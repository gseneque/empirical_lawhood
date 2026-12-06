# SPDX-License-Identifier: MPL-2.0
"""Join prospective choices to local receivers and independently recorded stock physics."""

from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math


def events(d):
    for p in sorted(d.glob("events.*.gz")):
        with gzip.open(p, "rt") as f:
            yield from (json.loads(line) for line in f)


def assess(spec, raw, d):
    rows = list(events(d))
    records = defaultdict(list)
    dispatch = {}
    with (d / "clocks.txt").open() as clocks:
        for line in clocks:
            if not line.endswith("\n"):
                break
            world, uid, slot, body, request, command, server, ns, phase, ms = (
                line.split()
            )
            if int(ns) > raw["cutoff_ns"]:
                break
            if phase == "dispatch-end":
                dispatch[(world, int(uid), int(body), int(request))] = int(ns)
            if phase == "integrated" and int(ms) > 0:
                records[(world, int(uid), int(body), int(request))].append(int(ns))
    return audit(spec, raw, rows, d / "apparatus.tsv", records, dispatch)


def review(specs, summaries, params):
    worlds = [summaries[s["tag"]] for s in specs if s["tag"] in summaries]
    modes = ("coop", "ffa", "tdm")
    totals = {m: Counter() for m in modes}
    blocks = defaultdict(dict)
    for spec in specs:
        result = summaries.get(spec["tag"])
        if result:
            totals[spec["mode"]].update(result.get("census", {}))
            blocks[spec["group"]][spec["arm"]] = dict(
                status=result["status"], census=result.get("census", {})
            )
    comparisons = []
    for group, arms in blocks.items():

        def rate(arm, num, den):
            data = arms.get(arm, {}).get("census", {})
            a, b = data.get(num, 0), data.get(den, 0)
            return dict(count=a, opportunities=b, rate=a / b if b else None)

        comparisons.append(
            dict(
                group=group,
                retained=rate("retained", "newcomer_prior_test", "successor_rides"),
                fresh=rate("fresh", "newcomer_prior_test", "successor_rides"),
                timed=rate("open", "completed_timed", "prospective_rival_reset"),
                live=rate(
                    "compared", "completed_live", "pre_feedback_disagreement_live"
                ),
                other=rate(
                    "compared", "completed_other", "pre_feedback_disagreement_other"
                ),
            )
        )
    return dict(
        worlds=[
            {
                k: v
                for k, v in w.items()
                if k not in ("candidates", "evidence", "native_rosters")
            }
            for w in worlds
        ],
        assigned=len(specs),
        closed=sum(w["status"] == "closed" for w in worlds),
        independent_blocks=len(blocks),
        by_mode=totals,
        opportunity_bearing_blocks=dict(
            coop=sum(
                all(
                    arms.get(k, {})
                    .get("census", {})
                    .get("successor_question_ready_rides", 0)
                    > 0
                    for k in ("retained", "fresh")
                )
                for arms in blocks.values()
            ),
            ffa=sum(a["timed"]["opportunities"] > 0 for a in comparisons),
            tdm=sum(
                a["live"]["opportunities"] > 0 and a["other"]["opportunities"] > 0
                for a in comparisons
            ),
        ),
        blocks=comparisons,
        minimum_comparable_blocks=params["minimum_opportunities"],
        units="Each world is one dependent history. Each matched set of four worlds contributes one block.",
    )


def physics(path, cutoff):
    bodies = defaultdict(list)
    edges = []
    fields = Counter()
    with path.open() as f:
        next(f)
        for line in f:
            if not line.endswith("\n"):
                break
            frame, sv, ns, event, ent, cause, link, x, y, z, detail = line.rstrip(
                "\n"
            ).split("\t")
            sv, ns = float(sv), int(ns)
            if ns > cutoff:
                break
            ent, cause, link = int(ent), int(cause), int(link)
            if event == "roster":
                fields[(ent, cause, link, int(x), int(y), int(z), detail)] += 1
                continue
            r = dict(
                n=int(frame),
                ns=ns,
                sv=sv,
                event=event,
                entity=ent,
                cause=cause,
                link=link,
                pos=[float(x), float(y), float(z)],
            )
            if event == "body":
                gen, hp, armor, ground, bot, team, name = detail.split(",", 6)
                r.update(
                    gen=int(gen),
                    hp=int(hp),
                    armor=int(armor),
                    ground=int(ground),
                    bot=int(bot),
                    team=team,
                    name=name,
                )
                bodies[cause].append(r)
            else:
                edges.append(r)
    return bodies, edges, [dict(state=list(k), frames=n) for k, n in fields.items()]


