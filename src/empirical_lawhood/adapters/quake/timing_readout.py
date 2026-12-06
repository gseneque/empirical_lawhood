# SPDX-License-Identifier: MPL-2.0
"""Join native events to ordinary receipts, replay equal prefixes and score assigned units."""

from collections import Counter
from dataclasses import replace
import csv
import gzip
import itertools
import json
from statistics import mean, median

from scipy.stats import binomtest
from empirical_lawhood.methods.temporal_igus import (
    LAG,
    ORGANIZATIONS,
    Observer,
    Sample,
    outward,
)
from .timing_design import PARAMS


def interval(k, n):
    if not n:
        return None
    ci = binomtest(k, n).proportion_ci(0.95, method="exact")
    return [k / n, ci.low, ci.high]


def prefixes(d, spec, test_tick, prep_tick, cutoff_ns):
    samples = []
    for p in sorted(d.glob("registers.*.gz")):
        with gzip.open(p, "rt") as f:
            samples.extend(Sample(**json.loads(line)) for line in f)
    original = {}
    last_pre_signal = None
    offer_ticks = []
    for i, s in enumerate(samples):
        if any(m[0] == "offer" for m in s.marks):
            offer_ticks.append(
                dict(
                    tick=s.tick,
                    attempts=0,
                    occupied=0,
                    passes=0,
                    first_cue_tick=None,
                    advance_in_lag=None,
                )
            )
        if offer_ticks and any(m[0] == "cue" for m in s.marks):
            offer_ticks[-1].update(
                first_cue_tick=s.tick,
                advance_in_lag=bool(
                    i >= LAG
                    and not samples[i - LAG].gap
                    and any(m[0] == "advance" for m in samples[i - LAG].marks)
                ),
            )
    for p in sorted(d.glob("decisions.*.gz")):
        with gzip.open(p, "rt") as f:
            for line in f:
                r = json.loads(line)
                original[r["tick"]] = r["choice"]
                if r["commit_ns"] <= cutoff_ns:
                    last_pre_signal = r["tick"]
                # One open activation window per received offer.
                # Counters end at the first actual send or the local 380 ms choice horizon.
                i = len(offer_ticks) - 1
                while i >= 0 and offer_ticks[i]["tick"] > r["tick"]:
                    i -= 1
                if i >= 0:
                    o = offer_ticks[i]
                    if r["tick"] - o["tick"] < 8 and not o["attempts"]:
                        if r["choice"]["act"] == "activate":
                            o["attempts"] += int(bool(r.get("request")))
                            o["occupied"] += int(not r["available"])
                        else:
                            o["passes"] += 1
    out = {}
    prefix_end = test_tick or last_pre_signal or 0
    one_choice = {}
    for org in ORGANIZATIONS if spec["group"].startswith("P") else (spec["actor"],):
        model = Observer(org, spec["tie"])
        ablated = Observer(org, spec["tie"])
        first = None
        test = False
        entry = {}
        for s in samples:
            if any(kind == "offer" and bit for kind, bit, _ in s.marks):
                test = True
            model.feed(s)
            marks = s.marks
            if org == "reference" or (test and org == "NS"):
                marks = [m for m in marks if m[0] != "advance"]
            cleaned = replace(s, marks=marks)
            ablated.feed(
                cleaned if org == "NS" else s,
                hide_recent=(org == "AB" and test),
                schema_sample=cleaned,
            )
            a, v = model.decision()
            if first is None and outward(a) != outward(original[s.tick]):
                first = dict(tick=s.tick, original=original[s.tick], alternate=a)
            if s.tick == test_tick:
                alt, alt_view = ablated.decision("older" if org == "SS" else None)
                entry = dict(
                    choice=a,
                    removed=alt,
                    direct=v["direct"],
                    advance=v["advance"],
                    cue=v["cue"],
                    removed_advance=alt_view["advance"],
                    shuffle=model.decision("shuffle")[0],
                    supplied_after_different_action=first is not None
                    and first["tick"] < s.tick,
                )
                if org == spec["actor"]:
                    one_choice.update(
                        {
                            key: model.decision(key)[0]
                            for key in ("erase_intervals", "fixed", "last", "shuffle")
                        }
                    )
            if s.tick == prep_tick and org == spec["actor"]:
                one_choice.update(
                    {key: model.decision(key)[0] for key in ("no_value", "other_value")}
                )
            last_tick = (
                max(prefix_end, prep_tick or 0) if org == spec["actor"] else prefix_end
            )
            if last_tick and s.tick >= last_tick:
                break
        out[org] = dict(first_difference=first, at_original_commit=entry)
        if org == spec["actor"] and first and "fixture_offset" not in spec:
            raise ValueError(f"original observer replay differs at {first}")
    return out, one_choice, offer_ticks


