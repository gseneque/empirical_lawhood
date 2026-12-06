# SPDX-License-Identifier: MPL-2.0
"""Recover physical acceptance witnesses from the disposable recorded native room."""

from bisect import bisect_right
import json
from math import dist

from empirical_lawhood.adapters.quake import (
    gallery_world as world,
    rolling_blocks as blocks,
)
from empirical_lawhood.adapters.quake.observations import situated_records
from empirical_lawhood.api import quake_encounter as quake


def verify(directory):
    pair = quake._load(directory / "pair.json")
    if not pair["commissioning"] or not pair["disposable"]:
        raise ValueError("native commissioning requires a disposable world")
    movies = quake._load(directory / "shared-demo.json")
    sealed = quake._load(directory / "gallery-seal.json")
    ticks = world.Ticks(pair["gallery"]["private"])
    if (
        movies["A"]["sha256"] != movies["B"]["sha256"]
        or sealed["movies"] != movies
        or sealed["world"] != pair["world"]
        or sealed["ticks"] != blocks.file_hash(ticks.path)
    ):
        raise ValueError("disposable native clocks are unbound")
    rows = ticks.rows(1, ticks.count())
    if any(r["tick"] != i for i, r in enumerate(rows, 1)):
        raise ValueError("disposable gallery tick loss")
    times = [r["time"] for r in rows]
    subject = {}
    fixtures = {}
    for role, other in (("A", "B"), ("B", "A")):
        positive = []
        follow = 0
        lagged = 0
        for left, right in zip(rows, rows[1:]):
            a, b = left[role], right[role]
            if not a["player"] or not b["player"] or left["mode"] or right["mode"]:
                continue
            if abs(a["command"]) > 96.001 or abs(a["height"]) > 48.25:
                raise ValueError("gallery travel exceeded its agreed limit")
            j = bisect_right(times, right["time"] - 0.75) - 1
            if j >= 0:
                src = rows[j][other]["bearing"]
                sign = 1 if right[other]["tip"][0] < 0 else -1
                expected = (sign * (src[0] + src[1]) + src[2]) * 48 / (3**0.5)
                lagged += abs(expected - b["delayed"]) < 0.02
            delta = b["height"] - a["height"]
            if (
                abs(delta) > 0.02
                and a["ground"] == a["brush"]
                and b["ground"] == b["brush"]
                and a["onground"]
                and b["onground"]
            ):
                if abs(delta - (b["position"][2] - a["position"][2])) < 0.25:
                    positive.append(right["tick"])
            pivot = -128 if a["tip"][0] < 0 else 128
            pred = (
                pivot + 32 * a["bearing"][0],
                32 * a["bearing"][1],
                112 + 32 * a["bearing"][2],
            )
            follow += dist(pred, b["tip"]) < 0.002
        if not positive or not follow or not lagged:
            raise ValueError(
                f"missing actual bearing, lag or carried-body witness for {role}"
            )
        subject[role] = {
            "carry_ticks": len(positive),
            "example_tick": positive[0],
            "next_pointer_ticks": follow,
            "lag_checks": lagged,
        }
    held = [r for r in rows if r["mode"] == 2]
    yoked = [r for r in rows if r["mode"] == 1]
    if not held or not yoked:
        raise ValueError("no held or yoked native fixture")

    def travel(series, role, field):
        values = [r[role][field] for r in series]
        return max(values) - min(values)

    if (
        travel(held, "A", "height") > 0.25
        or max(dist(r["B"]["tip"], held[0]["B"]["tip"]) for r in held) <= 1
        or travel(yoked, "A", "height") <= 1
        or max(dist(r["B"]["bearing"], yoked[0]["B"]["bearing"]) for r in yoked) > 0.002
        or rows[-1]["mode"] != 0
    ):
        raise ValueError("held pointer, quiet playback or restoration failed")
    for role, other in (("A", "B"), ("B", "A")):
        config = quake._load(pair["observers"][role])
        store = quake._storage(config)[3]
        cursor = store.cursor()
        if not cursor:
            raise ValueError(f"missing terminal checkpoint at {role}")
        report = json.loads(
            store.read(f"epochs/{cursor[1]['epoch']:08}/run-report.json")["report_json"]
        )
        if report["status"] != "PASS" or report["pending_effects"]:
            raise ValueError(f"ordinary contact fixture incomplete at {role}")
        quake._verify_commissioning_profile(
            store, report, quake.PUBLIC_PROFILE, gallery=True
        )
        tracked = {}
        frontiers = set()
        identities = {}

        def accept(record):
            if "/segments/" not in record[0]:
                return
            for event in json.loads(record[1])["value"]["events"]:
                if event.get("kind") != "ordinary-player-input" or event.get(
                    "infrastructure_exposure"
                ):
                    continue
                m = json.loads(event["raw_json"])
                scope = (
                    m.get("bridge_instance"),
                    m.get("world_instance"),
                    m.get("connection_generation"),
                )
                if m.get("channel") == "ordinary_server_packet" and m.get(
                    "ordinary_own_userid"
                ):
                    if m.get("ordinary_own_name") != "EL-" + role:
                        raise ValueError(
                            f"unexpected ordinary client identity at {role}"
                        )
                    identities[scope] = (m["ordinary_own_slot"], m["sequence"])
                identity = identities.get(scope)
                scene = m.get("ordinary_scene", {})
                if (
                    not scene.get("entities_complete")
                    or m.get("server_time") is None
                    or not identity
                    or identity[1] >= m["sequence"]
                ):
                    continue
                i = bisect_right(times, float(m["server_time"])) - 1
                if i < 0:
                    continue
                r = rows[i]
                if identity[0] != r[role]["player"] - 1:
                    continue
                entities = next(
                    (
                        record
                        for record in situated_records(m)
                        if record["id"] == "r2" and record["available"]
                    ),
                    None,
                )
                for raw in entities["value"] if entities else ():
                    if raw[0] == r[other]["pointer"]:
                        frontiers.add(m["sequence"])
                        if r["mode"] == 2:
                            tracked[tuple(raw[1:4])] = event["sequence"]

        store.catalogue()
        for part in store.parts:
            with part.packed.open("rb") as f:
                blocks.decode(f, accept)
        if len(frontiers) < 2 or (role == "A" and len(tracked) < 2):
            raise ValueError(f"ordinary pointer resolution failed for {role}")
        fixtures[role] = {
            "pointer_messages": len(frontiers),
            "held_coordinates": len(tracked),
            "held_examples": list(tracked.values())[:2],
            "peak_batch": report["peak_batch_events"],
            "peak_delivery_age_ns": report["peak_state_delivery_age_ns"],
            "ordinary_intake_queue": report.get("ordinary_intake_queue"),
            "gaps": report.get("gap_count", 0),
        }
    db = world.sealed_database(pair["database"])
    try:
        matched = any(
            json.loads(r[0]).get("matched")
            for r in db.execute(
                "SELECT row FROM gallery_journal WHERE kind='fixture-donor'"
            )
        )
    finally:
        db.close()
    if not matched:
        raise ValueError(
            "playback lacked an independently matched eight-second native donor"
        )
    return {
        "world": pair["world"],
        "native_sha256": sealed["native"],
        "movie_sha256": movies["A"]["sha256"],
        "tick_sha256": sealed["ticks"],
        "carry": subject,
        "ordinary": fixtures,
        "held_ticks": len(held),
        "yoked_ticks": len(yoked),
    }
