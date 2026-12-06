# SPDX-License-Identifier: MPL-2.0
"""Assess the E16 inherited preparation in each sealed native world."""

from bisect import bisect_right
from collections import Counter, defaultdict

from empirical_lawhood.adapters.quake.practice_custody import read
from empirical_lawhood.adapters.quake.succession_design import request_key, signature
from empirical_lawhood.adapters.quake.succession_records import (
    carriage,
    decoded,
    journals,
    native_moves,
    opened,
    physics,
    verify_receipts,
)


def primary_chain(choices, closes, index_ns):
    contrasts = {}
    compatible = set()
    chains = []
    partial = []
    for id, c in choices.items():
        d = c["decision"]
        if c["person"] != "C" or c["commit_ns"] <= index_ns:
            continue
        if d["mode"] == "contrast" and c["phase"] in ("screen", "overlap"):
            failed = choices.get(d["failed"], {})
            fail = closes.get(d["failed"], {})
            test = closes.get(id, {})
            fr = fail.get("result") or {}
            tr = test.get("result") or {}
            f = failed.get("decision", {})
            if (
                failed.get("commit_ns", 0) > index_ns
                and fr.get("ok")
                and f.get("expected")
                and f.get("question")
                and fr["gate"] != f["question"]["gate"]
                and d.get("rival_paths")
                and len(set(d.get("rivals", ()))) == 2
                and tr.get("ok")
                and sum(tr.get("forecast_pass") or []) == 1
            ):
                contrasts[id] = c
    for id, c in choices.items():
        d = c["decision"]
        if c["person"] != "C" or c["phase"] != "successors" or not d.get("question"):
            continue
        for test in contrasts.values():
            tq = test["decision"]["question"]
            if (
                signature(tq) != signature(d["question"])
                and tq["gate"] == d["question"]["gate"]
            ):
                compatible.add(id)
                break
        if (
            d["mode"] != "prepare"
            or d.get("repair") not in contrasts
            or signature(d["question"])
            == signature(contrasts[d["repair"]]["decision"]["question"])
            or d["entry"] == d["question"]["gate"]
            or not c.get("without_specific_test")
            or tuple(c["without_specific_test"]) == request_key(d)
        ):
            continue
        supply = (closes.get(id) or {}).get("result") or {}
        if not supply.get("ok") or supply["gate"] != d["question"]["gate"]:
            partial.append([id, "entry not supplied"])
            continue
        releases = [
            (k, v)
            for k, v in choices.items()
            if v["person"] == "C"
            and v["phase"] == "successors"
            and v["decision"].get("supplier") == id
            and v["decision"]["question"] == d["question"]
        ]
        if not releases:
            partial.append([id, "no matching release"])
        for k, v in releases:
            res = (closes.get(k) or {}).get("result") or {}
            if res.get("dose_match") and res.get("receiver") is not None:
                chains.append(
                    dict(
                        failure=contrasts[d["repair"]]["decision"]["failed"],
                        test=d["repair"],
                        preparation=id,
                        release=k,
                        question=d["question"],
                        ms=res["dose"],
                        receiver=res["receiver"],
                    )
                )
            else:
                partial.append([id, "unassessed or wrong dose", k, res.get("dose")])
    return dict(
        endpoint=int(bool(chains)),
        chains=chains,
        eligible_tests=list(contrasts),
        compatible=len(compatible),
        losses=partial,
    )


