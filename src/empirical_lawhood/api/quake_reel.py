# SPDX-License-Identifier: MPL-2.0
"""Plan and publish investigator-authored films from authenticated Quake encounters."""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from empirical_lawhood.adapters.quake import rolling_blocks, rolling_export
from empirical_lawhood.adapters.quake.installation import bind_file, digest_file
from empirical_lawhood.adapters.quake.reel_demo import (
    MAX_INTERVAL_MS,
    interval_coverage,
    scan,
)
from empirical_lawhood.domains.quake.reel import FPS, PLAN, validate_recipe
from empirical_lawhood.storage.atomic_files import rename_noreplace
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from . import quake_encounter as encounter


class Unavailable(ValueError):
    """The selected original supplies no scientific alignment for this scene."""


def _json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(
            value, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False
        )
        stream.write("\n")


def _input(base, name):
    path = (base / name).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("select original files or a verified regular-file replica")
    return path.resolve(strict=True)


def _select(base, source):
    config = encounter._load(_input(base, source["config"]))
    access = config.copy()
    if "access_profile" in source:
        path = _input(base, source["access_profile"])
        profile = encounter._load(path)["value"]
        if profile["access_mode"] != "READ_ONLY":
            raise ValueError("relocated reel access requires a read-only profile")
        access.update(
            operator_profile=str(path),
            directory=str(
                Path(profile["external_root_locator"])
                / profile["artifact_namespace"]
                / config["encounter_id"]
            ),
            released_projection=None,
        )
    contract = (
        _input(base, source["root_contract"]) if "root_contract" in source else None
    )
    root, profile, _, store = encounter._storage(
        access, artifact_root_contract=contract
    )
    manifest = store.read("manifest.json")
    if json.loads(manifest["configuration_json"]) != config:
        raise ValueError(
            "selected encounter configuration differs from its original manifest"
        )
    demo = source["demo"]
    if "sealed_blocks" in demo:
        if "rolling_retention" not in config:
            raise ValueError("sealed prefixes require rolling recording")
        store.select_sealed_prefix(demo["sealed_blocks"])
    if "rolling_retention" in config and "path" in demo:
        raise ValueError("select sealed blocks or demo closure for a rolling encounter")
    return root, profile, store, manifest


def _movie(base, source, store, target):
    demo = source["demo"]
    if "path" in demo:
        path = _input(base, demo["path"])
        if digest_file(path) != demo["sha256"]:
            raise ValueError("native demo digest differs from the recipe")
        return path, {
            "sha256": demo["sha256"],
            "bytes": path.stat().st_size,
            "storage": "loose",
        }
    if not hasattr(store, "parts"):
        raise ValueError("loose encounters require a selected original MVD and digest")
    if "closed" in demo:
        receipt = rolling_export.restore_demo(store, target)
        return target, {
            "sha256": receipt["sha256"],
            "bytes": receipt["bytes"],
            "storage": "closed",
        }
    total = sha256()
    receipts = []
    with target.open("xb") as movie:
        for part, receipt in rolling_export.series(store):
            data = rolling_blocks.demo_only(part.packed, receipt)
            movie.write(data)
            total.update(data)
            receipts.append(
                {
                    "block": receipt["block"],
                    "sha256": receipt["sha256"],
                    "demo_sha256": receipt["demo_sha256"],
                    "cut": receipt["cut"],
                }
            )
    return target, {
        "sha256": total.hexdigest(),
        "bytes": target.stat().st_size,
        "storage": "sealed-prefix",
        "blocks": receipts,
    }


def _event(store, path, seq, expected=None, *, follow_cutoff=False):
    """Follow original predecessors if a checkpoint contained no new actor input."""
    for _ in range(256):
        if expected is None and not store.exists(path):
            raise Unavailable(f"no original segment at {path}")
        seg = store.read(path, expected_sha256=expected)
        for event in seg["events"]:
            if event["sequence"] == seq:
                raw = event["raw_json"]
                if sha256(raw.encode()).hexdigest() != event["payload_sha256"]:
                    raise ValueError("changed witness payload")
                return json.loads(raw, parse_float=Decimal), {
                    "primary": store.primary_reference(path, seg),
                    "sequence": seq,
                    "payload_sha256": event["payload_sha256"],
                    "continuity": event["continuity_generation"],
                    "gap_count": seg["gap_count"],
                    "infrastructure_exposure": event["infrastructure_exposure"],
                }
        if not follow_cutoff or (seg["events"] and seg["events"][0]["sequence"] <= seq):
            break
        parent = seg.get("previous_checkpoint")
        if not parent:
            break
        prior = store.read_ref(parent)
        path, expected = (
            prior["primary_segment"]["path"],
            prior["primary_segment"]["sha256"],
        )
    raise Unavailable(f"no original event at recorder sequence {seq}")


