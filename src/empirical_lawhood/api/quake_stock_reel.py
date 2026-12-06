# SPDX-License-Identifier: MPL-2.0
"""Select readable, authenticated first-person scenes from the sealed E18 series."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from empirical_lawhood.adapters.quake import reel_demo, reel_render
from empirical_lawhood.adapters.quake.practice_custody import (
    atomic,
    digest,
    read,
    synced_dir,
)
from empirical_lawhood.api.quake_reel import _resolve_scene, Unavailable

QUESTIONS = {
    "coop": "Can one player give another a ride?",
    "ffa": "Can a player arrive before the armor comes back?",
    "tdm": "Can a teammate’s message change the next move?",
}
OBS = {
    "ordinary": "Watch where the player moves. Each movement came from a choice recorded before it happened.",
    "own-test": "The player tried an earlier movement again. The recorded duration matched its earlier test.",
    "item-change": "Armor disappeared or returned nearby. The change reached this player’s game.",
    "heard": "A teammate’s letter reached this player. The next movement is on screen.",
    "first-ride": "Earlier in the same game, the player whose view you see was the passenger.",
    "ride": "Someone else pressed the button. Watch the floor carry this player.",
    "ride-test": "After a ride supplied by the other player, this player repeated an earlier measurement.",
    "newcomer-test": "The newcomer used a ride supplied by the former passenger to repeat an earlier measurement.",
    "timed-approach": "A rival took the armor. This player moved closer before it returned.",
    "report-choice": "The teammate’s letter changed this choice before the player reached the site.",
    "armor-test": "After collecting armor, this player repeated an earlier measurement at the original duration.",
}
MOVES = {
    "forward": "moves forward",
    "back": "backs up",
    "left": "steps left",
    "right": "steps right",
    "veer-left": "turns left while moving",
    "veer-right": "turns right while moving",
    "jump": "tries a jump",
    "still": "holds still",
    "contact": "uses the action button",
}


def unpack(room, name, out):
    e = read(room / "seal.json")["files"][name]
    stored = room / e["stored"]
    if digest(stored) != e["stored_sha256"]:
        raise ValueError(f"Changed sealed file {stored}")
    with out.open("wb") as f:
        subprocess.run(["zstd", "-qdc", stored], stdout=f, check=True)
    if out.stat().st_size != e["bytes"] or digest(out) != e["sha256"]:
        raise ValueError(f"Original-byte readback differs at {room}/{name}")
    return e


def edit(mode, worlds, archive, work, cfg, plan, paths, secondary=False, suffix=""):
    counts = plan["census"]["by_mode"].get(mode, {})
    strong = sum(
        counts.get(k, 0)
        for k in (
            {
                "coop": ["succession_chain"],
                "ffa": ["completed_timed"],
                "tdm": ["completed_live", "completed_other"],
            }[mode]
        )
    )
    candidates = sorted(
        (
            (w, c)
            for w in worlds
            for c in w.get("candidates", [])
            if w.get("mode") == mode and (not secondary or c["tier"] < 3)
        ),
        key=lambda x: (-x[1]["tier"], -min(x[1]["delta"], 72), x[0]["tag"], x[1]["id"]),
    )
    frames = 210
    maps = {}
    for w, c in candidates:
        tag = w["tag"]
        seal = archive / "worlds" / tag / "seal.json"
        if digest(seal) != plan["world_seals"][tag]:
            raise ValueError("Changed world seal for footage")
        if tag not in maps:
            demo = work / (tag + ".mvd")
            e = unpack(seal.parent, "original.mvd", demo)
            targets = {
                json.dumps({"choice": a["id"]}, sort_keys=True): dict(
                    identity=a["identity"],
                    body=a["body"],
                    server=str(a["server"]),
                    continuity=1,
                )
                for u, a in candidates
                if u["tag"] == tag
            }
            origin, end, mapped, _ = reel_demo.scan(demo, targets)
            windows = {
                key: (
                    max(0, int(float(hit["demo_ms"])) - 1900) - 180,
                    max(0, int(float(hit["demo_ms"])) - 1900)
                    + (frames - 1) * 1000 / 30
                    + 180,
                )
                for key, hit in mapped.items()
            }
            guards = (
                reel_demo.scan(demo, {}, list(windows.values()))[3] if windows else {}
            )
            maps[tag] = (
                demo,
                e,
                origin,
                end,
                mapped,
                {key: guards[i] for i, key in enumerate(windows)},
            )
        demo, e, origin, end, mapped, guards = maps[tag]
        ref = {"choice": c["id"]}
        key = json.dumps(ref, sort_keys=True)
        if key not in mapped:
            continue
        moment = float(mapped[key]["demo_ms"])
        gs = guards[key]
        identity = c["identity"]
        for length, lead in ((210, 1900), (150, 1350), (100, 900), (72, 600)):
            lo = max(0, int(moment) - lead)
            hi = lo + (length - 1) * 1000 / 30
            if hi > end:
                continue
            coverage = reel_demo.interval_coverage(gs, identity, lo, hi)
            # A displayed frame may be 34 ms off the edit grid and its guard up to 120 ms away.
            if coverage and all(
                g.body == c["body"]
                for g in gs
                if list(g.identity) == identity and lo - 160 <= g.ms <= hi + 160
            ):
                break
        else:
            continue
        match = next(
            (
                g
                for g in gs
                if list(g.identity) == identity
                and g.body == c["body"]
                and g.request == c["request"]
                and -1e-7 <= float(g.server) - c["server"] <= 0.125
            ),
            None,
        )
        if not match:
            continue
        name = mode + (suffix or ("-comparison" if secondary else ""))
        label = (
            "After hearing the letter"
            if c["detail"] == "heard"
            else "At the marked moment"
        )
        action = f"{c['person']} {MOVES.get(c['act'], 'acts')}."
        prefix = "Commissioning" if cfg["disposable"] else "Encounter 18"
        source = dict(
            label=f"{prefix} · {tag.split('-')[0]} · {c['person']}",
            map="e1m1" if mode == "coop" else "dm6",
            player="EL-" + c["role"],
            slot=c["slot"],
            userid=c["userid"],
            origin_seconds=str(origin),
            assets={f"pak{i}": plan["asset_hashes"][f"pak{i}"] for i in (0, 1)},
            demo=dict(storage="loose", sha256=e["sha256"], bytes=e["bytes"]),
            world=tag,
            seal=digest(seal),
        )
        record = dict(
            reference=ref,
            clock=dict(
                identity=identity, body=c["body"], server=str(c["server"]), continuity=1
            ),
            request=c["request"],
            original_guard=match.record(),
            choice=c,
            source_result="recorded.json",
        )
        scene = dict(
            id=name,
            source=name,
            title=label,
            observation=OBS[c["detail"]],
            start_ms=lo,
            frames=length,
            cues=[
                dict(
                    frame=0,
                    text=f"You are looking through player {c['person']}’s eyes.",
                ),
                dict(witness=0, text=action),
            ],
        )
        try:
            scene = _resolve_scene(scene, [record], mapped, end)
        except Unavailable:
            continue
        scene["coverage"] = coverage
        if mode == "coop":
            presses = counts.get("vertical_presses", 0)
            rides = counts.get("other_supplied_ride", 0)
            finding = f"The lift buttons were pressed {presses} times. We could trace {rides} rides to the other player."
        elif mode == "ffa":
            takes = counts.get("armor_takes", 0)
            resets = counts.get("prospective_rival_reset", 0)
            finding = f"Armor was taken {takes} times. On {resets} occasions a player used a rival’s pickup to time its return."
        else:
            delivered = counts.get("received_live", 0)
            other = counts.get("received_other", 0)
            finding = f"Of the messages in the comparison, {delivered} carried the current choice and {other} carried an earlier one."
        if strong:
            finding += f" The full sequence occurred {strong} time{'s' if strong != 1 else ''}."
        if c["detail"] == "ordinary":
            scene["observation"] = (
                f"{c['person']} {MOVES.get(c['act'], 'acts')}. Its position changed by {c['delta']:g} game units during the measurement."
            )
        scope = (
            "This short equipment check uses fresh players. Scientific counts start in a separate series."
            if cfg["disposable"]
            else {
                "coop": "A floor can also return by itself. The server tells us who pressed a button.",
                "ffa": "A player on a fixed route can also arrive on time. The record compares the same choice without the earlier timing.",
                "tdm": "Some letters came from earlier occasions. The records say which letter actually arrived.",
            }[mode]
        )
        if c.get("earlier") and not secondary:
            if not edit(
                mode,
                [dict(w, candidates=[c["earlier"]])],
                archive,
                work,
                cfg,
                plan,
                paths,
                secondary=True,
                suffix="-earlier",
            ):
                plan["omitted"].append(
                    dict(
                        mode=mode,
                        reason="The earlier part of this sequence lacked continuous footage.",
                    )
                )
        plan["sources"][name] = source
        plan["chapters"].append(
            dict(question=QUESTIONS[mode], finding=finding, scope=scope, scenes=[scene])
        )
        paths[name] = demo
        return True
    return False


def publish(root, cfg):
    archive = Path(cfg["archive"])
    dst = archive / "reel"
    seal = read(archive / "series-seal.json")
    if (
        digest(archive / "readout.json") != seal["readout"]
        or digest(archive / "series-seal.json") != read(root / "complete.json")["seal"]
    ):
        raise ValueError("Changed scientific series")
    if dst.exists():
        manifest = read(dst / "manifest.json")
        if manifest["series"] != digest(archive / "series-seal.json") or any(
            digest(dst / k) != v for k, v in manifest["members"].items()
        ):
            raise ValueError("Published reel differs from its bound sources")
        print("E18 reel", dst, flush=True)
        return
    census = read(archive / "readout.json")
    worlds = []
    for tag, h in seal["worlds"].items():
        room = archive / "worlds" / tag
        if digest(room / "seal.json") != h:
            raise ValueError(f"Changed seal {tag}")
        manifest = read(room / "seal.json")
        if not manifest["interrupted"]:
            p = archive / "results" / (tag + ".json")
            if digest(p) != manifest["files"]["recorded.json"]["sha256"]:
                raise ValueError(f"Changed result {tag}")
            worlds.append(read(p))
    assets = read(Path(cfg["native"]) / "manifest.json")["files"]
    plan = dict(
        title="Three questions inside Quake",
        sources={},
        chapters=[],
        omitted=[],
        world_seals=seal["worlds"],
        census={k: v for k, v in census.items() if k != "worlds"},
        asset_hashes={f"pak{i}": assets[f"game/id1/pak{i}.pak"] for i in (0, 1)},
    )
    paths = {}
    scratch = next(
        (
            p
            for p in (Path("/dev/shm"), Path("/run/user") / str(os.getuid()), root)
            if p.is_dir()
            and os.access(p, os.W_OK)
            and shutil.disk_usage(p).free >= 512 * 1024**2
        ),
        root,
    )
    with (
        tempfile.TemporaryDirectory(prefix="e18-media-", dir=scratch) as tmp,
        tempfile.TemporaryDirectory(prefix=".e18-publish-", dir=archive) as stage,
    ):
        work, stage = Path(tmp), Path(stage)
        for mode in QUESTIONS:
            if not edit(mode, worlds, archive, work, cfg, plan, paths):
                plan["omitted"].append(
                    dict(
                        mode=mode,
                        reason="No continuous authenticated first-person interval.",
                    )
                )
            elif (
                plan["chapters"][-1]["scenes"][0]["evidence"][0]["choice"]["tier"] >= 4
            ):
                edit(mode, worlds, archive, work, cfg, plan, paths, secondary=True)
        atomic(stage / "plan.json", plan)
        result = dict(cuts=[], status="no authenticated footage")
        if paths:
            result = reel_render.render(plan, paths, Path(cfg["playback"]), stage, work)
            result["implementation"] = reel_render.implementation()
            for chapter in plan["chapters"]:
                sc = chapter["scenes"][0]
                body = sc["evidence"][0]["clock"]["body"]
                with (stage / "traces" / (sc["id"] + ".jsonl")).open() as f:
                    if any(json.loads(line)["native"]["body"] != body for line in f):
                        raise ValueError("Embodiment changed inside footage")
        transcript = []
        for chapter in plan["chapters"]:
            for scene in chapter["scenes"]:
                transcript.extend(
                    [
                        chapter["question"],
                        chapter["finding"],
                        scene["observation"],
                        chapter["scope"],
                        "",
                    ]
                )
        transcript.extend(f"{r['mode']} · {r['reason']}" for r in plan["omitted"])
        (stage / "transcript.txt").write_text("\n".join(transcript) + "\n")
        result["editor_release"] = cfg.get("binding_sha256")
        result["series"] = digest(archive / "series-seal.json")
        result["members"] = {
            str(p.relative_to(stage)): digest(p)
            for p in stage.rglob("*")
            if p.is_file()
        }
        atomic(stage / "manifest.json", result)
        stage.rename(dst)
        synced_dir(archive)
    print("E18 reel", dst, flush=True)
