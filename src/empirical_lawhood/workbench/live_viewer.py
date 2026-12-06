# SPDX-License-Identifier: MPL-2.0
"""Serve the two-page released viewer from a bounded in-memory presentation cache."""
from __future__ import annotations

import argparse
import hashlib
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from empirical_lawhood.api.live_view import MAX_BYTES, MAX_HISTORY, MAX_SOURCE_BYTES, PROGRAMMES, SAFE, _stamp, canonical, read_json, validate_snapshot

ASSET_NAMES = {"index.html", "style.css", "app.mjs", "model.mjs"}
CSP = ("default-src 'none'; script-src 'self' https://www.youtube.com https://s.ytimg.com; "
       "style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "frame-src https://www.youtube.com https://www.youtube-nocookie.com; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'self'")


class ViewCache:
    """An independent poller loads only approved presentation and evidence bytes.

    HTTP handlers cannot open run directories, call a scientific reader, or
    change source selection. Disk I/O depends on the poll cadence, not visitors.
    """
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.lock = threading.Lock()
        self.snapshots = {}
        self.histories = {}
        self.history_index = {}
        self.evidence = {}
        self.last_error = {}
        self.reloads = 0
        self.bytes_loaded = 0
        self.load_seconds = 0.0
        self.stop_event = threading.Event()
        self._fingerprints = {}

    def refresh(self):
        started = time.perf_counter()
        for programme in PROGRAMMES:
            path = self.directory / (programme + ".json")
            try:
                stat = path.stat()
                fingerprint = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
                if self._fingerprints.get(programme) == fingerprint:
                    continue
                value, raw = read_json(path, MAX_BYTES)
                validate_snapshot(value, programme)
                receipt, _ = read_json(self.directory / "bindings" / (programme + ".json"), MAX_BYTES)
                if (receipt.get("schema") != "el.live-view-selection-receipt.v1"
                        or receipt.get("programme") != programme
                        or receipt.get("snapshot_sha256") != hashlib.sha256(raw).hexdigest()
                        or any(receipt.get(key) != value["identity"][key] for key in ("selection_id", "publisher_generation", "run_id"))):
                    raise ValueError("snapshot lacks its selected publication binding")
                with self.lock:
                    previous = self.snapshots.get(programme)
                if previous is not None:
                    old, new = previous[1]["identity"], value["identity"]
                    if old["publisher_generation"] == new["publisher_generation"]:
                        if (new["sequence"] < old["sequence"]
                                or new["sequence"] == old["sequence"] and previous[0] != raw
                                or any(old[key] != new[key] for key in ("selection_id", "run_id", "actor_id", "dependence_root", "materials", "source_revision", "source_reference"))
                                or previous[1]["publication"].get("sequence_basis", "publication-ordinal") != value["publication"].get("sequence_basis", "publication-ordinal")):
                            raise ValueError("cache receiver rejects identity, ordering or byte substitution")
                    elif not receipt.get("explicit_replacement"):
                        raise ValueError("new source generation lacks explicit replacement")
                history, index = {}, []
                candidates = sorted((self.directory / "history" / programme).glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)[:MAX_HISTORY]
                for item in candidates:
                    if not SAFE.fullmatch(item.stem):
                        continue
                    try:
                        old, old_raw = read_json(item, MAX_BYTES)
                        validate_snapshot(old, programme)
                    except (ValueError, OSError, TypeError, KeyError):
                        continue
                    history[item.stem] = (old_raw, old)
                    index.append(dict(id=item.stem, run_id=old["identity"]["run_id"], source_date=old["time"]["source_date"], published_at_utc=old["time"]["published_at_utc"], activity=old["state"]["activity"]))
                with self.lock:
                    self.snapshots[programme] = (raw, value)
                    self.histories[programme] = history
                    self.history_index[programme] = canonical(dict(windows=index, retained_limit=MAX_HISTORY, description="Retained presentation windows only; not complete primary custody"))
                    self.last_error.pop(programme, None)
                self._fingerprints[programme] = fingerprint
                self.bytes_loaded += len(raw) + sum(len(item[0]) for item in history.values())
            except (OSError, ValueError, TypeError, KeyError):
                # Revocation or malformed input clears the public cache. A
                # publisher outage alone leaves unchanged valid bytes dated.
                with self.lock:
                    self.snapshots.pop(programme, None)
                    self.histories.pop(programme, None)
                    self.history_index.pop(programme, None)
                    self.last_error[programme] = "Released source unavailable"
                self._fingerprints.pop(programme, None)
        manifest_path = self.directory / "source-manifest.json"
        try:
            stat = manifest_path.stat()
            fingerprint = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
            if self._fingerprints.get("manifest") != fingerprint:
                manifest, _ = read_json(manifest_path, MAX_BYTES)
                if manifest.get("schema") != "el.live-view-source-selection.v1" or len(manifest["evidence"]) > 12:
                    raise ValueError("unsupported release manifest")
                evidence = {}
                for name, selected in manifest["evidence"].items():
                    if not SAFE.fullmatch(name) or not name.endswith((".json", ".md")):
                        raise ValueError("invalid release filename")
                    target = self.directory / "evidence" / name
                    if target.is_symlink():
                        raise ValueError("evidence releases must be regular local files")
                    with target.open("rb") as stream:
                        raw = stream.read(MAX_SOURCE_BYTES + 1)
                    if len(raw) > MAX_SOURCE_BYTES or len(raw) != selected["bytes"] or hashlib.sha256(raw).hexdigest() != selected["sha256"]:
                        raise ValueError("released evidence bytes changed")
                    evidence[name] = raw
                with self.lock:
                    self.evidence = evidence
                self._fingerprints["manifest"] = fingerprint
        except (ValueError, OSError, TypeError, KeyError):
            with self.lock:
                self.evidence = {}
            self._fingerprints.pop("manifest", None)
        self.reloads += 1
        self.load_seconds += time.perf_counter() - started

    def run(self, interval=1.0):
        while not self.stop_event.wait(interval):
            self.refresh()

    def get_snapshot(self, programme, history_id=None):
        with self.lock:
            selected = self.histories.get(programme, {}).get(history_id) if history_id else self.snapshots.get(programme)
        if selected is None:
            return 503, canonical(dict(status="unavailable", message="No valid released presentation is available."))
        raw, value = selected
        expiry = _stamp(value["publication"]["expires_at_utc"])
        if expiry is not None and datetime.now(timezone.utc) >= expiry:
            return 410, canonical(dict(status="withdrawn", message="This presentation release has expired."))
        return 200, raw


def handler_for(cache):
    assets = {name: files("empirical_lawhood").joinpath("package_data", "live_viewer", name).read_bytes() for name in ASSET_NAMES}

    class Handler(BaseHTTPRequestHandler):
        server_version = "EL-Live"

        def log_message(self, format, *args):
            # Public requests do not print selected local paths or source text.
            pass

        def do_POST(self):
            self.respond(405, b"Read-only viewer.\n", "text/plain; charset=utf-8")

        do_PUT = do_DELETE = do_PATCH = do_POST

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/":
                self.send_response(302)
                self.send_header("Location", "/rubisco")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path in ("/rubisco", "/quake"):
                self.respond(200, assets["index.html"], "text/html; charset=utf-8")
                return
            if path.startswith("/assets/") and path[8:] in ASSET_NAMES - {"index.html"}:
                name = path[8:]
                self.respond(200, assets[name], "text/javascript; charset=utf-8" if name.endswith(".mjs") else "text/css; charset=utf-8")
                return
            if path.startswith("/api/snapshots/") and path[15:] in PROGRAMMES:
                status, raw = cache.get_snapshot(path[15:])
                self.respond(status, raw, "application/json")
                return
            parts = path.strip("/").split("/")
            if len(parts) in (3, 4) and parts[:2] == ["api", "history"] and parts[2] in PROGRAMMES:
                if len(parts) == 3:
                    with cache.lock:
                        raw = cache.history_index.get(parts[2], b'{"windows":[],"retained_limit":32}')
                    self.respond(200, raw, "application/json")
                elif SAFE.fullmatch(parts[3]):
                    status, raw = cache.get_snapshot(parts[2], parts[3])
                    self.respond(status, raw, "application/json")
                else:
                    self.respond(404, b"Not found.\n", "text/plain")
                return
            if path.startswith("/evidence/"):
                with cache.lock:
                    raw = cache.evidence.get(path[10:])
                if raw is not None:
                    self.respond(200, raw, "application/json" if path.endswith(".json") else "text/plain; charset=utf-8")
                    return
            if path == "/health":
                with cache.lock:
                    value = dict(status="viewer-only", programmes={p: "cached" if p in cache.snapshots else "unavailable" for p in PROGRAMMES}, cache_refreshes=cache.reloads, cumulative_bytes_loaded=cache.bytes_loaded, cumulative_load_seconds=cache.load_seconds, maximum_snapshot_bytes=MAX_BYTES, maximum_history_windows_per_programme=MAX_HISTORY, native_calls=0, scientific_reconstruction_calls=0)
                self.respond(200, canonical(value), "application/json")
                return
            self.respond(404, b"Not found.\n", "text/plain; charset=utf-8")

        def respond(self, status, raw, media_type):
            tag = '"' + hashlib.sha256(raw).hexdigest() + '"'
            if status == 200 and self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.send_header("ETag", tag)
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                return
            self.send_response(status)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store" if status != 200 else "no-cache")
            self.send_header("ETag", tag)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            if self.command != "HEAD":
                try:
                    self.wfile.write(raw)
                except (BrokenPipeError, ConnectionResetError):
                    pass

    return Handler


def make_server(directory, host="127.0.0.1", port=8765):
    cache = ViewCache(directory)
    cache.refresh()
    server = ThreadingHTTPServer((host, port), handler_for(cache))
    server.daemon_threads = True
    return server, cache


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    server, cache = make_server(args.directory, args.host, args.port)
    thread = threading.Thread(target=cache.run, daemon=True)
    thread.start()
    print(f"EL Live: http://{args.host}:{server.server_port}/rubisco and /quake", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        cache.stop_event.set()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    main()
