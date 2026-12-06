# SPDX-License-Identifier: MPL-2.0
"""Read the E14 risk sets, transport clocks and recruitment from authenticated records."""

from bisect import bisect_left
from collections import Counter, defaultdict
import json
from pathlib import Path

from empirical_lawhood.adapters.quake.observations import contact_profile, control_menu
from empirical_lawhood.adapters.quake.public_marks import digest
from empirical_lawhood.adapters.quake.receipt_port import ReceiptPort
from empirical_lawhood.methods import receipt_forecasts as model
from empirical_lawhood.methods.receipt_igus import ReceiptIGUS
from empirical_lawhood.methods.online_el import _canonical
from empirical_lawhood.methods.transfer_design import CELLS, source_contrast


def recipient_replays(events, decisions, stores, configs):
    output = events.setdefault("public-mark-replay", [])
    for original in events.get("public-mark-replay-original", ()):
        role, cutoff = original["observer"], original["cutoff"]
        decision = decisions.get((role, cutoff))
        proof = {
            **original,
            "kind": "public-mark-replay",
            "factual_reproduced": False,
            "contact_changed": None,
        }
        output.append(proof)
        if not decision:
            continue
        store = stores[role]
        checkpoint = store.read_ref(decision["predecision"])
        segment = store.read_ref(checkpoint["primary_segment"])

        raw = next(
            (
                json.loads(e["raw_json"])
                for e in segment["events"]
                if e["sequence"] == decision["context_sequence"]
            ),
            None,
        )
        if raw is None:
            # A non-sensory tail can leave the latest context in an earlier segment.
            while raw is None and checkpoint.get("previous_checkpoint"):
                checkpoint = store.read_ref(checkpoint["previous_checkpoint"])
                if checkpoint["sequence"] < decision["context_sequence"]:
                    break
                segment = store.read_ref(checkpoint["primary_segment"])
                raw = next(
                    (
                        json.loads(e["raw_json"])
                        for e in segment["events"]
                        if e["sequence"] == decision["context_sequence"]
                    ),
                    None,
                )
        if not raw or any(
            _canonical(raw.get(k)) != v for k, v in original["context"].items()
        ):
            raise ValueError(
                "recipient native decision context differs from the original"
            )
        state = store.read_ref(decision["predecision"])["actor"]
        ctx = {
            "controls": control_menu(),
            "contact_profile": contact_profile(),
            "duration_ms": 64,
            "contact_available": decision["contact_available"],
            "peer_issue_monotonic_ns": original["choice_ns"],
            "transfer_tie_seed": configs[role]["transfer_tie_seed"],
        }
        factual = ReceiptIGUS(state).propose(ctx)
        other = ReceiptIGUS(state)
        other.allow_mark_associations = False
        ablated = other.propose(ctx)
        actual, ordinary = (ReceiptPort.contact(p, raw) for p in (factual, ablated))
        if (
            digest(factual) != decision["proposal_sha256"]
            or actual != original["native_json"]
        ):
            raise ValueError("recipient's archived factual choice failed to reproduce")
        proof.update(
            factual_reproduced=True,
            factual_native_json=actual,
            ordinary_native_json=ordinary,
            contact_changed=actual != ordinary,
        )


def server_timeline(path, end):
    events = defaultdict(list)
    if not Path(path).exists():
        return events
    with Path(path).open() as stream:
        for line in stream:
            world, user, slot, body, request, packet, native, host, phase, dose = (
                line.split()
            )
            if float(native) <= end:
                key = world, int(user), int(body), int(request)
                events[key].append(
                    {
                        "phase": phase,
                        "server_time": float(native),
                        "host_ns": int(host),
                        "slot": int(slot),
                        "packet": int(packet),
                        "applied_ms": int(dose),
                    }
                )
    return events


