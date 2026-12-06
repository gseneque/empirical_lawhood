# SPDX-License-Identifier: MPL-2.0
"""Receive-time joins, prospective held-out codes and physical E19 use chains."""

from collections import Counter, defaultdict
import csv
import random
from statistics import mean
from .practice_custody import read, digest

GALLERY = "gallery"
LETTERS = ("x", "q")
CELLS = ("00", "01", "10", "11")


def apparatus(d):
    with (d / "apparatus.tsv").open() as f:
        return [
            {
                k: (
                    v
                    if k in ("event", "detail")
                    else float(v)
                    if k in ("time", "az", "bz", "x", "y", "z")
                    else int(v)
                )
                for k, v in row.items()
            }
            for row in csv.DictReader(f, delimiter="\t")
        ]


def dispatches(d):
    path = d / "prints.tsv"
    records = []
    if path.is_file():
        for line in path.read_text().splitlines():
            (
                world,
                source,
                body,
                request,
                target,
                target_body,
                intended,
                out,
                echo,
                matched,
                sv,
                ns,
            ) = line.split()
            records.append(
                dict(
                    world=world,
                    source=int(source),
                    body=int(body),
                    request=int(request),
                    target=int(target),
                    target_body=int(target_body),
                    intended=intended,
                    byte=out,
                    echo=int(echo),
                    matched=int(matched),
                    sv=float(sv),
                    ns=int(ns),
                )
            )
    return records


def only(rows):
    return rows[0] if len(rows) == 1 else None


def joins(raw, rows, native):
    deliveries = []
    inherited = {}
    tape = raw["tape"]
    candidates = defaultdict(list)
    for event in rows:
        if event["event"] == "public-history":
            idx = event["link"] - 1
            if idx >= len(tape):
                raise ValueError("native public playback index")
            donor = tape[idx]
            for p in raw["received"]:
                if (
                    p["role"] == "AB"[event["role"]]
                    and p["byte"] == chr(event["value"])
                    and 0 <= p["ns"] - event["ns"] < 250_000_000
                ):
                    candidates[p["id"]].append(("archive", donor["source"]))
    for r in raw["routes"]:
        source = r["role"]
        peer = "B" if source == "A" else "A"
        lines = [
            t
            for t in native
            if (t["source"], t["body"], t["request"])
            == (r["source"], r["body"], r["request"])
        ]
        end = only(
            [
                t
                for t in lines
                if not t["echo"]
                and t["target"] == r["target"]
                and t["target_body"] == r["target_body"]
                and bool(t["matched"]) == (r.get("arm") != "live")
                and t["byte"] == r["wire"]
            ]
        )
        echo = only([t for t in lines if t["echo"] and t["byte"] == r["intended"]])
        good = bool(end and echo)
        start = end["ns"] if end else r["ns"]
        recs = [
            p
            for p in raw["received"]
            if p["role"] == peer
            and p["byte"] == r["wire"]
            and 0 <= p["ns"] - start < 250_000_000
            and (not end or p["scope"][0] == end["world"])
        ]
        self_prints = [
            p
            for p in raw["echoes"]
            if p["role"] == source
            and p["byte"] == r["intended"]
            and 0 <= p["ns"] - (echo["ns"] if echo else r["ns"]) < 250_000_000
        ]
        for p in recs:
            candidates[p["id"]].append(("live", r["id"]))
        deliveries.append(
            dict(
                **r,
                peer=only(recs),
                echo=only(self_prints),
                native=good,
                native_ns=start if good else None,
            )
        )
    for d in deliveries:
        p = d["peer"]
        if p and len(candidates[p["id"]]) != 1:
            d["peer"] = None
    for ident, possible in candidates.items():
        if len(possible) == 1 and possible[0][0] == "archive":
            inherited[ident] = possible[0][1]
    return deliveries, inherited


def mode(xs):
    c = Counter(xs)
    if not c or (len(c) > 1 and c.most_common(2)[0][1] == c.most_common(2)[1][1]):
        return None
    return c.most_common(1)[0][0]


