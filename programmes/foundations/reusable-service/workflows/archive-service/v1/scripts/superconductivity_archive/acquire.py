# SPDX-License-Identifier: CC-BY-4.0
"""Acquire or verify original public files using a reviewed source list and SHA-256 lock."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
ROOT = Path("/media/chevre/EL/empirical-lawhood/artifacts/superconductivity-portfolio")
REV = "20261201"


def hashes(path):
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(2**20), b""):
            sha.update(chunk)
            md5.update(chunk)
    return {"sha256": sha.hexdigest(), "md5": md5.hexdigest(), "bytes": path.stat().st_size}


def fetch(record, source, locked, online):
    name = record["name"]
    if Path(name).name != name:
        raise ValueError(name)
    path = source / name
    expected = locked.get(name, {})
    md5 = record.get("md5") or expected.get("md5")
    if not path.exists():
        if not online:
            raise FileNotFoundError(path)
        last = None
        for attempt in range(3):
            for url in record["urls"]:
                try:
                    request = Request(url, headers={"User-Agent": "Empirical-Lawhood research archive/1.0"})
                    with tempfile.NamedTemporaryFile(dir=source, delete=False) as out:
                        tmp = Path(out.name)
                        try:
                            with urlopen(request, timeout=50) as response:
                                shutil.copyfileobj(response, out, length=2**20)
                            out.flush()
                            digest = hashes(tmp)
                            if md5 and digest["md5"] != md5:
                                raise ValueError(f"Published MD5 differs for {name}")
                            if expected and digest["sha256"] != expected["sha256"]:
                                raise ValueError(f"Locked bytes differ for {name}")
                            os.replace(tmp, path)
                        finally:
                            tmp.unlink(missing_ok=True)
                    break
                except Exception as error:
                    last = error
            if path.exists():
                break
            time.sleep(attempt + 1)
        if not path.exists():
            raise RuntimeError(f"{name}: {last}")
    digest = hashes(path)
    if md5 and digest["md5"] != md5 or expected and digest != expected:
        raise ValueError(f"Cached source differs for {name}")
    print(f"{name}: {digest['bytes']:,} bytes", flush=True)
    return name, digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--names", nargs="+")
    args = parser.parse_args()
    sources = json.loads((HERE / "sources.json").read_text())
    lock = HERE / "source-lock.json"
    locked = json.loads(lock.read_text()) if lock.exists() else {}
    if args.names:
        sources = [s for s in sources if s["name"] in args.names]
        if {s["name"] for s in sources} != set(args.names):
            raise ValueError("Unknown source selection")
    if not args.online and set(s["name"] for s in sources) - locked.keys():
        raise ValueError("Offline verification requires the document's source lock")
    source = args.root / "sources" / REV
    source.mkdir(parents=True, exist_ok=True)
    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fetch, item, source, locked, args.online) for item in sources]
        for future in futures:
            try:
                name, value = future.result()
                locked[name] = value
            except Exception as error:
                errors.append(str(error))
    if args.online:
        lock.write_text(json.dumps(locked, indent=2, sort_keys=True) + "\n")
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
