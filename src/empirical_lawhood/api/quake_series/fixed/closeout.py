# SPDX-License-Identifier: MPL-2.0
"""Fixed study analysis. Require the entire signed allocation before fitting."""

import gzip
import time
from collections import Counter
from pathlib import Path
from statistics import mean

from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.api.quake_series import retention

from . import analysis as a
from . import observations as o
from . import screens, spectral
from .design import (
    LABEL,
    STUDIES,
    canonical,
    files,
    identity,
    persist,
    require,
    schedule,
    verify_document,
    verify_roster,
)
from .operate import path_info
from .replay import from_copy


def reconcile(root, b):
    out = []
    files = set()
    for u in b["units"]:
        for s in STUDIES:
            path = path_info(root, u, s)
            info = read(path)
            require(
                info["protocol"] == identity(b)
                and info["label"] == LABEL
                and info["founder"] == u["founder"]
                and info["study"] == s,
                "receipt substitution",
            )
            if info["state"] == "blocked":
                require(
                    s == "relay"
                    and out[-1]["state"] != "complete"
                    and info["slots"] == 0,
                    "false block",
                )
            out.append(info)
            files.add(path)
    require(files == set((root / "receipts").glob("*.json")), "wrong receipts")
    for batch in (1, 2):
        subset = out[: batch * 16]
        marker = read(root / "ledger" / f"batch-{batch}.json")
        require(
            marker
            == dict(
                label=LABEL,
                protocol=identity(b),
                batch=batch,
                stages=len(subset),
                receipts=identity(subset),
                spent=sum(x["elapsed"] for x in subset),
                used=sum(x["bytes"] for x in subset),
            ),
            "unclosed batch",
        )
    return out


def decorate(u, study, r):
    key = "/".join((u["founder"], study, r["tag"], str(r["slot"])))
    x = dict(
        r,
        key=key,
        study=study,
        **{k: u[k] for k in ("founder", "batch", "side", "block", "index")},
    )
    if "missing" in x:
        x["loss"] = x["missing"]
    elif study == "exchange":
        x["loss"] = "covered" if x["y"] else "unknown" if x["y"] is None else "no_yaw"
        if x.get("question"):
            x["body"] = x["question"]["scope"]
            x["ids"] = [u["founder"] + "." + x["question"]["identity"]]
    else:
        x["loss"] = a.loss(x)
    return x


def secondary(rows, intervals):
    """Second calculation using recorded outcomes, independent of matched-pair code."""

    def margin(arms, condition=lambda x: True):
        lo, hi = 0, 0
        for arm, sign in arms:
            v = [r["Y2"] for r in rows if r["arm"] == arm and condition(r)]
            lo += sign * mean(x if x is not None else int(sign < 0) for x in v)
            hi += sign * mean(x if x is not None else int(sign > 0) for x in v)
        return [lo, hi]

    stable = [("S", 1), ("M", -1)]
    redraw = [("S′", 1), ("M′", -1)]
    other = dict(
        retained=margin(stable),
        decoupled=margin(redraw),
        interaction=margin(stable + [("M′", 1), ("S′", -1)]),
        preserved=margin(redraw, lambda x: x["later"] == x["first"]),
        switched=margin(redraw, lambda x: x["later"] != x["first"]),
    )
    require(
        all(intervals[k] == v for k, v in other.items()),
        "discordant independent contrast",
    )
    return other


def reduce_unit(unit, parent, relay, location, states):
    original = parent["rows"]
    for r in original:
        if r["route_ns"] is None:
            trace = [
                e
                for e in o.events(o.verify(location.parent / "exchange", r["tag"]))
                if e["slot"] == r["slot"]
            ]
            (closed,) = [e for e in trace if e["event"] == "close"]
            o.no_route(r, trace, closed["ns"])
    observed = {(x["tag"], x["slot"]): x for x in original}
    require(len(original) == len(observed), "duplicate E21")
    exchange = []
    for j in schedule(unit, "exchange")[1]:
        for i, r in enumerate(j["slots"], 1):
            x = observed.pop((j["tag"], i), None)
            if x is None:
                require(states[0] != "complete", "lost E21")
                x = dict(r, tag=j["tag"], slot=i, missing=states[0])
            exchange.append(decorate(unit, "exchange", x))
    require(not observed, "extra E21")
    model = relay["model"]
    packets = o.annotate(location, relay["rows"], model)
    practice = [r for r in relay["rows"] if r["arm"] == "practice"]
    tests = [r for r in relay["rows"] if r["arm"] != "practice"]
    if not practice:
        require(not tests and states[1] != "complete", "absent practice")
        practice = [
            dict(tag="practice", slot=i, arm="practice", missing=states[1])
            for i in range(1, 17)
        ]
    require(len(practice) == 16 and (not tests or model), "invalid practice")
    checks = o.consultation(tests, model)
    reason = None if states[1] == "complete" else relay.get("fit_failure") or states[1]
    result = a.unit_result(unit, tests, reason)
    tests_all = a.complete(unit, tests, reason)
    rows = exchange + [
        decorate(unit, "relay", dict(x, model_available=bool(model)))
        for x in practice + tests_all
    ]
    result.update(
        states=states,
        model=model,
        fit_failure=relay.get("fit_failure"),
        parent_fits=parent.get("fits"),
        parent_seals=parent.get("seals", {}),
        physical_check=secondary(tests_all, result["intervals"]),
        consultation=checks,
        packet_audit=packets,
        crossing=o.crossing(tests),
        received=[len(original), len(relay["rows"])],
        record_digest=identity(rows),
    )
    return result, rows