def _fixpoint(raw, event, kind):
    if raw.get("server_time") is None or not raw.get("world_instance"):
        raise Unavailable("original witness has no qualified native clock")
    return {
        **event,
        "role": kind,
        "server": str(raw["server_time"]),
        "identity": [
            raw["world_instance"],
            raw["world_generation"],
            raw["connection_generation"],
        ],
        "body": raw["body_generation"],
    }


def _outcomes(rows):
    return [
        {
            "collection": r["collection"],
            "record": r["record"],
            "id": r["record"]["id"],
            "status": r["record"].get("status"),
            "sequence": r["record"].get("source_input_sequence"),
            "requests": r["record"].get("related_requests", []),
            "checkpoint": r["checkpoint"],
        }
        for r in rows
    ]


def _at_cutoff(store, ref, seq):
    cp = store.read_ref(ref)
    primary = cp["primary_segment"]
    return _event(store, primary["path"], seq, primary["sha256"], follow_cutoff=True)


def _witness(store, manifest, ref):
    if "event" in ref:
        epoch, segment, seq = ref["event"]
        raw, event = _event(store, f"epochs/{epoch:08}/segments/{segment:06}.json", seq)
        return {"reference": ref, "clock": _fixpoint(raw, event, "recorded-event")}
    if "trial" in ref:
        path = (
            "inquiries/" + sha256(ref["trial"].encode()).hexdigest() + "/selection.json"
        )
        if not store.exists(path):
            raise Unavailable(f"no original selection for {ref['trial']}")
        trial = encounter._inquiry_from_store(
            store, manifest["encounter_id"], ref["trial"]
        )
        selected = trial["selection"]
        cp, seq = selected["actor_checkpoint"], trial["plan"]["cutoff_sequence"]
        raw, event = _at_cutoff(store, cp, seq)
        return {
            "reference": ref,
            "selection": store.primary_reference(path, selected),
            "cutoff": cp,
            "cutoff_sequence": seq,
            "outcomes": _outcomes(trial["outcomes"]),
            "clock": _fixpoint(raw, event, "selection-cutoff"),
        }
    name = ref["request"]
    path = "operations/" + sha256(name.encode()).hexdigest() + "/request.json"
    if not store.exists(path):
        raise Unavailable(f"no original request for {name}")
    operation = encounter._operation_from_store(store, name)
    original = operation["request"]
    if original["encounter_id"] != manifest["encounter_id"]:
        raise ValueError("operation belongs to a different encounter")
    cp, seq = original["actor_checkpoint"], original["information_cutoff_sequence"]
    result = {
        "reference": ref,
        "request": store.primary_reference(path, original),
        "origin": original["origin"],
        "cutoff": cp,
        "cutoff_sequence": seq,
        "outcomes": _outcomes(operation.get("scientific_outcomes", [])),
        "omitted_receipts": operation["omitted_receipt_count"],
        "omitted_outcomes": operation.get("omitted_outcome_count", 0),
    }
    receipts = []
    for receipt in operation["receipts"]:
        if "primary" not in receipt:
            continue
        raw, event = _event(
            store,
            receipt["primary"]["path"],
            receipt["event_sequence"],
            receipt["primary"]["sha256"],
        )
        terminal = {
            k: raw.get(k)
            for k in (
                "status",
                "requested_ms",
                "server_applied_ms",
                "first_integration_server_time",
                "last_integration_server_time",
                "reannouncement",
            )
        }
        receipts.append(
            {
                **{
                    k: str(v) if isinstance(v, Decimal) else v
                    for k, v in terminal.items()
                },
                **event,
            }
        )
        if "clock" not in result:
            result["clock"] = _fixpoint(raw, event, "ordered-terminal")
    if "clock" not in result:
        raw, event = _at_cutoff(store, cp, seq)
        result["clock"] = _fixpoint(raw, event, "request-cutoff")
    result["terminals"] = receipts
    return result


