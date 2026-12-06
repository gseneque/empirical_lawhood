# SPDX-License-Identifier: MPL-2.0
"""Select custody and source for a domain continuation."""
import argparse
from pathlib import Path

from empirical_lawhood.api.study_requests import parse_study_selection
from .custody import SelectedProgramme, add_custody_location_arguments, measured_programme


def run_continuation(domain, run, source_option, argv):
    parser = argparse.ArgumentParser(description=f"Continue the selected {domain} programme.")
    parser.add_argument("--launch-selected-programme", action="store_true", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--source-preflight", type=Path, required=True)
    parser.add_argument("--" + source_option, required=True, type=Path, dest="originals")
    add_custody_location_arguments(parser)
    args = parse_study_selection(parser, argv)
    if not args.label or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in args.label):
        parser.error("select a lowercase path label")
    args.domain = domain
    with measured_programme(SelectedProgramme(args), "SELECTED_CONTINUATION_COMPLETED") as programme:
        run(programme, args.originals)
