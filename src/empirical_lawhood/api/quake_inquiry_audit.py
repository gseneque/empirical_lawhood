# SPDX-License-Identifier: MPL-2.0
"""Read and compare situated inquiry at its original delivered frontier."""

from collections import deque
from hashlib import sha256
import json
import math
from statistics import median

from empirical_lawhood.adapters.quake.observations import contact_profile, control_menu
from empirical_lawhood.execution.operational_encounter import exact_json
from empirical_lawhood.methods.online_el import MAX_ANCHORS
from empirical_lawhood.methods.online_evidence import compare_forecasts
from empirical_lawhood.methods.online_graining import TIMED_FAMILY, previous_at
from empirical_lawhood.methods.online_igus import OnlineIGUS
from empirical_lawhood.methods.online_procedures import choose_consumer
from empirical_lawhood.methods.online_receivers import scope
from empirical_lawhood.methods.situated_igus import SituatedIGUS
from empirical_lawhood.methods.procedural_igus import ProceduralIGUS
from empirical_lawhood.methods.public_mark_igus import PublicMarkIGUS
from empirical_lawhood.methods.peer_response_igus import PeerResponseIGUS
from empirical_lawhood.methods.first_use_igus import FirstUseIGUS
from empirical_lawhood.methods.reidentification_igus import ReidentificationIGUS


class NumericalParents(SituatedIGUS):
    """Original chronological numerical register, including its displaced rows."""

    @property
    def construction_samples(self):
        return self.samples


class ExactEntries(SituatedIGUS):
    def _consumer(self, record, questions):
        return choose_consumer(
            record, questions, self.construction_samples, self.current, self._baseline
        )


class OriginalLease(SituatedIGUS):
    _service_numeric_queue = OnlineIGUS._service_numeric_queue
    _question_order = staticmethod(OnlineIGUS._question_order)
    _select_work = OnlineIGUS._select_work


class OrdinaryParentService(ProceduralIGUS):
    allow_reacquisition = False


class WithoutComponentOmission(ProceduralIGUS):
    allow_omission = False


def _participant(state):
    if state["schema"] == ReidentificationIGUS.schema:
        return ReidentificationIGUS
    if state["schema"] == FirstUseIGUS.schema:
        return FirstUseIGUS
    if state["schema"] == PeerResponseIGUS.schema:
        return PeerResponseIGUS
    if state["schema"] == PublicMarkIGUS.schema:
        return PublicMarkIGUS
    return ProceduralIGUS if state["schema"] == ProceduralIGUS.schema else SituatedIGUS


def choice(actor, context):
    proposal = actor.propose(context)
    if proposal is None:
        return {"kind": "hold", "sha256": None}
    sci = proposal["scientific"]
    trial = sci.get("trial") or {}
    return {
        "kind": proposal.get("kind", "contact"),
        "proposal_id": proposal["proposal_id"],
        "question_id": trial.get("question_id", sci.get("question_id")),
        "mode": trial.get("mode", sci.get("purpose")),
        "receiver": trial.get("receiver", sci.get("predicted_channels")),
        "controls": proposal.get("controls"),
        "duration_ms": proposal.get("duration_ms"),
        "parents": [p["request_id"] for p in trial.get("parents", ())],
        "sha256": sha256(exact_json(proposal).encode()).hexdigest(),
    }


