# SPDX-License-Identifier: MPL-2.0
"""Read E22 questions from sealed packets, native contacts and ordinary position samples."""

from pathlib import Path
from .exchange_live import seal, history
from .exchange_controls import restore
from .exchange_readout import read_world, label_replays
from .inquiry_readout import verify, events, native, integration, ordinary
from .practice_custody import read, atomic
from .relay_design import design
from .relay_live import PULSES
from empirical_lawhood.methods import exchange_igus, relay_igus as method


def one(rows):
    if len(rows) != 1:
        raise ValueError("expected exactly one event")
    return rows[0]


def settled(ticks, ns, plateau):
    stop = [x for x in ticks if ns - 130_000_000 <= int(x["ns"]) <= ns]
    return (
        len(stop) >= 2
        and int(stop[-1]["ns"]) - int(stop[0]["ns"]) >= 90_000_000
        and all(
            x["bground"] == "1" and 7 <= float(x["bz"]) - plateau <= 9 for x in stop
        )
        and max(float(x["bz"]) for x in stop) - min(float(x["bz"]) for x in stop) < 0.1
    )


def pulse(key, part, level, trace, mech, client, logs, uid, q):
    obs = one([x for x in trace if x["event"] == "observation" and x["index"] == key])
    issued = [x for x in trace if x["event"] == "issue" and x["kind"] == key]
    physical = [x for x in mech if x["event"] == "drive" and int(x["link"]) == part]
    if obs["ids"] != q["ids"] or obs["body"] != q["body"]:
        raise ValueError("substituted observation")
    detail = dict(covered=False, value=None, sequence=obs["sequence"], delivered=False)
    if not issued:
        if physical or obs["value"] is not None:
            raise ValueError("unissued reading")
        return detail
    issue = one(issued)
    op, _, horizon = PULSES[key]
    op += int(key == "drive" and level == 4)
    if (
        issue["detail"]["ids"] != q["ids"]
        or issue["body"] != q["body"]
        or issue["request"]["impulse"] != op
    ):
        raise ValueError("pulse issue changed")
    world, _, body = q["body"]
    a = client[0][issue["origin"]]
    b = client[0][obs["sequence"]]
    dt = b["ct"] - a["ct"]
    if not (
        a["ns"] <= issue["commit"] < b["ns"] <= obs["ns"]
        and a["body"] == b["body"] == body
        and a["world"] == b["world"] == world
    ):
        raise ValueError("foreign pulse sample")
    value = b["z"] - a["z"] if abs(dt - horizon) < 0.065 else None
    if value != obs["value"]:
        raise ValueError("fabricated displacement")
    detail.update(
        value=value,
        seq=issue["seq"],
        origin=issue["origin"],
        age=dt,
        commit=issue["commit"],
        sample_ns=b["ns"],
        start=a["z"],
        end=b["z"],
    )
    if not physical:
        return detail
    cmd = one(physical)
    links = logs.get((world, uid, body, issue["seq"]), [])
    effort = [
        x for x in mech if x["event"] == "effort_micro" and int(x["link"]) == part
    ]
    delivered = sum(int(x["value"]) for x in effort) * 1e-6
    end = [x for x in mech if x["event"] == "drive_end" and int(x["link"]) == part]
    ns = int(cmd["ns"])
    if int(cmd["value"]) != level or ns < issue["commit"] or not same_rider(cmd, mech):
        raise ValueError("unbound physical dose")
    detail.update(
        delivered=True,
        amount=delivered,
        at=ns,
        linked=bool(links and abs(links[0][0] - ns) <= 5_000_000),
    )
    if not detail["linked"]:
        detail["covered"] = None
    elif end:
        last = int(one(end)["ns"])
        detail["covered"] = bool(
            value is not None
            and ns < last <= b["ns"]
            and abs(delivered - level) < 0.001
            and cmd["bground"] == "1"
        )
    return detail