def transport(events, pair, end):
    def records(kind):
        return events.get("public-mark-clock-" + kind, ())

    timeline = server_timeline(pair["transfer"]["server_clocks"], end)
    choices = {(e["observer"], e["cutoff"]): e for e in records("choice")}
    reserves = {(e["observer"], e["cutoff"]): e for e in records("reservation")}
    writes = {(e["observer"], e["request_id"]): e for e in records("write")}
    inbound = defaultdict(list)
    for e in records("native"):
        inbound[e["observer"], e["request_id"]].append(e)
    result = []
    for pub in records("publication"):
        role, request, cutoff = pub["observer"], pub["request_id"], pub["cutoff"]
        native = inbound[role, request]
        receipt = native[0] if native else {}
        location = receipt.get("location") or {}
        identity = location.get("identity") or [None] * 4
        key = (
            location.get("world"),
            identity[2],
            location.get("body"),
            receipt.get("request_sequence"),
        )
        server = timeline.get(key, [])
        choice, reserve, write = (
            choices.get((role, cutoff), {}),
            reserves.get((role, cutoff), {}),
            writes.get((role, request), {}),
        )
        terminal = next((r for r in native if r["terminal"]), {})
        result.append(
            {
                "role": role,
                "request": request,
                "cutoff": cutoff,
                "context_read_ns": choice.get("context_read_ns"),
                "choice_ns": [choice.get("begin_ns"), choice.get("end_ns")],
                "reservation_ns": [reserve.get("begin_ns"), reserve.get("end_ns")],
                "publication_ns": [pub["begin_ns"], pub["end_ns"]],
                "write_ns": [write.get("begin_ns"), write.get("end_ns")],
                "complete_write": write.get("complete"),
                "native_events": [
                    {
                        k: r[k]
                        for k in ("status", "reason", "receipt_monotonic_ns", "read_ns")
                    }
                    for r in native
                ],
                "server": server,
                "terminal": terminal.get("status"),
                "client_slack_ms": round(
                    1000
                    * (
                        float(pub["expires_client_time"])
                        - float(receipt["client_time"])
                    ),
                    3,
                )
                if receipt.get("client_time") is not None
                else None,
                "server_slack_ms": round(
                    1000
                    * (
                        float(pub["expires_server_time"])
                        - float(receipt["server_time"])
                    ),
                    3,
                )
                if receipt.get("server_time") is not None
                else None,
            }
        )
    return result


def exchange_clocks(events, sends):
    deliveries = {
        (e["observer"], e["cutoff"], e["observation"]["offset"]): e
        for e in events.get("public-mark-delivery", ())
    }
    choices = defaultdict(list)
    for e in events.get("public-mark-clock-choice", ()):
        if e["free"]:
            choices[e["observer"]].append(e)
    times = {}
    for role, items in choices.items():
        items.sort(key=lambda e: e["begin_ns"])
        times[role] = [e["begin_ns"] for e in items]
    result = []
    for send in sends:
        key = tuple(send.get("peer_key", ()))
        delivery = deliveries.get(key, {})
        location = delivery.get("location") or {}
        available = location.get("available_ns")
        role = send["recipient"]
        first = None
        if available and role in times:
            i = bisect_left(times[role], available)
            if i < len(times[role]):
                first = choices[role][i]
        result.append(
            {
                "sender": send["sender"],
                "send": send["send"],
                "original": send["mark"],
                "presented": send.get("presented"),
                "peer": role,
                "delivery": key or None,
                "peer_read_ns": location.get("arrival"),
                "peer_available_ns": available,
                "first_free_ns": first and first["begin_ns"],
                "first_free_cutoff": first and first["cutoff"],
                "first_free_still_heard": None
                if not first
                else first.get("heard") == delivery["cutoff"],
                "recipient_request": send.get("recipient_request"),
                "disposition": send["disposition"],
            }
        )
    return result


def onset(ticks, row, route):
    """Bracket the very first native body departure after choice, including unobserved ticks."""
    if not row or not route or not route.get("body_carried"):
        return None
    gate = row["physical_g"]
    matched = gate.get("native_pair")
    if not matched or gate["term"]["source"] != "s2":
        return None
    role = row["role"]
    series = ticks.interval(row["native"] - 1, route["floor_times"][-1] + 0.21)
    clock = row["authored"]["clock"]
    prior = next(
        (
            i
            for i in range(len(series) - 1)
            if series[i]["arrival"] * 1e9 <= clock < series[i + 1]["arrival"] * 1e9
        ),
        None,
    )
    if prior is None:
        return None
    start = row["authored"]["selected"]["start"]
    if (
        not start
        or abs(series[prior][role]["position"][2] - float(start[-1]["value"])) > 0.25
    ):
        return None
    for left, right in zip(series[prior:], series[prior + 1 :]):
        if (
            right["tick"] != left["tick"] + 1
            or right["tick"] > matched[1]
            or not 0 < right["time"] - left["time"] <= 0.20
            or any(
                t[role]["player"] != route["own_entity"]
                or t[role]["body"] != route["own_body"]
                for t in (left, right)
            )
        ):
            break
        delta = right[role]["position"][2] - left[role]["position"][2]
        if abs(delta) > 0.001:
            if (
                left["tick"] >= route["floor_ticks"][0]
                and right["tick"] <= route["floor_ticks"][1]
                and ((gate["term"]["test"] == "increases") == (delta > 0))
            ):
                return {
                    "ticks": [left["tick"], right["tick"]],
                    "host_ns": [
                        round(left["arrival"] * 1e9),
                        round(right["arrival"] * 1e9),
                    ],
                }
            return None
    return None


