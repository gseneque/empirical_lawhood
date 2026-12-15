# SPDX-License-Identifier: MPL-2.0
"""Separate physical, behavioural and explicit-comparison joins on sealed originals."""

from collections import Counter, defaultdict
from .inquiry_readout import (
    verify,
    events,
    native,
    ordinary,
    integration,
    join_question,
)
from .practice_custody import atomic, read
from empirical_lawhood.methods import exchange_igus as policy


def verified_prints(d, trace=None):
    """Match both addressed native prints. Ignore empty server slots (userid zero)."""
    trace = events(d) if trace is None else trace
    ids = {e["role"]: e for e in trace if e["event"] == "initial"}
    active = {e["userid"]: r for r, e in ids.items()}
    copies = defaultdict(list)
    for line in (d / "prints.tsv").read_text().splitlines():
        world, sid, body, seq, tid, tb, original, wire, echo, matched, _, ns = (
            line.split()
        )
        if int(tid) == 0:
            continue
        sr, tr = active[int(sid)], active[int(tid)]
        if (
            ids[sr]["body"][0] != world
            or ids[sr]["body"][-1] != int(body)
            or ids[tr]["body"][-1] != int(tb)
            or int(echo) != int(sr == tr)
            or (sr == tr and (matched != "0" or original != wire))
        ):
            raise ValueError("foreign print ownership")
        copies[sr, int(seq)].append((tr, original, wire, int(matched), int(ns)))
    proof = {}
    for e in trace:
        if e["event"] != "issue" or e["kind"] not in ("report", "reply"):
            continue
        k = (e["role"], e["seq"])
        if sorted(item[0] for item in copies[k]) != ["A", "B"]:
            continue
        peer = [x for x in copies[k] if x[0] != k[0]][0]
        if peer[3] != int(e["detail"]["channel"] in ("donor", "sham")) or any(
            x[1] != e["operation"] or x[4] < e["commit"] for x in copies[k]
        ):
            raise ValueError("native channel or dispatch mismatch")
        if peer[2] != e["detail"]["wire"]:
            raise ValueError("wrong addressed letter")
        proof[k] = peer[2]
    return proof


def reconstruct(counts, letter, local):
    supported = {
        k: max(range(2), key=v.__getitem__)
        for k, v in counts.items()
        if sum(v) >= 2 and max(v) / sum(v) >= 0.75
    }
    expected = supported.get(letter) if set(supported.values()) == {0, 1} else None
    return expected, None if expected is None or local is None else int(
        local != expected
    )