def semantic(rows, choices, deliveries):
    by_print = {d["peer"]["id"]: d for d in deliveries if d["peer"] and d["native"]}
    by_id = {c["id"]: c for c in choices}
    by_send = {d["id"]: d for d in deliveries}
    records = []
    for c in choices:
        first = by_print.get(c["view"]["mark"])
        back = by_send.get(c["id"])
        if (
            not first
            or not back
            or not back["native"]
            or not back["peer"]
            or not back["echo"]
            or not first["echo"]
        ):
            continue
        send = by_id[first["id"]]
        view = first["peer"]["own"]
        s = send["view"]["level"]
        if not view or view["level"] is None or s not in (0, 1):
            continue

        # Check that each anonymous local object was a native indicator of this body.
        def instrument(role, entity):
            return any(
                x["event"] == "expose"
                and x["role"] == int(role == "B")
                and x["link"] == entity
                for x in rows
            )

        earlier = next(
            (
                q["sample"]
                for q in reversed(choices)
                if q["role"] == send["role"]
                and q["sample"]["seq"] == send["view"]["seq"]
            ),
            None,
        )
        if (
            not earlier
            or not instrument(send["role"], earlier["entity"])
            or not instrument(c["role"], view["entity"])
        ):
            continue
        if c["view"]["level"] != view["level"] or first["peer"]["ns"] > c["commit_ns"]:
            continue
        records.append(
            dict(
                source=first["id"],
                source_ns=send["commit_ns"],
                receipt=first["peer"]["id"],
                reply=c["id"],
                role=c["role"],
                return_receipt=back["peer"]["id"],
                return_ns=back["peer"]["ns"],
                receipt_ns=first["peer"]["ns"],
                src=s,
                own=view["level"],
                cell=f"{s}{view['level']}",
                sent=first["intended"],
                wire=first["wire"],
                reply_byte=c["action"],
                age=(first["peer"]["ns"] - send["commit_ns"]) / 1e9,
                transit=first.get("transit"),
                arm=first["arm"],
                available=first["available"],
                return_intact=back["wire"] == c["action"],
                commit_ns=c["commit_ns"],
                participant_comparison=c["view"].get("common"),
                participant_expected=c["view"].get("expected"),
                direct_dependencies=(
                    c["alternatives"]["local"] != c["action"]
                    and c["alternatives"]["peer"] != c["action"]
                ),
                source_dependency=send["alternatives"]["local"] != send["action"],
            )
        )
    results = []
    for role in "AB":
        role_rows = [x for x in records if x["role"] == role]
        split = len(role_rows) // 2
        train = [
            x
            for x in role_rows[:split]
            if x["arm"] in ("live", "sham") and x["return_intact"]
        ]
        valid = role_rows[split:]
        # A retransmission of the same source print is one occasion.
        unique = {x["source"]: x for x in train}
        codes = {}
        for sign in (0, 1):
            subset = [x["sent"] for x in unique.values() if x["src"] == sign]
            candidate = mode(subset)
            if (
                len(subset) >= 2
                and candidate
                and subset.count(candidate) / len(subset) >= 0.75
            ):
                codes[sign] = candidate
        fitcode = len(set(codes.values())) == 2
        terms = {
            same: mode(
                [x["reply_byte"] for x in train if (x["src"] == x["own"]) == same]
            )
            for same in (True, False)
        }
        fitreturn = (
            set(x["cell"] for x in train) == set(CELLS)
            and all(terms.values())
            and terms[True] != terms[False]
        )
        rivals = {name: {} for name in ("constant", "own", "source", "age")}

        def inputs(x):
            return dict(
                constant=0, own=x["own"], source=x["src"], age=int(x["age"] >= 0.5)
            )

        for name, table in rivals.items():
            for value in (0, 1):
                ts = [x["reply_byte"] for x in train if inputs(x)[name] == value]
                # On tied training data fix the same lexical tie independently of test rows.
                table[value] = mode(ts) or "q"
        prior = train[-1]["reply_byte"] if train else "q"
        training_cutoff = max((x["return_ns"] for x in train), default=0)
        seen = set(unique)
        for x in valid:
            if x["source"] in seen or x["source_ns"] <= training_cutoff:
                continue
            seen.add(x["source"])
            x["qualified"] = bool(
                fitcode
                and fitreturn
                and x["available"]
                and x["return_intact"]
                and x["sent"] == codes[x["src"]]
            )
            if x["qualified"]:
                x["correct"] = x["reply_byte"] == terms[x["src"] == x["own"]]
                x["rivals"] = {
                    k: int(v[inputs(x)[k]] == x["reply_byte"])
                    for k, v in rivals.items()
                }
                x["rivals"]["previous"] = int(prior == x["reply_byte"])
            prior = x["reply_byte"]
        results.append(
            dict(
                role=role,
                training_cutoff=training_cutoff,
                train=len(train),
                train_sources=len(unique),
                train_cells=dict(Counter(x["cell"] for x in train)),
                source_code=codes,
                reply_code={str(k): v for k, v in terms.items()},
                source_fit=fitcode,
                reply_fit=fitreturn,
                held=[x for x in valid if "qualified" in x],
            )
        )
    return records, results


