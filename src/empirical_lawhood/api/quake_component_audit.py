# SPDX-License-Identifier: MPL-2.0
"""Read E09's prospectively specified pitch contrast and the participant's separate omission trials."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import json
import math
from statistics import median

from empirical_lawhood.adapters.quake import rolling_blocks as blocks
from empirical_lawhood.methods.component_inquiry import active

LEVELS = ("pitch-bin-5deg", "pitch-exact", "current-20", "current-and-previous-20")
READOUT = {
    "arms": [
        "full negative pitch alone",
        "full negative pitch plus primary attack, every other control zero",
    ],
    "receiver": "signed pitch increment s6",
    "population": "completed numerical contacts, positive starting health and measured dose",
    "requested_ms": 64,
    "horizon_seconds": ["0.45", "0.55"],
    "maximum_horizon_difference_seconds": "0.015",
    "maximum_start_time_difference_seconds": 30,
    "equal_measured_dose": True,
    "same_scope": ["source clock", "body", "uninterrupted continuity"],
    "entry_levels": list(LEVELS),
    "selection": "nearest eligible control in either direction, ties by earlier cutoff; reuse counted",
    "difference": "wrapped full-minus-omitted pitch increment, degrees; report orders and unsupported combinations",
}


def signed(value):
    return (value + 180) % 360 - 180


def eligible(event):
    low, high = map(float, READOUT["horizon_seconds"])
    controls = active(event["controls"])
    arms = {(("a3", -1.0),): "omitted", (("a3", -1.0), ("a6", 1.0)): "full"}
    if (
        controls not in arms
        or event["requested"] != READOUT["requested_ms"]
        or event["dose"] <= 0
        or not low <= float(event["horizon"]) <= high
    ):
        return None
    start, end = event["start"], event["end"]
    x, y = start["values"], end["values"]
    if (
        len(x) != 20
        or len(y) != 20
        or x[9] is None
        or float(x[9]) <= 0
        or x[6] is None
        or y[6] is None
    ):
        return None
    prev = event.get("previous")
    return {
        "arm": arms[controls],
        "id": event["request"],
        "dose": event["dose"],
        "cutoff": start["sequence"],
        "t": float(start["source_time"]),
        "horizon": float(event["horizon"]),
        "x": tuple(x),
        "previous": tuple(prev["values"]) if prev else None,
        "scope": (event["continuity"], start["clock_id"], start["context_id"]),
        "increment": signed(float(y[6]) - float(x[6])),
    }


def cell(s, level):
    x = s["x"]
    if level == LEVELS[0]:
        entry = (math.floor(signed(float(x[6])) / 5),)
    elif level == LEVELS[1]:
        entry = (float(x[6]),)
    elif level == LEVELS[2]:
        entry = x
    elif s["previous"] is not None:
        entry = x + s["previous"]
    else:
        return None
    return s["scope"] + (s["dose"],) + entry


def contrast(samples):
    aperture = READOUT["maximum_start_time_difference_seconds"]
    horizon_slack = float(READOUT["maximum_horizon_difference_seconds"])
    full = [s for s in samples if s["arm"] == "full"]
    control = [s for s in samples if s["arm"] == "omitted"]
    out = {}
    for level in LEVELS:
        groups = defaultdict(list)
        for c in sorted(control, key=lambda s: (s["t"], s["cutoff"])):
            if (k := cell(c, level)) is not None:
                groups[k].append(c)
        times = {k: [c["t"] for c in rows] for k, rows in groups.items()}
        pairs, unmatched = [], []
        for s in full:
            k = cell(s, level)
            ts = times.get(k, ())
            low, high = (
                bisect_left(ts, s["t"] - aperture),
                bisect_right(ts, s["t"] + aperture),
            )
            candidates = (
                c
                for c in groups.get(k, ())[low:high]
                if abs(c["horizon"] - s["horizon"]) <= horizon_slack
            )
            c = min(
                candidates,
                key=lambda v: (abs(v["t"] - s["t"]), v["cutoff"]),
                default=None,
            )
            if c is None:
                unmatched.append(s["id"])
            else:
                pairs.append(
                    {
                        "full": s["id"],
                        "omitted": c["id"],
                        "dose": s["dose"],
                        "body": s["scope"][2],
                        "full_first": s["cutoff"] < c["cutoff"],
                        "delta_degrees": signed(s["increment"] - c["increment"]),
                        "start_separation_seconds": abs(s["t"] - c["t"]),
                        "horizons": [s["horizon"], c["horizon"]],
                    }
                )
        out[level] = {
            "pairs": pairs,
            "matched": len(pairs),
            "unmatched": unmatched,
            "distinct_controls": len({p["omitted"] for p in pairs}),
            "bodies": len({p["body"] for p in pairs}),
            "full_first": sum(p["full_first"] for p in pairs),
            "omitted_first": sum(not p["full_first"] for p in pairs),
            "median_absolute_difference_degrees": median(
                abs(p["delta_degrees"]) for p in pairs
            )
            if pairs
            else None,
        }
    return {
        "eligible_full": len(full),
        "eligible_omitted": len(control),
        "by_entry": out,
    }


def readout(store, through_block):
    instrument = store.read("manifest.json")["inherited"].get("instrument", {})
    if instrument.get("investigator_readout") != READOUT:
        raise ValueError(
            "the selected encounter did not predeclare this component readout"
        )
    store.select_sealed_prefix(through_block)
    samples, live, receipts = [], [], []
    counts = Counter()
    reasons = defaultdict(Counter)

    def accept(row):
        if "/checkpoints/" not in row[0]:
            return
        for event in json.loads(row[1])["value"].get("inquiry_evidence", ()):
            kind = event["kind"]
            counts[kind] += 1
            if kind == "numerical-contact-measured":
                if sample := eligible(event):
                    samples.append(sample)
            elif kind.startswith("component-"):
                disposition = event.get("disposition") or event.get("reason")
                if disposition:
                    reasons[kind][disposition] += 1
                if kind != "component-opportunity":
                    live.append({**event, "checkpoint": row[0]})

    for part in store.parts:
        ref = part.packed_identity
        if blocks.file_hash(part.packed) != ref["sha256"]:
            raise ValueError("selected block differs from its receipt")
        with part.packed.open("rb") as source:
            digest, _, _ = blocks.decode(source, accept)
        if digest != ref["journal_sha256"]:
            raise ValueError("decoded evidence differs from its journal receipt")
        receipts.append({"block": ref["block"], "sha256": ref["sha256"]})
    assigned = {e["trial"] for e in live if e["kind"] == "component-arm-assigned"}
    assessed = [e for e in live if e["kind"] == "component-arm-assessed"]
    closed = {e["result"]["trial"] for e in assessed}
    if not closed <= assigned:
        raise ValueError("an assessed component arm lacks its original assignment")
    return {
        "rule": READOUT,
        "blocks": receipts,
        "independent_worldlines": 1,
        "evidence_counts": dict(counts),
        "live_arm_counts": {
            "assigned": len(assigned),
            "assessed": len(closed),
            "open_at_cut": sorted(assigned - closed),
            "dispositions": dict(Counter(e["result"]["status"] for e in assessed)),
            "simplifications_supported": counts["component-simplification-supported"],
            "later_uses_assigned": sum(
                e["kind"] == "component-arm-assigned"
                and e["assignment"]["role"] == "use-supported-simplification"
                for e in live
            ),
        },
        "natural_pitch_comparison": contrast(samples),
        "participant_dispositions": dict(reasons),
        "participant_evidence": live,
    }
