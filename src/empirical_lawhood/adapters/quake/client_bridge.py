# SPDX-License-Identifier: MPL-2.0
"""Bounded, once-contact Unix transport to the patched ordinary ezQuake client."""
from __future__ import annotations

import collections
import hashlib
import json
import select
import socket
import threading
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from empirical_lawhood.domains.quake.native_contracts import MAX_MESSAGE_BYTES, PROTOCOL, validate_request


class _NativeIntake:
    """Receive once in wire order while the recorder persists the previous batch."""

    def __init__(self, sock: socket.socket, maximum_records: int, fixture_stall: float = 0):
        self.sock = sock
        self.maximum_records = maximum_records
        self.records: collections.deque[tuple[bytes, int, str]] = collections.deque()
        self.buffered_bytes = 0
        self.maximum_bytes = 8 * 1024 * 1024
        self.peak_records = self.peak_bytes = 0
        self.condition = threading.Condition()
        self.stopped = threading.Event()
        self.fixture_stall = fixture_stall
        self.failure: Exception | None = None
        self.thread = threading.Thread(target=self._receive, name="quake-native-intake", daemon=True)
        self.thread.start()

    def _receive(self) -> None:
        stall_at = time.monotonic() + 18 if self.fixture_stall else None
        try:
            while not self.stopped.is_set():
                if stall_at is not None and time.monotonic() >= stall_at:
                    self.stopped.wait(self.fixture_stall)
                    stall_at = None
                if not select.select([self.sock], [], [], 0.1)[0]:
                    continue
                raw, _, flags, _ = self.sock.recvmsg(MAX_MESSAGE_BYTES)
                arrival = time.monotonic_ns()
                arrival_utc = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                if flags & socket.MSG_TRUNC:
                    raise ValueError("native bridge message exceeded selected byte bound")
                if not raw:
                    raise ConnectionError("native bridge closed; continuity requires explicit review")
                with self.condition:
                    self.condition.wait_for(lambda: self.stopped.is_set() or (
                        len(self.records) < self.maximum_records
                        and self.buffered_bytes + len(raw) <= self.maximum_bytes))
                    if self.stopped.is_set():
                        break
                    self.records.append((raw, arrival, arrival_utc))
                    self.buffered_bytes += len(raw)
                    self.peak_records = max(self.peak_records, len(self.records))
                    self.peak_bytes = max(self.peak_bytes, self.buffered_bytes)
                    self.condition.notify_all()
        except (ValueError, OSError) as error:
            with self.condition:
                self.failure = error
                self.condition.notify_all()

    def read(self, timeout: float) -> tuple[bytes, int, str] | None:
        with self.condition:
            self.condition.wait_for(lambda: self.records or self.failure or self.stopped.is_set(), timeout)
            if self.records:
                item = self.records.popleft()
                self.buffered_bytes -= len(item[0])
                self.condition.notify_all()
                return item
            if self.failure is not None:
                raise self.failure
            return None

    def close(self) -> None:
        self.stopped.set()
        with self.condition:
            self.condition.notify_all()
        self.thread.join()


