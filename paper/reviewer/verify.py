# SPDX-License-Identifier: MPL-2.0
"""Run the seven offline checks on the selected RC3 evidence."""
from pathlib import Path
import os
import subprocess
import sys

CHECKS = (
    ("verify.py",),
    ("quake-e15/replay.py",),
    ("materials/verify.py",),
    ("brine/verify.py",),
    ("battery/verify.py",),
    ("quake-e19/reproduce.py", "reply"),
    ("quake-e19/reproduce.py", "expiry"),
)


def main():
    evidence = Path(__file__).resolve().parent / "evidence"
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    for check, *options in CHECKS:
        print("Checking", check, *options, flush=True)
        subprocess.run([sys.executable, "-B", str(evidence / check), *options],
                       env=env, cwd=evidence.parent, check=True)
    print("All seven offline reviewer checks passed.")


if __name__ == "__main__":
    main()
