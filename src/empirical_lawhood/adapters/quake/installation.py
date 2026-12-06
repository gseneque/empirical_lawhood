# SPDX-License-Identifier: MPL-2.0
"""Bind a selected native build and legitimate assets without launching them."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from importlib.resources import files
from pathlib import Path
from typing import Any

SCHEMA = "el.quake.installation.v1"
REQUIRED_FILES = frozenset({"mvdsv", "ktx", "ezquake", "pak0", "pak1", "server_config", "client_config", "source_manifest", "build_log"})


def source_pins() -> dict[str, Any]:
    return json.loads(files("empirical_lawhood").joinpath("package_data/quake/native-pins.json").read_text())


def digest_file(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(data)
    return value.hexdigest()


def bind_file(path: Path) -> dict[str, Any]:
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"installation input is not a file: {path}")
    return {"path": str(path), "sha256": digest_file(path), "bytes": path.stat().st_size}


def verify_installation(manifest_path: Path | str, *, signed_pitch: bool = False, public_marks: bool = False,
                        gallery: bool = False) -> dict[str, Any]:
    """Read and verify current selected bytes, source pins and source patch census.

    This is installation custody, not a gameplay acceptance or binary attestation.
    The installer retains actual build invocation/output as original provenance.
    """
    path = Path(manifest_path).resolve(strict=True)
    value = json.loads(path.read_text())
    if not isinstance(value, dict) or value.get("schema") != SCHEMA:
        raise ValueError("unsupported native installation manifest")
    if value.get("pins") != source_pins():
        raise ValueError("native installation source selection differs from the shipped pins")
    records = value.get("files", {})
    if set(records) != REQUIRED_FILES | ({"gallery_map", "gallery_geometry", "gallery_build"} if gallery else set()):
        raise ValueError("native installation has an incomplete or extra file census")
    for role, record in records.items():
        if set(record) != {"path", "sha256", "bytes"} or not Path(record["path"]).is_absolute():
            raise ValueError(f"invalid installation file binding: {role}")
        candidate = Path(record["path"])
        if candidate.stat().st_size != record["bytes"] or digest_file(candidate) != record["sha256"]:
            raise ValueError(f"native installation bytes changed: {role}")
        if role in {"mvdsv", "ezquake"} and not os.access(candidate, os.X_OK):
            raise ValueError(f"native binary is not executable: {role}")
    source = json.loads(Path(records["source_manifest"]["path"]).read_text())
    if source.get("schema") != "el.quake.native-source-manifest.v1" or source.get("pins") != value["pins"]:
        raise ValueError("native source manifest mismatch")
    directory = files("empirical_lawhood").joinpath("package_data/quake")
    censuses = ["native-source-census.json"]
    if not public_marks:
        censuses.append("native-source-census-signed-pitch.json")
    if not signed_pitch and not public_marks:
        censuses.append("native-source-census-before-signed-pitch.json")
    if gallery:
        censuses = ["native-source-census-gallery.json"]
    selected_censuses = [json.loads(directory.joinpath(name).read_text()) for name in censuses]
    if "transfer_queue" in value:
        spec = json.loads(directory.joinpath("transfer-native.json").read_text())
        if value["transfer_queue"] != spec:
            raise ValueError("native queue instrument differs from its frozen source")
        selected_censuses = [c for c in selected_censuses if c["files"]["ezquake"].get("src/el_bridge.c") == spec["base"]]
        for c in selected_censuses:
            c["files"]["ezquake"]["src/el_bridge.c"] = spec["bridge"]
    if "transfer_motion" in value:
        motion = json.loads(directory.joinpath("transfer-motion.json").read_text())
        if motion != value["transfer_motion"]:
            raise ValueError("native motion instrument differs from its frozen source")
        for c in selected_censuses:
            for name, record in motion["files"].items():
                if c["files"]["mvdsv"].get(name)!=record["base"]:
                    raise ValueError("unexpected native motion base")
                c["files"]["mvdsv"][name]=record["source"]
    if "receipt_clocks" in value:
        timing = json.loads(directory.joinpath("receipt-clocks.json").read_text())
        if timing != value["receipt_clocks"]:
            raise ValueError("native timing instrument differs from the frozen definition")
        for name, member in timing["files"].items():
            owner, relative = name.split("/",1)
            selected_censuses = [c for c in selected_censuses if c["files"][owner].get(relative)==member["base"]]
            for c in selected_censuses:
                c["files"][owner][relative] = member["source"]
    if source not in selected_censuses:
        raise ValueError("native patched source differs from the shipped, source-checked census")
    source_roots = value.get("source_roots", {})
    if set(source_roots) != {"mvdsv", "ktx", "ezquake"} or set(source.get("files", {})) != set(source_roots):
        raise ValueError("native source ownership census is incomplete")
    for name, root in source_roots.items():
        selected = Path(root).resolve(strict=True)
        if not selected.is_dir() or not source["files"][name]:
            raise ValueError("missing patched native source")
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=selected, text=True).strip()
        if revision != value["pins"][name]["commit"]:
            raise ValueError(f"native checkout revision changed: {name}")
        changed = set(subprocess.check_output(["git", "diff", "--name-only", "HEAD"], cwd=selected, text=True).splitlines())
        if changed - set(source["files"][name]):
            raise ValueError(f"native checkout has changes outside the selected patch: {name}")
        if name != "ktx":
            submodule = subprocess.check_output(["git", "submodule", "status", "src/qwprot"], cwd=selected, text=True)
            if not submodule.startswith(" "):
                raise ValueError(f"native protocol submodule is missing or changed: {name}")
        for relative, expected in source["files"][name].items():
            current = (selected / relative).resolve(strict=True)
            if not current.is_relative_to(selected) or digest_file(current) != expected:
                raise ValueError(f"native source changed: {name}/{relative}")
    game = Path(value.get("game_directory", "")).resolve(strict=True)
    if gallery:
        apparatus = json.loads(directory.joinpath("gallery-build.json").read_text())
        if (records["gallery_map"]["sha256"] != apparatus["bsp_sha256"]
                or records["gallery_geometry"]["sha256"] != apparatus["map_sha256"]
                or Path(records["gallery_map"]["path"]) != game / "ktx/maps/elgallery.bsp"
                or Path(records["ktx"]["path"]) != game / "ktx/qwprogs.so"
                or Path(records["server_config"]["path"]) != game / "ktx/server.cfg"
                or json.loads(Path(records["gallery_build"]["path"]).read_text()) != apparatus):
            raise ValueError("gallery apparatus differs from the frozen native build")
    routes = value.get("bot_routes", {})
    route_root = game / "ktx/bots"
    census = {p.relative_to(route_root).as_posix(): digest_file(p) for p in route_root.rglob("*") if p.is_file()}
    if not routes or census != routes or "maps/dm6.bot" not in census:
        raise ValueError("native bot-route census changed or lacks DM6")
    if value.get("asset_provenance") != "operator-supplied-licensed-quake":
        raise ValueError("legitimate game asset provenance must be explicitly retained")
    return value
