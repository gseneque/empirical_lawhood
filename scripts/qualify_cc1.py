# SPDX-License-Identifier: MPL-2.0
"""Bounded, exposed commissioning of the paired C2 assay on new starts."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import numpy as np
from empirical_lawhood.domains.matrix.cc1_response import matched


def save(path, data):
    with path.open("xb") as f:
        np.savez_compressed(f, **data)
        f.flush()
        os.fsync(f.fileno())
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pair(job):
    path, k, amp, slope = job
    start = time.process_time()
    inp = matched.start(k, amp, slope)
    receipt = save(path / f"{k}.issue.npz", inp)
    out = matched.evaluate(inp)
    digest = save(path / f"{k}.original.npz", out)
    return dict(root=k, issue=receipt, original=digest, cpu=time.process_time() - start)


def reload(path, record):
    result = []
    for key in ("issue", "original"):
        f = path / f"{record['root']}.{key}.npz"
        if hashlib.sha256(f.read_bytes()).hexdigest() != record[key]:
            raise ValueError("changed input")
        with np.load(f, allow_pickle=False) as data:
            result.append(dict(data))
    x, y = result
    if not np.array_equal(matched.fingerprint(**x), y["issued"]):
        raise ValueError("foreign input")
    return x, y


def write(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, allow_nan=False, sort_keys=True, indent=2)
        f.write("\n")


def run(path, workers):
    path.mkdir(mode=0o700, exist_ok=False)
    start = time.monotonic()
    manifest = dict(
        scope="DEVELOPMENT_ONLY",
        version=matched.VERSION,
        claim="assay",
        rules=matched.RULES,
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        fit=list(range(470100, 470104)),
        test=list(range(470200, 470216)),
        workers=workers,
    )
    write(path / "plan.json", manifest)
    pairs = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for phase in ("fit", "test"):
            scale = 1.0 if phase == "fit" else matched.calibrate(pairs)
            jobs = [(path, k, 0.03 if k % 2 else 1.0, scale) for k in manifest[phase]]
            records = list(pool.map(pair, jobs))
            write(path / f"{phase}.json", records)
            pairs = [reload(path, r) for r in records]
    result = []
    for x, y in pairs:
        w = y["winners"]
        result.append(
            dict(
                root=int(x["assigned"]),
                amplitude=float(x["amp"]),
                feasible=w.any(1).tolist(),
                shared=bool(w.all(0).any()),
                choices=x["choices"].tolist(),
                winners=w.tolist(),
                service=y["service"].astype(int).tolist(),
                steps=int(y["steps"]),
            )
        )
    write(
        path / "result.json",
        dict(manifest, scale=scale, rows=result, elapsed=time.monotonic() - start),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=3)
    a = p.parse_args()
    run(a.destination, a.workers)