def decisions(store, epoch, segment, duration_ms=64):
    if min(epoch, segment) < 1:
        raise ValueError("select a positive epoch and segment")
    cp = store.read(f"epochs/{epoch:08}/checkpoints/{segment:06}.json")
    if "inquiry_evidence" not in cp:
        raise ValueError("this checkpoint predates the situated decision record")
    result = []
    for event in cp["inquiry_evidence"]:
        if event["kind"] != "decision-opportunity":
            continue
        out = dict(event)
        result.append(out)
        if event["disposition"] not in ("hold", "observation", "contact"):
            out["replay"] = "inhibited-before-participant"
            continue
        state = store.read_ref(event["predecision"])["actor"]
        if state["last_input_sequence"] != event["cutoff"]:
            raise ValueError(
                "opportunity cutoff differs from its predecision checkpoint"
            )
        context = {
            "controls": control_menu(),
            "contact_profile": contact_profile(),
            "duration_ms": duration_ms,
            "contact_available": event["contact_available"],
        }
        factory = _participant(state)
        subject = factory(state)
        if issubclass(factory, PeerResponseIGUS):
            clock = next((r["clock_ns"] for r in cp["inquiry_evidence"] if r["kind"]=="public-mark-peer-decision-clock"
                          and r["cutoff"]==event["cutoff"]),None)
            context["peer_issue_monotonic_ns"] = clock
            allocation = next((r["offer"] for r in cp["inquiry_evidence"] if r["kind"]=="public-mark-peer-assignment"
                               and r["cutoff"]==event["cutoff"]), None)
            if issubclass(factory, FirstUseIGUS):
                ctx=next((r for r in cp["inquiry_evidence"] if r["kind"]=="public-mark-transfer-service"
                          and r["cutoff"]==event["cutoff"]),{})
                context["transfer_tie_seed"]=ctx.get("tie_seed","fixture")
                allocation = next((r for r in cp["inquiry_evidence"] if r["kind"]=="public-mark-transfer-assignment"
                                   and r["cutoff"]==event["cutoff"]), None)
            if allocation:
                subject.offer_port = lambda offer, rows: allocation["assigned"]
        factual = choice(subject, context)
        out.update(
            factual=factual, matches=factual["sha256"] == event["proposal_sha256"]
        )
        if not out["matches"]:
            continue
        modes = {item["mode"] for item in event["mode_search"]}
        alternatives = {}
        if issubclass(factory, ProceduralIGUS):
            options = {}
            if state["procedure_inquiry"]["return_work"] or modes.intersection(("ordered", "overlay")):
                options["ordinary-parent-service-on-factual-queue"] = "allow_reacquisition"
            if modes.intersection(("parameter", "procedure-test")):
                options["without-component-omission-on-factual-cut"] = "allow_omission"
            if issubclass(factory, PublicMarkIGUS) and state["public_mark_inquiry"]["heard"]:
                options["without-acquired-peer-mark-on-factual-cut"] = "allow_mark_associations"
            for rule, flag in options.items():
                alternative = factory(state)
                setattr(alternative, flag, False)
                alternatives[rule] = choice(alternative, context)
            out["local_rule_choices"] = alternatives
            continue
        if modes.intersection(("ordered", "overlay", "parameter", "procedure-supply")):
            alternatives["numerical-parents"] = NumericalParents
        if "procedure-supply" in modes:
            alternatives["exact-entry"] = ExactEntries
        agenda = state["receiver_engine"]
        if agenda["numeric_waiting"] or any(
            q.get("renewed_until") for q in state["work_questions"].values()
        ):
            alternatives["original-lease-on-factual-queue"] = OriginalLease
        out["local_rule_choices"] = {
            rule: choice(kind(state), context) for rule, kind in alternatives.items()
        }
    return {
        "epoch": epoch,
        "segment": segment,
        "opportunities": result,
        "changes": [
            e for e in cp["inquiry_evidence"] if e["kind"] != "decision-opportunity"
        ],
        "reference_scope": "one rule at this factual cutoff; earlier divergent actions and queue histories are unresolved",
        "live_contacts": 0,
    }


def _training(store, actor, ids, cutoff):
    from empirical_lawhood.api.quake_encounter import _operation_outcomes

    known = {s["request_id"]: s for s in actor.samples}
    rows = []
    for rid in ids:
        if rid not in known:
            directory = "operations/" + sha256(rid.encode()).hexdigest()
            for item in _operation_outcomes(store, directory, rid):
                saved = store.read_ref(item["checkpoint"])["actor"]["samples"]
                found = next((s for s in saved if s["request_id"] == rid), None)
                if found is not None:
                    known[rid] = found
                    break
        sample = known.get(rid)
        if sample is None or sample["end"]["sequence"] > cutoff:
            return []
        rows.append(sample)
    return rows


def _alternative(actor, proposal, candidate, rows, anchors, dose):
    sci = proposal["scientific"]
    recipe = sci["paired_comparison"]
    receiver = recipe["receiver"]
    current = actor.current
    actor.current = rows[-1][
        "start"
    ]  # Fit in the original training scope, even for a transferred operation.
    actor.samples = deque(rows, maxlen=128)
    model = actor.fit_description(receiver, candidate["family"], candidate["lag"])
    actor.current = current
    if model is None or model["training_requests"] != recipe["training_requests"]:
        return None
    anchors = [
        {
            **s,
            "previous": previous_at(s, candidate["lag"])
            if candidate["family"] == TIMED_FAMILY
            else s["previous"],
        }
        for s in anchors
    ]
    movements = [
        actor._context_distance(s["end"], None, s, {**model, "history_enabled": False})
        for s in anchors
    ]
    movements = [m for m in movements if math.isfinite(m)]
    if not movements:
        return None
    support = actor._support(
        {
            "model": model,
            "anchors": anchors,
            "radius": max(1e-6, median(movements)),
            "scope": {k: current[k] for k in ("context_id", "clock_id")},
            "record_distinction": sci.get("record_distinction"),
        }
    )
    rate = actor._prediction(model, proposal["controls"], dose)[0][receiver]
    return model, support, rate


