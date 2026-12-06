# SPDX-License-Identifier: MPL-2.0
"""Editorial input for a read-only Quake reel. All edit times use MVD milliseconds."""

from __future__ import annotations

import re

RECIPE = "el.quake.reel-recipe.v1"
PLAN = "el.quake.reel-plan.v1"
FPS = 30
MAX_SCENES = 64


def fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set(
        required
    ) | set(optional):
        raise ValueError(f"expected fields {required}, optional {optional}")


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"expected an integer between {low} and {high}")
    return value


def label(value, limit):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or not value.isprintable()
    ):
        raise ValueError(f"expected display text of at most {limit} characters")


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", value
    ):
        raise ValueError("invalid reel identifier")


def digest(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value):
        raise ValueError("expected a SHA-256 digest")


def bounded_list(items, low, high):
    if not isinstance(items, list) or not low <= len(items) <= high:
        raise ValueError(f"expected {low} to {high} entries")
    return items


def validate_recipe(recipe):
    fields(recipe, ("schema", "title", "sources", "documents", "chapters"))
    if recipe["schema"] != RECIPE:
        raise ValueError("unsupported reel recipe version")
    label(recipe["title"], 120)
    sources = recipe["sources"]
    if not isinstance(sources, dict) or not 1 <= len(sources) <= 8:
        raise ValueError("select one to eight source encounters")
    for key, source in sources.items():
        identifier(key)
        fields(
            source,
            ("config", "demo", "label", "map", "player", "slot"),
            ("access_profile", "root_contract"),
        )
        label(source["label"], 40)
        label(source["player"], 32)
        identifier(source["map"])
        integer(source["slot"], 0, 31)
        for path in ("config", "access_profile", "root_contract"):
            if path in source:
                label(source[path], 4096)
        demo = source["demo"]
        if not isinstance(demo, dict):
            raise ValueError("expected a demo selection")
        if "path" in demo:
            fields(demo, ("path", "sha256"))
            label(demo["path"], 4096)
            digest(demo["sha256"])
        elif "sealed_blocks" in demo:
            fields(demo, ("sealed_blocks",))
            integer(demo["sealed_blocks"], 1, 100000)
        elif demo.keys() != {"closed"} or demo["closed"] is not True:
            raise ValueError("select a pinned MVD, closed demo or sealed block prefix")
    for doc in bounded_list(recipe["documents"], 0, 32):
        fields(doc, ("path", "sha256"))
        label(doc["path"], 4096)
        digest(doc["sha256"])
    ids = set()
    for group in bounded_list(recipe["chapters"], 1, 32):
        fields(group, ("question", "finding", "scope", "scenes"))
        for k, size in (("question", 200), ("finding", 520), ("scope", 330)):
            label(group[k], size)
        for scene in bounded_list(group["scenes"], 1, MAX_SCENES):
            fields(
                scene,
                ("id", "source", "title", "observation", "evidence", "frames", "cues"),
                ("start_ms", "lead_ms"),
            )
            key = scene["id"]
            identifier(key)
            identifier(scene["source"])
            if key in ids or scene["source"] not in sources:
                raise ValueError("duplicate scene or unknown encounter source")
            ids.add(key)
            if len(ids) > MAX_SCENES:
                raise ValueError("too many reel scenes")
            label(scene["title"], 100)
            label(scene["observation"], 450)
            integer(scene["frames"], 1, 1800)
            if ("start_ms" in scene) == ("lead_ms" in scene):
                raise ValueError(
                    "select one MVD start or a lead before the first witness"
                )
            integer(scene.get("start_ms", scene.get("lead_ms")), 0, 2**52)
            for ref in bounded_list(scene["evidence"], 1, 32):
                if not isinstance(ref, dict):
                    raise ValueError("expected a witness reference")
                if set(ref) == {"event"}:
                    coords = bounded_list(ref["event"], 3, 3)
                    for n in coords:
                        integer(n, 1, 2**53)
                elif len(ref) == 1 and next(iter(ref)) in ("trial", "request"):
                    identifier(next(iter(ref.values())))
                else:
                    raise ValueError(
                        "select a trial, request or original [epoch,segment,sequence]"
                    )
            for cue in bounded_list(scene["cues"], 0, 32):
                fields(cue, ("text",), ("frame", "demo_ms", "witness"))
                if len(cue) != 2:
                    raise ValueError("select one cue coordinate")
                label(cue["text"], 180)
                if "witness" in cue:
                    integer(cue["witness"], 0, len(scene["evidence"]) - 1)
                elif "frame" in cue:
                    integer(cue["frame"], 0, scene["frames"] - 1)
                else:
                    integer(cue["demo_ms"], 0, 2**52)
    return recipe
