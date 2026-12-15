# SPDX-License-Identifier: MPL-2.0
"""Export private observation and adjudication tables from a completed local rehearsal.

No launch operations. Keep one block or lineage intact. Read the verified summary
alongside the corresponding immutable client and native records.
"""

import argparse
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median

from empirical_lawhood.adapters.quake.inquiry_readout import verify, native, events
from empirical_lawhood.adapters.quake.practice_custody import read, digest
from empirical_lawhood.methods import exchange_igus as method
from empirical_lawhood.methods.continued_igus import select


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))


def write_csv(path, items):
    columns = list(dict.fromkeys(k for row in items for k in row))
    with path.open("x", newline="") as f:
        out = csv.DictWriter(f, fieldnames=columns)
        out.writeheader()
        for row in items:
            out.writerow(
                {
                    key: encode(v) if isinstance(v, (list, dict)) else v
                    for key, v in row.items()
                }
            )


def store(path, data):
    with path.open("x") as f:
        print(json.dumps(data, allow_nan=False, sort_keys=True, indent=2), file=f)


def minus(last, first):
    return None if last is None or first is None else (last - first) / 1e6


def before(x, y):
    return None if x is None or y is None else x < y


def dist(values):
    x = sorted(v for v in values if v is not None)
    if not x:
        return {"n": 0}
    return dict(
        n=len(x),
        minimum=x[0],
        median=median(x),
        p95=x[(95 * len(x) - 1) // 100],
        maximum=x[-1],
    )


def delta(r, s):
    return r - s if r is not None and s is not None else None


def counts(rows):
    fields = (
        "captured",
        "older_changed_wait",
        "read_shift_capture",
        "value_changed_choice",
        "inversion_changed_choice",
        "swap_changed_choice",
        "contact",
        "terminal_route_receipt",
        "lift",
        "rider",
        "raised",
        "released",
        "y",
        "exact",
        "changed_and_released",
        "changed_and_completed",
        "blind_success",
        "contrary",
        "null_answer",
    )
    return {"assigned": len(rows), "unknown": sum(x["y"] is None for x in rows)} | {
        k: sum(bool(x.get(k)) for x in rows) for k in fields
    }


def first(trace, event, kind=None):
    return next(
        (
            e
            for e in trace
            if e["event"] == event and (kind is None or e.get("kind") == kind)
        ),
        {},
    )


def stamp(x):
    v = x.get("mono_ns", x.get("ns"))
    return int(v) if v is not None else None


def end_values(r):
    q = r["question"] or {}
    v = r["replay"] or {}
    return dict(
        qid=q.get("identity"),
        prediction=q.get("prediction"),
        rest_ms=q.get("dose"),
        replay_ms=v.get("dose"),
        answer=v.get("answer"),
        origin=q.get("origin"),
        end_sample=v.get("sample"),
        contrary=bool(r["y"] == 1 and v.get("answer") not in (0, q.get("prediction"))),
        null_answer=bool(r["y"] == 1 and v.get("answer") == 0),
    )


def continued(spec, r, tape, clock):
    freeze = first(tape, "freeze")
    rows = freeze["pairs"]
    if r["table"]["None"] != r["swapped"]["None"]:
        raise ValueError("pool mutated")
    x = r["route"] or {}
    y = r["read"] or {}
    if x:
        other = "retained" if r["arm"] == "reassigned" else "reassigned"
        change = select(rows, x["value"], other, x["tie"]) != x["choice"]
    else:
        change = None
    changed = x.get("choice") != x.get("invert") if x else None
    lag = y.get("wait") != y.get("alternate") if y else None
    assignment = spec["schedule"][-1]
    a, c = assignment[4:6]
    late = spec["polarity"] ^ (c if spec["rule"] == "current" else int(a == c))
    vid = []
    for slot, s in enumerate(spec["schedule"], 1):
        actual = [z for z in clock if int(z["offer"]) == slot]
        marks = [e for e in tape if e["slot"] == slot and e["event"] == "mark"]
        times = {
            k: stamp(first(actual, k))
            for k in (
                "cue",
                "admit",
                "pulse",
                "pulse_end",
                "read",
                "read_end",
                "sample_value",
                "stroke",
                "lift",
                "advance",
            )
        }
        t = [e for e in tape if e["slot"] == slot]
        advance = first(marks, "mark", "advance")
        cue = first(marks, "mark", "cue")
        val = first(marks, "mark", "value")
        route = first(t, "issue", "route")
        opening = times["read"]
        overlap = None
        if all(times[k] for k in ("pulse_end", "pulse", "read", "read_end")):
            overlap = max(
                0,
                minus(
                    min(times["read_end"], times["pulse_end"]),
                    max(opening, times["pulse"]),
                ),
            )
        vid.append(
            dict(
                tag=spec["tag"],
                slot=slot,
                held=slot == 13,
                arm=r["arm"],
                rule=r["rule"],
                advance=s[4],
                cue=s[5],
                signal=s[6],
                advance_visible=advance.get("visible"),
                cue_visible=cue.get("visible"),
                value_visible=val.get("visible"),
                advance_arrival=advance.get("arrival"),
                cue_arrival=cue.get("arrival"),
                value_arrival=val.get("arrival"),
                value_at_choice=route.get("detail", {}).get("value"),
                route_choice=route.get("detail", {}).get("choice"),
                read_commit=first(t, "issue", "read").get("commit"),
                route_commit=route.get("commit"),
                actual_delay_ms=minus(times["pulse"], times["cue"]),
                capture_overlap_ms=overlap,
                cue_to_admission_ms=minus(times["admit"], times["cue"]),
                cue_to_contact_ms=minus(times["stroke"], times["cue"]),
                cue_to_route_choice_ms=minus(route.get("commit"), cue.get("arrival")),
                native_times_ns=times,
            )
        )
    details = dict(
        r,
        **end_values(r),
        exposure_pairs=rows,
        supported=len(rows),
        lag_access=y.get("older") is not None,
        planned_delay=1040 if late else 540,
        wait=y.get("wait"),
        wait_without_older=y.get("alternate"),
        older_changed_wait=lag,
        read_shift_capture=bool(lag and r["captured"]),
        value=x.get("value"),
        choice=x.get("choice"),
        value_changed_choice=x.get("blind") != x.get("choice") if x else None,
        inversion_changed_choice=changed,
        swap_changed_choice=change,
        changed_and_released=bool(changed and r["released"]),
        changed_and_completed=bool(changed and r["y"] == 1),
        blind_success=bool(x and x.get("value") is None and r["y"] == 1),
        overlap_ms=vid[-1]["capture_overlap_ms"],
        cue_to_admission_ms=vid[-1]["cue_to_admission_ms"],
    )
    return details, vid


def timing_summary(rows):
    m = {(x["rule"], x["arm"]): x for x in rows}
    if len(m) != len(rows):
        raise ValueError("duplicate timing arm")
    result = dict(
        totals=counts(rows),
        by_rule={
            k: counts([x for x in rows if x["rule"] == k]) for k in ("current", "joint")
        },
    )
    if len(rows) == 12:
        diffs = {}
        for rule in ("current", "joint"):
            r = m[rule, "retained"]
            for arm in ("withheld", "sham", "blinded", "optimised", "reassigned"):
                x = m[rule, arm]
                diffs[f"{rule}/{arm}"] = dict(
                    retained_minus=delta(r["y"], x["y"]),
                    same_pairs=x["exposure_pairs"] == r["exposure_pairs"],
                    same_intervals=x["intervals"] == r["intervals"],
                    matched_opening=all(
                        (x["question"] or {}).get(k) == (r["question"] or {}).get(k)
                        for k in ("dose", "prediction", "operation")
                    ),
                )
        j = diffs["joint/withheld"]["retained_minus"]
        k = diffs["current/withheld"]["retained_minus"]
        result.update(J=j, K=k, D=delta(j, k), paired=diffs)
    return result


def valid_episode(r, cut):
    """Physical consistency of two acquired readings through a monotonic cutoff."""
    if cut is None or r["print_ns"] is None or cut < r["print_ns"]:
        return None
    if r["source_level"] is None or r["local_level"] is None:
        return None
    # At the time of the receipt the local setting b is exposed. A redraw of
    # the same bit does not constitute a switch.
    if r["print_ns"] >= r["refresh_ns"]:
        return None
    if r["source_level"] != r["b"] or r["local_level"] != r["b"]:
        return False
    return r["z"] == r["b"] or cut < r["refresh_ns"]


def exchange_clock(r, trace, physical):
    def contact(k):
        return stamp(first(physical, k))

    reply = first(trace, "issue", "reply")
    report = first(trace, "issue", "report")
    power = first(trace, "issue", "power")
    route = first(trace, "issue", "route")
    dec = first(trace, "comparison")
    check = first(trace, "checked")
    power_choice = first(trace, "power_choice")
    returned = first(trace, "return", "release")
    refresh = contact("refresh")
    actual_power = contact("power")
    actual_route = contact("route")
    letter = r["print_ns"]
    route_interval = minus(actual_route, actual_power)
    changed = r["b"] != r["z"]
    at_check = (check.get("scene") or {}).get("ns")
    signal_at_contact = (
        None
        if actual_route is None
        else (r["z"] if refresh <= actual_route else r["b"])
    )
    if signal_at_contact != r["setting"]:
        raise ValueError("wrong physical contact setting")

    def lag(k):
        return None if letter is None else valid_episode(r, letter + k * 1000000)

    return dict(
        tag=r["tag"],
        slot=r["slot"],
        phase=r["phase"],
        cell=r["cell"],
        orientation=r["orientation"],
        channel=r["channel"],
        depth=r["depth"],
        source_ns=contact("source"),
        local_ns=contact("local"),
        source_scene=(first(trace, "report_choice").get("source") or {}).get("ns"),
        local_scene=((dec.get("receipt") or {}).get("own") or {}).get("ns"),
        report_choice=r["report_ns"],
        report_issue=report.get("commit"),
        print_ns=letter,
        comparison_ns=r["comparison_ns"],
        reply_issue=reply.get("commit"),
        reply_print_ns=r["return_ns"],
        power_choice=power_choice.get("ns"),
        power_commit=power.get("commit"),
        power_ns=actual_power,
        check_ns=contact("check"),
        checked_scene_ns=at_check,
        checked_bit=r["check"],
        original_local=r["local_level"],
        original_sender=r["source_level"],
        refresh=refresh,
        changed=changed,
        redraw=r["z"],
        route_commit=route.get("commit"),
        route_ns=actual_route,
        setting_on_contact=signal_at_contact,
        release=first(trace, "issue", "release").get("commit"),
        yaw_return_ns=returned.get("ns"),
        end_ns=contact("end"),
        valid_at_print=lag(0),
        valid_320=lag(320),
        valid_640=lag(640),
        valid_at_commit=valid_episode(r, r["comparison_ns"]),
        valid_at_power=valid_episode(r, actual_power),
        valid_at_check=valid_episode(r, at_check),
        valid_at_contact=valid_episode(r, actual_route),
        changed_in_flight=bool(
            changed and actual_route and r["comparison_ns"] < refresh <= actual_route
        ),
        forward_slack_ms=minus(r["comparison_ns"], letter),
        return_slack_ms=minus(power_choice.get("ns"), r["return_ns"]),
        local_age_ms=r["local_age"],
        source_age_ms=r["source_age"],
        direct_letter_age_sec=r["letter_age"],
        route_after_power_ms=route_interval,
        matched_slot=r["procedure"] == r["power"],
        actual_power_window=bool(
            route_interval is not None and 0 < route_interval < 1480
        ),
        consumed_sign=r["reading"],
        used_sign_current=(
            r["reading"] == signal_at_contact
            if r["reading"] is not None and signal_at_contact is not None
            else None
        ),
        y=r["y"],
        qid=(r["question"] or {}).get("identity"),
    )


def qualify(r, fits):
    if not fits:
        return None
    i = r["i"]
    report_ok = r["report"] == fits[i]["sources"][r["a"]]
    delivery_ok = (r["channel"] != "donor" and r["report"] == r["delivered"]) or (
        r["channel"] == "donor"
        and r["donor"] is not None
        and r["donor"]["letter"] == r["delivered"]
    )
    return bool(r["eligible"] and fits[i]["qualified"] and report_ok and delivery_ok)


def sensitivity(r):
    d = r["decision"]
    if r["phase"] != "held":
        return {}
    changes = r["changes"]
    if changes["same"]:
        raise ValueError("prefix sham changed the participant")
    return dict(
        peer_changed_reply="reply" in changes["peer"],
        local_changed_reply="reply" in changes["local"],
        opposite_letter_changed="reply" in changes["opposite_letter"],
        opposite_local_changed="reply" in changes["opposite_level"],
        decision_letter=d["letter"],
        expected=d["expected"],
        comparison=d["common"],
        explicit_used=bool(d["common"] is not None and r["used"]),
        reply_depends=bool(r["consulted"] and "reply" in changes["suppress"]),
        response_witness=bool(
            r["charged"] and r["confirmed"] and r["power_depends"] and r["y"] == 1
        ),
    )


def paired(rows):
    base = [r for r in rows if r["orientation"] == "00" and r["channel"] == "intact"]
    donor = [r for r in rows if r["orientation"] == "00" and r["channel"] == "donor"]
    double = [r for r in rows if r["orientation"] == "11" and r["channel"] == "intact"]

    def retain(group, cell):
        return sorted(
            [r for r in group if r["verified"] and r["cell"] == cell],
            key=lambda r: (r["repeat"], r["tag"], r["slot"]),
        )

    result = []
    for label, other in (("donor", donor), ("restoration", double)):
        for cell in ("00", "01", "10", "11"):
            a = retain(base, cell)
            b = retain(other, cell)
            joined = list(zip(a, b, strict=False))
            result.append(
                dict(
                    contrast=label,
                    cell=cell,
                    intact=len(a),
                    compared=len(b),
                    pairs=len(joined),
                    discarded=abs(len(a) - len(b)),
                    intact_wins=sum(
                        bool(x["correct"] and not y["correct"]) for x, y in joined
                    ),
                    other_wins=sum(
                        bool(y["correct"] and not x["correct"]) for x, y in joined
                    ),
                    differ=sum(x["reply"] != y["reply"] for x, y in joined),
                    assignments=[
                        [x["tag"], x["slot"], y["tag"], y["slot"]] for x, y in joined
                    ],
                )
            )
    return result


def aggregate(rows):
    group = defaultdict(list)
    for r in rows:
        if r["phase"] == "held":
            for cell in (r["cell"], "all"):
                group[r["orientation"], r["channel"], cell].append(r)
    result = []
    for (orientation, channel, cell), assigned in sorted(group.items()):
        valid = [r for r in assigned if r["verified"]]
        fields = (
            "correct",
            "crossed",
            "correct_comparison",
            "consulted",
            "used",
            "peer_changed_reply",
            "opposite_letter_changed",
            "opposite_local_changed",
            "procedure_depends",
            "power_depends",
            "source_depends",
            "changed_check",
            "corrective",
            "strong_corrective",
            "changed_in_flight",
            "response_witness",
            "reply_depends",
        )
        result.append(
            dict(
                orientation=orientation,
                channel=channel,
                cell=cell,
                n=len(assigned),
                verified=len(valid),
                donor_substitutions=sum(x["delivered"] != x["report"] for x in valid),
                q_delivered=sum(x["delivered"] == "q" for x in valid),
                comparison_computed=sum(x["common"] is not None for x in valid),
                y_assigned=sum(x["y"] == 1 for x in assigned),
                unknown_y=sum(x["y"] is None for x in assigned),
                **{k: sum(bool(x[k]) for x in valid) for k in fields},
            )
        )
    return result


def describe_trace(rows):
    by = {}
    for group in (
        "all",
        "held",
        "motor",
        "calibration",
        "consequence",
        "verification",
        "clock",
    ):
        v = [r for r in rows if group == "all" or r["phase"] == group]
        if not v:
            continue
        by[group] = dict(
            n=len(v),
            depth=dict(Counter(r["depth"] for r in v)),
            **{
                k: sum(bool(r.get(k)) for r in v)
                for k in (
                    "eligible",
                    "verified",
                    "correct_comparison",
                    "charged",
                    "confirmed",
                    "contact",
                    "lift",
                    "rider",
                    "released",
                    "y",
                    "exact",
                    "changed_in_flight",
                    "strong_corrective",
                    "valid_at_print",
                    "valid_at_contact",
                    "used_sign_current",
                    "contrary",
                    "null_answer",
                )
            },
            computed=sum(r["common"] is not None for r in v),
            unknown_y=sum(r["y"] is None for r in v),
            same_slot=sum(r["matched_slot"] for r in v),
            slot_without_power=sum(
                bool(r["matched_slot"] and not r["actual_power_window"]) for r in v
            ),
            crossed_with_power=sum(
                bool(not r["matched_slot"] and r["actual_power_window"]) for r in v
            ),
            redraw_same=sum(r["b"] == r["z"] for r in v),
            expired_at_640=sum(
                bool(r["valid_at_print"] and r["valid_640"] is False) for r in v
            ),
            agree_at_print_still_valid_at_route=sum(
                bool(r["valid_at_print"] and r["valid_at_contact"]) for r in v
            ),
            agree_at_print_lost_by_route=sum(
                bool(r["valid_at_print"] and r["valid_at_contact"] is False) for r in v
            ),
            missing_age=sum(
                r["source_age"] is None or r["local_age"] is None for r in v
            ),
        )
        for k in (
            "forward_slack_ms",
            "return_slack_ms",
            "local_age_ms",
            "source_age_ms",
            "route_after_power_ms",
        ):
            by[group][k] = dist([r[k] for r in v])
    return by


def export(root, out):
    cfg = read(root / "allocation.json")
    report = read(root / "summary.json")
    if cfg["mode"] not in ("rehearsal", "calibration") or report["production"]:
        raise ValueError("expected an exposed rehearsal")
    is17 = cfg["study"] == "continued"
    if not is17 and cfg["study"] != "exchange":
        raise ValueError("unknown study")
    out.mkdir(parents=True, exist_ok=False)
    receipts = {}
    tables = []
    validity = []
    interactions = []
    roster = []
    slots = {
        ((x["tag"], 13) if is17 else (x["tag"], x["slot"])): x for x in report["rows"]
    }
    if len(slots) != len(report["rows"]):
        raise ValueError("duplicate assignment")
    histories = []
    if not is17 and cfg["mode"] == "rehearsal":
        histories = [
            read(verify(root, f"h{h}con") / "recorded.json")["people"] for h in (0, 1)
        ]
        store(out / "frozen-histories.json", histories)
    with (
        (out / "issues.jsonl").open("x") as issues,
        (out / "observations.jsonl").open("x") as observations,
    ):
        for spec in cfg["jobs"]:
            tag = spec["tag"]
            d = verify(root, tag)
            receipts[tag] = digest(d / "manifest.json")
            tape = events(d)
            clock = [x for x in native(d) if x["event"] != "tick"]
            for ix, e in enumerate(tape):
                payload = dict(tag=tag, index=ix, **e)
                if e["event"] in (
                    "issue",
                    "comparison",
                    "power_choice",
                    "report_choice",
                    "route_choice",
                    "freeze",
                    "restore",
                ):
                    print(encode(payload), file=issues)
                else:
                    print(encode(payload), file=observations)
            for e in clock:
                interactions.append(dict(tag=tag, **e))
            for slot, assignment in enumerate(
                spec.get("schedule", spec.get("slots")), 1
            ):
                roster.append(
                    dict(
                        unit=cfg["id"],
                        tag=tag,
                        slot=slot,
                        assigned=assignment,
                        manifest=receipts[tag],
                        status="sealed",
                    )
                )
                if is17 and slot != 13:
                    continue
                r = slots.pop((tag, slot))
                if is17:
                    row, diag = continued(spec, r, tape, clock)
                    tables.append(row)
                    validity.extend(diag)
                else:
                    trace = [e for e in tape if e["slot"] == slot]
                    actual = [z for z in clock if int(z["epoch"]) == slot]
                    if any(r[k] != v for k, v in assignment.items()):
                        raise ValueError("foreign held slot")
                    diag = exchange_clock(r, trace, actual)
                    validity.append(diag)
                    fields = sensitivity(r)
                    good = qualify(r, report.get("verification"))
                    row = r | diag | fields | end_values(r) | dict(verified=good)
                    if r["phase"] == "held":
                        person = histories[r["j"]]["B"]
                        checked = r["check"]
                        changed = bool(
                            checked is not None
                            and method.route(person, 1 - checked, r["decision"]["tie"])
                            != r["selected"]
                        )
                        row.update(
                            replacing_check_changes_route=changed,
                            strong_corrective=bool(
                                r["corrective"]
                                and changed
                                and good
                                and r["received"] == r["reply"]
                                and r["decision"]["letter"] == r["delivered"]
                                and r["charged"]
                                and r["check"] == r["setting"]
                                and r["check_at"] is not None
                                and diag["actual_power_window"]
                                and r["procedure"] == 1
                            ),
                        )
                    tables.append(row)
    if slots or len(validity) != len(roster):
        raise ValueError("unreconciled slots")
    result = dict(
        study=cfg["study"],
        scope="EXPOSED_" + cfg["mode"].upper(),
        id=cfg["id"],
        source=cfg["head"],
        n_units=1,
        population_intervals=None,
        production=False,
        assigned=len(roster),
        measured=len(tables),
        release=cfg["native_sha"],
        manifest_sha256=receipts,
        verified_summary=digest(root / "summary.json"),
    )
    write_csv(out / "assignments.csv", roster)
    write_csv(out / "encounter-events.csv", interactions)
    write_csv(out / "validity.csv", validity)
    if is17:
        write_csv(out / "e17c-questions.csv", tables)
        result.update(timing_summary(tables))
        result.update(
            route_ms=dist([x["cue_to_contact_ms"] for x in validity]),
            calibrated_latency_ms=dist(cfg["latency"]),
        )
        write_csv(
            out / "unit_scores.csv", [{k: result.get(k) for k in ("id", "J", "K", "D")}]
        )
    else:
        write_csv(out / "e19c-use.csv", tables)
        write_csv(
            out / "e19c-comparisons.csv",
            [
                {
                    k: r.get(k)
                    for k in (
                        "tag",
                        "slot",
                        "phase",
                        "i",
                        "j",
                        "cell",
                        "channel",
                        "source_level",
                        "local_level",
                        "report",
                        "delivered",
                        "prior",
                        "donor",
                        "comparison_ns",
                        "letter_age",
                        "decision",
                        "expected",
                        "common",
                        "consulted",
                        "used",
                        "reply",
                        "target",
                        "correct",
                        "crossed",
                        "received",
                        "changes",
                        "eligible",
                        "verified",
                        "strong_corrective",
                    )
                }
                for r in tables
            ],
        )
        result.update(
            {
                k: v
                for k, v in report.items()
                if k not in ("scope", "rows", "production")
            }
        )
        result["stages"] = describe_trace(tables)
        if histories:
            result["matched"] = paired([r for r in tables if r["phase"] == "held"])
            groups = aggregate(tables)
            write_csv(out / "e19c-nested.csv", groups)
            result["qualified_summary"] = [x for x in groups if x["cell"] == "all"]
            write_csv(
                out / "unit_scores.csv",
                [dict(id=cfg["id"], **r) for r in groups if r["cell"] == "all"],
            )
            result["codes"] = [method.mapping(s["B"]["dictionary"]) for s in histories]
    store(out / "comparisons.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.stage, args.output)