def item_witness(e, edges):
    """A unique stock item transition in the local receipt bracket, allowing one network margin."""
    typ = "restore" if e["present"] else "take"
    ent = int(e["key"].split(".")[0])
    hits = [
        r
        for r in edges
        if r["event"] == typ
        and r["entity"] == ent
        and e["prior_ns"] - 125_000_000 <= r["ns"] <= e["ns"]
        and math.dist(r["pos"], e["site"]) <= 32
    ]
    return hits[0] if len(hits) == 1 else None


def grounded_intervals(samples, direction):
    """A whole received threshold must be physically accounted for by one brush."""
    start = None
    for a, b in zip(samples, samples[1:]):
        if not (
            a["ground"]
            and b["ground"]
            and a["link"]
            and a["link"] == b["link"]
            and a["gen"] == b["gen"]
            and b["n"] == a["n"] + 1
            and (b["pos"][2] - a["pos"][2]) * direction > 0
        ):
            start = None
            continue
        if start is None:
            start = a
        if (b["pos"][2] - start["pos"][2]) * direction >= 4:
            yield start, b


def witness(c, o, tier, detail):
    sv = o["receipt"].get("first_integration_server_time")
    if not sv or c["slot"] is None or c["userid"] != c["identity"][2]:
        return None
    return dict(
        id=c["id"],
        person=c["person"],
        role=c["role"],
        phase=c["phase"],
        tier=tier,
        detail=detail,
        act=c["act"],
        reason=c["reason"],
        body=c["body"],
        request=c["request"],
        identity=c["identity"],
        slot=c["slot"],
        userid=c["userid"],
        server=sv,
        dose=o["result"]["dose"],
        delta=round(math.dist(c["sample"]["pos"], o["end"]["pos"]), 1),
    )


