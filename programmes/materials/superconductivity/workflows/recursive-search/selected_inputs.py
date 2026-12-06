# SPDX-License-Identifier: MPL-2.0
"""Resolve the profile and authenticate the existing portfolio before any new assignments."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from sources import PORTFOLIO, PROJECT, RUN, SOURCE, STORE, digest, guard

ARCHIVE = PROJECT / "programmes/foundations/reusable-service/workflows/archive-service/v1/scripts/superconductivity_archive"


def verify_portfolio():
    subprocess.run([sys.executable, str(ARCHIVE / "acquire.py"), "--root", str(PORTFOLIO)], check=True)
    expected = json.loads((ARCHIVE / "large-source-lock.json").read_bytes())
    for kind in ("EPW", "QE"):
        folder = SOURCE / ("aiida-" + kind)
        for name, checksum in expected[kind].items():
            if digest(folder / name) != checksum:
                raise ValueError(f"Changed AiiDA {kind} inventory {name}")
        for lock in ("database-lock.json", "object-lock.json"):
            for row in json.loads((folder / lock).read_bytes()):
                relative = Path(row["member"]) if lock == "database-lock.json" else Path("objects", row["sha256"])
                member = folder / relative
                if not member.resolve().is_relative_to(folder) or member.stat().st_size != row["bytes"] or digest(member) != row["sha256"]:
                    raise ValueError(f"Changed AiiDA {kind} source {relative}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("run", "store", "portfolio", "verify-portfolio"))
    operation = parser.parse_args().operation
    guard()
    if (RUN / "run-index.json").exists():
        raise ValueError("The selected replay is already indexed. Use verify or select a fresh run.")
    if operation == "verify-portfolio":
        verify_portfolio()
    else:
        print({"run": RUN, "store": STORE, "portfolio": PORTFOLIO}[operation])
