# SPDX-License-Identifier: MPL-2.0
"""Issue an archive-only, structure-matched specimen screen before opening reference outcomes."""

from fractions import Fraction
import random

from .transition_service import verdict


def issue(evidence, spec):
    gate = spec["primary_strict_gate_K"]
    assigned = {record["material"]: dict(record, workchain_uuid=uid, gate=verdict(record, gate))
                for uid, record in evidence.items()}
    if len(assigned) != len(evidence) or len(assigned) != spec["roster"]:
        raise ValueError("roster must have one distinct accession for each assigned workchain")
    above = sorted((a for a, e in assigned.items() if e["kind"] == "crossing" and e["gate"] is True),
                   key=lambda a: (-assigned[a]["kelvin"], a))
    below = sorted((a for a, e in assigned.items() if e["kind"] == "crossing" and e["gate"] is False),
                   key=lambda a: (-assigned[a]["kelvin"], a))
    missing = sorted(a for a, e in assigned.items() if e["gate"] is None)
    size = spec["slots_per_policy"]
    if spec["redirected_slots"] != 2 or len(above) < size or not below or not missing or size < 2:
        raise ValueError("frozen capacity requires qualifying, near-threshold and censored accessions")
    field = set(above[:size])
    alternative = set([*above[:size-2], below[0], missing[0]])
    nominations = field | alternative
    rng = random.Random(spec["random_seed"])
    # Every accession outside the union has positive inclusion probability.
    # Nominees for either policy have probability one in the common adjudication.
    audit, probability, stratum = set(), {}, {}
    for name, qualifies in (("qualified", True), ("below-or-unresolved", False)):
        pool = sorted(a for a, e in assigned.items() if a not in nominations and (e["gate"] is True) == qualifies)
        if not pool:
            continue
        n = min(len(pool), spec["audit_draws_per_nonempty_reject_stratum"])
        if n < 1:
            raise ValueError("a nonempty reject stratum lacks an audit draw")
        audit.update(rng.sample(pool, n))
        for accession in pool:
            probability[accession] = str(Fraction(n, len(pool)))
            stratum[accession] = name
    selected = nominations | audit
    if len(selected) != spec["unique_request_cap"]:
        raise ValueError("source roster no longer supports the prescribed common request count")
    return {a: dict(workchain_uuid=e["workchain_uuid"], qualified_gate=e["gate"], source_kind=e["kind"],
                    source_limit_or_crossing_K=e["kelvin"], field_nomination=a in field,
                    alternative_nomination=a in alternative, audit_selected=a in audit,
                    reference_requested=a in selected, inclusion_probability=probability.get(a, "1"),
                    sampling_stratum=stratum.get(a, "nominated"))
            for a, e in sorted(assigned.items())}


def blank_receipts(roster, spec):
    return [dict(accession=a, workchain_uuid=entry["workchain_uuid"],
                 **{field: None for field in spec["eligibility_fields"]}, adjudicated_above_gate=None)
            for a, entry in roster.items() if entry["reference_requested"]]


def read_controls(roster, archive, spec):
    controls = {}
    for row in archive:
        key = row["assignment"]
        if key not in roster:
            raise ValueError("historical assessment outside the assignment")
        if row["after"] is not True:
            continue
        report = row["primary_report"]
        if (report["accession"] != key or report["sample"] != row["physical_sample_unit"] or
                not report["probe"] or report["pressure"] != "reported ambient" or
                not report["measurement_floor_K"] <= spec["primary_strict_gate_K"] < report["temperature_K"]):
            raise ValueError("positive control lost accession, specimen, pressure, probe or temperature match")
        controls[key] = report
    if set(controls) != set(spec["expected_published_control_accessions"]):
        raise ValueError("independently known controls changed")
    return controls


def evaluate(roster, archive, spec):
    controls = read_controls(roster, archive, spec)
    n = len(roster)
    summary = {}
    for policy in ("field_nomination", "alternative_nomination"):
        confirmed = sum(roster[a][policy] for a in controls)
        summary[policy] = dict(nominated=sum(r[policy] for r in roster.values()),
            historical_control_nominees=confirmed, confirmed_controls_outside_nominations=len(controls)-confirmed,
            retrospective_correct_fraction_bounds=[confirmed/n, (n-len(controls)+confirmed)/n],
            prospective_correct_fraction_bounds=[0, 1])
    return dict(assigned_accessions=n, historical_assessments=len(archive), published_positive_controls=controls,
                adjudications_requested=sum(r["reference_requested"] for r in roster.values()),
                common_nominations=sum(r["field_nomination"] and r["alternative_nomination"] for r in roster.values()),
                audit_draws=sum(r["audit_selected"] for r in roster.values()), prospective_specimens=0,
                experimentally_verified_prospective_coverage=0, equivalent_lab_work="unmeasured",
                design_weighted_experimental_gain=None, policies=summary)