class QuakeClientBridge:
    """One connection. Publication of intent is the caller's responsibility.

    A missing receipt never authorizes a second send. Reconciliation only reads
    received messages. Observation bytes remain exactly those delivered by the
    client, while ``received_monotonic_ns`` describes Python arrival separately.
    """

    def __init__(self, socket_path: str | Path, *, max_pending: int = 1024, intake_records: int | None = None,
                 fixture_stall: float = 0):
        if not 8 <= max_pending <= 65536:
            raise ValueError("max_pending must be between 8 and 65536")
        self.socket_path = str(socket_path)
        self.fixture_stall = fixture_stall
        self.native_queue = None
        self.max_pending = max_pending
        self.intake_records = max_pending if intake_records is None else intake_records
        if type(self.intake_records) is not int or not 8 <= self.intake_records <= 65536:
            raise ValueError('intake_records must be between 8 and 65536')
        self._socket: socket.socket | None = None
        self._intake: _NativeIntake | None = None
        self._read_failure: Exception | None = None
        self._pending: collections.deque[dict[str, Any]] = collections.deque()
        self._receipts: collections.OrderedDict[str, dict[str, Any]] = collections.OrderedDict()
        self._contacted: dict[str, str] = {}
        self._highest_request_sequence = 0
        self.handshake: dict[str, Any] | None = None
        self.write_clock = None

    def connect(self, timeout: float = 5.0) -> dict[str, Any]:
        if self._socket is not None:
            raise RuntimeError("bridge already connected")
        self._read_failure = None
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self._socket = sock
        try:
            sock.settimeout(timeout)
            sock.connect(self.socket_path)
            self._intake = _NativeIntake(sock, self.intake_records, self.fixture_stall)
            greeting = self._read(timeout)
            if not greeting or greeting.get("type") != "hello" or greeting.get("schema") != PROTOCOL:
                raise ValueError("native client bridge protocol mismatch")
            self.handshake = greeting
            return greeting
        except BaseException:
            self.close()
            raise

    def _read(self, timeout: float) -> dict[str, Any] | None:
        if self._intake is None:
            if self._read_failure is not None:
                raise self._read_failure
            raise RuntimeError("bridge is not connected")
        try:
            item = self._intake.read(max(0.0, timeout))
        except (ValueError, OSError) as error:
            self._read_failure = error
            self.close()
            raise
        if item is None:
            return None
        raw, arrival, arrival_utc = item
        value = json.loads(raw)
        if not isinstance(value, dict) or value.get("schema") != PROTOCOL:
            self.close()
            raise ValueError("invalid bridge record")
        value["raw_delivered_hex"] = raw.hex()
        if "transfer_native_queue" in value:
            self.native_queue = value["transfer_native_queue"]
        value["received_monotonic_ns"] = arrival
        value["received_at_utc"] = arrival_utc
        if value.get("type") == "receipt" and isinstance(value.get("request_id"), str):
            self._receipts[value["request_id"]] = value
            self._receipts.move_to_end(value["request_id"])
            while len(self._receipts) > self.max_pending:
                self._receipts.popitem(last=False)
        return value

    def receive(self, timeout: float = 1.0) -> dict[str, Any] | None:
        return self._pending.popleft() if self._pending else self._read(timeout)

    def intake_occupancy(self):
        with self._intake.condition:
            q = self._intake
            return {'maximum_records': q.maximum_records, 'peak_records': q.peak_records,
                    'maximum_bytes': q.maximum_bytes, 'peak_bytes': q.peak_bytes}

    def submit(self, request: Mapping[str, Any], *, timeout: float = 1.0) -> dict[str, Any]:
        value = validate_request(request)
        encoded = json.dumps({"type": "request", "schema": PROTOCOL, **value}, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        digest = hashlib.sha256(encoded).hexdigest()
        request_id = value["request_id"]
        if request_id in self._contacted:
            if self._contacted[request_id] != digest:
                raise ValueError("request identity reused with different operands")
            return self._receipts.get(request_id, {"status": "unknown_effect_do_not_repeat", "request_id": request_id})
        if value["request_sequence"] <= self._highest_request_sequence:
            raise ValueError("request sequence must advance; pruned effects cannot be replayed")
        if self._socket is None or self._intake is None:
            raise RuntimeError("bridge is not connected")
        if self._intake.failure is not None:
            raise self._intake.failure
        if self.handshake is None or value["bridge_instance"] != self.handshake["bridge_instance"]:
            raise ValueError("request belongs to another native bridge instance")
        # This frontier advances before contact, including a short/failed send.
        self._highest_request_sequence = value["request_sequence"]
        self._contacted[request_id] = digest
        while len(self._contacted) > self.max_pending:
            del self._contacted[next(iter(self._contacted))]
        begin = time.monotonic_ns() if self.write_clock is not None else None
        sent = 0
        try:
            sent = self._socket.send(encoded)
            if sent != len(encoded):
                raise OSError("incomplete native contact")
        except OSError:
            return {"status": "unknown_effect_do_not_repeat", "request_id": request_id}
        finally:
            if begin is not None:
                self.write_clock(request_id,begin,time.monotonic_ns(),sent==len(encoded))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            record = self._read(deadline - time.monotonic())
            if record is None:
                break
            if len(self._pending) >= self.max_pending:
                self.close()
                raise BufferError("actor intake backpressure: bridge closed with effects unresolved")
            self._pending.append(record)
            if record.get("type") == "receipt" and record.get("request_id") == request_id:
                return record
        return {"status": "unknown_effect_do_not_repeat", "request_id": request_id}

    def reconcile(self, request_id: str) -> dict[str, Any] | None:
        """Return a retained reply; do not send, poll a command or infer application."""
        return self._receipts.get(request_id)

    def close(self) -> None:
        if self._intake is not None:
            self._intake.close()
            self._intake = None
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def __enter__(self) -> QuakeClientBridge:
        self.connect()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
