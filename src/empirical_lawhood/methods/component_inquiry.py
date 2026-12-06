# SPDX-License-Identifier: MPL-2.0
"""Prospective within-world omission of a component of a measured contact or pair."""

from copy import deepcopy

from empirical_lawhood.methods.online_contacts import parent, sample_match
from empirical_lawhood.methods.online_procedures import AFTER, DURING, identity
from empirical_lawhood.methods.online_receivers import expressions, point, scope

MAX_AGE = 90
MAX_ATTEMPTS = 16
MATCH_SECONDS = 30
TIME_TOLERANCE = 0.015

RULE = {
    "arms": "full measured controls and exactly one active coordinate set to zero in one step",
    "nomination": "retained gated pair or two separately delivered matching compound contacts for an open receiver",
    "capacity": 1,
    "lease_seconds": MAX_AGE,
    "maximum_assigned_test_arms": MAX_ATTEMPTS,
    "order": "successive disjoint pairs, full/omitted then omitted/full; reverse initial order on alternate nominations",
    "support": "same clock, body, continuity, question, receiver and gate values at issue; original horizon and phase",
    "matching": "within 30 source seconds, equal positive measured stage doses and rechecked gate value; "
    "within 15 ms on the observed window span and both native stage spacing measures",
    "criterion": "both arms exhibit the frozen binary receiver event in one matched pair of each order; "
    "both orders require common measured exposure; any matched discordance ends the inquiry; jointly absent events supply no positive support",
    "use": "one later eligible omission on the same entry support, with its own delivery and outcome",
}


def active(controls):
    return tuple(sorted((k, float(v)) for k, v in controls.items() if float(v)))


def arm_steps(definition, arm):
    steps = deepcopy(definition["steps"])
    if arm == "omitted":
        steps[definition["stage"]]["controls"][definition["component"]] = 0
    return steps


def support(actor, receiver, gate):
    terms = expressions(receiver) + ([gate] if gate is not None else [])
    values = [actor._baseline(term) for term in terms]
    return values if all(value is not None for value in values) else None


def nomination(actor, mode, question, ordinal):
    """Select a measured origin. All controls, receivers and gates are anonymous here."""
    if mode == "procedure-test":
        records = sorted(
            actor.procedures.records.items(),
            key=lambda item: (item[1]["last_selected"], item[1]["formed"], item[0]),
        )
        for key, record in records:
            d = record["definition"]
            if question["receiver"] != d["gate"] or not any(
                len(active(s["controls"])) >= 2 for s in d["steps"]
            ):
                continue
            if support(actor, d["receiver"], d["gate"]) is None:
                continue
            return dict(
                steps=d["steps"],
                parents=d["parents"],
                receiver=d["receiver"],
                gate=d["gate"],
                horizon=d["horizon"],
                phase=d["observation_phase"],
                procedure=key,
                original_trial=d["original_trial"],
                requests=d["original_requests"],
                source_events=[r["event_sequence"] for r in d["original_receipts"]],
            )
    elif mode == "parameter" and "terms" not in question["receiver"]:
        term = question["receiver"]
        matches = {}
        for row in reversed(actor.construction_samples):
            controls = active(row["controls"])
            if len(controls) < 2 or not sample_match(row, term):
                continue
            key = (controls, row["requested_duration_ms"])
            if key in matches:
                first = matches[key]
                return dict(
                    steps=[
                        {
                            "controls": first["controls"],
                            "duration_ms": first["requested_duration_ms"],
                        }
                    ],
                    parents=[parent(first, term), parent(row, term)],
                    receiver=term,
                    gate=None,
                    horizon=question["horizon"],
                    phase=DURING if ordinal % 2 else AFTER,
                    procedure=None,
                    original_trial=None,
                    requests=[row["request_id"], first["request_id"]],
                    source_events=[
                        row["receipt_event_sequence"],
                        first["receipt_event_sequence"],
                    ],
                )
            matches[key] = row
    return None


def new_inquiry(actor, mode, question, seed, ordinal):
    components = [
        (i, key)
        for i, step in enumerate(seed["steps"])
        if len(active(step["controls"])) >= 2
        for key, _ in active(step["controls"])
    ]
    stage, component = components[ordinal % len(components)]
    entry = support(actor, seed["receiver"], seed["gate"])
    if entry is None:
        return None
    definition = {
        **seed,
        "entry": entry,
        "stage": stage,
        "component": component,
        "service_mode": mode,
        "question": question["id"],
        "continuity": actor.breaks,
        "nomination": point(actor.current),
        "scope": scope(actor.current),
        "reverse_first": bool(ordinal % 2),
    }
    return {
        "id": identity("omission", definition),
        "definition": definition,
        "assigned": 0,
        "first_arm": None,
        "supporting_pairs": {},
        "ready": False,
    }