def physical(spec, raw, rows, loops):
    choices = raw["choices"]
    ids = {c["id"]: c for c in choices}
    answers = {q["id"]: q for q in raw["returns"]}
    by_kind = defaultdict(list)
    for r in rows:
        by_kind[r["event"]].append(r)
    contacts = {}
    for c in choices:
        if c.get("sent_ns") is None:
            continue
        op = c["action"]
        k = "route" if op in ("left", "right") else op
        cand = [
            r
            for r in by_kind[k]
            if r["role"] == int(c["role"] == "B")
            and 0 <= r["ns"] - c["sent_ns"] < 240_000_000
            and (k != "route" or r["value"] == int(op == "right"))
        ]
        event = only(cand)
        if event:
            contacts[c["id"]] = event
    count = Counter()
    chains = []
    for first in loops:
        if first["src"] == first["own"]:
            continue
        c = ids[first["reply"]]
        q = c["question"]
        count["disagreement_return"] += 1
        origin = answers.get(q["origin"]) if q else None
        if (
            not origin
            or not origin["covered"]
            or origin["end_ns"] >= first["receipt_ns"]
        ):
            continue
        count["older_question"] += 1
        later = [
            x
            for x in choices
            if x["role"] == c["role"]
            and x["commit_ns"] >= first["commit_ns"]
            and x["commit_ns"] < first["commit_ns"] + 6_000_000_000
            and x["question"]
            and x["question"]["id"] == q["id"]
        ]
        for x in later:
            control = contacts.get(x["id"])
            if (
                not control
                or control["event"] not in ("check", "brace")
                or x["view"]["mark"] != first["receipt"]
            ):
                continue
            count["consulted_repair"] += 1
            role = control["role"]
            effects = [
                r
                for r in by_kind[
                    "protected" if control["event"] == "brace" else "expose"
                ]
                if r["role"] == role
                and 0
                <= r["ns"] - control["ns"]
                < (1_330_000_000 if control["event"] == "brace" else 5_000_000)
                and (control["event"] == "brace" or control["value"] != r["value"])
            ]
            if not effects:
                continue
            effect = effects[0]
            count["physical_repair"] += 1
            for route in later:
                a = contacts.get(route["id"])
                if not a or a["event"] != "route" or a["ns"] < effect["ns"]:
                    continue
                lift = only(
                    [
                        r
                        for r in by_kind["lift"]
                        if r["frame"] == a["frame"]
                        and r["role"] == role
                        and r["link"] == a["link"]
                    ]
                )
                power = only(
                    [
                        r
                        for r in by_kind["power"]
                        if r["role"] == 1 - role and r["link"] == a["link"]
                    ]
                )
                if not lift or not power or not control["ns"] <= power["ns"] <= a["ns"]:
                    continue
                count["partner_power_and_lift"] += 1
                evidence = next(
                    (
                        d["sample"]
                        for d in reversed(choices)
                        if d["role"] == route["role"]
                        and d["sample"]["seq"] == route["view"]["seq"]
                    ),
                    None,
                )
                stable = not any(
                    effect["ns"] < sw["ns"] <= a["ns"] for sw in by_kind["switch"]
                )
                if control["event"] == "brace":
                    usable = (
                        stable
                        and a["holder"] == role
                        and a["time"] < control["time"] + 1.32
                    )
                else:
                    usable = bool(
                        stable
                        and evidence
                        and evidence["level"] == effect["value"]
                        and evidence["entity"] == effect["link"]
                        and evidence["scene_ns"]
                        and effect["ns"] <= evidence["scene_ns"] <= route["commit_ns"]
                        and route["alternatives"]["local"] != route["action"]
                    )
                power_choice = next(
                    (ids[ident] for ident, v in contacts.items() if v is power), None
                )
                responsive = bool(
                    power_choice
                    and first["return_ns"] <= power_choice["commit_ns"]
                    and power_choice["view"]["mark"] == first["return_receipt"]
                    and power_choice["alternatives"]["peer"] != power_choice["action"]
                )
                if usable:
                    count["protected_or_measured_at_route"] += 1
                if responsive:
                    count["power_depends_on_return"] += 1
                for use in raw["returns"]:
                    if not (
                        use["covered"]
                        and use["question"] == q["id"]
                        and use["purpose"] == "test"
                        and 0 < use["start_ns"] - a["ns"] <= 1_150_000_000
                    ):
                        continue
                    t = next(
                        (
                            r
                            for r in reversed(by_kind["tick"])
                            if r["ns"] <= use["start_ns"]
                        ),
                        None,
                    )
                    g = "bground" if role else "aground"
                    z = "bz" if role else "az"
                    if t and t[g] and t[z] >= origin_height(choices, origin) + 8:
                        chains.append(
                            dict(
                                source=first["source"],
                                reply=first["reply"],
                                repair=x["id"],
                                usable_at_route=usable,
                                responsive_power=responsive,
                                power_choice=power_choice["id"]
                                if power_choice
                                else None,
                                control=control["frame"],
                                effect=effect["frame"],
                                power=power["frame"],
                                stroke=power["link"],
                                lift=lift["frame"],
                                route=route["id"],
                                ground_frame=t["frame"],
                                question=q["id"],
                                test=use["id"],
                                dose=use["dose"],
                                horizon=use["horizon"],
                                observation=use["outcome"],
                                prediction=use["prediction"],
                                selective=x["alternatives"]["peer"] != x["action"]
                                and x["view"].get("common") == "mismatch"
                                and x["view"].get("expected") == first["src"],
                                exact=use["exact"],
                            )
                        )
    return dict(
        funnel=dict(count),
        chains=chains,
        joined_controls={k: v["frame"] for k, v in contacts.items()},
    )