def save(path, data):
    raw = gzip.compress(canonical(data), compresslevel=5, mtime=0)
    if path.exists():
        require(path.read_bytes() == raw, "changed result")
    else:
        with path.open("xb") as f:
            f.write(raw)
    return digest(path)


def closed_issue(root):
    """Read only. The signing and launch paths still require the exact issuing code."""
    p = root / "ledger"
    profile = read(p / "public.json")
    b = verify_document(read(p / "issue.json"), "issue", profile, historical=True)
    verify_roster(b)
    require(
        b["root"] == str(root.resolve())
        and b["inputs"] == {k: digest(p / k) for k in b["inputs"]},
        "changed historical issue",
    )
    require(b["operator"] == files(root / "software/fixed"), "missing issuing source")
    check_reader(b["operator"], files(Path(__file__).resolve().parent))
    launch = verify_document(
        read(p / "launch.json"), "launch", profile, historical=True
    )
    require(
        launch
        == dict(
            label=LABEL,
            issue=identity(b),
            checks=digest(p / "preflight.json"),
            approved=True,
        ),
        "unverified historical launch",
    )
    return b


def check_reader(original, current):
    if current == original:
        return
    require(
        identity(original)
        == "64bf4cb25063e874ff6d620aa62cf3afe94f5bfd8bc3d1db6bcdf1bfa4ddc288"
        and set(original) == set(current)
        and {k for k in original if original[k] != current[k]}
        == {"observations.py", "spectral.py", "closeout.py"},
        "unsupported historical reader",
    )


def run(root):
    start = time.monotonic()
    b = closed_issue(root)
    retention.confirm(b["targets"], 0)
    receipts = reconcile(root, b)
    dest = root / "results"
    dest.mkdir(exist_ok=True)
    units = []
    records = []
    hashes = {}

    def write(name, data):
        k = name + ".json.gz"
        hashes[k] = save(dest / k, dict(protocol=identity(b), label=LABEL, data=data))

    seals = set(b["excluded_seals"])
    for u in b["units"]:
        pos = u["index"] * 2
        pair = receipts[pos : pos + 2]
        copies = []
        for i in range(2):
            data = [
                from_copy(b, u, s, info, i)
                if info["state"] != "blocked"
                else dict(rows=[], model={})
                for s, info in zip(STUDIES, pair, strict=True)
            ]
            path = Path(b["targets"][i]["path"]) / "series" / u["founder"] / "relay"
            result, rows = reduce_unit(u, *data, path, [x["state"] for x in pair])
            require([x["slots"] for x in pair] == result["received"], "count mismatch")
            copies.append(identity(result))
        require(copies[0] == copies[1], "archive disagreement")
        vals = set(result["parent_seals"].values())
        require(not (vals & seals), "history reused")
        seals.update(vals)
        units.append(result)
        records.extend(rows)
        write(f"founder-{u['index']:02d}", dict(result=result, records=rows))
        print("verified", u["index"], result["received"], flush=True)
    ids = [q for x in records if x["study"] == "relay" for q in x.get("ids", [])]
    require(
        len({r["key"] for r in records}) == len(records) == 4992
        and len(ids) == len(set(ids)),
        "duplicate assignment or identity",
    )
    counts = Counter(x.get("missing", "observed") for x in records)
    cohort = a.aggregate(units, b["analysis"]["seed"])
    write("cohort", dict(cohort=cohort, units=units, coverage=dict(counts)))
    write("screens", screens.run(records))
    for task in spectral.SPECS:
        write(task, spectral.run(task, records))
    summary = dict(
        label=LABEL,
        issue=identity(b),
        receipts=identity(receipts),
        results=hashes,
        reader=files(Path(__file__).resolve().parent),
        assigned=len(records),
        coverage=dict(counts),
    )
    marker = dest / "verified.json"
    if marker.exists():
        require(read(marker)["summary"] == summary, "altered report")
    else:
        persist(marker, dict(summary=summary, seconds=time.monotonic() - start))
    print("closed analysis", dict(counts), flush=True)
