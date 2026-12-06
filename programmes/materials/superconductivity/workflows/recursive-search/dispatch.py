# SPDX-License-Identifier: MPL-2.0
"""Reconstruct Bercx dispatch and commit equal-budget exposed nominations before the audit read."""

from collections import defaultdict
import sqlite3

from sources import AUDIT, RUN, SOURCE, guard, read_table, table


def queues():
    cases = read_table(RUN / "bercx/decisions.csv")
    source = {
        r["workchain_uuid"]: r for r in read_table(AUDIT / "temperature-endpoints.csv")
    }
    by = defaultdict(list)
    with sqlite3.connect(
        (SOURCE / "aiida-EPW/db.sqlite3").as_uri() + "?mode=ro&immutable=1", uri=True
    ) as db:
        for r in cases:
            uid = r["workchain"]
            ((clock,),) = db.execute("SELECT ctime FROM db_dbnode WHERE uuid=?", (uid,))
            by[r["family"]].append(
                dict(r, clock=clock, scalar=source[uid]["native_scalar_K"])
            )
    return by


def commit():
    output = []
    for group, units in sorted(queues().items()):
        chronological = sorted(units, key=lambda r: (r["clock"], r["workchain"]))
        augmented = sorted(
            units,
            key=lambda r: (
                -float(r["chosen_AD_K"]) if r["chosen_AD_K"] else float("inf"),
                r["workchain"],
            ),
        )
        for arm in (
            "published",
            "field-full",
            "field-augmented",
            "one-level",
            "recursive",
            "ordinary",
            "masked",
        ):
            queue = chronological if arm in ("published", "field-full") else augmented
            for objective, slots in (("gate", 10), ("downstream", 20)):
                remaining = 10
                for i, r in enumerate(queue):
                    called = i < slots
                    decision = None
                    child = False
                    if called:
                        if arm == "published":
                            decision = float(r["scalar"]) > 5 if r["scalar"] else None
                        else:
                            decision = {"True": True, "False": False, "": None}[
                                r["decision"]
                            ]
                            if arm in ("recursive", "ordinary", "masked"):
                                # Reuse the paid gate projection. Only a missing coordinate can trigger a fallback.
                                child = sample_missing[r["workchain"]] and bool(
                                    r["curve_object"]
                                )
                                if arm == "masked" and child:
                                    decision = None
                    nominate = (
                        objective == "downstream" and decision is True and remaining > 0
                    )
                    remaining -= int(nominate)
                    output.append(
                        dict(
                            group=group,
                            policy=arm,
                            objective=objective,
                            phase=r["phase"],
                            workchain=r["workchain"],
                            clock=r["clock"],
                            ordinal=i + 1,
                            initial="unresolved",
                            decision=decision,
                            nominated=nominate,
                            terminal=int(called)
                            if objective == "gate"
                            else int(nominate),
                            auxiliary=int(child)
                            if objective == "gate"
                            else int(called) + int(child),
                            fallback=child,
                        )
                    )
    return output


def main():
    global sample_missing
    sample_missing = {
        r["workchain"]: r["gate_sample"] == ""
        for r in read_table(RUN / "bercx/queries.csv")
        if r["policy"] == "gate-only" and r["gate"] == "5"
    }
    # For the downstream campaign, every consulted full-curve fallback also occupies an auxiliary slot.
    rows = commit()
    # Apply that cap causally at each event. The parent remains open if its last required read expires.
    counters = defaultdict(int)
    nominations = defaultdict(int)
    for r in rows:
        k = r["group"], r["policy"], r["objective"]
        if r["objective"] == "downstream":
            n = min(r["auxiliary"], 20 - counters[k])
            if n < r["auxiliary"]:
                r.update(decision=None, fallback=False)
            r["auxiliary"] = n
            r["nominated"] = r["decision"] is True and nominations[k] < 10
            r["terminal"] = int(r["nominated"])
            nominations[k] += r["terminal"]
            counters[k] += n
    table(RUN / "bercx/dispatch-commitments.csv", rows)
    refs = {r["workchain"]: r for r in read_table(RUN / "bercx/decisions.csv")}
    for r in rows:
        gold = refs[r["workchain"]]
        r.update(
            isotropic_reference=gold["reference"],
            historical_aniso_assigned=gold["aniso_assigned"],
            historical_aniso_completed=gold["aniso_completed"],
            downstream_reference=gold["downstream_hit"],
            verified_hit=r["nominated"] and gold["downstream_hit"] == "True",
            unverified_nomination=r["nominated"] and gold["downstream_hit"] == "",
        )
    table(RUN / "bercx/dispatch-decisions.csv", rows)


if __name__ == "__main__":
    guard()
    main()