def read_world(root, spec, *, raw=True):
    tag = spec["tag"]
    d = verify(root, tag)
    trace = events(d)
    times = native(d)
    logs = integration(d)
    proof = verified_prints(d, trace)
    uid = {e["role"]: e["userid"] for e in trace if e["event"] == "initial"}
    client = {k: ordinary(d, k) for k in "AB"}
    rows = []
    for idx, cfg in enumerate(spec["slots"], 1):
        subset = [e for e in trace if e["slot"] == idx]
        mech = [v for v in times if int(v["epoch"]) == idx and v["event"] != "tick"]

        def get(name, kind=None):
            return next(
                (
                    x
                    for x in subset
                    if x["event"] == name and (not kind or x.get("kind") == kind)
                ),
                None,
            )

        def event(name):
            return next((x for x in mech if x["event"] == name), None)

        def stamp(name):
            return int(event(name)["ns"]) if event(name) else None

        def elapsed(name):
            return (
                float(event(name)["time"]) - float(event("reset")["time"]) - 2
                if event(name)
                else None
            )

        actual = [int(event(k)["value"]) for k in ("source", "local", "refresh")]
        if actual != [cfg[k] for k in ("a", "b", "z")] or not event("end"):
            raise ValueError("physical assignment or reset changed")
        a, b, z = actual
        src = get("report_choice")
        decision = get("comparison")
        dec = decision["decision"]
        power = get("power_choice")
        choice = get("route_choice")
        route = event("route")
        lift = event("lift")
        joined = join_question(
            subset,
            uid["B"],
            client["B"],
            logs,
            role="B",
            powered=bool(
                lift
                and route
                and event("power")
                and lift["link"] == route["link"] == event("power")["link"]
                and 0 < elapsed("route") - elapsed("power") < 1.48
            ),
            rider=bool(
                event("rider")
                and lift
                and event("rider")["bbody"] == lift["bbody"]
                and event("rider")["bground"] == "1"
                and event("rider")["link"] == lift["link"]
            ),
            lift_ns=stamp("lift"),
        )
        packets = [x["packet"] for x in subset if x["event"] == "packet"]
        legs = {}
        for role, kind in (("A", "report"), ("B", "reply")):
            issue = get("issue", kind)
            printpair = [x for x in packets if x["sender"] == role]
            peer = None
            ok = False
            if (
                issue
                and len(printpair) == 2
                and len({x["receiver"] for x in printpair}) == 2
                and (role, issue["seq"]) in proof
            ):
                for p in printpair:
                    record = client[p["receiver"]][2][p["seq"], p["offset"]]
                    required = (
                        issue["operation"] if p["echo"] else proof[role, issue["seq"]]
                    )
                    if (
                        record["letter"] != required
                        or record["sender"] != "EL-" + role
                        or record["ns"] != p["ns"]
                        or p["ns"] < issue["commit"]
                    ):
                        raise ValueError("foreign client copy")
                    if not p["echo"]:
                        peer = p
                ok = bool(
                    peer and peer["ns"] < (decision if role == "A" else power)["ns"]
                )
            legs[role] = dict(ok=ok, issue=issue, peer=peer)
        if not get("close") or not get("restore"):
            raise ValueError("incomplete slot")
        if (
            cfg["phase"] in ("held", "verification")
            and get("restore")["prior"] != get("close")["after"]
        ):
            raise ValueError("frozen history changed")
        expected, common = reconstruct(dec["code"], dec["letter"], dec["level"])
        if (expected, common) != (dec["expected"], dec["common"]):
            raise ValueError("cannot reconstruct internal comparison")
        receipt = legs["A"]["peer"]
        sender = src["source"]
        source_age = (src["ns"] - sender["ns"]) / 1e6 if sender else None
        own_age = (
            (receipt["ns"] - receipt["own"]["ns"]) / 1e6
            if receipt and receipt["own"]
            else None
        )
        ready = bool(
            source_age is not None
            and own_age is not None
            and 0 <= source_age <= 100
            and 0 <= own_age <= 100
            and sender["level"] == a
            and receipt["level"] == b
            and legs["A"]["ok"]
            and legs["B"]["ok"]
            and stamp("source") <= sender["ns"] <= src["ns"]
            and stamp("local") <= receipt["own"]["ns"] <= receipt["ns"]
        )
        donor = legs["A"]["issue"]["detail"]["donor"] if legs["A"]["issue"] else None
        rows.append(
            dict(
                cfg,
                tag=tag,
                slot=idx,
                cell=str(a) + str(b),
                orientation=str(cfg["i"]) + str(cfg["j"]),
                prints=len(packets),
                report=src["letter"],
                delivered=receipt["letter"] if receipt else None,
                donor=donor,
                reply=dec["reply"],
                received=power["letter"],
                forward_ok=legs["A"]["ok"],
                return_ok=legs["B"]["ok"],
                source_age=source_age,
                local_age=own_age,
                source_level=src["view"]["level"],
                local_level=receipt["level"] if receipt else None,
                eligible=ready,
                depth=decision["depth"],
                letter_age=decision["view"]["age"],
                decision=dec,
                common=common,
                correct_comparison=common == int(a != b),
                procedure=decision["procedure"],
                power=power["slot_choice"],
                pooled=power["pooled"],
                check=get("checked")["level"],
                selected=choice["choice"],
                reading=choice["level"],
                setting=int(route["setting"]) if route else None,
                contact=bool(route),
                power_at=elapsed("power"),
                route_at=elapsed("route"),
                reset_ns=stamp("reset"),
                report_ns=src["ns"],
                comparison_ns=decision["ns"],
                power_ns=power["ns"],
                print_ns=receipt["ns"] if receipt else None,
                return_ns=legs["B"]["peer"]["ns"] if legs["B"]["peer"] else None,
                refresh_at=elapsed("refresh"),
                refresh_ns=stamp("refresh"),
                route_ns=stamp("route"),
                check_at=elapsed("check"),
                charged=get("close")["charged"],
                confirmed=get("close")["contact"],
                lift=bool(lift),
                prior=get("restore")["prior"],
                **joined,
            )
        )
    return rows


def tally(rows):
    return dict(
        n=len(rows),
        **{
            k: sum(r[k] is True or r[k] == 1 for r in rows)
            for k in (
                "forward_ok",
                "return_ok",
                "eligible",
                "correct_comparison",
                "charged",
                "confirmed",
                "lift",
                "rider",
                "released",
                "y",
                "exact",
            )
        },
        computed=sum(r["common"] is not None for r in rows),
        unknown=sum(r["y"] is None for r in rows),
    )