def audit(spec, raw, rows, table, records, dispatch):
    from bisect import bisect_left, bisect_right

    bodies, edges, rosters = physics(table, raw["cutoff_ns"])
    native_times = {u: [r["ns"] for r in rs] for u, rs in bodies.items()}
    sites = [r for r in edges if r["event"] == "site"]
    moves = [r for r in edges if r["event"] in ("engage", "return")]
    presses = [r for r in edges if r["event"] == "press"]
    items = [r for r in edges if r["event"] in ("take", "restore")]
    cs = {
        r["row"]["id"]: dict(
            **r["row"], person=r["person"], role=r["role"], phase=r["phase"]
        )
        for r in rows
        if r["kind"] == "choice"
    }
    outs = {r["id"]: r for r in rows if r["kind"] == "outcome"}
    rs = {r["row"]["id"]: r["row"] for r in rows if r["kind"] == "assignment"}
    received = {
        r["data"]["assignment"]: r
        for r in rows
        if r["kind"] == "received" and r["data"]["assignment"]
    }
    n = Counter(
        choices=len(cs),
        closed_receivers=len(outs),
        presses=len(presses),
        engagements=sum(r["event"] == "engage" for r in moves),
        automatic_or_reverse=sum(r["event"] == "return" for r in moves),
        armor_takes=sum(r["event"] == "take" for r in items),
        armor_restores=sum(r["event"] == "restore" for r in items),
        assigned_reports=len(rs),
        delivered_reports=len(received),
    )
    n.update(
        stock_monsters=sum(r["event"] == "inhabitant" for r in edges),
        vertical_buttons=len(sites),
        vertical_presses=sum(
            any(s["entity"] == p["entity"] for s in sites) for p in presses
        ),
    )
    for assignment in rs.values():
        n["offered_" + assignment["arm"]] += 1
        if assignment["id"] in received:
            n["received_" + assignment["arm"]] += 1
        if assignment["donor"] and assignment["wire"] != assignment["chosen"]:
            n["substituted_different_byte"] += 1
    for c in cs.values():
        if (
            c["reason"] == "report"
            and c["report"]
            and c["report"]["history"]
            and c["act"] != c["report"]["without_read"]
        ):
            n["history_and_read_changed_report"] += 1
    proof = defaultdict(list)
    cuts = defaultdict(list)
    per = defaultdict(Counter)
    rides = {}
    resets = {}
    relations = {}
    verified_resets = set()
    chronological = list(cs.values())

    def retain(stage, data):
        n[stage] += 1
        if len(proof[stage]) < 40:
            proof[stage].append(data)

    def cut(c, tier, detail, earlier=None):
        w = witness(c, outs[c["id"]], tier, detail)
        if not w:
            return
        if earlier:
            previous, stage = earlier
            if previous in cs and previous in outs:
                w["earlier"] = witness(cs[previous], outs[previous], 1, stage)
        # Retain the first candidate and a reproducible spread through the whole world.
        key = (tier, c["person"])
        pool = cuts[key]
        w["selection"] = hashlib.sha256(
            (spec["tag"] + "." + c["id"]).encode()
        ).hexdigest()
        pool.append(w)
        if len(pool) > 8:
            pool.remove(max(pool[1:], key=lambda r: r["selection"]))

    # One opportunity per continuous native bout. The actor never receives this map survey.
    if sites:
        frames = defaultdict(list)
        for series in bodies.values():
            for r in series:
                if r["hp"] > 0 and r["name"] in ("EL-A", "EL-B"):
                    frames[r["n"]].append(r)
        last = {}
        for frame, pair in sorted(frames.items()):
            if len(pair) != 2:
                continue
            for button in sites:
                for driver, passenger in (pair, pair[::-1]):
                    if (
                        passenger["ground"]
                        and passenger["link"] == button["link"]
                        and math.dist(driver["pos"], button["pos"]) <= 72
                    ):
                        key = (driver["cause"], passenger["cause"], button["entity"])
                        if last.get(key) != frame - 1:
                            retain(
                                "joint_geometry_bouts",
                                dict(
                                    frame=frame,
                                    button=button["entity"],
                                    driver=driver["cause"],
                                    passenger=passenger["cause"],
                                ),
                            )
                        last[key] = frame
    for c in chronological:
        i = c["id"]
        o = outs.get(i)
        group = per[c["person"]]
        group["choices"] += 1
        group[c["reason"]] += 1
        for e in c["changes"]:
            w = item_witness(e, items)
            if w:
                resets[(c["person"], e["seq"], e["key"])] = (e, w)
                if not e["present"] and c["slot"] is not None:
                    if w["cause"] == c["slot"] + 1:
                        n["witnessed_own_takes"] += 1
                    elif w["cause"] - 1 in e["other"]:
                        n["witnessed_rival_takes"] += 1
                retain(
                    "local_armor_changes",
                    dict(person=c["person"], seq=e["seq"], native=w),
                )
        if not o:
            continue
        out = o["result"]
        if out["usable"]:
            n["usable"] += 1
            group["usable"] += 1
            if (
                o["end"]["t"] - chronological[0]["sample"]["t"] > 1
                and c["request"] >= 5
            ):
                cut(c, 0, "ordinary")
        if out["usable"] and any(
            (c["person"], e["seq"], e["key"]) in resets for e in c["changes"]
        ):
            cut(c, 2, "item-change")
        if (
            spec["mode"] == "tdm"
            and out["usable"]
            and c.get("word")
            and c["word"]["assignment"] in received
        ):
            cut(c, 2, "heard")
        if c["reason"] == "test":
            group["registered_tests"] += 1
            n["registered_tests"] += 1
            if out["exact"]:
                n["exact_occurrences" if out["occurrence"] else "exact_absences"] += 1
                group["exact"] += 1
                cut(c, 1, "own-test")
        if sites and out["usable"] and out["sign"]:
            uid = c["userid"]
            lo, hi = c["sample"]["ns"] - 100_000_000, o["end"]["ns"]
            times = native_times.get(uid, [])
            body = bodies[uid][bisect_left(times, lo) : bisect_right(times, hi)]
            # Require consecutive grounded samples on the same brush throughout the native change.
            for a, b in grounded_intervals(body, out["sign"]):
                if b["ns"] < c["sample"]["ns"]:
                    continue
                mover = next(
                    (
                        r
                        for r in reversed(moves)
                        if r["entity"] == a["link"] and r["ns"] <= a["ns"]
                    ),
                    None,
                )
                if (
                    not mover
                    or mover["event"] != "engage"
                    or any(
                        r["entity"] == mover["entity"] and a["ns"] < r["ns"] <= b["ns"]
                        for r in moves
                    )
                    or not any(v["link"] == mover["entity"] for v in sites)
                ):
                    continue
                button = next(
                    (
                        r
                        for r in reversed(presses)
                        if r["link"] == a["link"]
                        and 0 <= mover["ns"] - r["ns"] <= 1_000_000_000
                    ),
                    None,
                )
                if (
                    not button
                    or button["cause"] != mover["cause"]
                    or a["entity"] == button["cause"]
                ):
                    continue
                supplier = next(
                    (
                        p
                        for p in reversed(chronological)
                        if p["slot"] is not None
                        and p["slot"] + 1 == button["cause"]
                        and 0 <= button["ns"] - p["commit_ns"] <= 750_000_000
                    ),
                    None,
                )
                if not supplier:
                    continue
                clock_key = (
                    supplier["identity"][0],
                    supplier["userid"],
                    supplier["body"],
                    supplier["request"],
                )
                # Button touch runs in native player physics, just before its integrated clock.
                clocks = [
                    ns
                    for ns in records.get(clock_key, ())
                    if abs(ns - button["ns"]) <= 25_000_000
                ]
                if not clocks:
                    continue
                ride = dict(
                    supplier_clock_ns=min(
                        clocks, key=lambda ns: abs(ns - button["ns"])
                    ),
                    passenger=c["person"],
                    supplier=supplier["person"],
                    supplier_choice=supplier["id"],
                    passenger_choice=i,
                    press=button,
                    engage=mover,
                    ground=[a, b],
                )
                rides[i] = ride
                retain("other_supplied_ride", ride)
                if c["person"] == "C":
                    n["successor_rides"] += 1
                    if (
                        out["change"] == out["sign"]
                        and str(out["sign"]) in c["available_questions"]
                    ):
                        n["successor_question_ready_rides"] += 1
                cut(c, 3, "ride")
                break
        if (
            c["reason"] == "test"
            and c["gate"]
            and c["gate"]["sign"] in (-1, 1)
            and c["question"]["gate"] == c["gate"]["sign"]
            and c["gate"]["id"] in rides
            and out["exact"]
        ):
            ride = rides[c["gate"]["id"]]
            if (
                c["question"]["id"] in cs
                and cs[c["question"]["id"]]["commit_ns"] < ride["press"]["ns"]
            ):
                retain(
                    "ride_used_for_prior_test", dict(choice=i, ride=ride, outcome=out)
                )
                if c["person"] == "C":
                    n["newcomer_prior_test"] += 1
                cut(c, 4, "ride-test", (ride["passenger_choice"], "ride"))
                supplier = cs[ride["supplier_choice"]]
                earlier = next(
                    (
                        x
                        for x in rides.values()
                        if x["passenger"] == supplier["person"]
                        and x["supplier"] == "A"
                        and x["press"]["ns"] < ride["press"]["ns"]
                        and x["engage"]["entity"] == ride["engage"]["entity"]
                    ),
                    None,
                )
                if (
                    c["person"] == "C"
                    and supplier["person"] == "B"
                    and earlier
                    and supplier["reason"] == "prepare"
                    and supplier["act"] != supplier["without_history"]
                ):
                    prep = supplier.get("preparation")
                    prior = cs.get(prep["id"]) if prep else None
                    if not prior or not any(
                        p["link"] == ride["engage"]["entity"]
                        and p["cause"] == supplier["slot"] + 1
                        and 0 <= p["ns"] - prior["commit_ns"] <= 750_000_000
                        for p in presses
                    ):
                        continue
                    retain(
                        "succession_chain",
                        dict(
                            choice=i,
                            first=earlier,
                            second=ride,
                            question=c["question"],
                            supplier=supplier["id"],
                        ),
                    )
                    cut(
                        c,
                        6,
                        "newcomer-test",
                        (earlier["passenger_choice"], "first-ride"),
                    )
        fc = c.get("forecast")
        if c["reason"] == "revisit" and fc:
            n["timed_commitments"] += 1
            if not out["usable"] or c["act"] in (
                fc["without_clock"],
                fc["without_reset"],
            ):
                continue
            person = c["person"]
            off = resets.get((person, fc["off"]["seq"], fc["key"]))
            cycles = [
                (
                    resets.get((person, v["off"], fc["key"])),
                    resets.get((person, v["on"], fc["key"])),
                )
                for v in fc["cycles"]
            ]
            if (
                not off
                or len(cycles) < 2
                or not all(
                    a
                    and b
                    and next(
                        (
                            r
                            for r in items
                            if r["entity"] == a[1]["entity"] and r["ns"] > a[1]["ns"]
                        ),
                        None,
                    )
                    == b[1]
                    for a, b in cycles
                )
            ):
                continue
            edge = off[1]
            if (
                edge["cause"] == c["slot"] + 1
                or edge["cause"] - 1 not in off[0]["other"]
                or not fc["own"]
            ):
                continue
            own = resets.get((person, fc["own"]["seq"], fc["key"]))
            if (
                not own
                or own[1]["cause"] != c["slot"] + 1
                or own[1]["ns"] >= edge["ns"]
            ):
                continue
            first_return = next(
                (
                    r
                    for r in items
                    if r["entity"] == edge["entity"] and r["ns"] > edge["ns"]
                ),
                None,
            )
            if (
                not first_return
                or first_return["event"] != "restore"
                or first_return["ns"] <= c["commit_ns"]
            ):
                continue
            occasion = (person, edge["n"], edge["entity"])
            if occasion in verified_resets:
                continue
            verified_resets.add(occasion)
            retain(
                "prospective_rival_reset",
                dict(
                    choice=i,
                    cycles=fc["cycles"],
                    off=edge,
                    own=own[1],
                    return_event=first_return,
                    forecast_error_seconds=(first_return["ns"] - edge["ns"]) / 1e9
                    - fc["delay"],
                ),
            )
            if (
                math.dist(o["end"]["pos"], fc["site"])
                < math.dist(c["sample"]["pos"], fc["site"]) - 4
            ):
                cut(c, 4, "timed-approach")
                relations[i] = dict(kind="timed", site=fc["site"], event=first_return)
        if out["exact"] and not out["usable"]:
            raise ValueError("An unreceived measurement cannot be exact")
        word = c.get("word")
        if word and c["reason"] == "follow-report" and word["assignment"] in rs:
            a = rs[word["assignment"]]
            arm = a["arm"]
            n["receipt_choices_" + arm] += 1
            other = "q" if word["letter"] == "x" else "x"
            alt = c["alternatives"].get(other)
            e = a["source"].get("read") if a["source"] else None
            if not (
                out["usable"]
                and e
                and a["source"]["history"]
                and a["chosen"] != a["source"]["without_read"]
                and alt
                and alt["act"] != c["act"]
                and c["act"] != c["without_letter"]
                and word["ns"] < c["commit_ns"]
            ):
                continue
            sender = cs[a["id"]]
            dispatched = dispatch.get(
                (
                    sender["identity"][0],
                    sender["userid"],
                    sender["body"],
                    sender["request"],
                )
            )
            if (
                not dispatched
                or not sender["commit_ns"] <= dispatched <= word["ns"]
                or sender["issued"] != word["letter"]
            ):
                continue
            item = item_witness(e, items)
            prior = c["alternatives"][word["letter"]]["source"]
            if not (
                item
                and prior["key"] == e["key"]
                and math.dist(c["sample"]["pos"], e["site"]) > 160
                and e["key"] not in c["sample"]["objects"]
                and word["channel"] == "team"
            ):
                continue
            direct = [
                r
                for (p, seq, k), (r, _) in resets.items()
                if p == c["person"] and k == e["key"]
            ]
            if (
                not direct
                or direct[-1]["present"] == e["present"]
                or direct[-1]["ns"] >= item["ns"]
            ):
                continue
            if any(
                other["id"] != i
                and other["person"] == c["person"]
                and item["ns"] <= other["sample"]["ns"] <= c["commit_ns"]
                and other["sample"]["complete"]
                and (
                    e["key"] in other["sample"]["objects"]
                    or math.dist(other["sample"]["pos"], e["site"]) <= 160
                )
                for other in chronological
            ):
                continue
            retain(
                "pre_feedback_disagreement_" + arm,
                dict(
                    choice=i,
                    assignment=a["id"],
                    donor=a["donor"],
                    prior=direct[-1],
                    current=item,
                ),
            )
            cut(c, 4, "report-choice")
            if (
                math.dist(o["end"]["pos"], e["site"])
                < math.dist(c["sample"]["pos"], e["site"]) - 4
            ):
                relations[i] = dict(kind=arm, site=e["site"], event=item)
    # A later armor-gated question must exist before the commitment, gain the actual condition,
    # and then return an exact-dose reading in the same embodiment.
    used_receivers = set()
    for i, r in relations.items():
        c = cs[i]
        for nxt in chronological:
            if (
                nxt["person"] != c["person"]
                or nxt["identity"] != c["identity"]
                or nxt["body"] != c["body"]
                or not 0 < nxt["commit_ns"] - c["commit_ns"] <= 15_000_000_000
            ):
                continue
            q, g = nxt["question"], nxt["gate"]
            if (
                nxt["reason"] != "test"
                or not q
                or q["gate"] != 2
                or not g
                or g["id"] not in cs
                or q["id"] not in cs
            ):
                continue
            gain = cs[g["id"]]
            if (
                gain["commit_ns"] < c["commit_ns"]
                or cs[q["id"]]["commit_ns"] >= c["commit_ns"]
                or not outs.get(nxt["id"], {}).get("result", {}).get("exact")
            ):
                continue
            take = next(
                (
                    e
                    for e in items
                    if e["event"] == "take"
                    and e["entity"] == r["event"]["entity"]
                    and e["cause"] == c["slot"] + 1
                    and gain["sample"]["ns"] - 100_000_000
                    <= e["ns"]
                    <= outs[g["id"]]["end"]["ns"]
                ),
                None,
            )
            if take and nxt["id"] not in used_receivers:
                used_receivers.add(nxt["id"])
                retain(
                    "completed_" + r["kind"],
                    dict(
                        choice=i,
                        receiver=nxt["id"],
                        take=take,
                        measurement=outs[nxt["id"]]["result"],
                    ),
                )
                cut(
                    nxt,
                    6,
                    "armor-test",
                    (i, "timed-approach" if r["kind"] == "timed" else "report-choice"),
                )
                break
    return dict(
        tag=spec["tag"],
        group=spec["group"],
        mode=spec["mode"],
        arm=spec["arm"],
        status="closed",
        phases=raw["phases"],
        cutoff_ns=raw["cutoff_ns"],
        actors={k: dict(v) for k, v in per.items()},
        census=dict(n),
        native_rosters=rosters,
        evidence=dict(proof),
        candidates=[w for vs in cuts.values() for w in vs],
    )
