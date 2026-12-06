# SPDX-License-Identifier: MPL-2.0
"""Resolve assessed scene terms to ordinary client measurements at the outcome frontiers."""

from collections import Counter, defaultdict
from hashlib import sha256
import json

from .encounter_ledger import encoded
from .observations import situated_records
from empirical_lawhood.methods.online_receivers import expressions


def measured_operand(native, event, witness, source, own):
    collection, slot, birth, axis = source.split(".")
    axis, slot = int(axis), int(slot)
    seq = event["sequence"]
    record = next((r for r in situated_records(native) if r["id"] == collection), None)
    if (
        not record
        or not record["available"]
        or record["payload_sha256"] != witness["record_digest"]
        or record["frontier"] != witness["frontier"]
        or witness["row_key"] != slot
        or witness["sequence"] != seq
        or seq < int(birth)
        or witness["payload_sha256"] != event["payload_sha256"]
        or event["infrastructure_exposure"] is not False
        or any(record["scope"][s] != witness[s] for s in ("clock_id", "context_id"))
    ):
        raise ValueError(
            "scored scene witness differs from its original delivered collection"
        )
    matches = [r for r in record["value"] if r[record["membership_key"]] == slot]
    if len(matches) != 1 or own is None:
        raise ValueError(
            "scored scene witness lacks a unique received row or own position"
        )
    received = matches[0][record["position_relation"]["columns"][axis]]
    return {
        **witness,
        "other_received": received,
        "self_predicted": own,
        "relative": received - own,
    }


def scene_consequences(db, store):
    """One row per assigned relative term, including those with no positive event witness."""
    terms = []
    needed = defaultdict(list)
    for tid, plan_json, assessment_json in db.execute("""
        SELECT t.id,t.plan,(SELECT record FROM outcomes WHERE category='assessments'
            AND id=t.id||'.outcome' ORDER BY checkpoint DESC LIMIT 1)
        FROM scenes s JOIN trials t ON t.id=s.trial ORDER BY t.cutoff,t.id"""):
        plan = json.loads(plan_json)
        assessment = json.loads(assessment_json) if assessment_json else {}
        status = assessment.get("status", "open-at-cutoff")
        window = (assessment.get("support") or {}).get("window") or {}
        witnesses = window.get("witnesses") or []
        for ordinal, expr in enumerate(expressions(plan["receiver"])):
            source = expr["source"]
            if not source.startswith(("r1.", "r2.")):
                continue
            pair = witnesses[ordinal] if ordinal < len(witnesses) else None
            term = {
                "source": source,
                "cutoff": plan["cutoff_sequence"],
                "trial_outcome": status,
                "assessment_sequence": assessment.get("source_input_sequence"),
                "status": "no paired outcome witness",
                "sides": [None, None],
            }
            terms.append((tid, ordinal, term))
            if not pair:
                continue
            if len(pair) != 2:
                raise ValueError("invalid relative-outcome witness pair")
            for side, witness in enumerate(pair):
                if witness is None:
                    continue
                if witness["sequence"] > term["assessment_sequence"]:
                    raise ValueError("outcome witness follows its assessment")
                needed[witness["sequence"]].append((term, side, witness))

    segment = None
    for seq in sorted(needed):
        row = db.execute(
            """SELECT i.segment,c.primary_digest,i.digest,i.context,i.body FROM inputs i
                JOIN checkpoints c ON c.path=replace(i.segment,'/segments/','/checkpoints/')
                WHERE i.seq=? AND i.kind='client_state' AND i.available_ns IS NOT NULL AND i.assisted=0""",
            (seq,),
        ).fetchone()
        if row is None:
            raise ValueError(
                "scored scene operand has no available ordinary primary source"
            )
        name, digest, native_digest, context, body = row
        if segment != name:
            original = store.read(name, expected_sha256=digest)
            events = {e["sequence"]: e for e in original["events"]}
            segment = name
        event = events[seq]
        if sha256(event["raw_json"].encode()).hexdigest() != native_digest:
            raise ValueError(
                "original scene measurement differs from the selected prefix"
            )
        native = json.loads(event["raw_json"])
        for term, side, witness in needed[seq]:
            own_seq = witness["own_position_sequence"]
            pose = db.execute(
                """SELECT x,y,z FROM worldline WHERE seq=? AND context=? AND body=?
                      AND available_ns IS NOT NULL AND assisted=0""",
                (own_seq, context, body),
            ).fetchone()
            if not pose or own_seq > seq:
                raise ValueError(
                    "scored scene operand lacks its earlier own-position frontier"
                )
            axis = int(term["source"].rsplit(".", 1)[1])
            term["sides"][side] = measured_operand(
                native, event, witness, term["source"], pose[axis]
            )
    db.execute("""CREATE TABLE scene_consequences(trial TEXT, term INTEGER, status TEXT, result TEXT,
                PRIMARY KEY(trial,term))""")
    counts = Counter()
    example = None
    for tid, ordinal, term in terms:
        before, after = term["sides"]
        if before is not None and after is not None:
            if (
                before["sequence"] > after["sequence"]
                or before["context_id"] != after["context_id"]
            ):
                raise ValueError(
                    "scored relative term crosses frontiers or participant contexts"
                )
            term["status"] = "both frontiers measured"
            term["delta"] = {
                key: after[key] - before[key]
                for key in ("other_received", "self_predicted", "relative")
            }
            if (
                example is None
                and term["trial_outcome"] == "occurred"
                and all(
                    term["delta"][key] != 0
                    for key in ("other_received", "self_predicted")
                )
            ):
                example = {
                    "trial": tid,
                    "term": ordinal,
                    "before": before["sequence"],
                    "after": after["sequence"],
                    "cutoff": term["cutoff"],
                    "delta": term["delta"],
                }
        elif before is not None or after is not None:
            term["status"] = "one frontier measured"
        counts[term["status"]] += 1
        db.execute(
            "INSERT INTO scene_consequences VALUES(?,?,?,?)",
            (tid, ordinal, term["status"], encoded(term)),
        )
    return {
        "assigned_terms": len(terms),
        "dispositions": dict(counts),
        "first_both_moved": example,
    }