def origin_height(choices, origin):
    source = next(c for c in choices if c["id"] == origin["id"])
    return source["sample"]["z"]


def assess(spec, raw, d):
    rows = apparatus(d)
    counts = Counter(r["event"] for r in rows)
    delivered, inherited = joins(raw, rows, dispatches(d))
    choices = raw["choices"]
    prior = {r["id"]: r for r in delivered}
    for row in delivered:
        if row.get("donor"):
            donor = prior.get(row["donor"]["id"])
            row["available"] = bool(
                donor
                and donor["native"]
                and donor["peer"]
                and donor["echo"]
                and donor["peer"]["id"] == row["donor"]["receipt"]
                and donor["wire"] == row["wire"]
                and donor["peer"]["ns"] < row["ns"]
                and donor["transit"] == row["transit"]
            )
    links, models = semantic(rows, choices, delivered)
    gallery = not raw["stock"]
    physics = (
        physical(spec, raw, rows, links)
        if gallery
        else dict(funnel={}, chains=[], joined_controls={})
    )
    public = [
        dict(
            source=r["id"],
            role=r["role"],
            byte=r["wire"],
            offset=(r["peer"]["ns"] - raw["start_ns"]) / 1e9,
        )
        for r in delivered
        if r["peer"]
        and r["echo"]
        and (r["native"] or not gallery)
        and r["arm"] in ("live", "sham")
    ]
    public.sort(key=lambda x: x["offset"])
    measurements = []
    for r in delivered:
        s = next(c for c in choices if c["id"] == r["id"])
        p = r["peer"]
        if (
            p
            and p["own"]
            and p["own"]["level"] is not None
            and s["view"]["level"] is not None
        ):
            measurements.append(
                dict(
                    source=r["id"],
                    peer=p["id"],
                    echo=(r["echo"] or {}).get("id"),
                    src=s["view"]["level"],
                    own=p["own"]["level"],
                    cell=f"{s['view']['level']}{p['own']['level']}",
                    arm=r["arm"],
                    native=r["native"],
                    age=(p["ns"] - s["commit_ns"]) / 1e9,
                    ordinary_entity=p["own"]["entity"],
                    epoch=s["epoch"],
                )
            )
    uses = [
        dict(
            choice=c["id"],
            mark=c["view"]["mark"],
            source=inherited[c["view"]["mark"]],
            action=c["action"],
            commit_ns=c["commit_ns"],
            dependent=c["alternatives"]["peer"] != c["action"],
            question=c["question"],
            epoch=c["epoch"],
        )
        for c in choices
        if c["view"]["mark"] in inherited
    ]
    corrections = []
    by_turn = {(c["role"], c["turn"]): c for c in choices}
    for c in choices:
        repair = c["correction"]
        if not repair or c["action"] not in LETTERS:
            continue
        ck = by_turn.get((c["role"], repair["check"]))
        old = by_turn.get((c["role"], repair["failure"]["turn"]))
        if not ck or not old:
            continue
        source = (
            inherited.get(old["view"]["mark"])
            if (old["forecast"] >= 0.5) != (old["without_peer_forecast"] >= 0.5)
            else None
        )
        corrections.append(
            dict(
                publication=c["id"],
                check=ck["id"],
                failed=old["id"],
                source=source,
                independent=bool(ck["turn"] > old["turn"] + 1 and ck["diagnostic"]),
                admitted=ck["id"] in physics["joined_controls"],
                corrected_choice=c["uncorrected"] != c["action"],
                public=any(x["source"] == c["id"] for x in public),
            )
        )
    opportunities = []
    for role in "AB":
        pp = [c for c in choices if c["role"] == role]
        for prev, nxt in zip(pp, pp[1:]):
            b = nxt["sample"]["level"]
            v = prev["view"]
            if prev["body"] != nxt["body"]:
                continue
            opportunities.append(
                dict(
                    person=prev["person"],
                    organization=prev["organization"],
                    epoch=prev["epoch"],
                    turn=prev["turn"],
                    depth=prev["depth"],
                    direct=prev["direct_reads"],
                    missed=nxt["missed"],
                    action=prev["action"],
                    charged=prev.get("read_seconds"),
                    heldout_depth=prev["depth"],
                    forecast=prev["forecast"],
                    observed=b,
                    latest=prev["sample"]["level"],
                    aged=v["earlier"],
                    newest_only=prev["newest_only"],
                    without_aged=prev["without_aged"],
                    aged_choice=prev["action"] != prev["alternatives"]["aged"],
                    cpu_ns=prev["cpu_elapsed_ns"],
                )
            )
    qlookup = {r["id"]: r for r in raw["returns"]}
    riding = []
    if gallery:
        for motor in raw["returns"]:
            if not (
                motor["covered"] and motor["purpose"] == "test" and motor["raised"]
            ):
                continue
            decision = next(c for c in choices if c["id"] == motor["id"])
            origin = qlookup.get(decision["question"]["origin"])
            if not origin or not origin["covered"]:
                continue
            role = int(motor["role"] == "B")
            lift = next(
                (
                    r
                    for r in reversed(rows)
                    if r["event"] == "lift"
                    and r["role"] == role
                    and 0 < motor["start_ns"] - r["ns"] < 1_150_000_000
                ),
                None,
            )
            if not lift:
                continue
            power = only(
                [
                    r
                    for r in rows
                    if r["event"] == "power"
                    and r["role"] != role
                    and r["link"] == lift["link"]
                ]
            )
            body = next(
                (
                    r
                    for r in reversed(rows)
                    if r["event"] == "tick" and r["ns"] <= motor["start_ns"]
                ),
                None,
            )
            if (
                power
                and origin["end_ns"] < power["ns"] < lift["ns"]
                and body
                and body["bground" if role else "aground"]
                and body["bz" if role else "az"] >= origin_height(choices, origin) + 8
            ):
                riding.append(
                    dict(
                        origin=origin["id"],
                        question=decision["question"]["id"],
                        power=power["frame"],
                        contact=lift["frame"],
                        setting=lift["setting"],
                        rider_frame=body["frame"],
                        test=motor["id"],
                        dose=motor["dose"],
                        horizon=motor["horizon"],
                        outcome=motor["outcome"],
                        exact=motor["exact"],
                    )
                )
    bysign = Counter(str(r["value"]) for r in rows if r["event"] == "lift")
    frames = [r for r in rows if r["event"] == "tick"]
    # Actual blocked contacts during a still-live peer power window.
    costs = []
    for r in rows:
        if r["event"] != "occupied" or r["value"] not in (183, 184):
            continue
        power = next(
            (
                t
                for t in reversed(rows)
                if t["event"] == "power"
                and t["link"] == r["link"]
                and t["ns"] < r["ns"]
            ),
            None,
        )
        if not power:
            continue
        timeout = 0.72 if spec["epoch_list"][power["epoch"] - 1][2] else 1.48
        closed = any(
            t["event"] == "route"
            and t["link"] == r["link"]
            and t["role"] == r["role"]
            and power["ns"] < t["ns"] < r["ns"]
            for t in rows
        )
        if (
            not closed
            and (r["time"] - power["time"]) < timeout
            and r["value"] - 183 == r["setting"]
        ):
            costs.append(
                dict(
                    frame=r["frame"],
                    power=power["frame"],
                    role=r["role"],
                    epoch=r["epoch"],
                )
            )
    return dict(
        tag=spec["tag"],
        status="closed",
        fixture=spec["fixture"],
        group=spec["group"],
        arm=spec["arm"],
        mode=spec["mode"],
        epochs=spec["epoch_list"],
        organizations=spec["organizations"],
        elapsed=raw["elapsed"],
        counts=dict(counts),
        choice_count=len(choices),
        cells=measurements,
        models=models,
        loops=links,
        physical=physics,
        qualification_pairs=riding,
        lift_signs=dict(bysign),
        costs=costs,
        opportunities=opportunities,
        missed=raw["missed"],
        entry=raw["restored"],
        returns=raw["returns"],
        channels=delivered,
        personal=raw["personal"],
        public=public,
        inherited=dict(
            offered=len(raw["tape"]),
            arrived=inherited,
            uses=uses,
            corrections=corrections,
            parent=raw["parent_status"],
        ),
        native_bodily_entry=any(
            (r["aground"] and r["az"] >= 31.9) or (r["bground"] and r["bz"] >= 31.9)
            for r in frames
        ),
        stock_roster=any(r["event"] == "roster" and r["entity"] == 2 for r in rows),
    )