def panel_source(events, choices, closes, ticks, motions, receipts, info):
    if not info:
        return {"status": "no assigned disagreement"}
    phases = [r for r in events if r["kind"] == "start" and r["phase"] == "pulse"]
    if not phases:
        return {"status": "assignment interrupted"}
    t0 = phases[0]["native"]
    panel = t0["panel"]
    frames = [
        r for r in ticks if r["panel"] == panel and r["time"] >= t0["time"] - 0.08
    ]
    first_probe = next((r for r in frames if r["probe"] >= 0), None)
    first_contact = next((r for r in frames if r["choice"] >= 0), None)
    base = dict(
        allocation=info,
        first_probe=first_probe,
        first_contact=first_contact,
        selected_current=None,
        carriage=None,
        downstream=False,
    )
    sends = [
        r
        for r in events
        if r["kind"] == "dispatch-intent" and r["phase"] == "pulse" and r["role"] == "B"
    ]
    if not sends or not first_probe:
        return {**base, "status": "missing report or probe"}
    sent = sends[0]
    route = sent["route"]
    peer = [
        r
        for r in receipts
        if r["choice"] == route["choice"] and not r["native"]["echo"]
    ]
    if len(peer) != 1 or not peer[0]["strict"]:
        return {**base, "status": "missing or late ordinary receipt"}
    got = peer[0]
    eligible = [
        c
        for c in choices.values()
        if c["role"] == "A"
        and c["phase"] in ("pulse", "pulse-followup")
        and c["commit_ns"] >= got["read_ns"]
    ]
    if not eligible:
        return {**base, "status": "no free choice"}
    c = eligible[0]
    sel = c["decision"]
    a = sel["act"]
    pre_feedback = not first_contact or first_contact["mono"] * 1e9 >= c["commit_ns"]
    base.update(
        choice=sel["id"],
        selected_current=a == f"u{info['setting']}",
        pre_feedback=pre_feedback,
        available=sel["mark_origin"] == got["packet"],
        mark_dependent=a != sel["without_mark"],
        report=route,
        receipt=got,
        report_dependent=route["learned"],
    )
    m = route.get("measured")
    req = c["request"]
    key = (
        req["world_instance"],
        got["native"]["dst"],
        req["body_generation"],
        req["request_sequence"],
    )
    car = carriage(ticks, m, motions.get(key, []))
    r = (closes.get(sel["id"]) or {}).get("result") or {}
    further = [
        (k, (closes.get(k) or {}).get("result") or {})
        for k, x in choices.items()
        if x["decision"].get("supplier") == sel["id"]
    ]
    exact = [
        k for k, v in further if v.get("dose_match") and v.get("receiver") is not None
    ]
    ordinary_rise = r.get("ok") and r.get("gate") == 1
    eligible_question = (
        sel.get("question") == info.get("question") and sel["mode"] == "prepare"
    )
    measured_first = bool(m and m["stroke"] == first_probe["stroke"])
    base.update(
        carriage=car,
        ordinary_rise=ordinary_rise,
        downstream=bool(exact),
        releases=further,
        measured_first=measured_first,
        same_question=eligible_question,
        donor_available=info.get("available", info["info"] == "current"),
    )
    # Both directions of any deliberate solicitation are independently replayed.
    first_measure = choices.get(m["source"], {}) if m else {}
    meter = first_measure.get("decision", {})
    requests = [
        x
        for x in receipts
        if x["person"] == "D"
        and not x["native"]["echo"]
        and x["strict"]
        and x["packet"] == meter.get("mark_origin")
    ]
    request_choice = (
        choices.get(requests[0]["choice"], {}).get("decision", {})
        if len(requests) == 1
        else {}
    )
    base["solicitation"] = bool(
        request_choice.get("question")
        and request_choice["act"] != request_choice["without_question"]
        and meter
        and meter["act"] != meter["without_mark"]
        and requests[0]["read_ns"] < first_measure["commit_ns"]
    )
    base["complete"] = bool(
        pre_feedback
        and eligible_question
        and base["selected_current"]
        and base["available"]
        and base["mark_dependent"]
        and route["learned"]
        and measured_first
        and car
        and car["verified"]
        and ordinary_rise
        and exact
        and base["donor_available"]
    )
    base["status"] = "assessed"
    return base


