# SPDX-License-Identifier: MPL-2.0
"""Investigator-only MVD markers, weapon counters and exact ordered log matches."""

from collections import Counter
from hashlib import sha256
import json
import re

from .encounter_ledger import encoded
from .reel_demo import MARKER, frames, guards
from .rolling_blocks import file_hash

MESSAGES = re.compile(
    MARKER.pattern
    + rb"|\x09//wps (\d+) (\w+) (\d+) (\d+)\n\x00|\x08[\x00-\x04]([ -~]{2,200})\n\x00"
    + rb"|\x28([\x00-\x1f])(.{4})(\\[^\x00\n]{1,1024})\x00",
    re.S,
)


def log_prefix(db, path, size):
    if path is None:
        return {"status": "unavailable"}
    db.execute(
        "CREATE TABLE scratch.log_lines(number INTEGER PRIMARY KEY, message TEXT)"
    )
    db.execute("CREATE INDEX scratch.log_message ON log_lines(message,number)")
    digest = sha256()
    remaining, number = size, 0
    with path.open("rb") as stream:
        while remaining:
            line = stream.readline(min(remaining, 1024 * 1024))
            if not line:
                raise ValueError("server log ends before the selected byte cutoff")
            remaining -= len(line)
            digest.update(line)
            if not line.endswith(b"\n"):
                if remaining:
                    raise ValueError("server log line exceeds the reader bound")
                break
            number += 1
            if line.startswith(b"[") and line[20:22] == b"] ":
                db.execute(
                    "INSERT INTO scratch.log_lines VALUES(?,?)",
                    (number, line[22:].rstrip(b"\r\n").decode("latin1")),
                )
    return {
        "status": "selected",
        "bytes": size,
        "sha256": digest.hexdigest(),
        "complete_lines": number,
    }


