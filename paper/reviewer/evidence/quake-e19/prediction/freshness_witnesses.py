# SPDX-License-Identifier: MPL-2.0
"""Inspect every input-sensitive control that changed the display or protected an interval."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from freshness import receiving_choices
from freshness_records import (
    SERIES,
    checked,
    inputs,
    native_history,
    original,
    read_receipts,
)


def choice_alternatives(actor, rec):
    select, compare = actor.select, actor.compare
    measured = {}

    def inspect(view, tie, order, memory):
        factual = select(view, tie, order, memory)
        if not measured:
            for level in (0, 1):
                for letter in ("q", "x"):
                    measured[f"{level}{letter}"] = select(
                        dict(view, level=level, letter=letter), tie, order, memory
                    )[0]
            # The original chooser calls compare both during selection and within action().
            with patch.object(
                actor, "compare", lambda v: dict(compare(v), common=None)
            ):
                measured["without_label"] = select(view, tie, order, memory)[0]
            measured["letter_age_zero"] = select(
                dict(view, age=0.0), tie, order, memory
            )[0]
            measured["letter_age_four_seconds"] = select(
                dict(view, age=4.0), tie, order, memory
            )[0]
        return factual

    with patch.object(actor, "select", inspect):
        factual = actor.step(rec["sample"], rec["missed"])
    assert all(rec[k] == v for k, v in factual.items() if k != "elapsed_ns")
    return measured


def trace(archive, series, spec, case, row, Participant):
    directory = archive / "worlds" / spec["tag"]
    seal = json.loads(
        checked(
            (directory / "seal.json").read_bytes(),
            series["worlds"][spec["tag"]],
            spec["tag"],
        )
    )
    native, _, _, _, _ = native_history(directory, seal)
    role = row["role"]
    i = "AB".index(role)
    actor = Participant(spec["organizations"][i], spec["tie"] + i)
    body, sender = None, None
    choices = []
    for name in sorted(seal["files"]):
        if not name.startswith("events."):
            continue
        for line in gzip.decompress(original(directory, seal, name)).splitlines():
            event = json.loads(line)
            rec = event.get("record", {})
            if rec.get("id") == row["source"] and event["kind"] == "choice":
                sender = {
                    k: rec[k]
                    for k in ("id", "action", "purpose", "commit_ns", "alternatives")
                }
            if rec.get("role") != role:
                continue
            if event["kind"] == "motor-return":
                actor.observe_motor(rec)
            elif event["kind"] == "choice":
                if body is not None and rec["body"] != body:
                    actor.boundary()
                body = rec["body"]
                if rec["id"] == case["choice"] or len(choices) == 1:
                    alternatives = choice_alternatives(actor, rec)
                    view, sample = rec["view"], rec["sample"]
                    choices.append(
                        dict(
                            id=rec["id"],
                            commit_ns=rec["commit_ns"],
                            action=rec["action"],
                            purpose=rec["purpose"],
                            common=view["common"],
                            expected=view["expected"],
                            personal_counts=view["code_support"],
                            consulted_print=view["mark"],
                            consulted_level=view["level"],
                            newest_level=sample["level"],
                            newest_entity=sample["entity"],
                            newest_scene=sample["scene"],
                            newest_scene_ns=sample["scene_ns"],
                            primary_input_seq=view["seq"],
                            basis=rec["basis"],
                            next_local_high_forecast=rec["forecast"],
                            alternatives=rec["alternatives"],
                            fixed_history=alternatives,
                        )
                    )
                else:
                    factual = actor.step(rec["sample"], rec["missed"])
                    assert (
                        factual["action"] == rec["action"]
                        and factual["forecast"] == rec["forecast"]
                    )
    assert len(choices) == 2 and choices[0]["consulted_print"] == row["print"]
    timeline = [
        dict(
            ns=int(r["ns"]),
            frame=int(r["frame"]),
            kind=r["event"],
            role=int(r["role"]),
            value=int(r["value"]),
            setting=int(r["setting"]),
        )
        for r in native
        if row["receipt_ns"] <= int(r["ns"]) <= case["committed"] + 1_800_000_000
        and (
            r["event"] == "switch"
            or (
                int(r["role"]) == i
                and r["event"] in ("check", "expose", "brace", "protected")
            )
        )
    ]
    assert any(r["ns"] == case["native_contact"]["effect_ns"] for r in timeline)
    assert sender and sender["action"] == row["wire"]
    return dict(
        source=sender,
        receiver=role,
        organization=row["organization"],
        arm=row["arm"],
        wire=row["wire"],
        receipt=row["print"],
        receipt_ns=row["receipt_ns"],
        local_level=row["local"],
        native_level=row["native_at_receipt"],
        sender_level=row["sender"],
        first_switch_ns=row["next_switch_ns"],
        choices=choices,
        native_timeline=timeline,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    encoded = args.receipts.read_bytes()
    rows = read_receipts(encoded)
    by_source = {r["source"]: r for r in rows}
    archive, series, specs, _, _, Participant = inputs()
    by_world = {s["tag"]: s for s in specs}
    selected = [
        c
        for c in receiving_choices(rows)["still_current_sensitive_controls"]
        if c["native_contact"] and c["native_contact"]["effect_ns"] is not None
    ]
    records = []
    for case in selected:
        row = by_source[case["source"]]
        records.append(
            trace(archive, series, by_world[row["world"]], case, row, Participant)
        )
    args.output.write_text(
        json.dumps(
            dict(
                series_sha256=SERIES,
                receipts_sha256=hashlib.sha256(encoded).hexdigest(),
                traces=records,
            ),
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    print(
        f"{len(records)} physical effects on still-current, input-sensitive control choices"
    )


if __name__ == "__main__":
    main()
