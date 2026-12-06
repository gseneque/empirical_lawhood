# SPDX-License-Identifier: MPL-2.0
"""Grade prospectively reidentified effects, causal source and use in one sealed world."""

from collections import Counter, defaultdict
from math import floor

from empirical_lawhood.methods.transfer_design import MARKS, source_contrast
from empirical_lawhood.methods.reidentification_igus import LIMITS


def verify_effect_schedule(offers, keys):
    from empirical_lawhood.adapters.quake import transfer_port as port

    earliest, slots, last = None, Counter(), {}
    available_count = diagnostic_count = assignment_count = 0
    for row in offers:
        a, role, now = row["authored"], row["role"], row["native"]
        selected = a["selected"]
        eligible = (selected and not a["startup"] and a["spaced"] and not a["open_window"]
                    and now >= last.get(role, 0))
        if eligible:
            last[role] = now + LIMITS["spacing"]
        active = (eligible and row["stage"] == "discovery" and not selected["w_only"]
                  and a["turn"] <= LIMITS["reviews"][-1])
        reg = None
        if active and not earliest and (selected.get("forecasts") or {}).get("choice") in MARKS:
            reg = {"role": role, "supplier": selected["supplier"], "mark": selected["forecasts"]["choice"],
                   "gate": selected["gate"], "issue": a["issue"], "native": now}
            earliest = reg
        if reg != row.get("effect_registration"):
            raise ValueError("first effect registration differs from the pre-choice operands")
        study = (active and earliest and role == earliest["role"] and selected["supplier"] == earliest["supplier"]
                 and available_count < LIMITS["effect_source_turns"] and assignment_count < LIMITS["source_offers"])
        if study:
            available_count += 1
        if row.get("effect_opportunity") != (available_count if study else None):
            raise ValueError("effect opportunity differs from the supported offer")
        draw = False
        if active and row["kind"] != "protected-free":
            slot = slots[role]
            if row["slot"] != slot:
                raise ValueError("discovery slot skipped an eligible choice")
            slots[role] += 1
            if study and port.diagnostic(keys, "discovery", role, slot):
                diagnostic_count += 1
                draw = diagnostic_count % 2 == 1
        if draw != (row["kind"] == "effect-source-probe") or (draw and row["index"] != assignment_count):
            raise ValueError("independent source draw differs from the sealed interleaving")
        assignment_count += int(draw)


def decision_changed(row, intervention):
    replay = row.get("replay", {})
    return bool(replay.get("factual", {}).get("reproduced") and intervention in replay
                and replay["factual"]["purpose"] != replay[intervention]["purpose"])


