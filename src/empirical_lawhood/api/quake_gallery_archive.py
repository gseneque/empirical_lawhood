# SPDX-License-Identifier: MPL-2.0
"""Authenticate two independent recording prefixes, then replay single-cutoff choices."""

from bisect import bisect_right
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from empirical_lawhood.adapters.quake import (
    gallery_world as world,
    rolling_blocks as blocks,
)
from empirical_lawhood.adapters.quake.observations import contact_profile, control_menu
from empirical_lawhood.adapters.quake.public_marks import (
    PublicMarkPort,
    connect,
    digest,
    encoded,
)
from empirical_lawhood.adapters.quake.reel_demo import frames, guards
from empirical_lawhood.api import quake_encounter as quake
from empirical_lawhood.api.quake_gallery_readout import decision, join
from empirical_lawhood.methods.online_el import _canonical
from empirical_lawhood.methods.peer_forecasts import exchange_rows, forecast
from empirical_lawhood.methods.peer_response_igus import PeerResponseIGUS

TABLES = {
    "gallery_plan": "world",
    "gallery_state": "id",
    "gallery_offers": "issue",
    "gallery_donors": "first",
    "gallery_journal": "ordinal",
    "assignments": "arm",
    "users": "role",
}


def ledger_hashes(db):
    result = {}
    for table, order in TABLES.items():
        h = sha256()
        for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
            h.update((encoded(list(row)) + "\n").encode())
        result[table] = h.hexdigest()
    return result


def seal(pair, movies):
    g = pair["gallery"]
    db = connect(pair["database"])
    try:
        value = {
            "schema": "el.quake.gallery-closure.v1",
            "world": pair["world"],
            "native": blocks.file_hash(Path(pair["native"])),
            "configuration": blocks.file_hash(Path(pair["work"]) / "pair.json"),
            "commitments": g["commitments"],
            "movies": movies,
            "tables": ledger_hashes(db),
            "ticks": blocks.file_hash(Path(g["private"]) / "ticks.bin"),
            "tick_bytes": (Path(g["private"]) / "ticks.bin").stat().st_size,
        }
    finally:
        db.close()
    if value["tick_bytes"] % world.Ticks(g["private"]).size:
        raise ValueError("native gallery record ends during a tick")
    blocks.immutable(Path(pair["work"]) / "gallery-seal.json", blocks.document(value))
    return value


def _replay(store, opportunity, offer, clock, override=None, swapped=None):
    saved = store.read_ref(opportunity["predecision"])["actor"]
    if saved["last_input_sequence"] != offer["authored"]["issue"]:
        raise ValueError("wrong predecision state for a gallery offer")
    actor = PeerResponseIGUS(saved)
    if swapped is not None:
        case = actor.peer["case"]
        if not case or case["id"] != offer["authored"]["case"]:
            raise ValueError("the boundary replay lost its local inquiry")
        case["attempts"] = swapped
    captured = []

    def apply(actual, rows):
        captured.append((actual, rows))
        return offer["assigned"]

    actor.offer_port = apply
    actor.estimate_replay = override
    proposal = actor.propose(
        {
            "controls": control_menu(),
            "contact_profile": contact_profile(),
            "duration_ms": 64,
            "contact_available": opportunity["contact_available"],
            "peer_issue_monotonic_ns": clock,
        }
    )
    actual = ((proposal or {}).get("command") or {}).get("argument")
    if not captured:
        return False, None
    reproduced = (digest(proposal) if proposal else None) == opportunity[
        "proposal_sha256"
    ]
    reproduced = (
        reproduced
        and _canonical(captured[0][0]) == offer["authored"]
        and _canonical(captured[0][1]) == offer["attempts"]
    )
    return reproduced, actual