def assess_world(d, spec):
    seal = read(d / "seal.json")
    if seal["interrupted"]:
        return {"endpoint": None, "status": "interrupted"}
    events = list(journals(d))
    proper = verify_receipts(d, events)
    choices = {r["decision"]["id"]: r for r in events if r["kind"] == "choice"}
    closes = {r["choice"]: r for r in events if r["kind"] == "outcome"}
    receipts = [
        r
        for r in events
        if r["kind"] == "received-print"
        and (r["token"], r["packet"], r["offset"]) in proper
    ]
    indexed = next((r for r in events if r["kind"] == "assignment"), None)
    chain = (
        primary_chain(choices, closes, indexed["mono_ns"])
        if indexed
        else {"endpoint": None, "chains": [], "eligible_tests": [], "compatible": 0}
    )
    scores = dict(chain)
    if indexed:
        peer = [
            r
            for r in receipts
            if r["choice"] == indexed["choice"] and not r["native"]["echo"]
        ]
        echo = [
            r
            for r in receipts
            if r["choice"] == indexed["choice"] and r["native"]["echo"]
        ]
        scores["receipt"] = dict(
            peer=peer,
            echo=echo,
            verified=bool(
                len(peer) == len(echo) == 1
                and peer[0]["strict"]
                and peer[0]["native"]["routed"]
                and echo[0]["letter"] == indexed["intended"]
                and peer[0]["letter"]
                == (
                    indexed["intended"]
                    if indexed["arm"] == "intact"
                    else indexed["alternative"]
                )
            ),
        )
    end = decoded(d, "recorded.json")
    if (
        indexed
        and not scores["endpoint"]
        and any(
            x["stop"] == "unavailable"
            for x in end["phases"]
            if x["stage"] in ("overlap", "successors")
        )
    ):
        scores["endpoint"] = None
    ticks = physics(d)
    [r["time"] for r in ticks]
    scores.update(
        choices=len(choices),
        mode_counts=dict(Counter(c["decision"]["mode"] for c in choices.values())),
        exposures=sum(bool((o.get("result") or {}).get("ok")) for o in closes.values()),
        assessed=[
            dict(
                id=k,
                person=choices[k]["person"],
                phase=choices[k]["phase"],
                supplier=v["result"]["supplier"],
                question=choices[k]["decision"]["question"],
                dose=v["result"]["dose"],
                receiver=v["result"]["receiver"],
            )
            for k, v in closes.items()
            if k in choices
            and (v.get("result") or {}).get("dose_match")
            and v["result"]["receiver"] is not None
        ],
        split=next((r for r in events if r["kind"] == "closed-common-contact"), None),
        first_differences=[
            r
            for r in events
            if r["kind"] in ("first-difference", "first-different-request")
        ],
        convention=next((r["code"] for r in events if r["kind"] == "convention"), None),
        receipt_counts=dict(
            Counter("strict" if r["strict"] else "late" for r in receipts)
        ),
        ambiguous=sum(r["kind"] == "unjoined-print" for r in events),
        scheduled=end["phases"],
    )
    catalogue = decoded(d, "founder-catalogue.json", {})
    founder_defs = {
        signature(q) for qs in catalogue.get("people", {}).values() for q in qs
    }
    used = {
        signature(q)
        for qs in catalogue.get("people", {}).values()
        for q in qs
        if any(
            (p.get("result") or {}).get("supplier")
            and (p.get("result") or {}).get("dose_match")
            and choices.get(p["choice"], {}).get("decision", {}).get("question") == q
            for p in catalogue.get("procedures", [])
        )
    }
    for chain in scores["chains"]:
        sig = signature(chain["question"])
        chain["founder_defined"] = sig in founder_defs
        chain["founder_used_equivalent"] = sig in used
    expired = next(
        (r["mono_ns"] for r in events if r["kind"] == "overlap-rows-expired"), None
    )
    for chain in scores["chains"]:
        c = choices[chain["preparation"]]
        chain["after_contact_expiry"] = (
            expired is not None and c["commit_ns"] >= expired
        )
        chain["purpose_changed_on_common_prefix"] = any(
            r["choice"] == chain["test"] and r.get("field") == "mode"
            for r in scores["first_differences"]
        )
        chain["founder_report_linked_to_test"] = bool(
            scores.get("receipt", {}).get("verified")
            and scores["split"]
            and any(t and t["test"] == chain["test"] for t in scores["split"]["tests"])
        )
        chain["founder_used_same_dose"] = any(
            c0["question"]
            and signature(c0["question"]) == signature(chain["question"])
            and c0["question"]["dose"] == chain["ms"]
            for c0 in (
                choices[p["choice"]]["decision"]
                for p in catalogue.get("procedures", [])
                if p["choice"] in choices
                and p["result"].get("dose_match")
                and p["result"].get("receiver") is not None
            )
        )
    scores["coverage"] = dict(
        by_action=dict(Counter(c["decision"]["act"] for c in choices.values())),
        frontier_ages=[
            min((c["frontier_age"] for c in choices.values()), default=None),
            max((c["frontier_age"] for c in choices.values()), default=None),
        ],
        dose_mismatches=[
            (
                i,
                choices[i]["decision"]["question"]["dose"],
                (r.get("result") or {}).get("dose"),
            )
            for i, r in closes.items()
            if i in choices
            and choices[i]["decision"]["mode"] == "release"
            and not (r.get("result") or {}).get("dose_match")
        ],
        missing_terminal=sum(not o["receipt"] for o in closes.values()),
    )
    scores["source"] = (
        panel_source(
            events, choices, closes, ticks, native_moves(d), receipts, end["source"]
        )
        if spec["kind"] == "source"
        else None
    )
    nomination = decoded(d, "nomination.json", {})
    test = nomination.get("test")
    diagnosis = {
        "imposed": end["fault"],
        "nominated": nomination.get("model"),
        "verdict": "declined",
        "heldout": None,
    }
    if test:
        old = choices.get(test["test"], {}).get("decision", {})
        for k, c in choices.items():
            x = c["decision"]
            if (
                c["person"] != "C"
                or c["phase"] != "holdout"
                or not x.get("question")
                or signature(x["question"]) == signature(old.get("question"))
            ):
                continue
            if (
                x["act"] != test["act"]
                or x["question"]["gate"] != test["gate"]
                or c["obs"]["objects"].get(test["feature"]) != test["bin"]
            ):
                continue
            if (
                x.get("repair") != test["test"]
                or not c.get("without_specific_test")
                or tuple(c["without_specific_test"]) == request_key(x)
            ):
                continue
            result = (closes.get(k) or {}).get("result") or {}
            actual = (result.get("gate") == test["gate"]) if result.get("ok") else None
            predicted = test["observed"]
            correct = {
                "physical": "common-response-reversed",
                "public": "public-report-reassigned",
            }.get(end["fault"])
            diagnosis.update(
                heldout=k,
                prediction=predicted,
                observed=actual,
                question=x["question"],
                verdict="indeterminate"
                if actual is None
                else "false correction on sham"
                if end["fault"] == "sham"
                else "supported"
                if actual == predicted and nomination["model"] == correct
                else "wrong",
            )
            break
        if diagnosis["heldout"] is None:
            diagnosis["verdict"] = "no applicable held-out inquiry"
    diagnosis["same_scope_founder_disconfirmation"] = None
    if end["fault"] == "sham":
        # Only a shared ordinary coordinate in the same stable scope can identify this
        # comparison. Across bodies, translate through strictly co-located received points.
        source_ref = end["provenance"].get("founder")
        if source_ref:
            from empirical_lawhood.adapters.quake.succession_custody import restore
            from empirical_lawhood.adapters.quake.succession_port import calibration

            original = restore(source_ref)["people"]["A"]["book"]
            successor_ref = end["provenance"].get("successor")
            successor = (
                restore(successor_ref)["people"]["A"]["book"] if successor_ref else {}
            )
            correspondence = calibration(original, successor)
            for k, c in choices.items():
                x = c["decision"]
                if (
                    c["person"] != "C"
                    or c["phase"] != "holdout"
                    or x.get("expected") is None
                    or not x.get("question")
                ):
                    continue
                applicable = []
                for f in catalogue.get("forecasts", []):
                    if (
                        f["person"] != "A"
                        or signature(f["question"]) != signature(x["question"])
                        or f["question"]["dose"] != x["question"]["dose"]
                        or f["operation"] != x["act"]
                        or f["mark"] != x["mark"]
                    ):
                        continue
                    translated = {
                        correspondence[a] + "." + axis: v
                        for coord, v in f["features"].items()
                        for a, axis in [coord.rsplit(".", 1)]
                        if a in correspondence
                    }
                    if (
                        translated
                        and len(translated) == len(f["features"])
                        and all(x["objects"].get(a) == v for a, v in translated.items())
                        and f["expected"] != x["expected"]
                    ):
                        applicable.append(f)
                if applicable:
                    rr = (closes.get(k) or {}).get("result") or {}
                    diagnosis["same_scope_founder_disconfirmation"] = dict(
                        founder=applicable[-1]["choice"],
                        successor=k,
                        founder_expected=applicable[-1]["expected"],
                        successor_expected=x["expected"],
                        observed=(rr["gate"] == x["question"]["gate"])
                        if rr.get("ok")
                        else None,
                    )
                    break
    scores["diagnosis"] = diagnosis
    scores["material"] = material_scores(
        d, spec, events, choices, closes, ticks, scores["assessed"]
    )
    publications = []
    for k, c in choices.items():
        x = c["decision"]
        if (
            not x.get("repair")
            or not c.get("without_specific_test")
            or tuple(c["without_specific_test"]) == request_key(x)
        ):
            continue
        if x["act"] in ("x", "q"):
            for delivery in receipts:
                if (
                    delivery["choice"] != k
                    or delivery["native"]["echo"]
                    or not delivery["strict"]
                ):
                    continue
                uses = [
                    (i, v)
                    for i, v in choices.items()
                    if v["person"] == delivery["person"]
                    and i.startswith(delivery["token"] + ".")
                    and v["decision"]["mark_origin"] == delivery["packet"]
                    and v["commit_ns"] >= delivery["read_ns"]
                    and v["decision"]["act"] != v["decision"]["without_mark"]
                    and v["decision"].get("question")
                ]
                publications.append(
                    dict(
                        producer=c["person"],
                        choice=k,
                        correction=x["repair"],
                        reader=delivery["person"],
                        packet=delivery["packet"],
                        uses=[
                            dict(
                                choice=i,
                                assessed=[
                                    a for a in scores["assessed"] if a["supplier"] == i
                                ],
                            )
                            for i, v in uses
                        ],
                    )
                )
    scores["publications"] = publications
    calibrations = [r for r in events if r["kind"] == "calibration"]
    imports = {q["id"] for r in calibrations for q in r["initial"]["questions"]}
    repaired = {r0["test"] for r in calibrations for r0 in r["initial"]["repairs"]}
    uses = []
    feedback = set()
    for i, c in choices.items():
        x = c["decision"]
        q = x.get("question") or {}
        key = (c["person"], x["act"])
        if q.get("id") in imports or x.get("repair") in repaired:
            uses.append(
                dict(
                    choice=i,
                    person=c["person"],
                    phase=c["phase"],
                    mode=x["mode"],
                    question=q,
                    before_local_contact=key not in feedback,
                    repair=x.get("repair"),
                    request_changed_on_test_deletion=bool(
                        c.get("without_specific_test")
                        and tuple(c["without_specific_test"]) != request_key(x)
                    ),
                    assessment=[
                        a
                        for a in scores["assessed"]
                        if a["id"] == i or a["supplier"] == i
                    ],
                )
            )
        if (closes.get(i, {}).get("result") or {}).get("ok"):
            feedback.add(key)
    scores["transfer"] = {
        "acquired_questions": len(imports),
        "calibrations": [
            {k: r[k] for k in ("role", "matched", "incompatible") if k in r}
            for r in calibrations
        ],
        "uses": uses,
        "first_personal_contact_count": len(feedback),
        "independent_assessments": [
            a for a in scores["assessed"] if a["question"]["id"] not in imports
        ],
    }
    return scores