def summary(root):
    cfg = read(root / "allocation.json")
    rows = [row for spec in cfg["jobs"] for row in read_world(root, spec)]
    report = dict(
        rows=rows, scope="EXPOSED_REHEARSAL", production=False, total=tally(rows)
    )
    if cfg["mode"] in ("rehearsal","admit"):
        report.update(interpret(root, rows))
    atomic(root / "summary.json", report)
    return report


def mode(rows, minimum=1, fraction=0.5):
    counts = Counter(rows)
    best = counts.most_common()
    if (
        len(rows) < minimum
        or not best
        or (len(best) > 1 and best[0][1] == best[1][1])
        or best[0][1] < fraction * len(rows)
    ):
        return None
    return best[0][0]


def fit_external(rows):
    eligible = [r for r in rows if r["eligible"]]
    sources = [
        mode([r["report"] for r in eligible if r["a"] == level], 2, 0.75)
        for level in (0, 1)
    ]
    replies = [
        mode([r["reply"] for r in eligible if (r["a"] ^ r["b"]) == diff])
        for diff in (0, 1)
    ]
    counts = Counter(r["cell"] for r in eligible)
    return dict(
        eligible=len(eligible),
        cells=dict(counts),
        sources=sources,
        replies=replies,
        qualified=len(counts) == 4 and set(sources) == set(replies) == {"q", "x"},
    )


def check_history(root, h, rows):
    # Recover B's code from the permitted calibration observations without
    # reading intended pin values or the contents of the held cases.
    state = read(verify(root, f"h{h}con") / "recorded.json")["people"]
    counts = {k: [0, 0] for k in "qx"}
    for r in rows:
        if (
            r["phase"] == "calibration"
            and r["delivered"]
            and r["local_level"] is not None
        ):
            counts[r["delivered"]][r["local_level"]] += 1
    if state["B"]["dictionary"] != counts:
        raise ValueError("calibration-only reconstruction differs")
    return state


def label_replays(r, people):
    from .exchange_live import seal

    if seal(people) != r["prior"]:
        raise ValueError("restoration changed a frozen dictionary")
    d = r["decision"]
    b = people["B"]
    a = people["A"]

    def infer(level, letter, drop=False):
        return policy.decode(b, level, letter, d["tie"], suppress=drop)

    level, letter = d["level"], d["letter"]
    base = infer(level, letter)
    if r["channel"] not in ("late", "fast") and base != d:
        raise ValueError("pre-choice reconstruction differs")
    if (
        r["channel"] not in ("late", "fast")
        and policy.power(a, r["received"], d["tie"]) != r["power"]
    ):
        raise ValueError("recomputed power differs")
    alternatives = dict(
        peer=infer(level, None),
        local=infer(None, letter),
        suppress=infer(level, letter, True),
        opposite_level=infer(1 - level if level is not None else None, letter),
        opposite_letter=infer(level, {"q": "x", "x": "q"}.get(letter)),
        same=infer(level, letter),
    )
    r["changes"] = {
        k: [
            field
            for field in ("expected", "common", "reply", "procedure")
            if v[field] != base[field]
        ]
        for k, v in alternatives.items()
    }
    r["consulted"] = bool(
        d["consulted"] is not None and r["channel"] not in ("late", "fast")
    )
    r["used"] = r["consulted"] and bool(
        set(r["changes"]["suppress"]) & {"reply", "procedure"}
    )
    r["procedure_depends"] = "procedure" in r["changes"]["peer"] and r["consulted"]
    r["power_depends"] = r["power"] != r["pooled"] and r["channel"] not in (
        "late",
        "fast",
    )
    r["changed_check"] = bool(
        r["procedure"]
        and r["check"] is not None
        and r["check"] != level
        and policy.route(b, level, d["tie"]) != r["selected"]
    )
    r["corrective"] = bool(
        r["channel"] == "intact"
        and r["orientation"] == "00"
        and r["a"] != r["b"]
        and r["eligible"]
        and r["correct_comparison"]
        and r["used"]
        and r["power_depends"]
        and r["procedure_depends"]
        and r["changed_check"]
        and r["charged"]
        and r["confirmed"]
        and r["y"] == 1
    )
    r["source_depends"] = policy.encode(a, None, d["tie"]) != r["report"]


