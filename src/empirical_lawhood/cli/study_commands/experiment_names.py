# SPDX-License-Identifier: MPL-2.0
"""Find an experiment or identify an acquisition, reanalysis or verification."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from empirical_lawhood.api.experiment_names import experiment_names, named_experiment, run_citation
from empirical_lawhood.api.study_requests import parse_study_selection


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="List public names, with optional programme and historical-label filters.")
    listing.add_argument("--programme", help="Programme path relative to programmes/.")
    listing.add_argument("--label", help="Original short label, such as E1 or R17.")
    show = commands.add_parser("show", help="Show the scientific title, source and native selector.")
    show.add_argument("--experiment", required=True, help="Public experiment name.")
    record = commands.add_parser("record", help="Emit a public citation for retained protocol and result bytes.")
    record.add_argument("--experiment", required=True)
    record.add_argument("--run-id", required=True, help="Run identity from the original acquisition or analysis.")
    record.add_argument("--producing-commit", required=True)
    record.add_argument("--activity", required=True, choices=("acquisition", "reanalysis", "verification"))
    record.add_argument("--protocol", required=True, type=Path, help="Original protocol or design manifest bound by this run.")
    record.add_argument("--evidence", required=True, type=Path, help="Original result, series seal or evidence manifest.")
    args = parse_study_selection(parser, argv)
    if args.command == "list":
        result = [asdict(item) for item in experiment_names().values()
                  if (not args.programme or item.programme == args.programme)
                  and (not args.label or args.label.casefold() in {label.casefold() for label in item.historical_labels})]
    else:
        experiment = named_experiment(args.experiment)
        if args.command == "show":
            result = asdict(experiment)
        else:
            result = run_citation(experiment, run_id=args.run_id, producing_commit=args.producing_commit,
                                  activity=args.activity, protocol=args.protocol, evidence=args.evidence)
    print(json.dumps(result, indent=2, ensure_ascii=False))