def material_scores(d, spec, events, choices, closes, ticks, assessed):
    from empirical_lawhood.adapters.quake.succession_custody import restore

    with opened(d / "material.tsv.zst") as f:
        strokes = [list(map(float, line.split())) for line in f]
    maps = {}
    for r in events:
        if r["kind"] == "typed-scene":
            maps.setdefault(r["person"], {}).update(r["handles"])
    ref = (
        restore(spec["ref"])
        if spec.get("ref") and spec["kind"] in ("static", "playback", "material")
        else {}
    )
    originals = ref.get("writers", [])
    times = [r["mono"] for r in ticks]
    local = defaultdict(list)
    seen_feedback = set()
    motor_feedback = set()
    trace = []
    for id, c in choices.items():
        x = c["decision"]
        t = c["commit_ns"] / 1e9
        tick = ticks[max(0, bisect_right(times, t) - 1)]
        p = c["person"]
        lane = spec["side"] ^ int(c["role"] == "B")
        handles = maps.get(p, {})
        coords = c.get("specific_coordinates", {})
        for tag in ("p", "d"):
            for j in range(2):
                target = tick[f"{tag}{lane}{j}"]
                handle = handles.get(str(target))
                if not target or not handle or handle + ".1" not in coords:
                    continue
                possible = [
                    row for row in strokes if int(row[3]) == j and row[2] / 1e9 < t
                ]
                writer = possible[-1] if possible and tag == "p" else None
                source = None
                if tag == "d" and originals and spec.get("display"):
                    # Match the displayed detent to recorded native playback index. Repeated
                    # identical values cannot identify a unique author by value alone.
                    index = tick.get("display_index", -1)
                    if 0 <= index < len(originals):
                        if j == 1 and spec.get("shifted"):
                            index = (index + spec.get("display_shift", 0)) % len(
                                originals
                            )
                        source = originals[index][j]
                if tag == "p" and not writer and originals:
                    source = originals[-1][1 - j if spec.get("swapped") else j]
                later = [a["id"] for a in assessed if a["supplier"] == id]
                trace.append(
                    dict(
                        person=p,
                        choice=id,
                        coordinate=handle + ".1",
                        medium="display" if tag == "d" else "working pin",
                        last_native_writer=writer,
                        source_writer=source,
                        from_source=writer is None and source is not None,
                        before_personal_feedback=(p, signature(x.get("question")))
                        not in seen_feedback
                        and (p, x["act"]) not in motor_feedback,
                        question=x.get("question"),
                        completed=later,
                        phase=c["phase"],
                    )
                )
        res = (closes.get(id) or {}).get("result") or {}
        if res.get("ok") and x["act"] in ("u0", "u1"):
            motor_feedback.add((p, x["act"]))
        if res.get("ok") and x.get("question") and res.get("receiver") is not None:
            seen_feedback.add((p, signature(x["question"])))
        if c["phase"].startswith("material-setting-") and x["act"] in ("u0", "u1"):
            local[c["phase"]].append(
                dict(
                    id=id,
                    person=p,
                    act=x["act"],
                    setting=tick["active"] ^ tick["reverse"],
                    observed=res.get("gate"),
                    report=x.get("mark_origin"),
                    used=x["act"] != x["without_mark"],
                )
            )
    return dict(strokes=len(strokes), traces=trace, heldout=dict(local))
