# SPDX-License-Identifier: CC-BY-4.0
"""Stable reading copies for archive replays. Source bytes remain under their native names."""
import csv
from hashlib import sha256
import io
import json
from pathlib import Path


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def csv_bytes(rows):
    if not rows:
        raise ValueError("Empty table requires an explicit schema")
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode("utf-8")


def write_bytes(path, payload):
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"Different result already exists at {path}. Select a fresh run.")
        return
    with path.open("xb") as stream:
        stream.write(payload)


def write_csv(path, rows):
    write_bytes(path, csv_bytes(rows))


def write_json(path, result):
    write_bytes(path, (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True,
                                  allow_nan=False) + "\n").encode())


def source_fact(path, locator):
    return {"file": path.name, "bytes": path.stat().st_size, "sha256": digest(path), "locator": locator}