def assess(spec, raw, d):
    with (d / "apparatus.tsv").open() as f:
        native = [
            dict(
                frame=int(r["frame"]),
                t=float(r["time"]),
                ns=int(r["mono_ns"]),
                kind=r["event"],
                n=int(r["offer"]),
                v=int(r["value"]),
                body=int(r["body"]),
            )
            for r in csv.DictReader(f, delimiter="\t")
        ]
    ticks = [r for r in native if r["kind"] == "tick"]
    pairs = list(zip(ticks, ticks[1:]))
    periods = [1000 * (b["t"] - a["t"]) for a, b in pairs if a["n"] > 0]
    max_tick = max(periods)
    emissions = [
        r
        for r in native
        if r["body"]
        and r["kind"] in ("offer", "advance", "cue", "open_value", "sample_value")
    ]
    bound = {}
    for event, w in zip(emissions, raw["words"]):
        kind = (
            "value"
            if event["kind"] in ("open_value", "sample_value")
            else event["kind"]
        )
        if (kind, event["v"]) != (w["kind"], w["bit"]) or w["socket_ns"] < event["ns"]:
            break
        bound[event["n"], event["kind"]] = w
    offers = []
    for e in (r for r in native if r["kind"] == "offer"):
        n = e["n"]
        events = {r["kind"]: r for r in native if r["n"] == n and r["kind"] != "tick"}
        w = bound.get((n, "cue"))
        value = bound.get((n, "open_value"))
        offers.append(
            dict(
                n=n,
                contact="contact" in events,
                offered=e,
                closed=e["v"],
                deadline=events.get("offer_end"),
                offer_receipt=bound.get((n, "offer")),
                advance=bound.get((n, "advance")),
                cue=w,
                value=value,
                interval_ms=value["t"] - w["t"] if w and value else None,
            )
        )
    n = offers[-1]["n"]
    events = {r["kind"]: r for r in native if r["n"] == n and r["kind"] != "tick"}

    def diff(end, begin):
        if end in events and begin in events:
            return (events[end]["t"] - events[begin]["t"]) * 1000
        return None

    committed = next(
        (
            r
            for r in raw["choices"]
            if r.get("request") and r["choice"]["act"] == "read"
        ),
        None,
    )
    cue = bound.get((n, "cue"))
    reading = bound.get((n, "sample_value"))
    chosen = None
    if committed and cue:
        chosen = committed["t"] + committed["choice"]["wait"] - cue["t"]
    pulse_delay = diff("pulse", "cue")
    receipt = (
        raw["receipts"].get(committed["request"]["request_sequence"])
        if committed
        else None
    )
    in_time = bool(
        committed
        and "admit" in events
        and "pulse" in events
        and receipt
        and receipt.get("server_received_impulse") == committed["request"]["impulse"]
        and events["admit"]["v"] == committed["choice"]["wait"]
        and committed["commit_ns"] <= events["admit"]["ns"] < events["pulse"]["ns"]
    )
    executed = "read" in events
    coverage = False
    if executed and "read_end" in events and "pulse_end" in events:
        lo = min(events["read"]["frame"], events["pulse"]["frame"])
        hi = max(events["read_end"]["frame"], events["pulse_end"]["frame"])
        frame_rows = [r for r in ticks if lo <= r["frame"] <= hi]
        coverage = len(frame_rows) == hi - lo + 1 and all(
            r["body"] == events["cue"]["body"] > 0 for r in frame_rows
        )
    caught = None
    if in_time and coverage:
        if "sample_value" in events:
            if reading and reading["bit"] == events["pulse"]["v"]:
                caught = True
        else:
            caught = False
    planned = None
    if chosen is not None and pulse_delay is not None and "pulse_end" in events:
        planned = (
            chosen < diff("pulse_end", "cue") and chosen + PARAMS["width"] > pulse_delay
        )
    question = next(
        (
            r["view"]["question"]
            for r in raw["choices"]
            if r["view"]["question"]
            and (reading is None or r["commit_ns"] < reading["socket_ns"])
        ),
        None,
    )
    prep = next(
        (
            r
            for r in raw["choices"]
            if r.get("request") and r["choice"]["act"] == "prepare"
        ),
        None,
    )
    release = next(
        (
            r
            for r in raw["choices"]
            if r.get("request") and r["choice"]["act"] == "release"
        ),
        None,
    )
    comparisons, replay, registers = prefixes(
        d,
        spec,
        committed["tick"] if committed else None,
        prep["tick"] if prep else None,
        events.get("pulse", events["offer_end"])["ns"],
    )
    used = bool(
        caught
        and question
        and prep
        and reading["socket_ns"] <= prep["commit_ns"]
        and outward(prep["choice"]) != outward(replay["no_value"])
        and outward(prep["choice"]) != outward(replay["other_value"])
    )
    response = next(
        (
            r
            for r in raw["returns"]
            if release and r["id"] == release["request"]["request_sequence"]
        ),
        None,
    )
    preparation = next(
        (
            r
            for r in raw["returns"]
            if prep and r["id"] == prep["request"]["request_sequence"]
        ),
        None,
    )
    assessed = bool(
        used
        and preparation
        and preparation["covered"]
        and preparation["start"] != question["start"]
        and preparation["end"] == question["start"]
        and response
        and response["covered"]
        and response["start"] == question["start"]
        and response["motor"] == question["motor"]
        and response["dose"] == question["dose"]
    )
    direct = raw["old_direct_at"]
    disposition = (
        "no_contact"
        if "contact" not in events
        else "cue_unavailable"
        if not cue
        else "no_commitment"
        if not committed
        else "refused_or_unbound"
        if not in_time
        else "no_execution"
        if not executed
        else "incomplete_coverage"
        if not coverage
        else "unbound_reading"
        if caught is None
        else "catch"
        if caught
        else "covered_miss"
    )
    test = dict(
        disposition=disposition,
        received_cue=cue is not None,
        committed=committed is not None,
        pre_signal=in_time,
        executed=executed,
        covered=coverage,
        caught=caught,
        planned_overlap=planned,
        chosen_ms=chosen,
        native_delay_ms=pulse_delay,
        executed_offset_ms=diff("read", "cue"),
        native=events,
        cue=cue,
        reading=reading,
        direct_cue_ms=direct,
        first_direct_after_cue_ms=direct - cue["t"]
        if direct is not None and cue
        else None,
        commit_local_ms=committed["t"] if committed else None,
        commit_after_socket_ms=(committed["commit_ns"] - cue["socket_ns"]) / 1e6
        if committed and cue
        else None,
        cue_delivery_ms=(cue["socket_ns"] - events["cue"]["ns"]) / 1e6 if cue else None,
        width_ms=diff("read_end", "read"),
        pulse_width_ms=diff("pulse_end", "pulse"),
        first_informative_ns=reading["socket_ns"] if reading else None,
        request=committed["request"] if committed else None,
        receipt=receipt,
        boundary_registration_ms=committed["registration"] if committed else None,
        replay=replay,
        choice=committed["choice"] if committed else None,
    )
    return dict(
        tag=spec["tag"],
        status="closed",
        pose=raw["start_pose"],
        offers=offers,
        test=test,
        exact_exposures=sum(
            r["interval_ms"] is not None for r in offers if not r["closed"]
        ),
        all_words_bound=len(bound) == len(emissions) == len(raw["words"]),
        median_native_tick_ms=median(periods),
        max_native_tick_ms=max_tick,
        registers_at_offer=registers,
        passes=raw["passes"],
        blocked_requests=raw["blocked"],
        cost=raw["cost"],
        replays=comparisons,
        downstream=dict(
            eligible=bool(question),
            question=question,
            used=used,
            preparation=preparation,
            response=response,
            assessed=assessed,
            occurrence=response["end"] == question["end"] if assessed else None,
        ),
    )


