# SPDX-License-Identifier: MPL-2.0
"""Trace both ordinary observers on one shared Quake world at an explicit pair of cutoffs."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from itertools import groupby
import json

from empirical_lawhood.adapters.quake.public_marks import encoded


def sealed_readout(configs, blocks_by_role):
    """Rebuild the joint readout from both original sealed prefixes, without the live database."""
    from empirical_lawhood.adapters.quake import rolling_blocks as blocks
    from empirical_lawhood.api.quake_encounter import _storage
    events = defaultdict(list)
    seals = {}
    worlds = set()
    for role, config in configs.items():
        store = _storage(config)[3]
        manifest = store.read("manifest.json")
        worlds.add((manifest["world_id"], manifest["dependence_root"]))
        if manifest["inherited"]["public_mark_observer"]["role"] != role:
            raise ValueError("mismatched observer at the selected prefix")
        store.select_sealed_prefix(blocks_by_role[role])
        seals[role] = []
        def accept(row):
            if "/checkpoints/" in row[0]:
                for e in json.loads(row[1])["value"].get("inquiry_evidence", ()):
                    if e["kind"].startswith("public-mark-"):
                        events[e["kind"]].append({**e, "observer": role, "checkpoint": row[0]})
        for part in store.parts:
            ref = part.packed_identity
            if blocks.file_hash(part.packed) != ref["sha256"]:
                raise ValueError("selected mark evidence differs from its seal")
            with part.packed.open("rb") as stream:
                journal, _, _ = blocks.decode(stream, accept)
            if journal != ref["journal_sha256"]:
                raise ValueError("reconstructed mark journal differs from its receipt")
            seals[role].append([ref["block"], ref["sha256"]])
    if len(worlds) != 1:
        raise ValueError("selected observer histories belong to different worlds")
    return {**public_readout(events), "sealed_prefixes": seals}


def summaries(db, cutoffs=None):
    query = "SELECT role,checkpoint,idx,cut,kind,row FROM evidence"
    args = ()
    if cutoffs is not None:
        query += " WHERE (role='A' AND cut<=?) OR (role='B' AND cut<=?)"
        args = (cutoffs["A"], cutoffs["B"])
    events = defaultdict(list)
    for role, cp, idx, cut, kind, raw in db.execute(query + " ORDER BY role,checkpoint,idx", args):
        events[kind].append({**json.loads(raw), "observer": role, "checkpoint": cp})
    result = public_readout(events)
    if cutoffs is None:
        committed = {r["arm"] for r in result["arms"]}
        result["assignments_awaiting_checkpoint"] = [
            dict(r) for r in db.execute("SELECT * FROM assignments ORDER BY arm") if r["arm"] not in committed
        ]
    return result


def public_readout(events):
    deliveries = events.get("public-mark-delivery", [])
    decisions = events.get("public-mark-free-decision", [])
    issues = events.get("public-mark-issued", [])
    by_trial = {(r["observer"], r["trial"]): r for r in issues}
    terminal = {(r["observer"], r["request"]): r for r in events.get("public-mark-terminal", [])}
    assessed = {(r["observer"], r["trial"]): r for r in events.get("public-mark-assessed", [])}
    replays = {(r["observer"], r["trial"]): r for r in events.get("public-mark-replay", [])}
    next_contact = {(r["observer"], r["dependency"]["supplier"]): r for r in issues
                    if r["dependency"]["role"] == "downstream"}
    free = {(r["observer"], r["heard"]["sequence"], r["heard"]["offset"]): r for r in decisions}
    contacts = {(r["observer"], r["heard"]["sequence"], r["heard"]["offset"]): r
                for r in events.get("public-mark-free-contact", [])}
    counts = Counter()
    echoes = defaultdict(list)
    for delivery in deliveries:
        obs, role = delivery["observation"], delivery["observer"]
        echoes[role, obs["sender"], delivery["original"]].append(delivery)
        key = "assisted" if delivery["assisted"] else ("self-echo" if obs["self_echo"] else "peer-delivery")
        counts[f"{role}/{key}"] += 1
        if not obs["self_echo"] and not delivery["assisted"]:
            counts["peer-deliveries"] += 1
            if (role, obs["sequence"], obs["offset"]) in free:
                counts["peer-deliveries-with-free-decision"] += 1
    responses = []
    used = Counter()
    times = {}
    for key, packet_list in echoes.items():
        packet_list[:] = sorted((r for r in packet_list if r.get("location")), key=lambda r: r["location"]["arrival"])
        times[key] = [r["location"]["arrival"] for r in packet_list]
    for issue in issues:
        role, d = issue["observer"], issue["dependency"]
        if d["role"] not in ("probe", "supply"):
            continue
        peer = "B" if role == "A" else "A"
        status = assessed.get((role, issue["trial"]), {}).get("status", "open")
        row = {"sender": role, "recipient": peer, "mark": d["mark"], "send": issue["request"],
               "trial": issue["trial"], "source": issue["checkpoint"], "receiver": issue["receiver"],
               "sender_outcome": status, "purpose": d["role"], "disposition": "dispatch-unconfirmed"}
        responses.append(row)
        t = terminal.get((role, issue["request"]), {})
        receipt = t.get("native_receipt", {})
        if not receipt.get("command_dispatched") or receipt.get("status") != "applied":
            continue
        start, end = issue.get("location"), t.get("location")
        row["disposition"] = "missing-timing"
        if not start or not end or not start.get("world") or start["world"] != end["world"]:
            continue
        # Both clients have ordinary reliable prints. Retain ambiguous or lost
        # copies explicitly. Arrival times come from the same machine clock.
        pair = []
        for receiver in (role, peer):
            stream = (receiver, "EL-" + role, d["mark"])
            arrivals = times.get(stream, ())
            lo = bisect_left(arrivals, start["arrival"])
            hi = bisect_right(arrivals, end["arrival"] + 250_000_000)
            hits = [v for v in echoes[stream][lo:hi] if v["location"]["world"] == start["world"]]
            if len(hits) != 1:
                row["disposition"] = ("ambiguous-" if hits else "missing-") + ("self-echo" if receiver == role else "peer-delivery")
                break
            pair.append(hits[0])
        if len(pair) != 2:
            continue
        arrival = pair[1]
        o = arrival["observation"]
        key = (peer, o["sequence"], o["offset"])
        used[key] += 1
        row.update(peer_key=key, presented=o["mark"], arm=arrival["assigned_arm"], echo=pair[0]["cutoff"],
                   peer_source=arrival["checkpoint"], disposition="peer-unavailable" if arrival["assisted"] else "no-free-decision")
        decision = free.get(key)
        if arrival["assisted"] or not decision:
            continue
        row["disposition"] = "ordinary-decision"
        b = by_trial.get((peer, decision.get("trial")))
        if not b or b["dependency"]["role"] != "recipient":
            continue
        heard = b["dependency"]["heard"]
        if (heard["sequence"], heard["offset"]) != (o["sequence"], o["offset"]):
            continue
        br = terminal.get((peer, b["request"]), {}).get("native_receipt", {})
        replay = replays.get((peer, b["trial"]), {})
        row.update(recipient_request=b["request"], learned=b["dependency"]["learned"]["request"],
                   step=b["dependency"]["learned"]["step"], recipient_receiver=b["receiver"],
                   recipient_outcome=assessed.get((peer, b["trial"]), {}).get("status", "open"),
                   contact_changed=replay.get("contact_changed"), factual_reproduced=replay.get("factual_reproduced"),
                   dose=br.get("applied_duration_ms"), disposition="recipient-contact-unconfirmed")
        if not br.get("control_values_received") or not br.get("applied_duration_ms"):
            continue
        row["disposition"] = "one-way-use"
        a = assessed.get((role, issue["trial"]), {})
        downstream = next_contact.get((role, issue["trial"]))
        observed = (a.get("witness_location") or {}).get("server_time")
        acted = br.get("last_integration_server_time")
        if downstream:
            dr = terminal.get((role, downstream["request"]), {}).get("native_receipt", {})
            row.update(downstream=downstream["request"], downstream_receiver=downstream["receiver"], downstream_dose=dr.get("applied_duration_ms"),
                       downstream_outcome=assessed.get((role, downstream["trial"]), {}).get("status", "open"))
            if (d["role"] == "supply" and status == "occurred" and observed is not None and acted is not None
                    and br.get("request_world_instance") == start["world"] and float(acted) <= float(observed)
                    and dr.get("request_world_instance") == start["world"]
                    and dr.get("control_values_received") and dr.get("applied_duration_ms", 0) > 0):
                row["disposition"] = "joint-use-candidate"
    for row in responses:
        if row.get("peer_key") and used[row["peer_key"]] > 1:
            row["disposition"] = "ambiguous-send"
        if row["disposition"] in ("one-way-use", "joint-use-candidate") and (
                not row["factual_reproduced"] or not row["contact_changed"]):
            row["disposition"] = "retained-route-without-demonstrated-contact-change"
        counts[row["disposition"]] += 1
    arms = []
    contrast = {"unchanged": Counter(), "exchanged": Counter()}
    for v in deliveries:
        if v["assigned_arm"] is None:
            continue
        o = v["observation"]
        key = (v["observer"], o["sequence"], o["offset"])
        matches = [r for r in responses if r.get("peer_key") == key]
        nomination = v.get("nomination") or {}
        contact = contacts.get(key)
        native = terminal.get((v["observer"], contact["request"]), {}).get("native_receipt", {}) if contact else {}
        step = contact and contact["step"]
        decision = free.get(key, {})
        target = nomination.get("step")
        if not target or not decision or len(matches) != 1 or matches[0]["disposition"].startswith("ambiguous-"):
            outcome = "insufficient-opportunity"
        elif not contact:
            outcome = "other-decision" if decision["decision"] == "observe-or-hold" else "delivery-unconfirmed"
        elif native.get("control_values_received") and native.get("applied_duration_ms", 0) > 0:
            outcome = "target-contact" if step == target else "other-decision"
        elif native.get("command_dispatched") and native["status"] == "applied":
            outcome = "other-decision"
        else:
            outcome = "delivery-unconfirmed"
        group = "unchanged" if v["original"] == o["mark"] else "exchanged"
        contrast[group][outcome] += 1
        arms.append({"arm": v["assigned_arm"], "original": v["original"], "presented": o["mark"],
                     "peer": v["observer"], "sequence": o["sequence"], "checkpoint": v["checkpoint"],
                     "nomination": nomination, "free_decision": key in free, "chosen_step": step,
                     "native_status": native.get("status"), "comparison": outcome,
                     "outcomes": [r["disposition"] for r in matches]})
    enough = all(group["target-contact"] + group["other-decision"] == 6 for group in contrast.values())
    challenge = "insufficient opportunity for the identity contrast"
    if enough:
        kept, swapped = (contrast[k]["target-contact"] for k in ("unchanged", "exchanged"))
        challenge = ("target contact more frequent with original identity" if kept > swapped else
                     "target contact more frequent with exchanged identity" if swapped > kept else
                     "equal target contact counts across identities")
    if any(r["disposition"] == "joint-use-candidate" for r in responses):
        review = "joint use candidate; inspect the receiver, both body motions and the live identity contrast"
    elif any(r["disposition"] == "one-way-use" for r in responses):
        review = "one-way use observed"
    else:
        review = "no confirmed linked change of contact"
    return {"independent_worlds": 1, "review": review, "counts": dict(counts), "sends": responses, "arms": arms,
            "identity_challenge": {"review": challenge, "counts": {k: dict(v) for k, v in contrast.items()}},
            "ended": dict(Counter(r["reason"] for r in events.get("public-mark-ended", [])))}


def nominate_challenge(db, report):
    if db.execute("SELECT 1 FROM challenge").fetchone():
        return
    candidates = [r for r in report["sends"] if r["sender"] == "A" and
                  r["disposition"] in ("one-way-use", "joint-use-candidate") and r["factual_reproduced"]]
    def key(r):
        return (r["mark"], encoded(r["step"]))
    for (mark, _), group in groupby(sorted(candidates, key=key), key):
        rows = []
        for row in group:
            if all(row["send"] != prior["send"] and row["recipient_request"] != prior["recipient_request"] for prior in rows):
                rows.append(row)
                if len(rows) == 2:
                    break
        if len(rows) >= 2:
            with db:
                db.execute("INSERT OR IGNORE INTO challenge VALUES(?,?)",
                           (mark, encoded({"uses": [[r["send"], r["recipient_request"]] for r in rows],
                                           "step": rows[0]["step"]})))
            return