def readout(pair, configs, cutoffs=None):
    base = Path(pair["work"])
    sealed = json.loads((base / "gallery-seal.json").read_bytes())
    private = Path(pair["gallery"]["private"])
    ticks = world.Ticks(private)
    db = world.sealed_database(pair["database"])
    try:
        if (
            sealed["world"] != pair["world"]
            or ledger_hashes(db) != sealed["tables"]
            or sealed["native"] != blocks.file_hash(Path(pair["native"]))
            or sealed["configuration"] != blocks.file_hash(base / "pair.json")
            or blocks.file_hash(ticks.path) != sealed["ticks"]
            or sealed["tick_bytes"] != ticks.path.stat().st_size
        ):
            raise ValueError("gallery sidecar custody mismatch")
        keys = world.get_plan(db, pair["world"], pair["gallery"]["commitments"])
        plan = world.schedule(keys)
        assigned = [
            json.loads(r[0])
            for r in db.execute("SELECT row FROM gallery_offers ORDER BY issue")
        ]
        journal = [
            (kind, stamp, json.loads(raw))
            for kind, stamp, raw in db.execute(
                "SELECT kind,native,row FROM gallery_journal ORDER BY ordinal"
            )
        ]
        donor_rows = [
            json.loads(r[0])
            for r in db.execute("SELECT row FROM gallery_donors ORDER BY first")
        ]
    finally:
        db.close()
    cutoffs = cutoffs or {r: sealed["movies"][r]["blocks"] for r in world.ROLES}
    stores = {}
    events = defaultdict(list)
    opportunities = {}
    peer_decisions = {}
    cut = {}
    ends = {}
    seals = {}
    clocks = {}
    peer_clocks = {}
    markers = {}
    limits = {}
    with tempfile.TemporaryFile() as movie:
        for role in world.ROLES:
            store = quake._storage(configs[role])[3]
            stores[role] = store
            manifest = store.read("manifest.json")
            if (
                manifest["world_id"] != pair["world"]
                or manifest["inherited"]["public_mark_observer"]["role"] != role
                or manifest["gallery_commitments"] != pair["gallery"]["commitments"]
            ):
                raise ValueError("selected actor stream has another gallery binding")
            store.select_sealed_prefix(cutoffs[role])
            seals[role] = []
            end = 0
            last_checkpoint = None

            def accept(record):
                nonlocal last_checkpoint
                if "/checkpoints/" not in record[0]:
                    return
                cp = json.loads(record[1])["value"]
                if last_checkpoint is None or record[0] > last_checkpoint:
                    last_checkpoint = record[0]
                for e in cp.get("inquiry_evidence", ()):
                    if (
                        e["kind"] == "decision-opportunity"
                        and role == "A"
                        and e["disposition"] in ("contact", "observation", "hold")
                    ):
                        opportunities[e["cutoff"]] = e
                    if (
                        e["kind"] == "decision-opportunity"
                        and role == "B"
                        and e["disposition"] == "contact"
                    ):
                        peer_decisions[e["cutoff"]] = e
                    if e["kind"].startswith("public-mark-"):
                        events[e["kind"]].append(
                            {**e, "observer": role, "checkpoint": record[0]}
                        )
                        if (
                            e["kind"] == "public-mark-peer-decision-clock"
                            and role == "A"
                        ):
                            clocks[e["cutoff"]] = e["clock_ns"]
                        if (
                            e["kind"] == "public-mark-peer-decision-clock"
                            and role == "B"
                        ):
                            peer_clocks[e["cutoff"]] = e["clock_ns"]
                        loc = e.get("location") or {}
                        if loc.get("server_time") is not None and loc.get("identity"):
                            limits[role] = max(
                                limits.get(role, 0), float(loc["server_time"])
                            )
                            markers[role] = loc["identity"]

            movie.seek(0)
            for part in store.parts:
                ref = part.packed_identity
                if blocks.file_hash(part.packed) != ref["sha256"]:
                    raise ValueError("gallery observer block hash differs")
                with part.packed.open("rb") as f:
                    ledger, data, head = blocks.decode(f, accept)
                if (
                    ledger != ref["journal_sha256"]
                    or sha256(data).hexdigest() != ref["demo_sha256"]
                    or head["cut"]["start"] != end
                    or head["cut"]["end"] != end + len(data)
                ):
                    raise ValueError("gallery observer slice or journal differs")
                if role == "A":
                    movie.write(data)
                else:
                    common = max(0, min(len(data), ends["A"] - end))
                    if movie.read(common) != data[:common]:
                        raise ValueError("shared movie prefixes differ")
                end += len(data)
                seals[role].append([ref["block"], ref["sha256"]])
            ends[role] = end
            if last_checkpoint is not None:
                cut[role] = store.read(last_checkpoint)["actor"]["last_input_sequence"]
        common_bytes = min(ends.values())
        movie.truncate(common_bytes)
        movie.seek(0)
        movie_hash = sha256()
        while data := movie.read(1024 * 1024):
            movie_hash.update(data)
        movie.seek(0)
        last = {}
        movie_frontiers = {}
        for offset, ms, _, payload in frames(movie, sealed_prefix=True):
            for g in guards(payload, ms, offset):
                for role, identity in markers.items():
                    if (g.world, g.user) == (identity[0], identity[2]):
                        last[role] = float(g.server)
                        movie_frontiers[role] = g.record()
        end = min(
            [last.get(r, 0) for r in world.ROLES]
            + [limits.get(r, 0) for r in world.ROLES]
            + [t for kind, t, _ in journal if kind == "ended"]
        )
    # A journaled assignment can survive a crash before the corresponding
    # checkpoint. It remains assigned with an unknown outcome on this prefix.
    available = {
        e["cutoff"]: e["offer"]
        for e in events["public-mark-peer-assignment"]
        if e["observer"] == "A"
    }
    eligible = []
    for o in assigned:
        issue = o["authored"]["issue"]
        if issue > cut.get("A", 0) or o["native"] > end:
            continue
        if available.get(issue) is not None and _canonical(o) != available[issue]:
            raise ValueError(
                "investigator assignment differs from the author's checkpoint"
            )
        if o["eligible"]:
            expected = world.allocation(keys, o["stage"], o["period"], o["index"])
            if expected != (o["kind"], o["assigned"], o["drive"]) or o[
                "seal"
            ] != digest(
                [
                    o["authored"],
                    o["attempts"],
                    o["donor"],
                    o["stage"],
                    o["period"],
                    o["index"],
                ]
            ):
                raise ValueError("cold allocation does not reproduce")
            if o["stage"] == "regular":
                tick = ticks.rows(o["tick"], o["tick"])[0]
                a = tick["A"]
                fits = [
                    d
                    for d in donor_rows
                    if d["last"] < o["tick"]
                    and abs(d["height"] - a["height"]) <= 2
                    and abs(d["target"] - a["target"]) <= 2
                    and abs(d["speed"] - a["speed"]) <= 8
                ]
                if (
                    not fits
                    or fits[world.draw(keys, "donor", str(issue), len(fits))]
                    != o["donor"]
                ):
                    raise ValueError("cold donor choice does not reproduce")
        eligible.append(o)
    for kind, group in list(events.items()):
        events[kind] = [
            r
            for r in group
            if (r.get("location") or {}).get("server_time") is not None
            and float(r["location"]["server_time"]) <= end
        ]
    for proof in events["public-mark-replay"]:
        if proof["observer"] != "B":
            continue
        opportunity = peer_decisions.get(proof["cutoff"])
        if not opportunity:
            proof["factual_reproduced"] = False
            continue
        original = stores["B"].read_ref(opportunity["predecision"])
        segment = stores["B"].read_ref(original["primary_segment"])
        raw = next(
            (
                json.loads(e["raw_json"])
                for e in segment["events"]
                if e["sequence"] == opportunity["context_sequence"]
            ),
            None,
        )
        if not raw:
            proof["factual_reproduced"] = False
            continue
        context = {
            "controls": control_menu(),
            "contact_profile": contact_profile(),
            "duration_ms": 64,
            "contact_available": opportunity["contact_available"],
            "peer_issue_monotonic_ns": peer_clocks.get(proof["cutoff"]),
        }
        original_actor = PeerResponseIGUS(original["actor"])
        alternative = PeerResponseIGUS(original["actor"])
        alternative.allow_mark_associations = False
        factual = original_actor.propose(context)
        ablated = alternative.propose(context)
        actual = PublicMarkPort.contact(factual, raw)
        other = PublicMarkPort.contact(ablated, raw)
        proof["factual_reproduced"] = (
            digest(factual) == opportunity["proposal_sha256"]
            and actual == proof["factual_native_json"]
            and other == proof["ordinary_native_json"]
        )
        proof["contact_changed"] = actual != other
    rows = join(events, eligible, ticks)
    checked_donors = {}
    for row in rows:
        d = row.get("donor")
        if not d:
            continue
        if d["first"] not in checked_donors:
            trace = ticks.rows(d["first"], d["last"])
            if (
                digest([(r["time"], r["A"]["target"]) for r in trace]) != d["sha256"]
                or trace[-1]["time"] - trace[0]["time"] < 8
            ):
                raise ValueError("discovery trajectory failed reconstruction")
            checked_donors[d["first"]] = trace
        if row.get("drive") != "yoked" or not row["ack_tick"]:
            continue
        trace = checked_donors[d["first"]]
        samples = [t["time"] - trace[0]["time"] for t in trace]
        previous, ack = ticks.rows(row["ack_tick"] - 1, row["ack_tick"])
        base_target = previous["A"]["target"]
        start = ack["time"]
        window = [
            t
            for t in ticks.interval(start, min(end, start + 8))
            if start <= t["time"] < start + 8 and t["time"] <= end
        ]
        errors = []
        clipped = 0
        for t in window:
            i = max(0, bisect_right(samples, t["time"] - start) - 1)
            target = base_target + trace[i]["A"]["target"] - trace[0]["A"]["target"]
            clipped += abs(target) > 48
            errors.append(abs(t["A"]["target"] - max(-48, min(48, target))))
        row["playback"] = {
            "ticks": len(window),
            "clipped": clipped,
            "complete": end >= start + 8,
            "maximum_target_error": max(errors, default=None),
        }
        row["protocol_ok"] &= bool(
            window
            and end >= start + 8
            and max(errors) < 0.05
            and all(t["mode"] == 1 for t in window)
        )
    outcomes = {
        r["assessment"]["issue"]: r["assessment"]
        for r in events["public-mark-peer-outcome"]
        if r["observer"] == "A"
    }
    freezes = {
        record["period"]: record
        for kind, t, record in journal
        if kind == "boundary-start" and t <= end
    }
    lock = None
    for kind, t, record in journal:
        if t <= end and kind in ("discovery-lock", "validation-start"):
            lock = record["lock"]
    for r in rows:
        op = opportunities.get(r["issue"])
        if not op or r["issue"] not in available:
            r["factual_reproduced"] = False
            continue
        factual, actual = _replay(
            stores["A"], op, _canonical(r), clocks.get(r["issue"])
        )
        r.update(factual_reproduced=factual, actual_public_operation=actual)
        if factual and r["eligible"] and r["kind"] == "free":
            if r.get("frozen"):
                freeze = freezes[r["period"]]
                old = [outcomes[i] for i in freeze["frozen_issues"]]
                if digest(old) != freeze["frozen_digest"]:
                    raise ValueError("outgoing estimates lack boundary evidence")

                def frozen(c, stats):
                    return forecast(c["attempts"], stats["w"], outgoing=old)

                expected = forecast(
                    r["attempts"], r["authored"]["forecasts"]["w"], outgoing=old
                )
                if expected != r["frozen"]:
                    raise ValueError("frozen estimates failed cold reconstruction")
                _, altered = _replay(
                    stores["A"], op, _canonical(r), clocks.get(r["issue"]), frozen
                )
                r["frozen"] = {**expected, "choice": altered}
            if r.get("exchanged"):
                issues = [
                    v["issue"]
                    for v in rows
                    if v["eligible"]
                    and v["stage"] == "boundary"
                    and v["period"] == r["period"]
                    and v["kind"] == "probe"
                ]
                w = r["authored"]["forecasts"]["w"]
                swapped = exchange_rows(r["attempts"], w, issues)
                if swapped is None or forecast(swapped, w) != r["exchanged"]:
                    raise ValueError(
                        "held-floor W reassignment failed cold reconstruction"
                    )
                _, altered = _replay(
                    stores["A"],
                    op,
                    _canonical(r),
                    clocks.get(r["issue"]),
                    swapped=swapped,
                )
                r["exchanged"] = {**r["exchanged"], "choice": altered}
    result = decision(rows, lock, plan, ticks)
    comparison = []
    for r in rows:
        a = r["assessment"]
        f = r["authored"]["forecasts"]
        if a.get("late") is None or r["operation"] not in world.OPS or not f["w"]:
            continue
        from fractions import Fraction

        op = r["operation"]
        actual = int(a["late"])
        comparison.append(
            {
                "issue": r["issue"],
                "operation": op,
                "direct_error": float((Fraction(f["late"][op]) - actual) ** 2),
                "composed_error": float((Fraction(f["composed"][op]) - actual) ** 2),
                "landmark": a.get("landmark"),
            }
        )
    sequence = [r for r in rows if r["eligible"] and r["stage"] == "regular"]
    rules = []
    previous = None
    last_failure = None
    free_order = 0
    for r in sequence:
        if r["kind"] == "free":
            operation = r["operation"]
            rules.append(
                {
                    "issue": r["issue"],
                    "free_ordinal": free_order + 1,
                    "observed": operation,
                    "fixed_q": operation == "q",
                    "fixed_x": operation == "x",
                    "alternate_q_first": operation == ("q", "x")[free_order % 2],
                    "alternate_x_first": operation == ("x", "q")[free_order % 2],
                    "switch_after_failure": operation
                    == (
                        {"x": "q", "q": "x"}[last_failure] if last_failure else previous
                    ),
                }
            )
            free_order += 1
        if (
            r["operation"] in ("q", "x")
            and r["assessment"].get("confirmed")
            and r["g"] is not None
        ):
            previous = r["operation"]
            last_failure = previous if r["g"] is False else None
    discovery_end = min(
        [end] + [t for kind, t, _ in journal if kind == "validation-start"]
    )
    author_services = [
        e
        for e in events["public-mark-peer-service"]
        if e["observer"] == "A" and float(e["location"]["server_time"]) <= discovery_end
    ]
    review_turns = {64, 128, 256}
    if author_services:
        review_turns.add(max(e["turn"] for e in author_services))
    census = []
    for e in sorted(author_services, key=lambda e: e["turn"]):
        if e["turn"] not in review_turns:
            continue
        through = e["cutoff"]
        native = float(e["location"]["server_time"])
        seen = [r for r in rows if r["issue"] <= through and r["stage"] == "discovery"]
        in_support = {
            r["cutoff"]
            for r in events["public-mark-peer-in-support"]
            if r["observer"] == "A" and r["cutoff"] <= through
        }
        exercised = set()
        terminal = {
            r["request"]: r["native_receipt"]
            for r in events["public-mark-peer-native-terminal"]
            if r["observer"] == "B" and float(r["location"]["server_time"]) <= native
        }
        for r in events["public-mark-issued"]:
            if (
                r["observer"] == "B"
                and r["dependency"]["role"] == "recipient"
                and (terminal.get(r["request"], {}).get("applied_duration_ms") or 0) > 0
            ):
                exercised.add(digest(r["dependency"]["learned"]["step"]))
        census.append(
            {
                "service_turn": e["turn"],
                "A_cutoff": through,
                "native": native,
                "retained_procedures": e["retained"],
                "false_start_offers": len(seen),
                "assigned": sum(v["eligible"] for v in seen),
                "distinct_B_responses_applied": len(exercised),
                "in_support_decisions": len(in_support),
                "in_support_without_local_offer": len(
                    in_support - {v["issue"] for v in seen}
                ),
                "G_returns_delivered": sum(
                    v["g"] is True
                    and v["assessment"].get("end", through + 1) <= through
                    for v in seen
                ),
                "available_discovery_donors": sum(
                    ticks.rows(d["last"], d["last"])[0]["time"] <= native
                    for d in donor_rows
                ),
            }
        )
    result.update(
        offers=rows,
        keys=keys,
        assignment_plan=plan,
        seals=seals,
        individual_cutoffs=cut,
        issue_forecast_comparisons=comparison,
        simple_choice_comparisons=rules,
        movie_guard_frontiers=movie_frontiers,
        common_movie_bytes=common_bytes,
        common_movie_sha256=movie_hash.hexdigest(),
        common_native_end=end,
        reviews=[r for r in journal if r[1] <= end],
        discovery_opportunities=census,
        excluded_after_common_prefix=len(assigned) - len(eligible),
        assignments_outside_common_prefix=[
            {
                "issue": o["authored"]["issue"],
                "kind": o.get("kind"),
                "operation": o["assigned"],
                "drive": o.get("drive"),
                "native": o["native"],
            }
            for o in assigned
            if o["eligible"]
            and (o["authored"]["issue"] > cut.get("A", 0) or o["native"] > end)
        ],
    )
    return result