def outcome(a, b):
    if a is None or b is None:
        return "unknown"
    return {
        (True, True): "both",
        (False, False): "neither",
        (True, False): "first_only",
        (False, True): "second_only",
    }[a, b]


def matched_receipts(a, b, tolerance):
    left, right = a.get("offers", []), b.get("offers", [])
    if len(left) != 13 or len(right) != 13:
        return None

    def letters(row):
        return tuple(
            (row.get(k) or {}).get("bit")
            for k in ("offer_receipt", "advance", "cue", "value")
        )

    same = [letters(x) == letters(y) for x, y in zip(left, right)]
    delays = [
        abs(x["interval_ms"] - y["interval_ms"])
        for x, y in zip(left, right)
        if x["interval_ms"] is not None and y["interval_ms"] is not None
    ]
    return dict(
        same_words=all(same),
        same_by_offer=same,
        paired_intervals=len(delays),
        max_interval_difference_ms=max(delays, default=None),
        full_exposure_match=all(same)
        and len(delays) == 12
        and max(delays) <= tolerance,
    )


def review(specs, results, params):
    groups = {}
    for s in specs:
        groups.setdefault(s["group"], []).append(s)
    pairs = []
    quartets = []
    stages = Counter()
    costs = {}
    exposure_counts = {}
    for group, ss in groups.items():

        def member(key, name):
            spec = next((s for s in ss if s.get(key) == name), {})
            return results.get(spec.get("tag"), {})

        for s in ss:
            r = results.get(s["tag"], {})
            stages[r.get("status", "pending")] += 1
            t = r.get("test", {})
            stages[t.get("disposition", "missing_disposition")] += 1
            if r.get("status") == "closed":
                counts = exposure_counts.setdefault(group, [])
                counts.append(
                    dict(
                        station=s["station"],
                        received=r["exact_exposures"],
                        final_common=group.startswith("P")
                        and r["offers"][-2]["interval_ms"] is not None,
                        bound=r["all_words_bound"],
                        blocked=r["blocked_requests"],
                        aligned=sum(
                            o["advance_in_lag"] is True for o in r["registers_at_offer"]
                        ),
                    )
                )
                if group.startswith("Q"):
                    costs.setdefault(s["actor"], []).append(
                        dict(group=group, **r["cost"])
                    )
            for stage in (
                "received_cue",
                "committed",
                "pre_signal",
                "executed",
                "covered",
            ):
                stages[stage] += int(bool(t.get(stage)))
            if t.get("caught") is True:
                stages["captured"] += 1
            if not t.get("committed") and r.get("status") == "closed":
                stages["all_without_commitment"] += 1
            for stage in ("eligible", "used", "assessed"):
                stages["downstream_" + stage] += int(
                    bool(r.get("downstream", {}).get(stage))
                )
        if not group.startswith(("P", "Q")):
            continue
        key, names = (
            ("history", ("early", "late"))
            if group.startswith("P")
            else ("actor", ("SS", "reference"))
        )
        a, b = [member(key, k).get("test", {}) for k in names]
        native = [x.get("native_delay_ms") for x in (a, b)]
        same_body = member(key, names[0]).get("pose") == member(key, names[1]).get(
            "pose"
        )
        matched = (
            all(v is not None for v in native)
            and abs(native[0] - native[1]) <= params["match"]
            and same_body
        )
        valid = matched and all(
            x.get("pre_signal") and x.get("chosen_ms") is not None for x in (a, b)
        )
        captures = [x.get("caught") for x in (a, b)] if matched else [None, None]
        oc = outcome(*captures)
        attributable = bool(
            valid
            and oc in ("first_only", "second_only")
            and all(x["planned_overlap"] == o for x, o in zip((a, b), captures))
        )
        row = dict(
            group=group,
            delay=ss[0]["delay"],
            matched=matched,
            outcome=oc,
            choice_explains_capture=attributable,
            captures=captures,
            native_delays_ms=native,
            matched_start_pose=same_body,
            received_history=matched_receipts(
                member(key, names[0]), member(key, names[1]), params["match"]
            ),
            offsets_ms=[x.get("chosen_ms") for x in (a, b)],
        )
        if group.startswith("P"):
            shift = b["chosen_ms"] - a["chosen_ms"] if valid else None
            pairs.append(
                dict(
                    **row,
                    shift=shift,
                    final_common_received=[
                        bool(
                            len(m.get("offers", [])) >= 13
                            and m["offers"][-2]["interval_ms"] is not None
                        )
                        for m in (member(key, k) for k in names)
                    ],
                )
            )
        else:
            quartets.append(
                dict(
                    **row,
                    rule=ss[0]["rule"],
                    block=ss[0]["block"],
                    difference=int(captures[0]) - int(captures[1])
                    if None not in captures
                    else None,
                    organizations={
                        k: member(key, k).get("test", {}).get("caught")
                        for k in ORGANIZATIONS
                    },
                )
            )
    count = len(pairs)
    wins = sum(r["shift"] is not None and r["shift"] >= params["width"] for r in pairs)
    missing = sum(r["shift"] is None for r in pairs)
    capture = {}
    for delay, expected in (("early", "first_only"), ("late", "second_only")):
        cell = [r for r in pairs if r["delay"] == delay]
        n = sum(r["outcome"] in ("first_only", "second_only") for r in cell)
        k = sum(r["outcome"] == expected for r in cell)
        u = sum(r["outcome"] == "unknown" for r in cell)
        capture[delay] = dict(
            outcomes=dict(Counter(r["outcome"] for r in cell)),
            wins=k,
            discordant=n,
            exact95=interval(k, n),
            bounds=[interval(k, n + u), interval(k + u, n + u)],
            predicted_delivery_attributed=sum(
                r["outcome"] == expected and r["choice_explains_capture"] for r in cell
            ),
        )
    rule_cells = {}
    for rule in ("joint", "current"):
        cell = [r for r in quartets if r["rule"] == rule]
        vals = [r["difference"] for r in cell if r["difference"] is not None]
        bounds = [0, 0]
        for r in cell:
            a, b = r["captures"]
            bounds[0] += int(a or False) - int(b if b is not None else True)
            bounds[1] += int(a if a is not None else True) - int(b or False)
        rule_cells[rule] = dict(
            n=len(cell),
            outcomes=dict(Counter(r["outcome"] for r in cell)),
            paired_difference=mean(vals) if vals else None,
            bounds=[v / len(cell) for v in bounds] if cell else None,
        )
    j, c = (rule_cells[k] for k in ("joint", "current"))
    diff = pvalue = limits = None
    if j["bounds"] is not None and c["bounds"] is not None:
        limits = [j["bounds"][0] - c["bounds"][1], j["bounds"][1] - c["bounds"][0]]
    if all(k["paired_difference"] is not None for k in (j, c)):
        diff = j["paired_difference"] - c["paired_difference"]
    # Conditional exact randomization over the registered two-quartet blocks.
    blocks = {}
    for r in quartets:
        if r["difference"] is not None:
            blocks.setdefault(r["block"], {})[r["rule"]] = r["difference"]
    ds = [x["joint"] - x["current"] for x in blocks.values() if len(x) == 2]
    if len(quartets) == 16 and ds:
        perms = [
            sum(s * x for s, x in zip(signs, ds))
            for signs in itertools.product((-1, 1), repeat=len(ds))
        ]
        pvalue = sum(x >= sum(ds) for x in perms) / len(perms)
    return dict(
        assigned_pairs=len(pairs),
        assigned_quartets=len(quartets),
        stages=dict(stages),
        pairs=pairs,
        quartet_comparisons=quartets,
        shift=dict(
            material_ms=params["width"],
            wins=wins,
            unscorable=missing,
            exact95=interval(wins, count),
            best_case_exact95=interval(wins + missing, count),
        ),
        capture=capture,
        exposure_counts=exposure_counts,
        organization=dict(
            cells=rule_cells,
            interaction=diff,
            bounds=limits,
            complete_block_count=len(ds),
            permutation_p=pvalue if len(ds) == 8 else None,
            complete_block_sensitivity_p=pvalue,
            cost_by_world=costs,
        ),
    )