def select_arm(actor, inquiry, question):
    d = inquiry["definition"]
    number = inquiry["assigned"]
    order = (number // 2 + int(d["reverse_first"])) % 2
    arm = "omitted" if inquiry["ready"] or (number % 2) != order else "full"
    basis = "prospective-component-omission"
    if inquiry["ready"]:
        basis = "use-supported-simplification"
    prior = inquiry["first_arm"]
    events = d["source_events"] + [d["nomination"]["sequence"]]
    if prior:
        events.append(prior["end"])
    proofs = inquiry["supporting_pairs"]
    for pair in proofs.values():
        events.extend(row["end"] for row in pair)
    descriptor = {
        "id": inquiry["id"],
        "component": d["component"],
        "stage": d["stage"],
        "arm": arm,
        "role": basis,
        "attempt": number + 1,
        "order": "omitted/full" if order else "full/omitted",
        "entry": d["entry"],
        "evidence_sequences": sorted(set(events)),
        "origin_requests": d["requests"],
        "origin_procedure": d["procedure"],
        "origin_trial": d["original_trial"],
        "full_steps": d["steps"],
        "supporting_trials": {k: [r["trial"] for r in v] for k, v in proofs.items()},
    }
    inquiry["assigned"] += 1
    proposal = actor._seal_trial(
        "component-pair" if d["gate"] else "component-contact",
        question,
        d["receiver"],
        arm_steps(d, arm),
        d["parents"],
        d["horizon"],
        d["phase"],
        component_comparison=descriptor,
    )
    actor.evidence(
        "component-arm-assigned",
        comparison=inquiry["id"],
        trial=actor.trial["plan"]["id"],
        assignment=descriptor,
        start=point(actor.current),
    )
    return proposal


def result(actor, trial, status, reason):
    plan = trial["plan"]
    descriptor = plan["component_comparison"]
    window = trial.get("window") or {}
    span = trial.get("sample_span")
    if window and span is None and status in ("occurred", "absent"):
        span = repr(float(actor.current["source_time"]) - float(window["start_time"]))
    return {
        "trial": plan["id"],
        "arm": descriptor["arm"],
        "start": plan["start"],
        "end": actor.last_input_sequence,
        "status": status,
        "reason": reason,
        "requests": list(trial["requests"]),
        "receipts": [r.get("event_sequence") for r in trial["receipts"]],
        "doses": [r.get("applied_duration_ms") for r in trial["receipts"]],
        "span": span,
        "spacing": trial.get("spacing"),
        "gate_value": (trial.get("first_recheck") or {}).get("value"),
        "witnesses": window.get("witnesses", []),
    }


def exposure_difference(first, second, stages):
    if first["span"] is None or second["span"] is None:
        return "unscored-window"
    if (
        len(first["doses"]) != stages
        or first["doses"] != second["doses"]
        or any(not v for v in first["doses"])
    ):
        return "unmatched-dose"
    if abs(float(first["span"]) - float(second["span"])) > TIME_TOLERANCE:
        return "unmatched-window-span"
    if stages == 2:
        if first["gate_value"] != second["gate_value"] or first["gate_value"] is None:
            return "unmatched-gate"
        for k in ("onset_to_onset_seconds", "end_to_onset_seconds"):
            if (
                any(not row["spacing"] for row in (first, second))
                or abs(float(first["spacing"][k]) - float(second["spacing"][k]))
                > TIME_TOLERANCE
            ):
                return "unmatched-spacing"
    return None


def compare(first, second, stages):
    if first["arm"] == second["arm"]:
        raise ValueError("a component comparison requires opposite assignments")
    if any(
        row["status"] not in ("occurred", "absent") or row["span"] is None
        for row in (first, second)
    ):
        return "unscored-window"
    if (
        float(second["start"]["source_time"]) - float(first["start"]["source_time"])
        > MATCH_SECONDS
    ):
        return "outside-time-support"
    mismatch = exposure_difference(first, second, stages)
    if mismatch:
        return mismatch
    if first["status"] != second["status"]:
        return "discordant"
    return "both-occurred" if first["status"] == "occurred" else "both-absent"