def check_prefix(row, trace, sender_seed):
    """Reconstruct the common tie and the information used before contact."""
    tie = exchange_igus.index(sender_seed, "exchange", row["context"], "held")
    for name in ("report_choice", "power_choice", "route_choice"):
        if one([e for e in trace if e["event"] == name])["tie"] != tie:
            raise ValueError("different exchange tie")
    decision = row["decision"]
    comparison = one([e for e in trace if e["event"] == "comparison"])
    if (
        decision["tie"] != tie
        or decision["letter"] != comparison["view"]["letter"]
        or decision["level"] != comparison["view"]["level"]
        or comparison["ns"] >= one([e for e in trace if e["event"] == "consult"])["ns"]
    ):
        raise ValueError("changed prefix or policy tie")


def world(root, job, model, frozen, founder=None):
    d = verify(root, job["tag"])
    trace = events(d)
    times = native(d)
    uid = one([x for x in trace if x["event"] == "initial" and x["role"] == "B"])[
        "userid"
    ]
    client = ordinary(d, "B")
    logs = integration(d)
    rows = read_world(root, job)
    for r in rows:
        label_replays(r, restore(frozen, r))
        slot = r["slot"]
        t = [x for x in trace if x["slot"] == slot]
        mech = [x for x in times if int(x["epoch"]) == slot]
        q = one([x for x in t if x["event"] == "questions"])
        decision = one([x for x in t if x["event"] == "consult"])
        if "prefix_block" in r:
            check_prefix(r, t, frozen[0]["A"]["seed"])
            if decision["arm"] != r["arm"] or q["ns"] >= r["reset_ns"]:
                raise ValueError("changed intervention or late registration")
        if not (
            len(set(q["ids"])) == 2
            and q["role"] == "B"
            and q["ns"] < r["report_ns"]
            and q["model"] == decision["model"] == seal(model)
            and decision["ids"] == q["ids"]
            and q["body"] == decision["body"]
            and q["priors"] == [0.5, 0.5]
        ):
            raise ValueError("question not open before exchange")
        if founder is not None:
            expected = [
                f"{founder}.{job['tag']}-B.{slot}.{k}" for k in ("carriage", "load")
            ]
            if (
                q["ids"] != expected
                or q["repeat"] != r["repeat"]
                or q["bands"] != [model.get(k) for k in ("first", "second")]
                or q["pulses"] != {k: list(v) for k, v in PULSES.items()}
                or q["required"] != ["raised", "docked"]
                or q["tolerances"] != dict(age=0.065, band=0.5, dwell_ms=90, dose=0.001)
            ):
                raise ValueError("changed question or pre-observation commitment")
        probe = pulse("probe", 1, 1, t, mech, client, logs, uid, q)
        arm = r["arm"]
        old = probe["value"]
        choice = decision["decision"]
        if model:
            steps = [x for x in t if x["event"] == "retention"]
            expected = method.retention(old, model, arm)
            initial = one(
                [x for x in t if x["event"] == "inference" and x["index"] == "first"]
            )
            if [x["record"] for x in steps] != expected or any(
                x["step"] != i
                or x["ids"] != q["ids"]
                or not initial["ns"] < x["ns"] < decision["ns"]
                for i, x in enumerate(steps)
            ):
                raise ValueError("unverified change to first answer")
            reading = steps[-1]["record"]
            chosen = method.consult(reading, model, r["decision"]["tie"])
            if arm in ("L", "H"):
                chosen = {"drive": 2 if arm == "L" else 4}
            if chosen != choice:
                raise ValueError("nonreproducible second decision")
        elif choice != {"drive": r["calibration_drive"]}:
            raise ValueError("wrong calibration effort")
        drive = pulse("drive", 2, choice["drive"], t, mech, client, logs, uid, q)
        load = pulse("load", 3, 1, t, mech, client, logs, uid, q)
        dock = [x for x in mech if x["event"] == "dock"]
        if dock:
            at = int(one(dock)["ns"])
            if not settled(
                [x for x in mech if x["event"] == "tick"], at, drive["start"]
            ) or at >= load.get("at", at + 1):
                raise ValueError("unsettled or late dock")
        r.update(
            ids=q["ids"],
            probe=probe,
            drive=drive,
            load=load,
            choice=choice,
            docked=bool(dock),
            observations=dict(
                first=old,
                height=drive["value"],
                drive=choice["drive"],
                second=load["value"],
            ),
        )
        if q["ns"] >= decision["ns"] or q["ns"] >= probe.get("commit", decision["ns"]):
            raise ValueError("late question")
        if drive.get("commit", decision["ns"] + 1) < decision["ns"]:
            raise ValueError("drive before consultation")
        for k, key, item in ((1, "first", probe), (2, "second", load)):
            inference = one(
                [x for x in t if x["event"] == "inference" and x["index"] == key]
            )
            sample = one(
                [
                    x
                    for x in t
                    if x["event"] == "observation"
                    and x["index"] == ("probe" if k == 1 else "load")
                ]
            )
            if sample["ns"] > inference["ns"] or inference["ns"] < q["ns"]:
                raise ValueError("unobserved or premature response")
            belief = method.posterior(item["value"], model.get(key))
            if (
                belief != inference["belief"]
                or inference["ids"] != q["ids"]
                or (k == 1 and inference["ns"] >= decision["ns"])
            ):
                raise ValueError("unsealed inference")
            required = (
                r["powered"]
                and r["rider"]
                and (k == 1 or (bool(dock) and drive["covered"]))
            )
            y = None if required is None else (item["covered"] if required else False)
            r[f"Y{k}"] = None if y is None else int(y)
            r[f"D{k}"] = (
                None if y is None or not model else int(y and belief["mode"] == r[key])
            )
            r[f"gain{k}"] = (
                None
                if y is None or not model
                else (0.25 - (belief["probability"] - r[key]) ** 2 if y else 0)
            )
        r["joined"] = bool(
            r["D1"]
            and choice.get("record") is not None
            and choice["record"] == old
            and r["Y2"]
        )
    if [r["observations"] for r in rows] != read(d / "recorded.json")["observations"]:
        raise ValueError("instrument memory mismatch")
    return rows


