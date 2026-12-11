# SPDX-License-Identifier: MPL-2.0
"""Current EL execution for selected historical response studies."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from empirical_lawhood.api.study_requests import parse_study_selection


def _design(study, seed, mode):
    from empirical_lawhood.api.historical_response import preparations, rf7

    if study == "sci01":
        from empirical_lawhood.api.historical_response.sci01 import design

        return design()
    if study == "rf7":
        return rf7.design(seed, mode)
    if study == "ra5":
        return preparations.ra5_design(seed, mode)
    if study == "pybamm-v8":
        return preparations.battery_design(seed, mode)
    if study == "x5":
        from empirical_lawhood.api.historical_response import x5

        return x5.design(seed, mode)
    from empirical_lawhood.api.historical_response.retained import design

    return design(study)


def main(selection):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "study", choices=("p3a11", "x5", "rf7", "p3a10", "ra5", "pybamm-v8", "sci01")
    )
    parser.add_argument(
        "operation",
        choices=(
            "prepare",
            "qualify",
            "develop",
            "acquire",
            "evaluate",
            "reduce",
            "compare",
            "read",
        ),
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        required=True,
        help="One new external workspace per study allocation.",
    )
    parser.add_argument("--mode", choices=("historical", "disjoint", "retained"))
    parser.add_argument("--seed", type=int, help="Seed for a new physical allocation.")
    parser.add_argument(
        "--previous",
        action="append",
        type=Path,
        help="Additional exposed workspace to exclude by physical coordinates.",
    )
    parser.add_argument(
        "--reserve-decisions",
        type=Path,
        help="Reviewed technical-loss receipts for a battery evaluation before reveal.",
    )
    args = parse_study_selection(parser, selection)
    from empirical_lawhood.api.historical_response.storage import (
        StudyProducts,
        source_identity,
    )
    from empirical_lawhood.science.evidence.evidence import OutcomeAccess

    study, op = args.study, args.operation
    retained = study in ("p3a10", "p3a11", "sci01")
    if op != "prepare" and any(
        x is not None for x in (args.mode, args.seed, args.previous)
    ):
        raise ValueError("allocation operands belong to prepare")
    if args.reserve_decisions and (study, op) != ("pybamm-v8", "evaluate"):
        raise ValueError("reserve decisions require a PyBaMM held evaluation")
    if op == "prepare":
        mode = args.mode or ("retained" if retained else None)
        if mode not in (("retained",) if retained else ("historical", "disjoint")):
            raise ValueError("select the study's allocation mode")
        if (mode == "disjoint") != (args.seed is not None) or (
            args.previous and mode != "disjoint"
        ):
            raise ValueError(
                "a disjoint study requires a seed and can exclude prior allocations"
            )
        seed = 20260720 if study == "rf7" and mode == "historical" else args.seed
        design = _design(study, seed, mode)
        exclusions = []
        for previous in args.previous or ():
            earlier = StudyProducts.open(previous, study, for_write=False)
            entry = earlier.read("issue")
            if study == "rf7":

                def physical(d):
                    return {
                        (v,) for split in d["physical_seeds"].values() for v in split
                    }
            else:

                def physical(d):
                    return set(map(tuple, d["physical_vectors"]))

            if physical(design) & physical(entry["design"]):
                raise ValueError(
                    "fresh physical allocation intersects a previous study"
                )
            exclusions.append(sha256(earlier.bytes("issue.json")).hexdigest())
        identity = source_identity(study)
        products = StudyProducts.open(args.workspace, study, new=True)
        digest = products.publish(
            "issue",
            {
                "study": study,
                "mode": mode,
                "seed": seed,
                "design": design,
                "workspace_identity": products.plane.root.contract.storage_root_id,
                "previous_issue_digests": exclusions,
                "implementation": identity,
            },
            access=OutcomeAccess.OUTCOME_BLIND,
        )
        print(json.dumps({"study": study, "mode": mode, "issue_sha256": digest}))
        return
    products = StudyProducts.open(args.workspace, study, for_write=op != "read")
    issue = products.read("issue")
    if (
        issue["study"] != study
        or issue["workspace_identity"] != products.plane.root.contract.storage_root_id
    ):
        raise ValueError("workspace and study issue differ")
    if op == "compare":
        from empirical_lawhood.api.historical_response.reference import compare

        print(json.dumps(compare(products, issue)))
        return
    if op == "read":
        name = next(
            (
                n
                for n in ("comparison", "result", "freeze", "qualification")
                if products.exists(n + ".json")
            ),
            "issue",
        )
        print(json.dumps(products.read(name), indent=2))
        return
    if issue["implementation"] != source_identity(study):
        raise ValueError(
            "study implementation or numerical environment differs from the issue"
        )
    from empirical_lawhood.api.historical_response.runner import operate

    result = operate(products, issue, op, args.reserve_decisions)
    print(json.dumps(result))
