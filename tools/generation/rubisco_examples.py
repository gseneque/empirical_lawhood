# SPDX-License-Identifier: MPL-2.0
"""Project the disclosed kinetic and response examples from their declared source records."""

from decimal import Decimal as D
from empirical_lawhood.design.experiment_inputs import ExperimentInputBinding, ExperimentInputSelection
from empirical_lawhood.design.recursive_authoring import RecursiveStudyDraft
from empirical_lawhood.domains.rubisco.assay.records import AssayQuery
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.disclosed_examples import DisclosedAssumption
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.experiment_specification import PROTOCOL_ID as KINETIC_PROTOCOL, kinetic_experiment_specification
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.recursive_translation import kinetic_join_draft
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_supply import ApparentKineticConstants, JointKineticSupply, KineticSupplyContext, KineticSupplyMember, KineticSupportInterval, KineticTargetComparison
from empirical_lawhood.domains.rubisco.rubisco_response.disclosed_examples import disclosed_study
from empirical_lawhood.domains.rubisco.rubisco_response.experiment_specification import PROTOCOL_ID as RESPONSE_PROTOCOL, response_experiment_specification
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from pathlib import Path
import argparse

WORKFLOWS = Path(__file__).resolve().parents[2] / "programmes/biology/photosynthesis/workflows"


def kinetic_inputs():
    assumed = DisclosedAssumption("example.rubisco.kinetic-assumptions.v1",
        "Invented material and matched 298.15 K apparent-rate assay. Supplied constants 6,75,1,3000; "
        "reference bounds 5.46 and 238 are displayed values only, not authenticated challenge controls. "
        "A partial family lacks oxygenation kinetics; a rejected member remains in the denominator.")
    parent = ObjectIdentity.from_record(assumed.assumption_id, assumed)
    context = KineticSupplyContext("example.rubisco.context.v1", parent, parent, D("298.15"))
    constants = ApparentKineticConstants(D("6"), D("75"), D("1"), D("3000"))
    unknown = KineticSupportInterval(None, None)
    members = (
        KineticSupplyMember("example.case.a-supplied", "AVAILABLE",
            KineticSupportInterval(D("6"), D("6")), KineticSupportInterval(D("240"), D("240")),
            constants, (), (parent,)),
        KineticSupplyMember("example.case.b-partial", "AVAILABLE", unknown, unknown, None,
            ("kcat_o", "ko"), (parent,)),
        KineticSupplyMember("example.case.c-rejected", "FALSIFIED", unknown, unknown, None,
            ("unsupported-member",), (parent,)),
    )
    supply = JointKineticSupply("example.rubisco.supply.v1", context,
        tuple(row.member_id for row in members), members, "DISCLOSED_SYNTHETIC", None,
        ("unknown-biological-calibration", "unknown-constant-covariance"),
        ("no-mutation-to-kinetics-model", "supplied-apparent-kinetics-only"), 0)
    query = AssayQuery(D("10"), D("250"), D("2.5"))
    comparison = KineticTargetComparison("example.rubisco.comparison.v1",
        ObjectIdentity.from_record(context.context_id, context),
        KineticSupportInterval(D("5.46"), D("5.46")), KineticSupportInterval(D("238"), D("238")),
        (parent,), "DECLARED_CONDITIONAL_MATCH", D("0"))
    draft = kinetic_join_draft(supply, query, comparison, relative_tolerance=D("1e-10"))
    return {name:record.canonical_bytes() for name, record in (
        ("assumptions.json", assumed), ("supply.json", supply), ("query.json", query),
        ("comparison.json", comparison), ("draft.json", draft))}


def kinetic_study(inputs):
    filenames = {"material": ("assumptions.json", DisclosedAssumption),
        "supply": ("supply.json", JointKineticSupply), "query": ("query.json", AssayQuery),
        "comparison": ("comparison.json", KineticTargetComparison)}
    records = {key: decode_canonical_bytes(inputs[name], kind, maximum_bytes=None)
        for key, (name, kind) in filenames.items()}
    records["campaign"] = decode_canonical_bytes(inputs["draft.json"],
        RecursiveStudyDraft, maximum_bytes=None).campaign
    specification = kinetic_experiment_specification(
        specification_id="specification.rubisco-kinetic-experiment.exposed",
        campaign=records["campaign"], material=records["material"], supply=records["supply"],
        source_query=records["query"], comparison=records["comparison"])
    filenames["campaign"] = ("campaign.json", type(records["campaign"]))
    selection = ExperimentInputSelection("selection.rubisco-kinetic-experiment.original-sources", KINETIC_PROTOCOL,
        tuple(ExperimentInputBinding(key, specification.source_query if key == "query" else getattr(specification, key),
            filenames[key][0], len(record.canonical_bytes())) for key, record in sorted(records.items())))
    return {"campaign.json": records["campaign"].canonical_bytes(),
        "experiment.json": specification.canonical_bytes(), "experiment-sources.json": selection.canonical_bytes()}


def response_study():
    study = disclosed_study()
    specification = response_experiment_specification(study)
    selection = ExperimentInputSelection("selection.rubisco-response.original-source", RESPONSE_PROTOCOL,
        (ExperimentInputBinding("study", study.identity, "study.json", len(study.canonical_bytes())),))
    return {"experiment.json": specification.canonical_bytes(), "experiment-sources.json": selection.canonical_bytes(),
            "study.json": study.canonical_bytes()}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    inputs = kinetic_inputs()
    studies = {
        "rubisco-kinetic-join": {**inputs, **kinetic_study(inputs)},
        "rubisco-response": response_study(),
    }
    missing = {}
    for study, records in studies.items():
        for name, payload in records.items():
            path = WORKFLOWS / study / name
            if path.is_file():
                if path.read_bytes() != payload:
                    raise SystemExit(f"Published example differs at {study}/{name}. Select a successor identity.")
            elif args.check:
                raise SystemExit(f"Missing published example at {study}/{name}")
            else:
                missing[path] = payload
    for path, payload in missing.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(payload)
