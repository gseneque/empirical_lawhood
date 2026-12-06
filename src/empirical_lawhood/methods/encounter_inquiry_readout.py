# SPDX-License-Identifier: MPL-2.0
"""Factual operand tenure and downstream use in the situated participant record."""

import numpy as np

from .marked_process.consequences import moments
from .online_receivers import MAX_BLIND_SECONDS
from .scene_attention import QuestionSceneAgenda


def relative_terms(receiver):
    if "terms" in receiver:
        for item in receiver["terms"]:
            yield from relative_terms(item)
    elif receiver.get("source", "").startswith(("r1.", "r2.")):
        yield receiver["source"]


def scene_cells(rows):
    """Give each assigned relative-scene trial unit weight in its selection cell."""
    labels = ("some absent", "all present", "unresolved")
    codes, marks = [], []
    for membership, fresh, status in rows:
        codes.append(2 * labels.index(membership) + int(fresh))
        marks.append(status in ("occurred", "absent"))
    if not codes:
        return []
    outcomes = np.asarray(marks, dtype=float)[:, None]
    cells, counts, observed, _ = moments(
        np.asarray(codes), np.ones_like(outcomes), outcomes
    )
    return [
        {
            "membership": labels[int(cell) // 2],
            "fresh": bool(cell % 2),
            "selected": int(count),
            "scored": int(scored),
        }
        for cell, count, scored in zip(cells, counts[:, 0], observed[:, 0])
    ]


def scene_operands(sources, state, cutoff):
    if state["last_input_sequence"] != cutoff:
        raise ValueError("scene selection uses a different participant frontier")
    current = state["current"]
    agenda = QuestionSceneAgenda(
        state["receiver_engine"]["agenda"], lambda *args, **kwargs: None
    )
    terms = []
    for source in sources:
        collection, key, birth, axis = source.split(".")
        pair = agenda.relative_sources.get(source)
        record = state["received_records"].get(collection) or {}
        same = (
            record.get("available") is True
            and record.get("sequence") == current["sequence"]
            and record.get("scope", {}).get("context_id") == current["context_id"]
        )
        membership = (
            any(str(row[0]) == key for row in record["value"]) if same else None
        )
        age = (
            float(current["source_time"]) - float(pair[3]["source_time"])
            if pair
            else None
        )
        if age is None:
            condition = (
                "new-tenure"
                if key in agenda.tracks.get(collection, {})
                else "outside-attended-slots"
            )
        else:
            condition = "fresh" if 0 <= age <= MAX_BLIND_SECONDS else "stale"
        term = {
            "source": source,
            "kind": condition,
            "current_membership": membership,
            "age_seconds": age,
            "tenure_birth": int(birth),
            "axis": int(axis),
            "track_frontier": pair[3]["sequence"] if pair else None,
            "collection_frontier": record.get("sequence"),
        }
        if pair is not None and pair[2] and pair[0] is not None:
            term["relative_pair"] = {
                "before": pair[2]["own_position_sequence"],
                "after": pair[3]["own_position_sequence"],
                "relative_before": float(pair[0]),
                "relative_after": float(pair[1]),
            }
        terms.append(term)
    flags = [r["current_membership"] for r in terms]
    membership = (
        "some absent"
        if False in flags
        else ("all present" if all(f is True for f in flags) else "unresolved")
    )
    return {
        "terms": terms,
        "membership": membership,
        "fresh": all(t["kind"] == "fresh" for t in terms),
    }


def verify_return(event, plan):
    ticket = event["reservation"]
    if not (
        ticket["phase"] == "return"
        and plan["question_id"] == ticket["blocked"]
        and plan["mode"] == ticket["mode"]
        and ticket["request"] in {p["request_id"] for p in plan["parents"]}
        and ticket["nomination"] < ticket["receipt"] <= plan["cutoff_sequence"]
    ):
        raise ValueError(
            "returned prerequisite lacks its original question, parent, or measured receipt"
        )
    return ticket
