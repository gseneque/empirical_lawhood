# SPDX-License-Identifier: MPL-2.0
"""Report native progress and reconcile an interrupted stage without opening a client."""

import argparse
import json
from pathlib import Path
from empirical_lawhood.api.quake_series.followon import status, validate_stage
from empirical_lawhood.api.quake_series.retention import interrupted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("status", "recover", "audit-routes"))
    parser.add_argument("stage", type=Path)
    a = parser.parse_args()
    root = a.stage.resolve()
    validate_stage(root)
    report = status(root)
    if a.operation == "audit-routes":
        from empirical_lawhood.adapters.quake.continued_audit import audit

        report["routes"] = audit(root)
    if a.operation == "recover":
        report["reconciliation"] = interrupted(root, report)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