def assess(rows, events, study, ticks, pair, end, grade, sends):
    def records(kind):
        return events.get("public-mark-transfer-receipt-" + kind, ())

    forecasts = {
        (e["observer"], e["issue"], e["supplier"], e["forecast"]["cutoff"]): e
        for e in records("forecast")
    }
    groups, details, reviews = defaultdict(list), [], {}
    by_issue = {(r["role"], r["issue"]): r for r in rows}
    routes = {(r["sender"], r["send"]): r for r in study["physical_gallery_pathways"]}
    for entry in records("assessed"):
        role, sid, a = entry["observer"], entry["supplier"], entry["assessment"]
        issue = a["issue"]
        key = (role, sid)
        row = by_issue.get((role, issue))
        gate = entry.get("gate") or {}
        hit, loc = gate.get("hit") or {}, gate.get("hit_location") or {}
        route = routes.get((role, ((row or {}).get("public_send") or {}).get("send")))
        bracket = onset(ticks, row, route)
        quotes = []
        for p in a["points"]:
            f = forecasts.get((role, issue, sid, p["cutoff"]))
            if not f or f["forecast"] != p:
                raise ValueError(
                    "assessed receipt forecast lacks its exact prospective record"
                )
            available = (f.get("location") or {}).get("available_ns")
            issued = f["forecast_ns"]
            if (
                not available
                or available > issued
                or (
                    hit
                    and not (p["cutoff"] < hit["seq"] and issued <= loc["available_ns"])
                )
            ):
                raise ValueError("receipt forecast falls outside its received risk set")
            source = row and row["physical_w"]
            same = bool(
                source
                and source.get("status") == "attributed"
                and source.get("received")
                and (f.get("witness_pair") or {}).get("hit")
                and source["received"][-1] == f["witness_pair"]["hit"]["seq"]
            )
            future = None if not bracket else issued < bracket["host_ns"][0]
            quotes.append(
                {
                    **p,
                    "issued_ns": issued,
                    "available_ns": available,
                    "body_available_ns": loc.get("available_ns"),
                    "native_body_still_future": future,
                    "first_native_body_departure": bracket,
                    "physically_attributed_prior_cue": same and p["present"],
                }
            )
        details.append(
            {
                "role": role,
                "supplier": sid,
                **a,
                "points": quotes,
                "reason": entry["reason"],
            }
        )
        if a["operation"] and a["mode"] == "diagnostic" and a["confirmed"]:
            groups[key].append(a)
            if key not in reviews:
                report = model.review(groups[key])
                if report["reviewable"]:
                    reviews[key] = {"issue": issue, **report}
    summaries = [
        {
            "role": r,
            "supplier": s,
            "first_review": reviews.get((r, s)),
            **model.review(values),
        }
        for (r, s), values in groups.items()
    ]
    indexed = {(r["role"], r["issue"]): r for r in details}
    cells = []
    for r in rows:
        if r["kind"] not in ("effect-source-probe", "source-probe"):
            continue
        a = indexed.get((r["role"], r["issue"]), {})
        send = r["public_send"] or {}
        cells.append(
            {
                "role": r["role"],
                "issue": r["issue"],
                "kind": r["kind"],
                "index": r["index"],
                "supplier": r["authored"]["selected"]["supplier"],
                "assigned": r["assigned"],
                "pattern": r["authored"]["selected"].get("receipt_pattern"),
                "presented": r["presented"],
                "send": send.get("send"),
                "delivery": send.get("peer_key"),
                "disposition": send.get("disposition"),
                "peer_request": send.get("recipient_request"),
                "dose_ms": send.get("dose"),
                "print_bound": r["assigned_print_bound"],
                "positive_peer": r["positive_peer"],
                "source": a.get("source"),
                "body": a.get("body", r.get("g")),
            }
        )
    cohorts = defaultdict(list)
    for cell in cells:
        cohorts[cell["kind"], cell["role"], cell["supplier"]].append(cell)
    first_cells = []
    for (kind, role, sid), members in cohorts.items():
        seen = set()
        for i, r in enumerate(members, 1):
            seen.add((r["assigned"], r["presented"]))
            if seen >= set(CELLS):
                first_cells.append(
                    {
                        "kind": kind,
                        "role": role,
                        "supplier": sid,
                        "through": r["issue"],
                        "assigned": i,
                        "delivered": sum(bool(m["print_bound"]) for m in members[:i]),
                        "positive_peer": sum(m["positive_peer"] for m in members[:i]),
                    }
                )
                break
    cue_contrasts = []
    for (kind, role, sid), members in cohorts.items():
        first = next(
            (i for i, c in enumerate(members) if c["pattern"] is not None), None
        )
        if first is None:
            continue
        pattern = members[first]["pattern"]
        selected = members[first:]
        if any(c["pattern"] not in (None, pattern) for c in selected):
            raise ValueError("source pattern changed inside its frozen comparison")
        arms = [
            {
                "index": i,
                "original": c["assigned"],
                "presented": c["presented"],
                "g": c["source"] if c["pattern"] == pattern else None,
            }
            for i, c in enumerate(selected)
        ]
        presentation = source_contrast(arms, "x")
        origin = source_contrast(
            [
                {**a, "original": a["presented"], "presented": a["original"]}
                for a in arms
            ],
            "x",
        )
        cue_contrasts.append(
            {
                "kind": kind,
                "role": role,
                "supplier": sid,
                "pattern": pattern,
                "before_candidate": first,
                "first_issue": selected[0]["issue"],
                "assigned": len(arms),
                "cells": presentation["cells"],
                "presented_x_minus_q": presentation["presentation_difference"],
                "original_x_minus_q": origin["presentation_difference"],
                "unchanged_x_minus_quiet": presentation["identity_minus_quiet"],
            }
        )
    changes = [
        b["issue"]
        for b in grade["boundaries"]
        if b.get("toggle") and b["status"] == "expected-preference"
    ]
    strong = []
    for use in study["verified_source_sensitive_uses"]:
        row = by_issue[use["role"], use["issue"]]
        detail = indexed.get((use["role"], use["issue"]), {})
        if (
            row["kind"] == "free"
            and changes
            and use["issue"] > min(changes)
            and any(
                p["native_body_still_future"] and p["physically_attributed_prior_cue"]
                for p in detail.get("points", ())
            )
            and row["public_send"].get("contact_changed")
            and row["public_send"].get("factual_reproduced")
        ):
            strong.append(use["issue"])
    ready = any(r["reviewable"] for r in summaries)
    first = grade.get("nomination") or {}
    nomination = first.get("nomination") or {}
    own = next(
        (
            s
            for s in summaries
            if (s["role"], s["supplier"])
            == (first.get("role"), nomination.get("supplier"))
        ),
        {},
    )
    independent = study["independent_effect_registration"] or {}
    same_effect = bool(
        first
        and independent
        and independent["role"] == first["role"]
        and independent["supplier"] == nomination["supplier"]
        and independent["mark"] == nomination["mark"]
    )
    verified_source = grade["physical_source"] == "verified-partner-supply" or (
        same_effect and study["independent_effect_source_verified"]
    )
    free = study["free_choices_for_frozen_experiment"]
    insensitive = [
        r
        for r in free
        if r["operation"]
        and by_issue[r["role"], r["issue"]]["authored"]["selected"].get("eligible")
        and not by_issue[r["role"], r["issue"]]["authored"]["selected"].get(
            "entry_already_available"
        )
        and not r["source_memory_changes_choice"]
        and (by_issue[r["role"], r["issue"]].get("replay") or {})
        .get("factual", {})
        .get("reproduced")
    ]
    adequate = bool(own.get("reviewable") and verified_source and len(insensitive) >= 6)
    decision = (
        "verified-receipt-timed-source-recruitment"
        if strong
        and own.get("advantage")
        and verified_source
        and grade["recognition_across_boundaries"]
        else "covered-source-insensitive-use"
        if adequate and not own["advantage"] and not strong
        else "insufficient-opportunity-for-strong-result"
    )
    contacts = transport(events, pair, end)
    return {
        "decision": decision,
        "cue_review_available": ready,
        "by_hypothesis": summaries,
        "windows": details,
        "prospective_forecasts": len(forecasts),
        "opens": len(records("open")),
        "closed": len(details),
        "unconditional_source_assignments": cells,
        "first_full_cells": first_cells,
        "randomized_cue_contrasts": cue_contrasts,
        "native_clock_contacts": contacts,
        "public_exchange_clocks": exchange_clocks(events, sends),
        "populated_commissioning": workload_readout(events, contacts)
        if pair["commissioning"]
        else None,
        "later_candidate_uses": strong,
        "covered_source_insensitive_choices": len(insensitive),
        "window_dispositions": dict(Counter(r["status"] for r in details)),
    }