def contrast(values, threshold, minimum):
    """Bootstrap the mean paired difference, resampling independent lineages only."""
    if not values:
        return dict(
            lineages=0, mean=None, interval=None, decision="insufficient opportunity"
        )
    ordered = list(values.values())
    n = len(ordered)
    rng = random.Random(190031)
    interval = None
    decision = "insufficient independent lineages"
    if n >= minimum:
        bootstrap = sorted(mean(rng.choices(ordered, k=n)) for _ in range(4000))
        interval = [bootstrap[99], bootstrap[3899]]
        if interval[0] > 0 and mean(ordered) >= threshold:
            decision = "positive contrast"
        elif interval[1] < threshold:
            decision = "meaningful advantage excluded in these conditions"
        else:
            decision = "insufficient precision"
    return dict(
        lineages=n,
        mean=mean(ordered),
        interval=interval,
        decision=decision,
        paired=values,
    )


def review(specs, results, params):
    allocation = Counter(s["group"] for s in specs)
    disposition = {
        s["tag"]: results.get(s["tag"], {}).get("status", "unissued") for s in specs
    }
    groups = defaultdict(list)
    cells = Counter()
    loss = Counter()
    for s in specs:
        if disposition[s["tag"]] != "closed":
            continue
        w = results[s["tag"]]
        groups[s["group"]].append(w)
        for x in w["cells"]:
            if x["native"]:
                cells[x["cell"]] += 1
        loss.update(
            dict(
                choices=w["choice_count"],
                sends=len(w["channels"]),
                peer=sum(bool(x["peer"]) for x in w["channels"]),
                both_prints=sum(bool(x["peer"] and x["echo"]) for x in w["channels"]),
                donor_missing=sum(not x["available"] for x in w["channels"]),
                receive_cells=len(w["cells"]),
                two_way=len(w["loops"]),
                older_questions=w["physical"]["funnel"].get("older_question", 0),
                heldout=sum(len(m["held"]) for m in w["models"]),
                qualified=sum(x["qualified"] for m in w["models"] for x in m["held"]),
                inherited_offered=w["inherited"]["offered"],
                inherited_arrived=len(w["inherited"]["arrived"]),
                covered_tests=sum(
                    x["covered"] and x["purpose"] == "test" for x in w["returns"]
                ),
            )
        )
    coverage = dict(
        scheduled_lineages=len(allocation),
        lineages_with_issued_room=len(
            {s["group"] for s in specs if disposition[s["tag"]] != "unissued"}
        ),
        worlds=dict(Counter(disposition.values())),
        denominators=dict(loss),
        physical_cells={k: cells[k] for k in CELLS},
    )
    advantages = {}
    source_effect = {}
    lineage = {}
    transmissions = []
    environments = defaultdict(dict)
    transport = {}
    succession = {}
    independent_exposure = 0
    for group, worlds in groups.items():
        clean = []
        arm_differences = []
        for w in worlds:
            for model in w["models"]:
                tests = [r for r in model["held"] if r["qualified"]]
                live = [r for r in tests if r["arm"] in ("live", "sham")]
                other = [r for r in tests if r["arm"] == "other"]
                if {r["cell"] for r in live} != set(CELLS):
                    continue
                clean.extend(live)
                matched_live, matched_other = [], []
                for byte in LETTERS:
                    for delay in (0, 1):
                        l = [
                            r
                            for r in live
                            if r["wire"] == byte and r["transit"] == delay
                        ]
                        o = [
                            r
                            for r in other
                            if r["wire"] == byte and r["transit"] == delay
                        ]
                        n = min(len(l), len(o))
                        matched_live.extend(l[:n])
                        matched_other.extend(o[:n])
                if all(
                    {r["cell"] for r in side} == set(CELLS)
                    for side in (matched_live, matched_other)
                ):
                    arm_differences.append(
                        mean(int(r["correct"]) for r in matched_live)
                        - mean(int(r["correct"]) for r in matched_other)
                    )
        if clean:
            best = max(mean(r["rivals"][k] for r in clean) for k in clean[0]["rivals"])
            advantages[group] = mean(int(r["correct"]) for r in clean) - best
        if arm_differences:
            source_effect[group] = mean(arm_differences)
        constructions = []
        support = {
            (r["source"], r["reply"])
            for r in clean
            if r["correct"] and r["direct_dependencies"] and r["source_dependency"]
        }
        by_arm = {}
        has_entry = any(
            w["qualification_pairs"] for w in worlds if w["mode"] == GALLERY
        )
        had_repair = any(
            w["physical"]["funnel"].get("older_question", 0) > 0
            and (w["costs"] or w["counts"].get("protected", 0))
            for w in worlds
            if w["mode"] == GALLERY
        )
        independent_exposure += int(bool(arm_differences) and has_entry and had_repair)
        climate = []
        transferred = []
        for w in worlds:
            constructions.extend(
                x
                for x in w["physical"]["chains"]
                if (x["source"], x["reply"]) in support
                and x["selective"]
                and x["usable_at_route"]
                and x["responsive_power"]
            )
            by_arm[w["tag"]] = dict(
                costly_losses=len(w["costs"]),
                raw_chains=len(w["physical"]["chains"]),
                covered=sum(x["covered"] for x in w["returns"]),
                missed=w["missed"],
            )
            strata = defaultdict(list)
            for row in w["opportunities"]:
                strata[row["person"], row["epoch"]].append(row)
            for (person, e), rs in strata.items():
                valid = [
                    r for r in rs if r["observed"] in (0, 1) and r["latest"] in (0, 1)
                ]
                climate.append(
                    dict(
                        world=w["tag"],
                        person=person,
                        epoch=e,
                        organization=rs[0]["organization"],
                        conditions=w["epochs"][e - 1],
                        opportunities=len(rs),
                        scored=len(valid),
                        depth=dict(Counter(r["depth"] for r in rs)),
                        direct=sum(r["direct"] for r in rs),
                        spent=sum(r["missed"] for r in rs),
                        cpu_ns=sum(r["cpu_ns"] for r in rs),
                        older_changed_choices=sum(r["aged_choice"] for r in rs),
                        brier=mean((r["forecast"] - r["observed"]) ** 2 for r in valid)
                        if valid
                        else None,
                        persistence=mean(
                            (r["latest"] - r["observed"]) ** 2 for r in valid
                        )
                        if valid
                        else None,
                        aged_forecast_gain=mean(
                            (r["without_aged"] - r["observed"]) ** 2
                            - (r["forecast"] - r["observed"]) ** 2
                            for r in valid
                        )
                        if valid
                        else None,
                    )
                )
            if w["mode"] != GALLERY:
                for r in w["returns"]:
                    if r["purpose"] == "test":
                        incoming = w["entry"].get(r["role"], {}).get("question")
                        transferred.append(
                            dict(
                                world=w["tag"],
                                arm=w["arm"],
                                mode=w["mode"],
                                held_before_world=bool(
                                    incoming and r["question"] == incoming["id"]
                                ),
                                **r,
                            )
                        )
        for w in worlds:
            for c in w["inherited"]["corrections"]:
                if not (
                    c["source"]
                    and c["admitted"]
                    and c["corrected_choice"]
                    and c["public"]
                    and c["independent"]
                ):
                    continue
                for child in worlds:
                    for u in child["inherited"]["uses"]:
                        if (
                            u["source"] == c["publication"]
                            and u["dependent"]
                            and u["question"]
                        ):
                            tested = [
                                r
                                for r in child["returns"]
                                if r["question"] == u["question"]["id"]
                                and r["purpose"] == "test"
                                and r["covered"]
                                and r["start_ns"] > u["commit_ns"]
                            ]
                            transmissions.append(
                                dict(
                                    group=group,
                                    correction=c,
                                    successor=u["choice"],
                                    downstream=[r["id"] for r in tested],
                                )
                            )
        founder_rows = [r for r in climate if r["world"].endswith("-founders")]
        for org in set(r["organization"] for r in founder_rows):
            block = [r for r in founder_rows if r["organization"] == org]
            for axis, name in enumerate(("persistence", "transit", "access_cost")):
                for metric in ("brier", "aged_forecast_gain", "missed_fraction"):
                    sides = []
                    for val in (0, 1):
                        b = [r for r in block if r["conditions"][axis] == val]
                        nums = (
                            [r["spent"] / (r["spent"] + r["opportunities"]) for r in b]
                            if metric == "missed_fraction"
                            else [r[metric] for r in b if r[metric] is not None]
                        )
                        sides.append(mean(nums) if nums else None)
                    if None not in sides:
                        environments[f"{org}/{name}/{metric}"][group] = (
                            sides[1] - sides[0]
                        )
        stock = [w for w in worlds if w["mode"] != GALLERY]
        if set(w["arm"] for w in stock) == {"fresh", "retained"}:
            paired = {}
            for w in stock:
                trials = [
                    r for r in w["returns"] if r["purpose"] == "test" and r["covered"]
                ]
                hits = [r for r in trials if r["prediction"] == r["outcome"]]
                paired[w["arm"]] = dict(
                    questions_on_entry=sum(
                        bool(x["question"]) for x in w["entry"].values()
                    ),
                    tests=len(trials),
                    correct=len(hits),
                    imported_covered=sum(
                        x["covered"] and x["held_before_world"]
                        for x in transferred
                        if x["world"] == w["tag"]
                    ),
                )
            transport[group] = paired
        paired = {}
        for w in worlds:
            if "-g1-" in w["tag"]:
                ih = w["inherited"]
                paired[w["arm"]] = dict(
                    offered=ih["offered"],
                    received=len(ih["arrived"]),
                    dependent=sum(x["dependent"] for x in ih["uses"]),
                    corrections=sum(
                        x["public"]
                        and x["corrected_choice"]
                        and x["admitted"]
                        and x["independent"]
                        and bool(x["source"])
                        for x in ih["corrections"]
                    ),
                )
        if paired:
            succession[group] = paired
        lineage[group] = dict(
            complete_heldout_chains=constructions,
            worlds=by_arm,
            architecture=climate,
            stock_personal_tests=transferred,
        )
    minimum = params["minimum_lineages"]
    semantic_result = contrast(advantages, params["meaningful_advantage"], minimum)
    treatment_result = contrast(source_effect, params["meaningful_advantage"], minimum)
    complete = any(r["complete_heldout_chains"] for r in lineage.values())
    null_upper = (
        (1 - 0.05 ** (1 / independent_exposure))
        if independent_exposure and not complete
        else None
    )
    return dict(
        opportunities_only=coverage,
        conditional_context={
            k: {
                field: value
                for field, value in contrast(v, 0, minimum).items()
                if field != "decision"
            }
            for k, v in environments.items()
        },
        stock_transfer=transport,
        public_succession=succession,
        complete_chain_opportunity=dict(
            lineages_with_full_comparison=independent_exposure,
            zero_count_upper_95=null_upper,
            meaningful_rate_excluded=bool(
                null_upper is not None
                and independent_exposure >= minimum
                and null_upper < params["meaningful_advantage"]
            ),
        ),
        dispositions=disposition,
        semantics=semantic_result,
        live_vs_donor=treatment_result,
        lineages=lineage,
        corrections=transmissions,
        headline="complete mechanism and supported contrasts"
        if complete
        and semantic_result["decision"]
        == treatment_result["decision"]
        == "positive contrast"
        else "complete headline remains open",
        thresholds=dict(
            independent_lineages=minimum, advantage=params["meaningful_advantage"]
        ),
    )


