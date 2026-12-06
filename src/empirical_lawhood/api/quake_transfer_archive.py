# SPDX-License-Identifier: MPL-2.0
"""Sealed paired-prefix readout of first free use, physical supply and source recognition."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from empirical_lawhood.adapters.quake import (
    gallery_world,
    rolling_blocks as blocks,
    transfer_port as protocol,
)
from empirical_lawhood.adapters.quake.observations import contact_profile, control_menu
from empirical_lawhood.adapters.quake.public_marks import connect, digest, encoded
from empirical_lawhood.adapters.quake.reel_demo import frames, guards
from empirical_lawhood.adapters.quake.transfer_physics import witness
from empirical_lawhood.adapters.quake.transfer_motion import NativeMoves
from empirical_lawhood.api import quake_encounter as quake
from empirical_lawhood.api.quake_gallery_readout import physical
from empirical_lawhood.api.quake_public_readout import public_readout
from empirical_lawhood.methods.first_use_igus import FirstUseIGUS, purpose
from empirical_lawhood.methods.transfer_design import MARKS, source_contrast

TABLES = {
    "experiment": "world",
    "users": "role",
    "assignments": "arm",
    "transfer_plan": "world",
    "transfer_state": "id",
    "transfer_offers": "ordinal",
    "transfer_history": "role,issue,consumer,supplier,mark,kind",
    "transfer_prints": "arm",
    "transfer_contacts": "role,request",
    "evidence": "role,checkpoint,idx",
}


def launch_binding(pair, root):
    from empirical_lawhood.api.recursive_authoring import implementation_binding

    code = implementation_binding(root)
    from empirical_lawhood.adapters.quake.build_inputs import pair_operator_sources

    paths = pair_operator_sources(root)
    paths.update(
        native=Path(pair["native"]),
        pair=Path(pair["work"]) / "pair.json",
        launch=Path(pair["work"]) / "launch",
    )
    paths.update({r: Path(p) for r, p in pair["observers"].items()})
    if pair["transfer"].get("profile"):
        spec = root / "programmes/interactive/quake/workflows/encounter/protocols/encounter-13-reidentification.md"
        if pair["transfer"].get("receipt_source"):
            from empirical_lawhood.methods.receipt_igus import SPECIFICATION
            spec = spec.with_name(SPECIFICATION)
        if blocks.file_hash(spec) != pair["transfer"]["design_sha256"]:
            import os
            supplied = os.environ.get("EL_QUAKE_ORIGINAL_PROTOCOLS")
            if supplied and Path(supplied).is_absolute():
                spec = Path(supplied) / spec.name
        if blocks.file_hash(spec) != pair["transfer"]["design_sha256"]:
            raise ValueError("the successor design differs from its prelaunch digest")
        paths["specification"] = spec
    return {
        "schema": "el.quake.transfer-launch.v1",
        "world": pair["world"],
        "git": code.observed_git_head,
        "source": code.code_sources_sha256,
        "lock": code.dependency_lock_sha256,
        "transfer": pair["transfer"],
        "files": {k: blocks.file_hash(p) for k, p in paths.items()},
    }


def table_hashes(db):
    hashes = {}
    for table, order in TABLES.items():
        h = sha256()
        for r in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
            h.update((encoded(list(r)) + "\n").encode())
        hashes[table] = h.hexdigest()
    return hashes


def closure(pair, db):
    base = Path(pair["work"])
    extras = {}
    if pair["transfer"].get("receipt_source"):
        clocks=Path(pair["transfer"]["server_clocks"])
        extras["server_clocks"]=blocks.file_hash(clocks) if clocks.exists() else None
    motion = Path(pair["transfer"]["motion"])
    if motion.exists():
        observed = NativeMoves(motion)
        extras.update(
            motion=blocks.file_hash(motion),
            motion_records=observed.count,
            motion_tail_bytes=observed.trailing,
        )
    if pair.get("gallery"):
        ticks = gallery_world.Ticks(pair["gallery"]["private"])
        if ticks.path.stat().st_size % ticks.size:
            raise ValueError("partial native transfer tick")
        extras["ticks"] = blocks.file_hash(ticks.path)
    return {
        "world": pair["world"],
        "binding": blocks.file_hash(base / "transfer-binding.json"),
        "pair": blocks.file_hash(base / "pair.json"),
        "native": blocks.file_hash(Path(pair["native"])),
        "tables": table_hashes(db),
        "commitments": pair["transfer"]["commitments"],
        **extras,
    }


def seal(pair, movies):
    destination = Path(pair["work"]) / "transfer-ledger.sqlite3"
    db = connect(pair["database"])
    try:
        if not destination.exists():
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as f:
                tmp = Path(f.name)
            try:
                backup = sqlite3.connect(tmp)
                try:
                    db.backup(backup)
                    backup.execute("PRAGMA journal_mode=DELETE")
                finally:
                    backup.close()
                with tmp.open("rb") as f:
                    os.fsync(f.fileno())
                os.link(tmp, destination)
                blocks.sync_directory(destination.parent)
            finally:
                tmp.unlink(missing_ok=True)
        value = {
            "schema": "el.quake.transfer-closure.v1",
            "movies": movies,
            **closure(pair, db),
            "ledger": blocks.file_hash(destination),
        }
    finally:
        db.close()
    blocks.immutable(Path(pair["work"]) / "transfer-seal.json", blocks.document(value))
    return value


def commissioning_proof(directory, native, gallery, *, reidentification=False, receipt_source=False):
    p = quake._load(directory / "pair.json")
    if (
        not p["commissioning"]
        or not p.get("transfer")
        or bool(p.get("gallery")) != gallery
        or bool(p.get("transfer", {}).get("profile")) != reidentification
        or bool(p.get("transfer", {}).get("receipt_source")) != receipt_source
    ):
        raise ValueError("select a disposable transfer pair with the same participant instrument and venue")
    s = quake._load(directory / "transfer-seal.json")
    if s["native"] != blocks.file_hash(native) or s["world"] != p["world"]:
        raise ValueError("commissioned native selection differs")
    if reidentification:
        root = Path(__file__).resolve().parents[3]
        if launch_binding(p, root) != quake._load(directory / "transfer-binding.json"):
            raise ValueError("successor commissioning must use the frozen production source")
    configs = {r: quake._load(f) for r, f in p["observers"].items()}
    report = readout(p, configs)
    workload = report.get("receipt_source",{}).get("populated_commissioning")
    if receipt_source and not (workload and workload["passed"] and s["server_clocks"]):
        raise ValueError("E14 needs all four randomized letter cells and quiet, in both directions, under mature load")
    if s.get("motion_records", 0) <= 0 or s.get("motion_tail_bytes") != 0:
        raise ValueError("commissioning lacks complete native movement records")
    if report["common_end"] <= 0 or any(
        x["gaps"] for x in report["frontiers"].values()
    ):
        raise ValueError("commissioning has no complete paired interval")
    results = {}
    for role, cfg in configs.items():
        store = quake._storage(cfg)[3]
        cur, state = store.cursor()
        original = store.read(f"epochs/{state['epoch']:08}/run-report.json")
        a = json.loads(original["report_json"])
        if (
            original["checkpoint"] != cur["checkpoint"]
            or a["status"] != "PASS"
            or a["pending_effects"]
        ):
            raise ValueError(f"incomplete {role} commissioning")
        quake._verify_commissioning_profile(
            store, a, cfg["commissioning_profile"], gallery=gallery, transfer=True
        )
        results[role] = {
            "checkpoint": cur["checkpoint"],
            "queue": a["ordinary_intake_queue"],
            "native_queue": a["native_outbound_queue"],
            "peak_state_delivery_age_ns": a["peak_state_delivery_age_ns"],
            "stale_decisions": a["stale_decisions"],
            "public_marks": len(a["public_mark_calibration"]),
            "native_messages": a["native_messages"],
        }
    return {
        "world": p["world"],
        "seal": blocks.file_hash(directory / "transfer-seal.json"),
        "observers": results,
        **({"populated_round_trips":workload["round_trips"],"workload_digest":digest(workload)} if receipt_source else {}),
    }


def collect(pair, configs, cuts, seal_doc, db):
    events, decisions, stores, frontiers, byte_ends = defaultdict(list), {}, {}, {}, {}
    last_roles = {}
    with tempfile.TemporaryFile() as movie:
        for role in protocol.ROLES:
            store = quake._storage(configs[role])[3]
            stores[role] = store
            manifest = store.read("manifest.json")
            if (
                manifest["world_id"] != pair["world"]
                or manifest["transfer_commitments"] != pair["transfer"]["commitments"]
                or manifest["inherited"]["public_mark_observer"]["role"] != role
            ):
                raise ValueError("prefix selects a different observer")
            store.select_sealed_prefix(cuts[role])
            position = 0
            frontier = {
                "cutoff": 0,
                "native": 0.0,
                "gaps": 0,
                "pending": [],
                "blocks": [],
                "ages": {},
            }
            last_cp = None
            movie.seek(0)

            def accept(record):
                nonlocal last_cp
                name, raw = record[:2]
                if name.endswith("/run-report.json"):
                    summary = json.loads(json.loads(raw)["value"]["report_json"])
                    frontier["ages"] = {
                        k: summary[k]
                        for k in (
                            "peak_state_delivery_age_ns",
                            "state_deliveries_over_500ms",
                            "stale_decisions",
                            "native_outbound_queue",
                            "ordinary_intake_queue",
                            "rolling_write_timing",
                            "status",
                            "pending_effects",
                        )
                        if k in summary
                    }
                if "/checkpoints/" not in name:
                    return
                cp = json.loads(raw)["value"]
                ch = sha256(raw).hexdigest()
                previous = cp.get("previous_checkpoint")
                if previous and last_cp is not None and previous != last_cp:
                    raise ValueError("transfer checkpoint ancestry differs")
                last_cp = {"path": name, "sha256": ch}
                frontier.update(
                    cutoff=cp["sequence"],
                    gaps=cp.get("gap_count", 0),
                    pending=cp.get("pending_effects", []),
                    checkpoint=last_cp,
                    stale_decisions=cp.get("stale_decision_count", 0),
                )
                for i, e in enumerate(cp.get("inquiry_evidence", ())):
                    if e["kind"] == "decision-opportunity" and e["disposition"] in (
                        "contact",
                        "hold",
                        "observation",
                    ):
                        decisions[role, e["cutoff"]] = e
                    if not e["kind"].startswith("public-mark-"):
                        continue
                    indexed = db.execute(
                        "SELECT row FROM evidence WHERE role=? AND checkpoint=? AND idx=?",
                        (role, name, i),
                    ).fetchone()
                    if indexed is not None and json.loads(indexed[0]) != {
                        **e,
                        "checkpoint_sha256": ch,
                    }:
                        raise ValueError(
                            "actor mark evidence differs from its original checkpoint"
                        )
                    events[e["kind"]].append(
                        {**e, "observer": role, "checkpoint": name}
                    )
                    loc = e.get("location") or {}
                    if loc.get("identity") and loc.get("server_time") is not None:
                        frontier["native"] = max(
                            frontier["native"], float(loc["server_time"])
                        )
                        last_roles[role] = loc["identity"]

            for part in store.parts:
                ref = part.packed_identity
                if blocks.file_hash(part.packed) != ref["sha256"]:
                    raise ValueError("changed sealed transfer block")
                with part.packed.open("rb") as f:
                    journal, data, header = blocks.decode(f, accept)
                if (
                    journal != ref["journal_sha256"]
                    or sha256(data).hexdigest() != ref["demo_sha256"]
                    or header["cut"]["start"] != position
                    or header["cut"]["end"] != position + len(data)
                ):
                    raise ValueError("transfer block journal or movie differs")
                if role == "A":
                    movie.write(data)
                else:
                    common = max(0, min(len(data), byte_ends["A"] - position))
                    if movie.read(common) != data[:common]:
                        raise ValueError("different movies at shared prefix")
                position += len(data)
                frontier["blocks"].append([ref["block"], ref["sha256"]])
            if last_cp:
                frontier["cutoff"] = store.read_ref(last_cp)["actor"][
                    "last_input_sequence"
                ]
            byte_ends[role], frontiers[role] = position, frontier
        size = min(byte_ends.values())
        movie.truncate(size)
        movie.seek(0)
        h = sha256()
        while chunk := movie.read(1 << 20):
            h.update(chunk)
        if all(
            cuts[r] == seal_doc["movies"][r]["blocks"] for r in protocol.ROLES
        ) and any(
            h.hexdigest() != seal_doc["movies"][r]["sha256"] for r in protocol.ROLES
        ):
            raise ValueError("restored movie differs from the closure")
        movie.seek(0)
        native = {r: 0.0 for r in protocol.ROLES}
        for offset, ms, _, data in frames(movie, sealed_prefix=True):
            for g in guards(data, ms, offset):
                for role, identifier in last_roles.items():
                    if (g.world, g.user) == (identifier[0], identifier[2]):
                        native[role] = float(g.server)
        end = min([*native.values(), *(f["native"] for f in frontiers.values())])
    return (
        events,
        decisions,
        stores,
        frontiers,
        end,
        {"bytes": size, "sha256": h.hexdigest(), "guards": native},
    )


def replay(store, decision, offer, intervention=None):
    saved = store.read_ref(decision["predecision"])["actor"]
    if "receipt_clock" in saved:
        from empirical_lawhood.methods.receipt_igus import ReceiptIGUS
        actor = ReceiptIGUS(saved)
    elif "reidentification" in saved:
        from empirical_lawhood.methods.reidentification_igus import ReidentificationIGUS
        actor = ReidentificationIGUS(saved)
    else:
        actor = FirstUseIGUS(saved)
    actor.intervention = intervention
    observed = []

    def respond(authored, _):
        observed.append(authored)
        return offer["assigned"]

    actor.offer_port = respond
    p = actor.propose(
        {
            "controls": control_menu(),
            "contact_profile": contact_profile(),
            "duration_ms": 64,
            "contact_available": decision["contact_available"],
            "peer_issue_monotonic_ns": offer["authored"]["clock"],
            "transfer_tie_seed": offer["authored"]["tie_seed"],
        }
    )
    reproduced = (digest(p) if p else None) == decision[
        "proposal_sha256"
    ] and observed == [offer["authored"]]
    aim = purpose(p)
    if (
        observed
        and observed[0]["free"]
        and (observed[0]["selected"] or {}).get("leaf")
        and aim
    ):
        leaf = observed[0]["selected"]["leaf"]
        aim = {
            **aim,
            "intended_experiment": {
                k: leaf[k]
                for k in ("gate", "step", "dose_range", "receiver", "horizon")
            },
        }
    return {
        "reproduced": reproduced,
        "purpose": aim,
        "outward": ((p or {}).get("command") or {}).get("argument"),
        "free": observed[0]["free"] if observed else None,
    }


def verify_draw(keys, row):
    s, role, slot, ix = row["stage"], row["role"], row["slot"], row["index"]
    if row["seal"] != digest([role, row["authored"], s, row["kind"], slot, ix]):
        raise ValueError("changed pre-choice seal")
    if slot is not None:
        expected = protocol.diagnostic(keys, s, role, slot)
        if expected != (row["assigned"] is not None):
            raise ValueError("free or diagnostic offer differs from its commitment")
    if row["kind"] == "effect-source-probe":
        operations = protocol.allocation(keys, ix, "effect/")
    elif row["kind"] == "source-probe":
        operations = protocol.allocation(keys, ix)
    elif row["kind"] == "diagnostic":
        sid = row["authored"]["selected"]["supplier"] if "supplier_draw" in row else None
        op = protocol.discovery_operation(keys, role, slot, sid, row.get("supplier_draw"))
        operations = (op, op)
    elif row["kind"] == "w-probe":
        op = protocol.boundary_probe(keys, row["interval"], ix)
        operations = (op, next(m for m in MARKS if m != op) if row["changed"] else op)
    else:
        operations = (None, None)
    if (row["assigned"], row["presented"]) != operations:
        raise ValueError("transfer allocation does not reproduce")


def readout(pair, configs, cuts=None):
    base = Path(pair["work"])
    sealed = quake._load(base / "transfer-seal.json")
    ledger = base / "transfer-ledger.sqlite3"
    if blocks.file_hash(ledger) != sealed["ledger"]:
        raise ValueError("archived private assignment ledger differs from its seal")
    db = gallery_world.sealed_database(ledger)
    try:
        if any(sealed.get(k) != v for k, v in closure(pair, db).items()):
            raise ValueError("transfer closure differs from original files")
        keys = protocol.keys_for(db, pair["world"], pair["transfer"]["commitments"])
        side = None
        if pair["transfer"].get("profile") and pair.get("gallery"):
            gallery_keys = gallery_world.get_plan(db, pair["world"], pair["gallery"]["commitments"])
            side = gallery_world.schedule(gallery_keys)["side"]
        state = protocol.get_state(db)
        presentations = {
            arm: (sender, issue)
            for arm, sender, issue in db.execute(
                "SELECT arm,role,issue FROM transfer_prints"
            )
        }
        cuts = cuts or {r: sealed["movies"][r]["blocks"] for r in protocol.ROLES}
        if set(cuts) != set(protocol.ROLES) or any(
            not 1 <= cuts[r] <= sealed["movies"][r]["blocks"] for r in cuts
        ):
            raise ValueError("select two existing positive sealed prefixes")
        ev, decisions, stores, ends, end, movie = collect(
            pair, configs, cuts, sealed, db
        )
        if state["ended"] is not None:
            end = min(end, state["ended"])
        offers = [
            json.loads(r[0])
            for r in db.execute("SELECT row FROM transfer_offers ORDER BY ordinal")
        ]
    finally:
        db.close()

    def in_prefix(e):
        location = e.get("location") or {}
        return (
            location.get("server_time") is not None
            and float(location["server_time"]) <= end
        )

    ev = {k: [e for e in vals if in_prefix(e)] for k, vals in ev.items()}
    receipt_source = pair["transfer"].get("receipt_source",False)
    if receipt_source:
        from empirical_lawhood.api import quake_receipt_readout
        quake_receipt_readout.recipient_replays(ev,decisions,stores,configs)
    sends = public_readout(ev)["sends"]
    by_send = {(s["sender"], s["send"]): s for s in sends}
    terminal = {
        (e["observer"], e["request"]): e["native_receipt"]
        for e in ev.get("public-mark-peer-native-terminal", ())
    }
    motor = defaultdict(list)
    for (role, req), t in terminal.items():
        if (
            t.get("control_values_received")
            and t.get("applied_duration_ms")
            and t.get("first_integration_server_time") is not None
        ):
            motor[role].append(
                (
                    req,
                    float(t["first_integration_server_time"]),
                    float(t["last_integration_server_time"]),
                )
            )
    outcomes = {
        (e["observer"], e["assessment"]["issue"], e["supplier"]): e
        for e in ev.get("public-mark-transfer-outcome", ())
    }
    issues = {
        (e["observer"], e["dependency"]["transfer_issue"]): e
        for e in ev.get("public-mark-issued", ())
        if e["dependency"].get("role") == "downstream"
        and "transfer_issue" in e["dependency"]
    }
    assessed = {
        (e["observer"], e["trial"]): e for e in ev.get("public-mark-assessed", ())
    }
    checks = {
        (e["observer"], e["cutoff"]): e
        for e in ev.get("public-mark-transfer-assignment", ())
    }
    ticks = (
        gallery_world.Ticks(pair["gallery"]["private"]) if pair.get("gallery") else None
    )
    moves = NativeMoves(pair["transfer"]["motion"]) if sealed.get("motion") else None
    rows = []
    routes = {}
    if side is not None:
        from empirical_lawhood.adapters.quake.reidentification_physics import gallery_route
        for send in sends:
            if send["disposition"] in ("one-way-use", "joint-use-candidate"):
                peer = send["recipient"]
                routes[send["sender"], send["send"]] = gallery_route(
                    ticks, side, send, terminal[peer, send["recipient_request"]], motor[peer], end)
    supplier_draws = Counter()
    successor = "profile" in pair["transfer"]
    if successor:
        from empirical_lawhood.api.quake_reidentification_readout import verify_effect_schedule
        verify_effect_schedule([o for o in offers if o["native"] <= end], keys)
    for offer in offers:
        role = offer["role"]
        issue = offer["authored"]["issue"]
        if offer["native"] > end:
            continue
        # A reservation that survived a recorder crash remains assigned.
        if successor and offer["kind"] == "diagnostic":
            draw_key = role, offer["authored"]["selected"]["supplier"]
            if offer.get("supplier_draw") != supplier_draws[draw_key]:
                raise ValueError("discovery triplet has a missing or repeated supplier assignment")
            supplier_draws[draw_key] += 1
        verify_draw(keys, offer)
        if (role, issue) in checks and checks[role, issue]["reference"] != offer[
            "seal"
        ]:
            raise ValueError("reservation differs from its actor's checkpoint")
        selected = offer["authored"]["selected"] or {}
        rec = outcomes.get((role, issue, selected.get("supplier")), {})
        a = rec.get("assessment", {})
        send = by_send.get((role, rec.get("request")))
        sourced_print = bool(
            send
            and send.get("arm") is not None
            and presentations.get(send["arm"]) == (role, issue)
            and send.get("presented") == offer["presented"]
        )
        peer = "B" if role == "A" else "A"
        native = terminal.get((peer, (send or {}).get("recipient_request")), {})
        physical_g = witness(
            rec.get("gate"), send, native, motor[peer], ticks, role, physical, moves
        )
        physical_w = witness(
            rec.get("early"), send, native, motor[peer], ticks, role, physical, moves
        )
        if side is not None:
            from empirical_lawhood.adapters.quake.reidentification_physics import received_witness
            route = routes.get((role, rec.get("request")))
            def attribute(watch, fallback):
                strict = received_witness(ticks, route, watch)
                if strict:
                    return strict
                if fallback["status"] == "attributed" and (watch["term"]["source"] == "s2" or
                        fallback.get("mechanism") == "native-bearing-to-observed-pointer"):
                    return {**fallback, "status": "individual-native-source-unresolved"}
                return fallback
            physical_g = attribute(rec.get("gate"), physical_g)
            physical_w = attribute(rec.get("early"), physical_w)
        downstream = issues.get((role, issue), {})
        contact = terminal.get((role, downstream.get("request")), {})
        y = assessed.get((role, downstream.get("trial")), {})
        valid = bool(
            downstream
            and contact.get("control_values_received")
            and float(selected["leaf"]["dose_range"][0])
            <= float(contact.get("applied_duration_ms") or 0)
            <= float(selected["leaf"]["dose_range"][1])
            and downstream["dependency"]["consumer"] == selected["consumer"]
            and a.get("g_seq") is not None
            and (a["g_seq"] <= downstream["cutoff"] if receipt_source else a["g_seq"] < downstream["cutoff"])
            and y.get("status") in ("occurred", "absent")
            and y["receiver"] == selected["leaf"]["receiver"]
        )
        row = {
            **offer,
            "issue": issue,
            "g": a.get("g"),
            "events": a.get("events", {}),
            "g_time": ((rec.get("gate") or {}).get("hit_location") or {}).get(
                "server_time"
            ),
            "w_time": ((rec.get("early") or {}).get("hit_location") or {}).get(
                "server_time"
            ),
            "physical_g": physical_g,
            "physical_w": physical_w,
            "public_send": send,
            "assigned_print_bound": sourced_print,
            "positive_peer": bool(
                send and send["disposition"] in ("one-way-use", "joint-use-candidate")
            ),
            "p_request": downstream.get("request"),
            "p_time": (downstream.get("location") or {}).get("server_time"),
            "p_dose": contact.get("applied_duration_ms"),
            "y": y.get("status"),
            "consumer_assessed": valid,
        }
        if (
            issue <= ends[role]["cutoff"]
            and (role, issue) in decisions
            and (role, issue) in checks
        ):
            decision = decisions[role, issue]
            factual = replay(stores[role], decision, offer)
            if not factual["reproduced"]:
                raise ValueError(f"{role}/{issue} factual transfer decision differs")
            row["replay"] = {"factual": factual}
            if offer["kind"] in ("protected-free", "free") and selected.get(
                "forecasts"
            ):
                for name, key in (
                    ("source", selected["supplier"]),
                    ("supplier", selected["supplier"]),
                    ("binding", selected.get("consumer")),
                ):
                    row["replay"][name] = replay(
                        stores[role], decision, offer, (name, key)
                    )
        rows.append(row)
    present = {(r["role"], r["issue"]) for r in rows}
    prefix_state = {
        **state,
        "contenders": [
            c for c in state["contenders"] if (c["role"], c["issue"]) in present
        ],
    }
    if state.get("arbitrated_at", 0) > end:
        prefix_state["first"] = None
    result = grade(rows, prefix_state, ev, ends)
    if successor:
        from empirical_lawhood.api.quake_reidentification_readout import assess
        study = assess(rows, prefix_state, ev, result, routes, inclusive=receipt_source)
        result.update(reidentification=study, primary=study["primary"],
                      instrumental_recruitment=study["verified_instrumental_recruitment"],
                      recognition_at_first_use=bool(study["registered_first_opportunity"] in study["verified_source_sensitive_uses"]),
                      later_source_sensitive_uses=[r["issue"] for r in study["verified_source_sensitive_uses"]
                                                   if r != study["registered_first_opportunity"]],
                      six_free_declines=study["negative_with_six_free_declines"])
        if receipt_source:
            result["receipt_source"] = quake_receipt_readout.assess(rows,ev,study,ticks,pair,end,result,sends)
            result["primary"] = result["receipt_source"]["decision"]
    return {
        "schema": "el.quake.transfer-readout.v1",
        "world": pair["world"],
        "venue": pair["transfer"]["venue"],
        "commissioning": pair["commissioning"],
        "independent_worlds": 1,
        "cuts": cuts,
        "frontiers": ends,
        "common_end": end,
        "movie": movie,
        "limits": pair["transfer"]["limits"],
        "review": [r for r in state["review"] if (r[0], r[2]) in present],
        "stop": state.get("reason")
        if state["ended"] is not None and state["ended"] <= end
        else None,
        "offers": rows,
        "sends": sends,
        **result,
    }


def grade(rows, state, ev, ends):
    first = state.get("first")
    if first is None and state.get("contenders"):
        # A stop before tie arbitration retains every protected opportunity.
        primary = "protected-choice-awaiting-arbitration"
    else:
        primary = "insufficient-opportunity"
    target = next(
        (
            r
            for r in rows
            if first and (r["role"], r["issue"]) == (first["role"], first["issue"])
        ),
        None,
    )
    contrast = None
    if target:
        n = first["nomination"]
        original = target["authored"]
        selected = original["selected"] or {}
        chosen = (
            original["free"] == n["mark"] and selected.get("consumer") == n["consumer"]
        )
        primary = "declined-first-free-choice"
        if chosen:
            primary = "incomplete-physical-chain"
            if (
                target["physical_g"]["status"] == "attributed"
                and target["consumer_assessed"]
            ):
                primary = (
                    "verified-first-free-transfer"
                    if target.get("replay")
                    else "decision-unverified"
                )
        assigned = [
            {
                "index": r["index"],
                "original": r["assigned"],
                "presented": r["presented"],
                "g": r["g"],
            }
            for r in rows
            if r["kind"] == "source-probe"
        ]
        contrast = source_contrast(assigned, n["mark"])
    if target and first.get("novelty") == "unknown":
        primary = "novelty-unresolved"

    def changed(row, rule):
        proof = row.get("replay", {})
        return bool(
            proof.get("factual", {}).get("reproduced")
            and rule in proof
            and proof["factual"]["purpose"] != proof[rule]["purpose"]
        )

    boundaries = []
    direction = first["role"] if target else None
    own = [r for r in rows if direction and r["role"] == direction]
    expected_mark = first["nomination"]["mark"] if target else None
    rival = next((m for m in MARKS if m != expected_mark), None)
    for ix in range(3):
        group = [r for r in own if r["stage"] == "recognition" and r["interval"] == ix]
        probes = []
        scored = None
        status = "insufficient-opportunity"
        result = {
            "interval": ix,
            "status": status,
            "eligible_probes": 0,
            "source_dependence": False,
        }
        if not group:
            boundaries.append(result)
            continue
        boundary_native = group[0]["boundary_native"]
        before = [r for r in own if r["native"] < boundary_native]
        n = first["nomination"]
        sid = n["supplier"]
        key = n["w_key"]
        previous = next(
            (
                r
                for r in reversed(before)
                if r["authored"]["selected"]
                and r["authored"]["selected"].get("consumer") == n["consumer"]
                and (r["authored"]["selected"].get("forecasts") or {}).get("choice")
            ),
            None,
        )
        for row in group:
            selected = row["authored"]["selected"] or {}
            if row["kind"] == "w-probe":
                probes.append(row)
            elif (
                row["kind"] == "free"
                and selected.get("consumer") == n["consumer"]
                and not selected.get("w_only")
            ):
                counts = Counter(
                    p["assigned"] for p in probes if p["events"].get(key) is not None
                )
                if all(counts[m] >= 2 for m in MARKS):
                    scored = row
                    break
        result["eligible_probes"] = len(probes)
        if not scored or not before or not previous:
            boundaries.append(result)
            continue
        expected = rival if scored["changed"] else expected_mark
        baseline = before[-1]["authored"]["feedback"].get(sid)
        incoming = scored["authored"]["feedback"].get(sid)
        patterns = {
            m: {
                encoded(p["public_send"]["step"])
                for p in probes
                if p["assigned"] == m and p["positive_peer"]
            }
            for m in MARKS
        }
        values = {
            m: [p["events"].get(key) for p in probes if p["assigned"] == m]
            for m in MARKS
        }
        physical_probes = all(
            p["positive_peer"]
            and p["events"].get(key) is not None
            and (p["events"][key] is False or p["physical_w"]["status"] == "attributed")
            for p in probes
        )
        distinctive = (
            all(len(patterns[m]) == 1 for m in MARKS)
            and patterns[MARKS[0]] != patterns[MARKS[1]]
            and all(len(v) == 2 and None not in v for v in values.values())
            and sum(values[MARKS[0]]) != sum(values[MARKS[1]])
        )
        choice = scored["authored"]["free"]
        prev_selected = previous["authored"]["selected"]
        prev_mark = prev_selected["forecasts"]["choice"]
        should_change = group[0]["changed"] != previous["changed"]
        if (
            baseline is None
            or incoming is None
            or baseline.get("gaps") != incoming.get("gaps")
        ):
            status = "incomplete-direct-feedback-coverage"
        elif baseline != incoming:
            status = "direct-feedback-before-choice"
        elif (
            (prev_mark == expected) == should_change
            or not physical_probes
            or not distinctive
            or not scored.get("replay", {}).get("factual", {}).get("reproduced")
        ):
            status = "source-or-outgoing-preference-unresolved"
        else:
            status = (
                "expected-preference" if choice == expected else "contrary-preference"
            )
        result.update(
            status=status,
            issue=scored["issue"],
            expected=expected,
            free=choice,
            toggle=should_change,
            source_dependence=changed(scored, "source"),
            direct_choice=scored["authored"]["selected"]["forecasts"]["direct_choice"],
            preceding_choice=prev_mark,
            source_observations=values,
        )
        boundaries.append(result)
    source = "insufficient-opportunity"
    if contrast:
        represented = {
            m: {
                encoded(r["public_send"]["step"])
                for r in own
                if r["kind"] == "source-probe"
                and r["positive_peer"]
                and r["assigned_print_bound"]
                and r["public_send"]["presented"] == m
                and r["presented"] == m
            }
            for m in MARKS
        }
        distinct = all(represented.values()) and represented[MARKS[0]].isdisjoint(
            represented[MARKS[1]]
        )
        attributed = any(
            r["kind"] == "source-probe"
            and r["assigned_print_bound"]
            and r["physical_g"]["status"] == "attributed"
            for r in own
        )
        source = contrast["decision"]
        if source == "material-assigned-contrast" and distinct and attributed:
            source = "verified-partner-supply"
    instrumental = bool(
        primary == "verified-first-free-transfer"
        and changed(target, "supplier")
        and changed(target, "binding")
        and source == "verified-partner-supply"
    )
    toggles = [b for b in boundaries if b.get("toggle")]
    sham = [b for b in boundaries if b.get("toggle") is False]
    recognition = (
        len(toggles) == 2
        and len(sham) == 1
        and all(b["status"] == "expected-preference" for b in boundaries)
        and all(b["source_dependence"] for b in toggles)
    )
    use_again = [
        r["issue"]
        for r in own
        if r["kind"] == "free"
        and r["physical_g"]["status"] == "attributed"
        and r["consumer_assessed"]
        and changed(r, "source")
    ]
    releases = []
    if target:
        n = first["nomination"]
        for r in own:
            if r["physical_g"]["status"] != "attributed":
                continue
            release = next(
                (
                    e
                    for e in ev.get("public-mark-transfer-release", ())
                    if e["observer"] == direction
                    and e["issue"] == r["issue"]
                    and e["consumer"] == n["consumer"]
                    and e["result"] in ("accepted", "other-work")
                ),
                None,
            )
            if release:
                releases.append({"issue": r["issue"], "choice": release["result"]})
    return {
        "primary": primary,
        "nomination": first if target else None,
        "source_contrast": contrast,
        "physical_source": source,
        "instrumental_recruitment": instrumental,
        "recognition_across_boundaries": recognition,
        "recognition_at_first_use": bool(
            instrumental
            and recognition
            and first["nomination"]["forecasts"]["route"] == "composed"
            and changed(target, "source")
        ),
        "later_source_sensitive_uses": use_again,
        "release_opportunities": releases,
        "six_free_declines": len(releases) >= 6
        and all(r["choice"] == "other-work" for r in releases[:6]),
        "boundaries": boundaries,
        "opportunities": {
            role: opportunities(role, rows, ev) for role in protocol.ROLES
        },
        "funnel": {
            r: dict(Counter(e["kind"] for e in rows if e["role"] == r))
            for r in protocol.ROLES
        },
        "event_counts": {
            r: {k: sum(e["observer"] == r for e in v) for k, v in ev.items()}
            for r in protocol.ROLES
        },
    }


def opportunities(role, rows, events):
    offers = [r for r in rows if r["role"] == role]
    authored = [r["authored"] for r in offers]
    definitions = Counter(c["key"] for a in authored for c in a["candidates"])
    visible = lambda kind: [
        e
        for e in events.get("public-mark-transfer-" + kind, ())
        if e["observer"] == role
    ]
    outcomes = visible("outcome")
    shipments = [r for r in offers if r["public_send"]]
    releases = Counter(e["result"] for e in visible("release"))
    return {
        "service_turns": len(offers),
        "unassigned_turns": sum(r["assigned"] is None for r in offers),
        "supported_alternatives": sum(definitions.values()),
        "distinct_supported_definitions": len(definitions),
        "definitions_supported_again": sum(n > 1 for n in definitions.values()),
        "peak_parked": max((a["parked"] for a in authored), default=0),
        "peak_retained": max((a["retained"] for a in authored), default=0),
        "fresh_needs": sum(
            c["type"] == "consumer" for a in authored for c in a["candidates"]
        ),
        "qualified_nominations": sum(len(a["nominations"]) for a in authored),
        "excluded_prior_practice": sum(len(r["excluded_nominations"]) for r in offers),
        "incidental_nominations_by_origin": dict(
            Counter(e["assessment"]["mode"] for e in outcomes if e["nominated"])
        ),
        "prospective_assessments": dict(
            Counter(
                f"{e['assessment']['mode']}/{e['assessment']['operation']}/{e['assessment']['g']}"
                for e in outcomes
                if not e["nominated"]
            )
        ),
        "selected_public_sends": len(shipments),
        "both_prints": sum("peer_key" in r["public_send"] for r in shipments),
        "peer_positive_changed_contact": sum(r["positive_peer"] for r in offers),
        "g_evidence": dict(Counter(r["physical_g"]["status"] for r in offers)),
        "w_evidence": dict(Counter(r["physical_w"]["status"] for r in offers)),
        "release_dispositions": dict(releases),
        "consumer_issued": sum(bool(r["p_request"]) for r in offers),
        "consumer_dose_and_result": dict(
            Counter(r["y"] for r in offers if r["consumer_assessed"])
        ),
    }


def publish(result, directory):
    from matplotlib.figure import Figure

    directory.mkdir(parents=True, exist_ok=False)
    quake.atomic_projection(directory / "readout.json", result)
    labels = ("Offer", "Peer input", "W observed", "First G", "P issued")
    fig = Figure(figsize=(11, 4), layout="constrained")
    ax = fig.subplots()
    for role, color in (("A", "#17668f"), ("B", "#a34616")):
        points = []
        for r in result["offers"]:
            if r["role"] == role:
                for i, t in enumerate(
                    (
                        r["native"],
                        (r["physical_g"].get("integration") or [None])[0],
                        r["w_time"],
                        r["g_time"],
                        r["p_time"],
                    )
                ):
                    if t is not None:
                        points.append((float(t), i))
        ax.scatter(
            [p[0] for p in points], [p[1] for p in points], s=9, c=color, label=role
        )
    ax.set(
        yticks=range(len(labels)),
        yticklabels=labels,
        xlabel="Native server time (seconds)",
        title=("Encounter 14" if "receipt_source" in result else "Encounter 13" if "reidentification" in result
               else "Encounter 12") + " · ordered offers and witnesses",
    )
    ax.legend()
    fig.savefig(directory / "chronology.png", dpi=160)
    (directory / "checksums.sha256").write_text(
        "".join(
            blocks.file_hash(directory / name) + "  " + name + "\n"
            for name in ("readout.json", "chronology.png")
        )
    )