def publish(result, directory):
    from matplotlib.figure import Figure

    directory.mkdir(parents=True, exist_ok=False)
    quake.atomic_projection(directory / "readout.json", result)
    fig = Figure(figsize=(12, 5), layout="constrained")
    ax = fig.subplots()
    labels = (
        "Offered",
        "Free choice",
        "Probe",
        "Yoked drive",
        "B received",
        "B responded",
        "G observed",
        "P delivered",
        "Y occurred",
    )
    colors = {"q": "#286aa1", "x": "#bb5921", "quiet": "#337c50"}
    for r in result["offers"]:
        i = r["issue"]
        if not r["eligible"]:
            ax.scatter(i, 0, marker="|", color="0.82", s=16)
            continue
        op = r["operation"]
        color = colors.get(op, "0.45")
        outcomes = (
            True,
            r["kind"] == "free",
            r["kind"] == "probe",
            r["drive"] == "yoked",
            False,
            r["positive_b"],
            r["g"] is True,
            r["p_applied"],
            r["y"] == "occurred",
        )
        hits = [j for j, v in enumerate(outcomes) if v]
        ax.scatter([i] * len(hits), hits, color=color, s=12)
        if r["presented"]:
            ax.scatter(i, 4, color=colors[r["presented"]], marker="s", s=12)
        if r["g"] is None:
            ax.scatter(i, 6, marker="x", color="0.5", s=12)
        if r["y"] == "absent":
            ax.scatter(i, 8, marker="o", facecolors="none", edgecolors=color, s=12)
    for period in result.get("periods", []):
        if period["changed"]:
            for value, style in [
                ("adverse_available", "--"),
                ("alternative_available", ":"),
            ]:
                if period[value] is not None:
                    ax.axvline(period[value], color="0.35", ls=style, lw=0.8)
    ax.set(
        yticks=range(len(labels)),
        yticklabels=labels,
        xlabel="A’s ordinary history at issue or feedback (original sequence)",
        title="Encounter 11   ·   one shared gallery history",
    )
    from matplotlib.lines import Line2D

    ax.legend(
        handles=[
            Line2D([], [], linestyle="none", marker="o", color=c, label=n)
            for n, c in (
                ("q", "#286aa1"),
                ("x", "#bb5921"),
                ("quiet", "#337c50"),
                ("other", "0.45"),
            )
        ]
        + (
            [
                Line2D([], [], color="0.35", ls="--", label="Old mark absent"),
                Line2D([], [], color="0.35", ls=":", label="Alternative returned"),
            ]
            if result.get("periods")
            else []
        ),
        ncols=4,
    )
    fig.savefig(directory / "chronology.png", dpi=170)