def qualify(cal, auto):
    report = {}
    for label, path, mode in (
        ("physical", cal, "calibration"),
        ("autonomous", auto, "rehearsal"),
    ):
        cfg = read(path / "config.json")
        complete = read(path / "complete.json")
        seal = path / "cold/series-seal.json"
        schedule = read(path / "schedule.json")
        if (
            cfg["mode"] != mode
            or not cfg["disposable"]
            or digest(seal) != complete["seal"]
        ):
            raise ValueError("unsealed or wrong qualification series")
        worlds = [read(path / "results" / (s["tag"] + ".json")) for s in schedule]
        if any(w.get("status") != "closed" for w in worlds):
            raise ValueError("incomplete qualification")
        founder = next(w for w in worlds if w["arm"] == "founders")
        if label == "physical":
            probes = [
                c
                for c in founder["cells"]
                if c["native"] and c["echo"] and c["src"] != c["own"]
            ]
            physical = [
                r for w in worlds if w["fixture"] for r in w["qualification_pairs"]
            ]
            checks = dict(
                two_routes=all(founder["lift_signs"].get(s, 0) > 0 for s in ("0", "1")),
                disagreement=bool(probes),
                four_cells={
                    c["cell"] for c in founder["cells"] if c["native"] and c["echo"]
                }
                == set(CELLS),
                both_sends=all(
                    any(
                        c["role"] == r and c["native"] and c["peer"] and c["echo"]
                        for c in founder["channels"]
                    )
                    for r in "AB"
                ),
                physical_cost=bool(founder["costs"]),
                physical_benefit=founder["counts"].get("protected", 0) > 0,
                bodily_test=bool(physical),
                matched_channel=any(
                    c["available"]
                    and c["native"]
                    and c["donor"]
                    and c["intended"] != c["wire"]
                    and c["peer"]
                    for c in founder["channels"]
                ),
                stock_modes={w["mode"] for w in worlds if w["stock_roster"]}
                == {"coop", "ffa", "tdm"},
            )
        else:
            checks = dict(
                autonomous=all(not w["fixture"] for w in worlds),
                all_five={r["organization"] for w in worlds for r in w["opportunities"]}
                == {"reference", "split", "behind", "no-schema", "adaptive"},
                two_clients=all(w["choice_count"] for w in worlds),
                actual_ordinary=bool(founder["cells"]),
                personal_test_open=any(
                    p["motor"] for p in founder["personal"].values()
                ),
                stock=any(w["stock_roster"] for w in worlds),
                public_reception=any(w["inherited"]["arrived"] for w in worlds),
            )
        if not all(checks.values()):
            raise ValueError(f"{label} admission failed: {checks}")
        report[label] = dict(
            checks=checks,
            series_seal=complete["seal"],
            worlds=len(worlds),
            founder=founder["tag"],
            disagreement_examples=[c for c in founder["cells"] if c["src"] != c["own"]][
                :3
            ],
            costs=founder["costs"][:3],
            riding_tests=[r for w in worlds for r in w["qualification_pairs"]][:3],
        )
    return report