def simple_rules(verification, labels):
    def value(r, key):
        return {
            "constant": 0,
            "local": r["b"],
            "source": r["a"],
            "age": int((r["letter_age"] or 0) > 0.5),
        }[key]

    rules = {}
    for key in ("constant", "local", "source", "age"):
        groups = defaultdict(Counter)
        for r in verification:
            if r["eligible"]:
                groups[value(r, key)][labels[r["a"] ^ r["b"]]] += 1
        rules[key] = {
            k: min("qx", key=lambda symbol: (-counts[symbol], symbol))
            for k, counts in groups.items()
        }

    def predict(r):
        return {
            k: v.get(value(r, k), rules["constant"].get(0, "q"))
            for k, v in rules.items()
        }

    return rules, predict


def interpret(root, rows):
    states = []
    fits = []
    verification = []
    for h in (0, 1):
        prior = [r for r in rows if r["i"] == h and r["phase"] != "held"]
        states.append(check_history(root, h, prior))
        ver = [r for r in prior if r["phase"] == "verification"]
        verification.append(ver)
        fits.append(fit_external(ver))
    held = [r for r in rows if r["phase"] == "held"]
    if len(held) != 128:
        raise ValueError("incomplete assigned lineage")
    from .exchange_live import donors

    allocation = read(root / "allocation.json")
    plan = donors(root, allocation["jobs"][-1])
    if plan != read(root / "donors.json"):
        raise ValueError("donor precommitment changed")
    used = set()
    cutoff = max(
        r["route_ns"] or r["comparison_ns"] for ver in verification for r in ver
    )
    labels = fits[0]["replies"]
    rules, predict = simple_rules(verification[0], labels)
    previous = verification[0][-1]["reply"]
    for r in held:
        if r["report_ns"] <= cutoff:
            raise ValueError("held delivery precedes verification")
        donor = r["donor"]
        if donor != plan.get(f"{r['tag']}/{r['slot']}"):
            raise ValueError("unallocated donor")
        if donor:
            k = donor["tag"], donor["seq"]
            if k in used or (
                r["delivered"] is not None and donor["letter"] != r["delivered"]
            ):
                raise ValueError("reused donor or substituted byte")
            used.add(k)
        i, j = r["i"], r["j"]
        label_replays(r, dict(A=states[i]["A"], B=states[j]["B"]))
        parity = r["a"] ^ r["b"]
        r["target"] = labels[parity]
        r["correct"] = r["reply"] == labels[parity] if labels[parity] else None
        r["crossed"] = (
            r["reply"] == labels[parity ^ i ^ j] if labels[parity ^ i ^ j] else None
        )
        r["rivals"] = dict(predict(r), previous=previous)
        previous = r["reply"]
    groups = defaultdict(list)
    for r in held:
        groups[r["orientation"] + "-" + r["channel"]].append(r)

    def groupinfo(g):
        valid = [r for r in g if r["eligible"]]
        fields = (
            "correct",
            "crossed",
            "consulted",
            "used",
            "procedure_depends",
            "power_depends",
            "corrective",
            "changed_check",
        )
        return dict(
            tally(g),
            cells=dict(Counter(r["cell"] for r in valid)),
            **{k: sum(bool(r[k]) for r in valid) for k in fields},
            substitutes=sum(r["delivered"] != r["report"] for r in valid),
        )

    paired = {}
    for k in ("masked", "reversed", "late", "fast", "donor", "sham"):

        def keyed(g):
            return {(r["cell"], r["repeat"]): r for r in g}

        base = keyed(groups["00-intact"])
        other = keyed(groups["00-" + k])
        pairs = [(base[x], other[x]) for x in base if x in other]
        diffs = [
            u["y"] - v["y"]
            for u, v in pairs
            if u["y"] is not None and v["y"] is not None
        ]
        paired[k] = dict(
            pairs=len(pairs),
            measured=len(diffs),
            wins=diffs.count(1),
            losses=diffs.count(-1),
            changed=sum(u["power"] != v["power"] for u, v in pairs),
        )
    baseline = [r for r in groups["00-intact"] if r["eligible"]]
    rivals = {
        name: sum(r["rivals"][name] == r["target"] for r in baseline)
        for name in (*rules, "previous")
    }
    return dict(
        verification=fits,
        qualified=all(d["qualified"] for d in fits)
        and fits[0]["sources"] == fits[1]["sources"][::-1]
        and fits[0]["replies"] == fits[1]["replies"],
        donors=len(used),
        rules=rules,
        rivals=rivals,
        groups={k: groupinfo(g) for k, g in groups.items()},
        paired=paired,
    )