def _resolve_scene(scene, records, mapped, last_ms):
    for item in records:
        key = json.dumps(item["reference"], sort_keys=True)
        if key not in mapped:
            raise Unavailable(
                "no native marker brackets the selected scientific clock and body"
            )
        item["mapping"] = mapped[key]
    first_clock = records[0]["clock"]
    if any(
        item["clock"][k] != first_clock[k]
        for item in records
        for k in ("identity", "continuity")
    ):
        raise Unavailable(
            "witnesses cross a world, connection or recorder continuity boundary"
        )
    primary = Decimal(records[0]["mapping"]["demo_ms"])
    start = scene.get("start_ms")
    if start is None:
        start = int(primary) - scene["lead_ms"]
    end = Decimal(start) + Decimal(scene["frames"] - 1) * 1000 / FPS
    if start < 0 or end > last_ms or not start <= primary <= end:
        raise Unavailable(
            "first witness or requested frames fall outside the selected interval"
        )
    cues = []
    for cue in scene["cues"]:
        if "frame" in cue:
            frame = cue["frame"]
        else:
            stamp = (
                Decimal(records[cue["witness"]]["mapping"]["demo_ms"])
                if "witness" in cue
                else Decimal(cue["demo_ms"])
            )
            frame = int(
                ((stamp - start) * FPS / 1000).to_integral_value(
                    rounding="ROUND_CEILING"
                )
            )
        if not 0 <= frame < scene["frames"] or (cues and frame <= cues[-1]["frame"]):
            raise ValueError(f"unordered or out-of-range cue in {scene['id']}")
        cues.append(
            {
                "frame": frame,
                "text": cue["text"],
                "coordinate": {k: v for k, v in cue.items() if k != "text"},
            }
        )
    return {
        **scene,
        "start_ms": start,
        "evidence": records,
        "cues": cues,
        "status": "admitted",
    }


@contextmanager
def _resolve(recipe_bytes, base, scratch):
    recipe = validate_recipe(json.loads(recipe_bytes))
    chapters = [{**c, "scenes": []} for c in recipe["chapters"]]
    documents = []
    for doc in recipe["documents"]:
        actual = bind_file(_input(base, doc["path"]))
        if actual["sha256"] != doc["sha256"]:
            raise ValueError("scientific document differs from its selected digest")
        documents.append(actual)
    plan = {
        "schema": PLAN,
        "recipe_sha256": sha256(recipe_bytes).hexdigest(),
        "base": str(base),
        "title": recipe["title"],
        "documents": documents,
        "sources": {},
        "chapters": chapters,
    }
    paths, protected = {}, set()
    selections = {}
    for name, source in recipe["sources"].items():
        root, profile, store, manifest = _select(base, source)
        installation = json.loads(manifest["native_build_manifest_json"])
        configuration = json.loads(manifest["configuration_json"])
        protected.update(
            (
                Path(root),
                Path(profile.external_root_locator),
                Path(installation["game_directory"]),
                Path(configuration["directory"]),
                Path(configuration["operator_profile"]).parent,
            )
        )
        if "rolling_retention" in configuration:
            retention = configuration["rolling_retention"]
            protected.add(Path(retention["demo"]).parent)
            if retention.get("staging_directory"):
                protected.add(Path(retention["staging_directory"]))
        selections[name] = store, manifest, installation
    scratch = Path(scratch or tempfile.gettempdir()).absolute()
    if (
        ".." in scratch.parts
        or any(p.is_symlink() for p in (scratch, *scratch.parents))
        or any(scratch.is_relative_to(p) for p in protected)
    ):
        raise ValueError("select scratch outside source and encounter custody")
    with tempfile.TemporaryDirectory(dir=scratch, prefix="reel-input-") as work:
        for name, source in recipe["sources"].items():
            store, manifest, installation = selections[name]
            path, movie = _movie(base, source, store, Path(work) / (name + ".mvd"))
            paths[name] = path
            context = {
                k: manifest[k]
                for k in (
                    "source_revision",
                    "actor_id",
                    "world_id",
                    "encounter_id",
                    "dependence_root",
                    "native_build_manifest_sha256",
                )
            }
            info = {
                **context,
                **{k: source[k] for k in ("label", "map", "player", "slot")},
                "manifest": store.primary_reference("manifest.json", manifest),
                "demo": movie,
                "assets": {
                    k: installation["files"][k]["sha256"] for k in ("pak0", "pak1")
                },
            }
            geometry = installation["files"].get("gallery_map")
            if geometry and Path(geometry["path"]).name == source["map"] + ".bsp":
                info["map_asset"] = geometry
            cache, failures = {}, {}
            scenes = [
                s
                for c in recipe["chapters"]
                for s in c["scenes"]
                if s["source"] == name
            ]
            for scene in scenes:
                for ref in scene["evidence"]:
                    key = json.dumps(ref, sort_keys=True)
                    if key not in cache and key not in failures:
                        try:
                            cache[key] = _witness(store, manifest, ref)
                        except Unavailable as exc:
                            failures[key] = f"unavailable {ref}: {exc}"
            origin, last, mapped, _ = scan(
                path,
                {k: v["clock"] for k, v in cache.items()},
                prefix=movie["storage"] == "sealed-prefix",
            )
            plan["sources"][name] = {
                **info,
                "origin_seconds": origin,
                "last_complete_ms": last,
            }
            admitted = []
            for i, chapter in enumerate(recipe["chapters"]):
                for scene in chapter["scenes"]:
                    if scene["source"] != name:
                        continue
                    keys = [
                        json.dumps(ref, sort_keys=True) for ref in scene["evidence"]
                    ]
                    try:
                        if reason := next(
                            (failures[k] for k in keys if k in failures), None
                        ):
                            raise Unavailable(reason)
                        result = _resolve_scene(
                            scene, [dict(cache[k]) for k in keys], mapped, last
                        )
                    except Unavailable as exc:
                        result = {**scene, "status": "omitted", "reason": str(exc)}
                    chapters[i]["scenes"].append(result)
                    if result["status"] == "admitted":
                        admitted.append(result)
            limits = [
                (s["start_ms"], s["start_ms"] + Decimal(s["frames"] - 1) * 1000 / FPS)
                for s in admitted
            ]
            windows = [
                (lo - MAX_INTERVAL_MS, hi + MAX_INTERVAL_MS) for lo, hi in limits
            ]
            if windows:
                selected = scan(
                    path, {}, windows, prefix=movie["storage"] == "sealed-prefix"
                )[3]
                for j, scene in enumerate(admitted):
                    coverage = interval_coverage(
                        selected[j],
                        scene["evidence"][0]["clock"]["identity"],
                        *limits[j],
                    )
                    if coverage is None:
                        scene.update(
                            status="omitted",
                            reason="native guard coverage is discontinuous in the selected clip",
                        )
                    else:
                        scene["coverage"] = coverage
        for group, original in zip(chapters, recipe["chapters"], strict=True):
            order = {s["id"]: i for i, s in enumerate(original["scenes"])}
            group["scenes"].sort(key=lambda s: order[s["id"]])
        yield plan, paths, protected


