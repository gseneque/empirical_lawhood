# SPDX-License-Identifier: MPL-2.0
"""Run a local fixed E19d replication. This command cannot grant protected admission."""

import argparse
import os
from pathlib import Path

from empirical_lawhood.api.quake_series.fixed import commission, operate


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    cmd = parser.add_subparsers(dest="command", required=True)
    cmd.add_parser("analyse")
    cmd.add_parser("commit-stream").add_argument("selection", type=Path)
    for name in ("issue", "preflight"):
        cmd.add_parser(name).add_argument("author", type=Path)
    run = cmd.add_parser("batch")
    run.add_argument("number", type=int, choices=[1, 2])
    run.add_argument("--reconcile", action="store_true")
    a = parser.parse_args()
    root = a.root.resolve(strict=True)
    if a.command == "analyse":
        from empirical_lawhood.api.quake_series.fixed import closeout

        closeout.run(root)
    if a.command == "commit-stream":
        commission.commit(root, a.selection)
    if a.command == "issue":
        commission.bind(root, a.author)
    if a.command == "preflight":
        commission.preflight(root, a.author)
    if a.command == "batch":
        operate.run(root, a.number, resume=a.reconcile)


if __name__ == "__main__":
    main()