def workload_readout(events, contacts):
    native = {(r["role"], r["request"]): r for r in contacts}
    trials = defaultdict(dict)
    for e in events.get("public-mark-workload", ()):
        trials[e["cell"]][e["function"]] = e
    rows = []
    for cell, ends in sorted(trials.items()):
        send = ends.get("sender", {})
        reply = ends.get("recipient", {})
        s = native.get((send.get("observer"), send.get("request")), {})
        r = native.get((reply.get("observer"), reply.get("request")), {})
        original = send.get("original")
        heard = reply.get("heard") or []
        dispatch = [
            x["host_ns"] for x in s.get("server", []) if x["phase"] == "dispatch-begin"
        ]
        dose = [
            x
            for x in r.get("server", [])
            if x["phase"] == "integrated" and x["applied_ms"] > 0
        ]

        def admitted(c):
            return (
                c.get("complete_write")
                and c.get("client_slack_ms", -1) is not None
                and c["client_slack_ms"] > 0
                and any(
                    e["status"] == "accepted_by_client"
                    and e["receipt_monotonic_ns"] >= c["write_ns"][0]
                    for e in c.get("native_events", [])
                )
            )

        ordered = bool(
            send
            and reply
            and dispatch
            and heard
            and dose
            and admitted(s)
            and admitted(r)
            and send["context_read_ns"]
            <= send["begin_ns"]
            <= send["context_read_ns"] + 200_000_000
            and reply["context_read_ns"]
            <= reply["begin_ns"]
            <= reply["context_read_ns"] + 200_000_000
            and send["end_ns"]
            <= s["write_ns"][0]
            <= dispatch[0]
            <= heard[2]
            <= reply["begin_ns"]
            and reply["end_ns"] <= r["write_ns"][0] <= dose[0]["host_ns"]
        )
        rows.append(
            {
                "cell": cell,
                "sender": send.get("observer"),
                "original": original,
                "presented": reply.get("presented"),
                "quiet": bool(send and original == "quiet" and not send["request"]),
                "round_trip": ordered,
                "send": send.get("request"),
                "reply": reply.get("request"),
                "sender_actor_bytes": send.get("actor_bytes"),
                "recipient_actor_bytes": reply.get("actor_bytes"),
                "sender_choice_ms": (send["end_ns"] - send["begin_ns"]) / 1e6
                if send
                else None,
                "reply_choice_ms": (reply["end_ns"] - reply["begin_ns"]) / 1e6
                if reply
                else None,
                "slack_ms": [s.get("client_slack_ms"), r.get("client_slack_ms")],
                "dose_ms": dose[-1]["applied_ms"] if dose else None,
            }
        )
    covered = {
        role: {
            (r["original"], r["presented"])
            for r in rows
            if r["sender"] == role and r["round_trip"]
        }
        for role in ("A", "B")
    }
    passed = all(
        c == set(CELLS[:-1]) and any(r["quiet"] and r["sender"] == role for r in rows)
        for role, c in covered.items()
    )
    return {
        "passed": passed,
        "cells": rows,
        "round_trips": sum(r["round_trip"] for r in rows),
    }