def summary(root, *, persist=True):
    cfg = read(root / "allocation.json")
    q = cfg["qualification"]
    if (
        design(cfg["seed"], **q, calibration=cfg["mode"] == "calibration")
        != cfg["jobs"]
    ):
        raise ValueError("changed E22 schedule")
    frozen = [history(Path(q["parent"]), f"h{h}con")["people"] for h in (0, 1)]
    model = {}
    rows = []
    for job in cfg["jobs"]:
        batch = world(
            root,
            job,
            model,
            frozen,
            None
            if cfg["mode"] == "calibration" and q.get("practice_access") is None
            else seal(q["seals"]),
        )
        rows.extend(batch)
        if job["tag"] == "check1" and q.get("prefix_block") is not None:
            model = method.fit([r["observations"] for r in rows])
        if job["tag"] == "practice":
            model = method.fit([r["observations"] for r in batch])

    ids = [key for r in rows for key in r["ids"]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate question")
    if (
        cfg["mode"] == "calibration"
        and q.get("practice_access") == "scheduled"
        and q.get("prefix_block") is None
    ):
        model = method.fit([r["observations"] for r in rows])

    def counts(seq):
        return dict(
            n=len(seq),
            **{
                k: sum(x[k] == 1 for x in seq)
                for k in ("Y1", "D1", "docked", "Y2", "D2", "joined")
            },
            unknown=sum(x["Y1"] is None or x["Y2"] is None for x in seq),
        )

    result = dict(
        scope="EXPOSED",
        production=False,
        founders=1,
        model=model,
        rows=rows,
        by_arm={
            arm: counts([r for r in rows if r["arm"] == arm])
            for arm in sorted({r["arm"] for r in rows})
        },
    )
    if persist:
        atomic(root / "summary.json", result)
    return result


def same_rider(contact, events):
    # Game entity generation and protocol client generation are separate counters.
    # Their physical linkage uses the original impulse, user and integration clock.
    start = one([x for x in events if x["event"] == "lift"])
    return (
        int(start["bbody"]) > 0
        and int(start["ns"]) < int(contact["ns"])
        and all(
            x["bbody"] == start["bbody"]
            for x in events
            if int(start["ns"]) <= int(x["ns"]) <= int(contact["ns"])
        )
    )
