# SPDX-License-Identifier: MPL-2.0
"""Bind the selected evidence rows to the EL, participant and game readouts."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from statistics import mean

from empirical_lawhood.adapters.quake.encounter_ledger import encoded
from empirical_lawhood.adapters.quake.observations import contact_profile, control_menu
from empirical_lawhood.api import quake_component_audit
from empirical_lawhood.api.quake_inquiry_audit import compare_alternatives
from empirical_lawhood.domains.quake.encounter_forecasts import evaluate
from empirical_lawhood.domains.quake.encounter_motion import EMBARGO, motion_summary
from empirical_lawhood.methods import component_inquiry
from empirical_lawhood.methods.encounter_inquiry_readout import (
    relative_terms,
    scene_cells,
    scene_operands,
    verify_return,
)
from empirical_lawhood.methods.procedural_igus import ProceduralIGUS
from empirical_lawhood.methods.public_mark_igus import PublicMarkIGUS
from empirical_lawhood.methods.peer_response_igus import PeerResponseIGUS
from empirical_lawhood.methods.first_use_igus import FirstUseIGUS
from empirical_lawhood.methods.reidentification_igus import ReidentificationIGUS
from empirical_lawhood.methods.situated_igus import SituatedIGUS


def outcome(db, identity):
    row = db.execute(
        "SELECT record FROM outcomes WHERE category='assessments' AND id=? ORDER BY checkpoint DESC LIMIT 1",
        (identity,),
    ).fetchone()
    return json.loads(row[0]) if row else {}


def changes(db, kind):
    for cp, raw in db.execute(
        "SELECT checkpoint,record FROM changes WHERE kind=? ORDER BY id", (kind,)
    ):
        yield cp, json.loads(raw)


def numeric(ledger):
    db = ledger.db
    interface = ledger.manifest["inherited"].get("actuator_interface", {})
    gains = {
        r["id"]: r["gain_degrees"]
        for r in interface.get("coordinates", ())
        if "gain_degrees" in r
    }
    groups = defaultdict(list)
    recipes = Counter()
    alternatives = Counter()
    refinements = Counter()
    sample_sources = {
        e["request_id"]: cp
        for cp, e in changes(db, "parent-admitted")
        if e["branch"] == "numerical"
    }

    def training(actor, ids, cutoff):
        available = {r["request_id"]: r for r in actor.samples}
        rows = []
        for rid in ids:
            row = available.get(rid)
            if row is None and rid in sample_sources:
                row = next(
                    (
                        r
                        for r in ledger.actor(sample_sources[rid])["samples"]
                        if r["request_id"] == rid
                    ),
                    None,
                )
            if row is None or row["end"]["sequence"] > cutoff:
                return []
            rows.append(row)
        return rows

    for rid, cut, cp, raw in db.execute(
        "SELECT r.id,r.cutoff,r.checkpoint,p.record FROM requests r JOIN proposals p USING(token) ORDER BY r.ordinal"
    ):
        proposal = json.loads(raw)
        sci = proposal["scientific"]
        design = sci.get("comparison")
        if not design:
            continue
        receiver = int(design["receiver"].removeprefix("s"))
        if design["cutoff_sequence"] != cut:
            raise ValueError("issued forecast cutoff differs from its request")
        assessment = outcome(db, proposal["proposal_id"] + ".assessment")
        receipt, pose = None, None
        if "observed" in assessment:
            receipt = db.execute(
                "SELECT seq,dose FROM receipts WHERE request=? AND seq=? AND terminal=1",
                (rid, assessment["support"]["receipt_sequence"]),
            ).fetchone()
            if receiver < 3:
                current = ledger.actor(cp).get("current")
                if current:
                    pose = db.execute(
                        """SELECT p.seq,p.vx,p.vy,p.vz FROM poses p JOIN inputs i USING(seq)
                        WHERE p.seq=? AND i.assisted=0 AND i.available_ns IS NOT NULL""",
                        (current["sequence"],),
                    ).fetchone()
        if not assessment:
            for suffix in ("gap", "delivery", "acquisition"):
                assessment = outcome(db, proposal["proposal_id"] + "." + suffix)
                if assessment:
                    break
        result = evaluate(
            proposal, assessment, receipt, pose, gains.get(f"a{receiver - 3}")
        )
        recipe = sci.get("paired_comparison") or {}
        if recipe:
            recipes[recipe["status"]] += 1
            if recipe["cutoff"] != cut:
                raise ValueError(
                    "alternative comparison uses a different original cutoff"
                )
            comparison = {
                "status": recipe["status"]
                if "observed" in assessment
                else "no-measured-assessment"
            }
            if recipe["ordered_candidates"] and "observed" in assessment:
                comparison = compare_alternatives(
                    {
                        "dose_ms": result["dose"],
                        "elapsed": result["elapsed"],
                        "issued_context": result["context_admitted"],
                        "issued_horizon": result["horizon_admitted"],
                    },
                    proposal,
                    assessment,
                    ledger.actor(cp),
                    training,
                )
            result["alternative"] = comparison
            alternatives[comparison["status"]] += 1
            if comparison["status"] == "paired":
                delta = comparison["issued_minus_alternative_normalized_error"]
                if sci["sealed_response_function"]["family"] >= 3:
                    delta = -delta
                refinements[
                    "better" if delta > 0 else "worse" if delta < 0 else "equal"
                ] += 1
        result.update(
            cutoff=cut,
            recipe=recipe.get("status"),
            model=sci.get("model_id"),
            question=sci.get("question_id"),
        )
        db.execute(
            "INSERT INTO forecasts VALUES(?,?,?,?)",
            (rid, receiver, result["status"], encoded(result)),
        )
        groups[receiver].append(result)
    rows = {}
    for receiver, assigned in groups.items():
        good = [r for r in assigned if r["status"] == "admitted"]
        base = [r for r in good if "baseline_error" in r]
        rows[f"s{receiver}"] = {
            "assigned": len(assigned),
            "dispositions": dict(Counter(r["status"] for r in assigned)),
            "assessment_statuses": dict(
                Counter(r["disposition"] or "open or unavailable" for r in assigned)
            ),
            "admitted": len(good),
            "mean_actor_error": mean(r["actor_error"] for r in good) if good else None,
            "mean_persistence_error": mean(r["persistence_error"] for r in good)
            if good
            else None,
            "actor_within_absolute_tolerance": sum(
                r["actor_error"] <= r["tolerance"] for r in good
            ),
            "actor_closer_than_persistence": sum(
                r["actor_error"] < r["persistence_error"] for r in good
            ),
            "baseline": base[0]["baseline"] if base else None,
            "baseline_cases": len(base),
            "mean_baseline_error": mean(r["baseline_error"] for r in base)
            if base
            else None,
            "baseline_closer_than_actor": sum(
                r["baseline_error"] < r["actor_error"] for r in base
            ),
        }
    return {
        "receivers": rows,
        "paired_cases": alternatives["paired"]
        if recipes
        or ledger.manifest["inherited"]["organization_revision"]
        in (SituatedIGUS.schema, ProceduralIGUS.schema, PublicMarkIGUS.schema, PeerResponseIGUS.schema, FirstUseIGUS.schema, ReidentificationIGUS.schema)
        else None,
        "paired_recipe_dispositions": dict(recipes),
        "alternative_outcomes": dict(alternatives),
        "common_support_refinements": dict(refinements),
    }


def inquiries(ledger):
    db = ledger.db
    statuses = defaultdict(Counter)
    for tid, mode, cut, cp, raw in db.execute(
        "SELECT id,mode,cutoff,checkpoint,plan FROM trials ORDER BY cutoff,id"
    ):
        plan = json.loads(raw)
        status = outcome(db, tid + ".outcome").get("status", "open-at-cutoff")
        statuses[mode][status] += 1
        terms = list(relative_terms(plan["receiver"]))
        if terms:
            row = scene_operands(terms, ledger.actor(cp), cut)
            row.update(cutoff=cut, checkpoint=cp, status=status)
            for term in row["terms"]:
                pair = term.get("relative_pair")
                if not pair:
                    continue
                before, after = [
                    db.execute(
                        "SELECT x,y,z FROM poses WHERE seq=?", (pair[k],)
                    ).fetchone()
                    for k in ("before", "after")
                ]
                axis = term["axis"]
                if (
                    before
                    and after
                    and before[axis] is not None
                    and after[axis] is not None
                ):
                    own = after[axis] - before[axis]
                    relative = pair["relative_after"] - pair["relative_before"]
                    pair.update(
                        own_predicted_delta=own,
                        relative_delta=relative,
                        received_other_delta=relative + own,
                    )
            db.execute("INSERT INTO scenes VALUES(?,?)", (tid, encoded(row)))
    endings, used = Counter(), Counter()
    for cp, event in changes(db, "prerequisite-return-ended"):
        reason = event["reason"]
        endings[reason] += 1
        if reason != "used-by-origin":
            continue
        tid = event["trial"]
        (plan,) = db.execute("SELECT plan FROM trials WHERE id=?", (tid,)).fetchone()
        ticket = verify_return(event, json.loads(plan))
        if not db.execute(
            "SELECT 1 FROM receipts WHERE seq=? AND request=? AND terminal=1 AND dose>0",
            (ticket["receipt"], ticket["request"]),
        ).fetchone():
            raise ValueError(
                "returned operand has no matching positive terminal receipt"
            )
        status = outcome(db, tid + ".outcome").get("status", "open-at-cutoff")
        used[status] += 1
        db.execute(
            "INSERT INTO uses VALUES(?,?)",
            (
                tid,
                encoded(
                    {
                        "ticket": ticket,
                        "later_status": status,
                        "checkpoint": cp,
                        "cutoff": event["cutoff"],
                    }
                ),
            ),
        )
    counts = dict(db.execute("SELECT kind,count(*) FROM changes GROUP BY kind"))
    instrument = ledger.manifest["inherited"].get("instrument") or {}
    revision = ledger.manifest["inherited"]["organization_revision"]
    return_supported = revision in (ProceduralIGUS.schema, PublicMarkIGUS.schema, PeerResponseIGUS.schema, FirstUseIGUS.schema, ReidentificationIGUS.schema) or bool(endings)
    om = None
    if "investigator_readout" in instrument or counts.get(
        "component-inquiry-nominated"
    ):
        definitions = {
            e["comparison"]: e["definition"]
            for _, e in changes(db, "component-inquiry-nominated")
        }
        assigned = {e["trial"] for _, e in changes(db, "component-arm-assigned")}
        closed = {
            e["result"]["trial"] for _, e in changes(db, "component-arm-assessed")
        }
        if not closed <= assigned:
            raise ValueError("component assessment has no original arm")
        pairs = Counter()
        for _, e in changes(db, "component-pair-assessed"):
            verdict = component_inquiry.compare(
                *e["arms"], len(definitions[e["comparison"]]["steps"])
            )
            if verdict != e["result"]:
                raise ValueError(
                    "exposure comparison differs from its original assessment"
                )
            pairs[verdict] += 1
        om = {
            "nominated": len(definitions),
            "assigned": len(assigned),
            "assessed": len(closed),
            "open_at_cutoff": sorted(assigned - closed),
            "pair_dispositions": dict(pairs),
            "matched_pairs": sum(
                pairs[k] for k in ("both-occurred", "both-absent", "discordant")
            ),
            "simplifications_supported": counts.get(
                "component-simplification-supported", 0
            ),
        }
    natural = None
    if instrument.get("investigator_readout") == quake_component_audit.READOUT:
        samples = [
            sample
            for _, e in changes(db, "numerical-contact-measured")
            if (sample := quake_component_audit.eligible(e))
        ]
        natural = quake_component_audit.contrast(samples)
    cells = scene_cells(
        db.execute("""SELECT json_extract(result,'$.membership'),json_extract(result,'$.fresh'),
                      json_extract(result,'$.status') FROM scenes ORDER BY trial""")
    )
    return {
        "trial_dispositions": dict(statuses),
        "scene_trials": sum(c["selected"] for c in cells),
        "scored_scenes": sum(c["scored"] for c in cells),
        "scene_cells": cells,
        "scene_profile_available": bool(ledger.feature_checkpoints),
        "return_routes": {
            "reserved": counts.get("prerequisite-reserved", 0),
            "measured": counts.get("prerequisite-measured-for-return", 0),
            "endings": dict(endings),
            "used_outcomes": dict(used),
        }
        if return_supported
        else None,
        "omission": om,
        "investigator_pitch_comparison": natural,
        "change_counts": counts,
    }


def condition_supply(ledger):
    db = ledger.db
    db.execute("""CREATE TABLE condition_supply(kind TEXT, identity TEXT, requirement TEXT,
        cutoff INTEGER, result TEXT, PRIMARY KEY(kind,identity))""")
    numeric, events = defaultdict(Counter), Counter()
    for rid, cut, raw in db.execute(
        "SELECT r.id,r.cutoff,p.record FROM requests r JOIN proposals p USING(token) ORDER BY r.ordinal"
    ):
        p = json.loads(raw)
        s = p["scientific"]
        purpose = s.get("purpose")
        if purpose not in ("condition-supply", "joined-assessment"):
            continue
        record = next(
            (
                o
                for suffix in ("assessment", "delivery", "gap", "acquisition")
                if (o := outcome(db, p["proposal_id"] + "." + suffix))
            ),
            {},
        )
        status = record.get("status", "open-at-cutoff")
        req = s["requirement"]
        numeric[purpose][status] += 1
        db.execute(
            "INSERT INTO condition_supply VALUES(?,?,?,?,?)",
            (
                purpose,
                rid,
                req["id"],
                cut,
                encoded(
                    {
                        "requirement": req,
                        "decision": s.get("decision"),
                        "status": status,
                        "question": s.get("question_id"),
                        "assessment": record.get("id"),
                        "receiver": s.get("receiver"),
                    }
                ),
            ),
        )
    for tid, cut, raw in db.execute(
        "SELECT id,cutoff,plan FROM trials WHERE mode='procedure-supply' ORDER BY cutoff"
    ):
        plan = json.loads(raw)
        supplier, consumer = (
            outcome(db, tid + ".supplier"),
            outcome(db, tid + ".outcome"),
        )
        status = consumer.get("status", "open-at-cutoff")
        events[status] += 1
        db.execute(
            "INSERT INTO condition_supply VALUES(?,?,?,?,?)",
            (
                "procedure-supply",
                tid,
                plan.get("procedure_origin"),
                cut,
                encoded(
                    {
                        "supplier": supplier.get("status"),
                        "consumer": status,
                        "consumer_at_issue": plan.get("consumer_at_selection"),
                        "consumer_recheck": (consumer.get("support") or {}).get(
                            "consumer_recheck"
                        ),
                        "consumer_definition": plan.get("consumer"),
                        "prior_retest": plan.get("consumer_proof"),
                    }
                ),
            ),
        )
    return {
        "numerical_dispositions": dict(numeric),
        "event_consumer_dispositions": dict(events),
    }


def replay_choice(factory, state, context, disabled=None):
    actor = factory(state)
    if disabled:
        setattr(actor, disabled, False)
    p = actor.propose(context)
    if p is None:
        return {
            "digest": None,
            "question": None,
            "contact": None,
        }, actor.attempted_modes
    sci = p["scientific"]
    trial = sci.get("trial") or {}
    return {
        "digest": sha256(encoded(p).encode()).hexdigest(),
        "question": [
            trial.get("mode", sci.get("purpose")),
            trial.get("question_id", sci.get("question_id")),
            trial.get("receiver", sci.get("receiver")),
        ],
        "contact": None
        if p.get("kind") == "observation-window"
        else [p["controls"], p["duration_ms"], p.get("command")],
    }, actor.attempted_modes


def replays(ledger):
    db = ledger.db
    db.execute(
        "CREATE TABLE decision_replays(ordinal INTEGER, rule TEXT, status TEXT, result TEXT, PRIMARY KEY(ordinal,rule))"
    )
    factories = {actor.schema: actor for actor in (ProceduralIGUS, PublicMarkIGUS, PeerResponseIGUS, FirstUseIGUS, ReidentificationIGUS)}
    factory = factories.get(ledger.manifest["inherited"]["organization_revision"])
    if factory is None:
        return None
    labels = defaultdict(set)
    flags = {"prerequisite-early-service": "allow_reacquisition", "prerequisite-return-ended": "allow_reacquisition",
             "component-arm-assigned": "allow_omission", "public-mark-replay": "allow_mark_associations"}
    for kind in flags:
        for _, e in changes(db, kind):
            if kind != "prerequisite-return-ended" or e["reason"] == "used-by-origin":
                labels[e["cutoff"]].add(kind)
    counts = defaultdict(Counter)
    for ordinal, cut, raw in db.execute(
        "SELECT ordinal,cutoff,record FROM decisions WHERE disposition IN ('hold','observation','contact') ORDER BY ordinal"
    ):
        if cut not in labels:
            continue
        e = json.loads(raw)
        cp = e["predecision"]
        state = ledger.actor(cp["path"])
        if state["last_input_sequence"] != cut or db.execute(
            "SELECT digest FROM checkpoints WHERE path=?", (cp["path"],)
        ).fetchone() != (cp["sha256"],):
            raise ValueError("decision replay lacks its predecision frontier")
        ctx = {
            "controls": control_menu(),
            "contact_profile": contact_profile(),
            "duration_ms": ledger.manifest["effect_duration_ms"],
            "contact_available": e["contact_available"],
        }
        factual, modes = replay_choice(factory, state, ctx)
        valid = factual["digest"] == e["proposal_sha256"] and modes == e["mode_search"]
        for kind in sorted(labels[cut]):
            record = {"cutoff": cut, "factual": factual, "checkpoint": cp}
            status = "factual-digest-or-mode-mismatch"
            counts[kind]["selected"] += 1
            if valid:
                alternative, _ = replay_choice(factory, state, ctx, disabled=flags[kind])
                record["alternative"] = alternative
                counts[kind]["reproduced"] += 1
                counts[kind]["changed_contact"] += (
                    alternative["contact"] != factual["contact"]
                )
                counts[kind]["changed_question"] += (
                    alternative["question"] != factual["question"]
                )
                status = "reproduced"
            db.execute(
                "INSERT INTO decision_replays VALUES(?,?,?,?)",
                (ordinal, kind, status, encoded(record)),
            )
    return dict(counts)


def movement(ledger):
    db = ledger.db
    split = ledger.sequence // 2
    origins = dict(
        db.execute(
            """SELECT i.context,i.t FROM inputs i JOIN
            (SELECT context,min(seq) AS first FROM inputs WHERE seq>? AND kind='client_state'
             AND available_ns IS NOT NULL AND t IS NOT NULL GROUP BY context) s ON i.seq=s.first""",
            (split,),
        )
    )
    for r in ledger.motion.rows:
        start = r["start"]
        (clock,) = db.execute(
            "SELECT context FROM inputs WHERE seq=?", (start,)
        ).fetchone()
        r["forward_evaluation"] = (
            start > split and clock in origins and r["t"] - origins[clock] >= EMBARGO
        )
        if "end" in r:
            r["terminal_receipts_in_window"] = [
                list(row)
                for row in db.execute(
                    "SELECT seq,request,dose FROM receipts WHERE terminal=1 AND seq BETWEEN ? AND ? ORDER BY seq",
                    (start, r["end"]),
                )
            ]
        db.execute(
            "INSERT INTO motion VALUES(?,?,?,?)",
            (start, r.get("end"), r["status"], encoded(r)),
        )
    return {
        **motion_summary(ledger.motion.rows),
        "forward_split_after_sequence": split,
        "embargo_seconds": EMBARGO,
    }


def repertoire(ledger):
    """Signed control patterns for all participant requests, including refused contacts."""
    windows = []
    last = ledger.sequence
    for q in range(4):
        low, high = q * last // 4, (q + 1) * last // 4
        signatures, coordinates, commands = Counter(), Counter(), Counter()
        positive = 0
        rows = ledger.db.execute(
            """SELECT p.record,r.record,l.server_applied_ms FROM requests r
            JOIN proposals p USING(token) JOIN request_ledger l ON l.id=r.id
            WHERE r.origin='online-el' AND r.cutoff BETWEEN ? AND ? ORDER BY r.ordinal""",
            (low + int(q > 0), high),
        )
        for raw, native, dose in rows:
            proposal = json.loads(raw)
            active = {k: v for k, v in proposal["controls"].items() if v}
            pattern = " ".join(
                f"{k}={v}"
                for k, v in sorted(active.items(), key=lambda p: int(p[0][1:]))
            )
            coordinates.update(active.keys())
            command = json.loads(native).get("ordinary_command")
            if command:
                verb = command.split()[0]
                commands[verb] += 1
                pattern = f"{pattern} {verb}".strip()
            signatures[pattern or "(no active coordinate)"] += 1
            positive += bool(dose and dose > 0)
        assigned = sum(signatures.values())
        windows.append(
            {
                "from_cutoff": low + int(q > 0),
                "through_cutoff": high,
                "assigned": assigned,
                "positive_dose": positive,
                "distinct_patterns": len(signatures),
                "most_frequent": sorted(
                    signatures.items(), key=lambda p: (-p[1], p[0])
                )[:3],
                "active_coordinates": dict(coordinates),
                "ordinary_command_verbs": dict(commands),
            }
        )
    return windows


def summarise(ledger):
    db = ledger.db
    receipt_counts = defaultdict(Counter)
    for rid, origin in db.execute("SELECT id,origin FROM requests ORDER BY ordinal"):
        row = db.execute(
            "SELECT status FROM receipts WHERE request=? AND terminal=1 ORDER BY seq LIMIT 1",
            (rid,),
        ).fetchone()
        receipt_counts[origin][row[0] if row else "open-at-cutoff"] += 1
    counts = dict(db.execute("SELECT origin,count(*) FROM requests GROUP BY origin"))
    opportunity = (
        dict(
            db.execute(
                "SELECT disposition,count(*) FROM decisions GROUP BY disposition"
            )
        )
        if ledger.feature_checkpoints
        else None
    )
    spans = [
        dict(context=c, body=b)
        for c, b in db.execute(
            "SELECT DISTINCT context,body FROM inputs WHERE kind='client_state' AND body>0 ORDER BY context,body"
        )
    ]
    result = {
        "schema": "el.quake.post-encounter.readout.v2",
        "units": 1,
        "inputs": dict(ledger.channels),
        "last_primary_sequence": ledger.sequence,
        "segments": ledger.segments,
        "epochs": ledger.epochs,
        "delivered": db.execute(
            "SELECT count(*) FROM inputs WHERE available_ns IS NOT NULL"
        ).fetchone()[0],
        "masked_inputs": dict(
            db.execute(
                "SELECT kind,count(*) FROM inputs WHERE assisted=1 GROUP BY kind"
            )
        ),
        "body_count": len(spans),
        "host_clocks": sorted(x for x in ledger.clocks if x is not None),
        "source_clocks": [
            {"id": v, "scope": k} for k, v in ledger.source_clocks.items()
        ],
        "native_worlds": sorted(ledger.native_worlds),
        "native_sequence_jumps": ledger.native_jumps,
        "gap_markers": [
            list(r)
            for r in db.execute(
                "SELECT after_sequence,kind,detail,segment FROM gaps ORDER BY id"
            )
        ],
        "requests": counts,
        "terminal_dispositions": dict(receipt_counts),
        "opportunities": opportunity,
        "action_repertoire": repertoire(ledger),
        "forecasts": numeric(ledger),
        "inquiries": inquiries(ledger),
        "condition_supply": condition_supply(ledger),
        "motion": movement(ledger),
        "one_decision_replays": replays(ledger),
    }
    if observer := ledger.manifest["inherited"].get("public_mark_observer"):
        result["public_marks"] = {
            "observer": observer["role"],
            "events": dict(db.execute("SELECT kind,count(*) FROM changes WHERE kind LIKE 'public-mark-%' GROUP BY kind")),
        }
    return result