def assess(rows, state, evidence, grade, routes, *, inclusive=False):
    def records(kind):
        return evidence.get("public-mark-transfer-" + kind, ())

    outcomes = {(e["observer"], e["assessment"]["issue"], e["supplier"]): e for e in records("outcome")}
    seeds = defaultdict(list)
    for e in records("effect-example"):
        x = e["example"]
        seeds[e["observer"], e["supplier"]].append(
            {"issue": x["issue"], "request": x["request"], "mark": x["mark"], "gate": e["gate"],
             "initial": x["initial"], "first_sequence": x["hit"]["seq"],
             "cues": [c["term"] for c in x["cues"]], "checkpoint": e["checkpoint"]})
    arms = defaultdict(list)
    frozen = state.get("first") if grade["nomination"] else None
    n = frozen["nomination"] if frozen else {}
    decisions = {(e["observer"], e["cutoff"]): e["clock_ns"]
                 for e in evidence.get("public-mark-peer-decision-clock", ())}
    issues = {(e["observer"], e["request"]): e for e in evidence.get("public-mark-issued", ())}
    releases = []
    for e in records("release"):
        t, h = e.get("represented_release"), e.get("represented_hit")
        age = float(t) - float(h) if t is not None and h is not None and e["same_scope"] else None
        releases.append({"role": e["observer"], "issue": e["issue"], "consumer": e["consumer"],
                         "choice": e["result"], "age_s": age,
                         "within_original_lease": age is not None and 0 <= age <= .75})
    release_at = {(r["role"], r["issue"], r["consumer"]): r for r in releases}
    free_uses = []
    free_decisions = []
    for r in rows:
        c = r["authored"]["selected"]
        if not c:
            continue
        k = r["role"], c["supplier"]
        rec = outcomes.get((k[0], r["issue"], k[1]))
        a = rec["assessment"] if rec else {}
        start = c["start"][-1]["value"] if c["start"] else None
        if r["kind"] == "diagnostic":
            arms[k].append({"issue": r["issue"], "original": r["assigned"], "initial": start,
                            "confirmed": a.get("confirmed", False), "status": a.get("status", "open"),
                            "g": r["g"], "native": r["native"], "source": r["physical_g"]["status"]})
        if (not frozen or k != (frozen["role"], n["supplier"]) or c.get("consumer") != n["consumer"]
                or r["kind"] not in ("protected-free", "free") or r["issue"] < frozen["issue"]):
            continue
        operation = r["authored"]["free"]
        real = r["public_send"]
        g = (rec or {}).get("gate") or {}
        w = (rec or {}).get("early") or {}
        gloc = g.get("hit_location") or {}
        wloc = w.get("hit_location") or {}
        p = issues.get((r["role"], r["p_request"]), {})
        clock_p = decisions.get((r["role"], p.get("cutoff")))
        g_available = gloc.get("available_ns")
        release = release_at.get((k[0], r["issue"], n["consumer"]), {})
        age = release.get("age_s")
        ordered = bool(clock_p and g_available and r["authored"]["clock"] < g_available <= clock_p
                       and (g.get("hit") or {}).get("seq", 0) < p.get("cutoff", 0) + int(inclusive)
                       and release.get("choice") == "accepted" and age is not None and 0 <= age <= 2)
        used = bool(c.get("entry_already_available") is False and operation and real and real["mark"] == operation and r["positive_peer"]
                    and ordered and r["physical_g"]["status"] == "attributed"
                    and r["consumer_assessed"] and decision_changed(r, "supplier")
                    and decision_changed(r, "binding") and a.get("confirmed"))
        w_order = bool(wloc.get("available_ns") and g_available and w.get("hit") and g.get("hit")
                       and w["hit"]["seq"] < g["hit"]["seq"] and wloc["available_ns"] <= g_available
                       and w["hit"]["scope"] == g["hit"]["scope"])
        source_sensitive = bool(used and w_order and r["physical_w"]["status"] == "attributed"
                                and (c["forecasts"] or {}).get("route") == "composed"
                                and decision_changed(r, "source"))
        original_lift = bool(r["physical_g"].get("mechanism") == "native-look-delayed-brush-carries-observer"
                             and c["gate"]["test"] == "increases")
        row = {"role": r["role"], "issue": r["issue"], "operation": operation,
               "received_first_g": (g.get("hit") or {}).get("seq"), "g_available_ns": g_available,
               "p_issue_clock_ns": clock_p, "ordered_release": ordered, "p": r["p_request"],
               "applied_ms": r["p_dose"], "y": r["y"], "supported_dose_and_outcome": r["consumer_assessed"],
               "release_age_represented_s": age, "physical_g": r["physical_g"],
               "physical_w": r["physical_w"], "effect_memory_changes_choice": decision_changed(r, "supplier"),
               "consumer_binding_changes_choice": decision_changed(r, "binding"),
               "source_memory_changes_choice": decision_changed(r, "source"), "source_before_g": w_order,
               "verified_deliberate_chain": used, "source_sensitive_chain": source_sensitive,
               "original_lift": original_lift}
        free_decisions.append(row)
        if used:
            free_uses.append(row)

    hypotheses = []
    for k in dict.fromkeys([*seeds, *arms]):
        examples, trials = seeds[k], arms[k]
        focus = next((e for e in records("effect-focus") if (e["observer"], e["supplier"]) == k), {})
        acquired = [e for e in examples if e["issue"] in focus.get("examples", ())]
        baseline = {floor(float(s["initial"])/8) for s in acquired}
        by_operation = {}
        for op in ("x", "q", "quiet"):
            these = [r for r in trials if r["original"] == op]
            covered = [r for r in these if r["g"] is not None and r["confirmed"]]
            repeat = [r for r in covered if r["g"] and op != "quiet"]
            bins = [floor(float(r["initial"])/8) for r in repeat]
            by_operation[op] = {"assigned": len(these), "confirmed": sum(r["confirmed"] for r in these),
                                "covered_confirmed": len(covered), "returns": sum(bool(r["g"]) for r in covered),
                                "absent": sum(r["g"] is False for r in covered),
                                "unknown_by_assignment": sum(r["g"] is None for r in these),
                                "repeat_issues": [r["issue"] for r in repeat],
                                "starts_on_returns": [r["initial"] for r in repeat],
                                "original_bins": sorted(baseline), "tested_return_bins": bins,
                                "reidentified": len(repeat) >= 2 and len(acquired) >= 2 and
                                                min(r["issue"] for r in repeat) > max(s["issue"] for s in acquired),
                                "returned_in_new_bin": bool(baseline and set(bins)-baseline)}
        covered_nonreturn = all(by_operation[op]["covered_confirmed"] >= 2 and
                                by_operation[op]["returns"] == 0 for op in MARKS)
        hypotheses.append({"role": k[0], "supplier": k[1], "examples": examples,
                           "no_return_on_either_letter_in_covered_tests": covered_nonreturn,
                           "discovery_tests": trials, "by_operation": by_operation})
    registration = next((r["effect_registration"] for r in rows if "effect_registration" in r), None)
    source_rows = [r for r in rows if r["kind"] == "effect-source-probe"]
    effect_contrast = None
    independent_source = False
    if registration:
        es = registration
        if any(r["role"] != es["role"] or r["authored"]["selected"]["supplier"] != es["supplier"]
               or r["native"] < es["native"] for r in source_rows):
            raise ValueError("source assignments differ from the sealed effect registration")
        effect_contrast = source_contrast([{"index": r["index"], "original": r["assigned"],
            "presented": r["presented"], "g": r["g"]} for r in source_rows], es["mark"])
        response = {m: {str(sorted(r["public_send"]["step"]["controls"].items()))
                        for r in source_rows if r["presented"] == m and r["assigned_print_bound"]
                        and r["positive_peer"] and r["public_send"]["presented"] == m} for m in MARKS}
        independent_source = (effect_contrast["decision"] == "material-assigned-contrast"
                              and all(response.values()) and response[MARKS[0]].isdisjoint(response[MARKS[1]])
                              and any(r["assigned_print_bound"] and r["physical_g"]["status"] == "attributed"
                                      for r in source_rows))
    elif source_rows:
        raise ValueError("effect source assignments precede registration")
    same_effect = bool(frozen and registration and registration["role"] == frozen["role"]
                       and registration["supplier"] == n["supplier"] and registration["mark"] == n["mark"])
    material = grade["physical_source"] == "verified-partner-supply" or (same_effect and independent_source)
    recognized = [r for r in free_uses if material and r["source_sensitive_chain"]]
    primary = next((r for r in free_decisions if frozen and r["issue"] == frozen["issue"]), None)
    choice = grade["primary"] if not primary else "declined-first-free-choice"
    if primary and primary["operation"]:
        choice = ("verified-source-sensitive-use" if primary in recognized else
                  "verified-deliberate-use" if material and primary in free_uses else
                  "deliberate-chain-source-contrast-open" if primary in free_uses else "incomplete-physical-chain")
    eligible_declines = [r for r in releases if frozen and r["role"] == frozen["role"]
                         and r["consumer"] == n["consumer"] and r["choice"] in ("accepted", "other-work")
                         and any(f["issue"] == r["issue"] and f["physical_g"]["status"] == "attributed"
                                 for f in free_decisions)]
    return {
        "primary": choice, "releases": releases,
        "independent_effect_registration": registration, "independent_effect_source_contrast": effect_contrast,
        "independent_effect_supported_offers": sum("effect_opportunity" in r for r in rows),
        "independent_effect_source_verified": bool(independent_source),
        "registered_first_opportunity": primary, "prior_practice": frozen.get("novelty") if frozen else None,
        "per_role": {role: {"service_turns": sum(r["role"] == role for r in rows),
                            "seed_closures": dict(Counter(e["reason"] for e in records("effect-seed-end")
                                                        if e["observer"] == role)),
                            "focused_periods": sum(e["observer"] == role for e in records("effect-focus")),
                            "independent_consumers": sum(e["observer"] == role for e in records("effect-consumer")),
                            "differentiated_suppliers": len({e["supplier"] for e in records("effect-qualified")
                                                             if e["observer"] == role}),
                            "offers_with_entry_already_available": sum(r["role"] == role and
                                bool((r["authored"]["selected"] or {}).get("entry_already_available")) for r in rows),
                            "qualifying_reidentifications": sum(h["role"] == role and
                                any(x["reidentified"] for x in h["by_operation"].values()) for h in hypotheses)}
                     for role in ("A", "B")},
        "hypotheses": hypotheses, "free_choices_for_frozen_experiment": free_decisions,
        "free_deliberate_chains": free_uses, "verified_instrumental_recruitment": bool(material and free_uses),
        "verified_source_sensitive_uses": recognized,
        "recognized_and_used": bool(recognized),
        "recognized_and_used_original_body_lift": any(r["original_lift"] for r in recognized),
        "physical_gallery_pathways": list(routes.values()),
        "carried_upward_after_acquired_peer_response": [r for r in routes.values()
                                                        if r.get("body_carried") and r["floor_delta"] > 0],
        "negative_with_six_free_declines": len(eligible_declines) >= 6 and all(
            r["choice"] == "other-work" for r in eligible_declines[:6]),
        "source_contrast": grade["physical_source"], "source_recognition_at_boundaries": grade["recognition_across_boundaries"],
    }