@contextmanager
def _destination(path, protected):
    path = Path(path).absolute()
    if (
        ".." in path.parts
        or any(p.is_symlink() for p in (path, *path.parents))
        or any(path.is_relative_to(p) for p in protected)
    ):
        raise ValueError(
            "select a separate non-symlink output outside source and encounter custody"
        )
    if path.exists():
        raise FileExistsError(path)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".quake-reel-") as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir(mode=0o700)
        yield stage
        for file in stage.rglob("*"):
            if file.is_file():
                with file.open("rb") as stream:
                    os.fsync(stream.fileno())
        for directory in sorted(
            (p for p in stage.rglob("*") if p.is_dir()), reverse=True
        ):
            rolling_blocks.sync_directory(directory)
        rolling_blocks.sync_directory(stage)
        rename_noreplace(stage, path)
        rolling_blocks.sync_directory(path.parent)


def plan_reel(recipe, output, *, scratch=None):
    recipe = Path(recipe).resolve(strict=True)
    data = read_bounded_bytes(recipe, maximum_bytes=1 << 20)
    with _resolve(data, recipe.parent, scratch) as (plan, _, protected):
        with _destination(output, protected) as stage:
            (stage / "recipe.json").write_bytes(data)
            _json(stage / "plan.json", plan)
        scenes = [s for c in plan["chapters"] for s in c["scenes"]]
        return {
            "plan": str(Path(output).absolute()),
            "admitted": sum(s["status"] == "admitted" for s in scenes),
            "omitted": [s["id"] for s in scenes if s["status"] == "omitted"],
        }


def render_reel(plan_dir, playback, output, *, scratch=None):
    from empirical_lawhood.adapters.quake.reel_render import render, implementation

    running = implementation()
    directory = Path(plan_dir).resolve(strict=True)
    selected = encounter._load(directory / "plan.json", maximum=32 << 20)
    data = read_bounded_bytes(directory / "recipe.json", maximum_bytes=1 << 20)
    with _resolve(data, Path(selected["base"]), scratch) as (plan, paths, protected):
        if plan != selected:
            raise ValueError(
                "current evidence or recipe differs from the selected reel plan"
            )
        with _destination(output, protected | {directory}) as stage:
            (stage / "recipe.json").write_bytes(data)
            _json(stage / "plan.json", plan)
            result = render(plan, paths, Path(playback), stage, scratch)
            for key, path in paths.items():
                if digest_file(path) != plan["sources"][key]["demo"]["sha256"]:
                    raise ValueError("source movie changed during rendering")
            if running != implementation():
                raise ValueError("reel implementation changed during rendering")
            if (
                read_bounded_bytes(directory / "recipe.json", maximum_bytes=1 << 20)
                != data
                or encounter._load(directory / "plan.json", maximum=32 << 20)
                != selected
            ):
                raise ValueError("selected plan changed during rendering")
            for doc in plan["documents"]:
                if bind_file(Path(doc["path"])) != doc:
                    raise ValueError("scientific document changed during rendering")
            result["implementation"] = running
            result["plan_sha256"] = digest_file(stage / "plan.json")
            _json(stage / "manifest.json", result)
    return {
        "output": str(Path(output).absolute()),
        "frames": result["frames"],
        "sha256": result["movie_sha256"],
    }