def native_readout(ledger, movie, rolling, selected_sha, log, log_bytes):
    db = ledger.db
    server = log_prefix(db, log, log_bytes)
    if movie is None:
        return {"demo": {"status": "unavailable"}, "server_log": server}
    fingerprint = file_hash(movie)
    if selected_sha is not None and fingerprint != selected_sha:
        raise ValueError("loose demo differs from the operator's selected digest")
    count = end = milliseconds = guard_count = matched = line = 0
    previous, pending = None, []
    counters, changes = {}, Counter()
    slot_users, participant_changes = {}, Counter()

    def emit(offset, ms, kind, data):
        db.execute(
            "INSERT INTO demo_events VALUES(?,?,?,?)", (offset, ms, kind, encoded(data))
        )

    def emit_counter(offset, ms, record, after):
        before = record["previous_guard"]
        record["next_guard"] = after
        if (
            before
            and after
            and all(before[k] == after[k] for k in ("world", "generation", "user"))
            and before["user"] == record["slot_user"]
        ):
            participant_changes[record["weapon"]] += 1
            record["participant_slot_verified"] = True
            if (
                before["body"] == after["body"]
                and before["request"] == after["request"]
            ):
                row = db.execute(
                    """SELECT r.id,r.origin,r.record,l.terminal_sequence,l.server_applied_ms,p.record
                      FROM requests r JOIN request_ledger l ON l.id=r.id LEFT JOIN proposals p USING(token)
                      WHERE r.ordinal=? AND json_extract(r.record,'$.body_generation')=?
                      AND json_extract(r.record,'$.world_instance')=?
                      AND json_extract(r.record,'$.world_generation')=?""",
                    (
                        before["request"],
                        before["body"],
                        before["world"],
                        before["generation"],
                    ),
                ).fetchone()
                if row:
                    rid, origin, raw, receipt, dose, proposal = row
                    issued = json.loads(raw)
                    scope = tuple(
                        issued.get(k)
                        for k in (
                            "world_instance",
                            "world_generation",
                            "bridge_instance",
                            "connection_generation",
                        )
                    )
                    geometry = db.execute(
                        """SELECT count(*),min(z),max(z),min(vz),max(vz),min(seq),max(seq)
                        FROM worldline WHERE context=? AND body=? AND health>0""",
                        (ledger.source_clocks.get(scope), before["body"]),
                    ).fetchone()
                    plan = (
                        (json.loads(proposal)["scientific"].get("trial") or {})
                        if proposal
                        else {}
                    )
                    tid = plan.get("id")
                    assessment = (
                        db.execute(
                            "SELECT json_extract(record,'$.status') FROM outcomes WHERE category='assessments' AND id=? ORDER BY checkpoint DESC LIMIT 1",
                            (tid + ".outcome",),
                        ).fetchone()
                        if tid
                        else None
                    )
                    record["bracketed_request"] = {
                        "id": rid,
                        "origin": origin,
                        "attack": bool(issued["buttons"] & 1),
                        "terminal_sequence": receipt,
                        "server_applied_ms": dose,
                        "trial": tid,
                        "trial_outcome": assessment[0] if assessment else None,
                        "living_body": dict(
                            zip(
                                (
                                    "samples",
                                    "min_z",
                                    "max_z",
                                    "min_vz",
                                    "max_vz",
                                    "first_sequence",
                                    "last_sequence",
                                ),
                                geometry,
                            )
                        ),
                    }
        emit(offset, ms, "weapon-counter", record)

    with movie.open("rb") as stream:
        for offset, milliseconds, _, payload in frames(stream, sealed_prefix=rolling):
            count += 1
            end = stream.tell()
            for m in MESSAGES.finditer(payload):
                if m[1]:
                    guard = next(guards(m[0], milliseconds, offset))
                    if guard.world not in ledger.native_worlds:
                        previous = None
                        for earlier_offset, earlier_ms, record in pending:
                            emit_counter(earlier_offset, earlier_ms, record, None)
                        pending.clear()
                        continue
                    guard_count += 1
                    previous = guard.record()
                    for earlier_offset, earlier_ms, record in pending:
                        emit_counter(earlier_offset, earlier_ms, record, previous)
                    pending.clear()
                elif m[2]:
                    slot, weapon, shots, hits = (
                        int(m[2]),
                        m[3].decode(),
                        int(m[4]),
                        int(m[5]),
                    )
                    key = slot, slot_users.get(slot), weapon
                    old = counters.get(key)
                    counters[key] = (shots, hits)
                    if old == counters[key] or (old is None and shots == hits == 0):
                        continue
                    changes[weapon] += 1
                    pending.append(
                        (
                            offset,
                            milliseconds,
                            {
                                "slot": slot,
                                "weapon": weapon,
                                "counts": [shots, hits],
                                "slot_user": slot_users.get(slot),
                                "previous_counts": old,
                                "previous_guard": previous,
                            },
                        )
                    )
                elif m[7]:
                    slot_users[m[7][0]] = int.from_bytes(m[8], "little", signed=True)
                elif log:
                    message = m[6].decode("latin1")
                    row = db.execute(
                        "SELECT number FROM scratch.log_lines WHERE message=? AND number>? ORDER BY number LIMIT 1",
                        (message, line),
                    ).fetchone()
                    if row:
                        line = row[0]
                        matched += 1
                        emit(
                            offset,
                            milliseconds,
                            "matching-print",
                            {"line": line, "message": message},
                        )
    for offset, ms, record in pending:
        emit_counter(offset, ms, record, None)
    if movie.stat().st_size < end or file_hash(movie) != fingerprint:
        raise ValueError("selected demo changed during readback")
    if not rolling and ledger.native_worlds and not guard_count:
        raise ValueError("loose demo has no native guard in the selected world")
    first_contacts = {}
    for (
        offset,
        ms,
        raw,
    ) in db.execute("""SELECT offset,milliseconds,result FROM demo_events WHERE kind='weapon-counter'
                AND json_extract(result,'$.bracketed_request.attack')=1
                AND json_extract(result,'$.bracketed_request.origin')='online-el'
                AND json_extract(result,'$.bracketed_request.server_applied_ms')>0 ORDER BY milliseconds,offset,rowid"""):
        event = json.loads(raw)
        first_contacts.setdefault(
            event["weapon"],
            {
                "movie_ms": ms,
                "frame_offset": offset,
                "counter": event["counts"],
                **event["bracketed_request"],
            },
        )
    return {
        "demo": {
            "status": "verified",
            "scope": "sealed byte prefix"
            if rolling
            else "separately selected complete native movie",
            "sha256": fingerprint,
            "bytes": movie.stat().st_size,
            "complete_frames": count,
            "trailing_bytes": movie.stat().st_size - end,
            "last_movie_ms": milliseconds,
            "matching_world_guards": guard_count,
            "weapon_counter_changes": dict(changes),
            "participant_counter_changes": dict(participant_changes),
            "first_positive_attack_by_weapon": first_contacts,
        },
        "server_log": dict(server, ordered_matching_prints=matched if log else None),
    }