def compare_forecast(store, request_id):
    from empirical_lawhood.api.quake_encounter import _operation_outcomes

    directory = "operations/" + sha256(request_id.encode()).hexdigest()
    request = store.read(directory + "/request.json")
    if json.loads(request["request_json"])["request_id"] != request_id:
        raise ValueError("request identity changed")
    out = {
        "request_id": request_id,
        "live_contacts": 0,
        "comparison": "investigator-only",
    }
    if not request.get("scientific_proposal"):
        return {**out, "status": "infrastructure"}
    sealed = store.read_ref(request["scientific_proposal"])
    proposal = json.loads(sealed["proposal_json"])
    sci = proposal["scientific"]
    recipe = sci.get("paired_comparison")
    if not recipe:
        return {**out, "status": "no-issued-paired-recipe"}
    out.update(recipe=recipe, cutoff=sealed["information_cutoff_sequence"])
    if out["cutoff"] != recipe["cutoff"]:
        raise ValueError("paired recipe differs from its issuing cutoff")
    outcomes = [
        o["record"]
        for o in _operation_outcomes(store, directory, request_id)
        if o["collection"] == "assessments"
    ]
    assessment = next(
        (
            o
            for o in outcomes
            if o.get("model_id") == sci["model_id"] and "observed" in o
        ),
        None,
    )
    if assessment is None:
        return {
            **out,
            "status": "no-measured-assessment",
            "dispositions": [o["status"] for o in outcomes],
        }
    support = assessment["support"]
    scale = float(recipe["scale"])
    out.update(
        issued_status=assessment["status"],
        issued_context=support["context_admitted"],
        issued_horizon=support["horizon_admitted"],
        elapsed=support["observed_horizon"],
        dose_ms=support["actual_duration_ms"],
        receipt_sequence=support["receipt_sequence"],
        issued_raw_error=float(assessment["error"]) * scale,
        persistence_raw_error=float(support["persistence_error"]) * scale,
    )
    if not recipe["ordered_candidates"]:
        return {**out, "status": recipe["status"]}
    state = store.read_ref(sealed["actor_checkpoint"])["actor"]
    return compare_alternatives(out, proposal, assessment, state,
                                lambda actor, ids, cutoff: _training(store, actor, ids, cutoff))


def compare_alternatives(out, proposal, assessment, state, training):
    """Assess the original ordered alternatives with a source-bound training-row reader."""
    sci = proposal["scientific"]
    recipe = sci["paired_comparison"]
    index, scale = recipe["receiver"], float(recipe["scale"])
    actor = _participant(state)(state)
    if actor.last_input_sequence != recipe["cutoff"]:
        raise ValueError("paired comparison has no matching original checkpoint")
    rows = training(actor, recipe["training_requests"], recipe["fit_cutoff"])
    if not rows:
        return {**out, "status": "fit-operands-unavailable"}
    anchors = [
        s
        for s in actor.samples
        if s["controls"] == proposal["controls"]
        and scope(s["start"]) == scope(actor.current)
    ][-MAX_ANCHORS:]
    out["candidates_examined"] = []
    for candidate in recipe["ordered_candidates"]:
        tested = _alternative(actor, proposal, candidate, rows, anchors, out["dose_ms"])
        if tested is None:
            out["candidates_examined"].append(
                {"candidate": candidate, "status": "inadequate-matched-fit-or-anchors"}
            )
            continue
        model, alt_support, rate = tested
        elapsed = float(out["elapsed"])
        horizon_ok = (
            0.5 * float(model["minimum_horizon"])
            <= elapsed
            <= 2 * float(model["maximum_horizon"])
        )
        out["candidates_examined"].append(
            {"candidate": candidate, "context": alt_support, "horizon": horizon_ok}
        )
        if not alt_support["admitted"] or rate is None:
            continue
        scored = compare_forecasts(
            sci["comparison"], rate, float(assessment["observed"][index]), elapsed, True
        )
        common = out["issued_context"] and out["issued_horizon"] and horizon_ok
        return {
            **out,
            "status": "paired" if common else "outside-common-support",
            "candidate": candidate,
            "alternative_raw_error": scored["error"] * scale,
            "alternative_rate": rate,
            "issued_rate": assessment["predicted"][index],
            "observed_rate": assessment["observed"][index],
            "issued_minus_alternative_normalized_error": float(assessment["error"])
            - scored["error"]
            if common
            else None,
        }
    return {**out, "status": "no-supported-comparison"}
