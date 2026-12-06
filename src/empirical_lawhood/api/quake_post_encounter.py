# SPDX-License-Identifier: MPL-2.0
"""Compose the offline Quake evidence, scientific readouts and report."""

from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import sqlite3
from tempfile import TemporaryDirectory

from empirical_lawhood.adapters.quake import encounter_prefix
from empirical_lawhood.adapters.quake.encounter_demo import native_readout
from empirical_lawhood.adapters.quake.encounter_ledger import Ledger
from empirical_lawhood.adapters.quake.encounter_scene import scene_consequences
from empirical_lawhood.adapters.quake.rolling_blocks import file_hash
from empirical_lawhood.adapters.quake.rolling_export import fresh_output
from empirical_lawhood.api.quake_encounter import _load, _storage
from empirical_lawhood.api.quake_post_readouts import summarise
from empirical_lawhood.api.quake_post_report import render
from empirical_lawhood.api.recursive_authoring import implementation_binding
from empirical_lawhood.domains.quake.encounter_motion import MotionWindows
from empirical_lawhood.storage.operational_encounter import document_bytes


def checkpoint_option(text):
    try:
        epoch, segment = map(int, text.split(":"))
    except ValueError as exc:
        raise ValueError("expected an epoch and segment such as 47:97") from exc
    if min(epoch, segment) < 1:
        raise ValueError("select a positive epoch and segment")
    return epoch, segment


def write_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False, indent=2, sort_keys=True) + "\n")


def verify(directory, reference=None):
    """Verify derived files and denominators, optionally against an independently retained cutoff."""
    directory = Path(directory).resolve(strict=True)
    manifest = _load(directory / "manifest.json", maximum=16 * 1024 * 1024)
    if manifest.get("schema") != "el.quake.post-encounter.manifest.v1" or set(
        manifest["outputs_sha256"]
    ) != {"report.md", "summary.json", "evidence.sqlite3"}:
        raise ValueError("unsupported post-encounter output manifest")
    for name, digest in manifest["outputs_sha256"].items():
        path = directory / name
        if path.is_symlink() or file_hash(path) != digest:
            raise ValueError(f"derived artifact differs from its manifest: {name}")
    result = _load(directory / "summary.json", maximum=64 * 1024 * 1024)
    schema = result.get("schema")
    if (
        schema
        not in (
            "el.quake.post-encounter.readout.v1",
            "el.quake.post-encounter.readout.v2",
        )
        or manifest["readout_schema"] != schema
    ):
        raise ValueError("unsupported scientific readout or different manifest schema")
    with closing(
        sqlite3.connect(
            (directory / "evidence.sqlite3").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("invalid evidence database")
        if (
            db.execute("SELECT count(*) FROM inputs").fetchone()[0]
            != result["last_primary_sequence"]
            or result["last_primary_sequence"]
            != manifest["selection"]["last_primary_sequence"]
            or dict(db.execute("SELECT origin,count(*) FROM requests GROUP BY origin"))
            != result["requests"]
            or db.execute("SELECT count(*) FROM motion").fetchone()[0]
            != result["motion"]["assigned"]
        ):
            raise ValueError("derived scientific census differs from its evidence")
        if schema == "el.quake.post-encounter.readout.v2":
            scenes = result["inquiries"]["outcome_operands"]
            measured = dict(
                db.execute(
                    "SELECT status,count(*) FROM scene_consequences GROUP BY status"
                )
            )
            if (
                measured != scenes["dispositions"]
                or sum(measured.values()) != scenes["assigned_terms"]
            ):
                raise ValueError("scene outcome denominator differs from its evidence")
    if reference:
        cases = _load(reference)["cases"]
        hits = [
            c
            for c in cases
            if (c["encounter"], c["source_commit"], c["last_checkpoint_sha256"])
            == (
                manifest["encounter"],
                manifest["source_commit"],
                manifest["selection"]["last_checkpoint"]["sha256"],
            )
        ]
        if len(hits) != 1:
            raise ValueError(
                "scientific reference does not identify exactly this original prefix"
            )
        for field, expected in hits[0]["expected"].items():
            found = result
            for key in field.split("."):
                found = found[key]
            if isinstance(expected, dict) and "absolute_tolerance" in expected:
                ok = math.isclose(
                    found,
                    expected["value"],
                    abs_tol=expected["absolute_tolerance"],
                    rel_tol=0,
                )
            else:
                ok = found == expected
            if not ok:
                raise ValueError(f"historical reference differs at {field}: {found!r}")
    return {
        "verified": True,
        "encounter": manifest["encounter"],
        "sequence": result["last_primary_sequence"],
        "historical_reference_checked": reference is not None,
    }


def analyse(
    config_path,
    output,
    *,
    through_block=None,
    through_checkpoint=None,
    scratch=None,
    demo=None,
    demo_sha256=None,
    server_log=None,
    log_bytes=None,
    access_profile=None,
    root_contract=None,
):
    cfg = _load(config_path)
    rolling = "rolling_retention" in cfg
    if (through_block is None) == (through_checkpoint is None) or rolling != (
        through_block is not None
    ):
        raise ValueError(
            "select a sealed block for rolling evidence or a checkpoint for loose evidence"
        )
    if (through_block is not None and through_block < 1) or (
        through_checkpoint is not None and min(through_checkpoint) < 1
    ):
        raise ValueError("select a positive evidence frontier")
    if (demo is None) != (demo_sha256 is None) or (rolling and demo is not None):
        raise ValueError("an optional loose MVD requires its original SHA-256")
    if (server_log is None) != (log_bytes is None) or (
        log_bytes is not None and log_bytes < 1
    ):
        raise ValueError("select the server log together with a positive byte cutoff")
    access = dict(cfg)
    if access_profile:
        p = _load(access_profile)["value"]
        if rolling or p["access_mode"] != "READ_ONLY":
            raise ValueError(
                "relocated loose evidence requires its read-only access profile"
            )
        access.update(
            operator_profile=str(access_profile),
            directory=str(
                Path(p["external_root_locator"])
                / p["artifact_namespace"]
                / cfg["encounter_id"]
            ),
            released_projection=None,
        )
    _, profile, _, store = _storage(access, artifact_root_contract=root_contract)
    source = Path(profile.external_root_locator)
    destination = Path(output).absolute()
    scratch_parent = Path(scratch).absolute() if scratch else destination.parent
    protected = [
        source,
        Path(cfg["directory"]),
        Path(cfg["native_build_manifest"]).parent,
    ]
    if rolling:
        protected += [store.staging, store.demo.parent]
    for path in (scratch_parent, destination):
        if (
            ".." in path.parts
            or any(p.is_symlink() for p in (path, *path.parents))
            or any(path.is_relative_to(p) for p in protected)
        ):
            raise ValueError(
                "select output and scratch outside original encounter custody"
            )
    manifest = store.read("manifest.json")
    native_file = Path(cfg["native_build_manifest"])
    native_hash = file_hash(native_file) if native_file.is_file() else None
    if (
        json.loads(manifest["configuration_json"]) != cfg
        or manifest["encounter_id"] != cfg["encounter_id"]
        or (
            native_hash is not None
            and native_hash != manifest["native_build_manifest_sha256"]
        )
    ):
        raise ValueError(
            "configuration or native installation manifest differs from the original encounter"
        )
    analyst_root = Path(__file__).resolve().parents[3]
    analyst = implementation_binding(analyst_root)
    with (
        fresh_output(destination, source) as stage,
        TemporaryDirectory(dir=scratch_parent, prefix=".el-analysis-") as tmp,
    ):
        temp = Path(tmp)
        ledger = Ledger(
            stage / "evidence.sqlite3",
            temp / "checkpoints.sqlite3",
            MotionWindows(),
            manifest,
        )
        with closing(ledger.db):
            movie = None
            if rolling:
                movie = temp / "prefix.mvd"
                with movie.open("xb") as stream:
                    selection = encounter_prefix.rolling_prefix(
                        store, through_block, ledger.visit, stream
                    )
            else:
                selection = encounter_prefix.loose_prefix(
                    store, through_checkpoint, ledger.visit
                )
                if demo:
                    movie = Path(demo)
            ledger.finish()
            result = summarise(ledger)
            result["inquiries"]["outcome_operands"] = scene_consequences(
                ledger.db, store
            )
            result["native"] = native_readout(
                ledger, movie, rolling, demo_sha256, server_log, log_bytes
            )
            last = ledger.previous
            selection.update(
                last_checkpoint=last,
                last_primary_sequence=ledger.sequence,
                trailing_uncheckpointed_segment=ledger.primary,
            )
            sources = {
                "schema": "el.quake.post-encounter.manifest.v1",
                "encounter": cfg["encounter_id"],
                "actor": manifest["actor_id"],
                "world": manifest["world_id"],
                "dependence_root": manifest["dependence_root"],
                "independent_units": manifest["independent_units"],
                "selection": selection,
                "native_evidence": {
                    kind: {
                        key: value
                        for key, value in entry.items()
                        if key
                        in (
                            "status",
                            "sha256",
                            "bytes",
                            "scope",
                            "trailing_bytes",
                            "complete_lines",
                        )
                    }
                    for kind, entry in result["native"].items()
                },
                "readout_schema": result["schema"],
                "source_commit": manifest["source_revision"],
                "source_binding_sha256": sha256(
                    manifest["source_binding_json"].encode()
                ).hexdigest(),
                "manifest_sha256": sha256(document_bytes(manifest)).hexdigest(),
                "config_sha256": file_hash(Path(config_path)),
                "access_profile_sha256": file_hash(Path(access["operator_profile"])),
                "root_contract_sha256": file_hash(root_contract)
                if root_contract
                else None,
                "native_manifest_sha256": manifest["native_build_manifest_sha256"],
                "native_manifest_file_reverified": native_hash is not None,
                "organization": manifest["inherited"]["organization_revision"],
                "instrument_sha256": manifest["inherited"].get("instrument_sha256"),
                "inherited_interface_sha256": sha256(
                    json.dumps(
                        manifest["inherited"], sort_keys=True, separators=(",", ":")
                    ).encode()
                ).hexdigest(),
                "analyser": {
                    "commit": analyst.observed_git_head,
                    "clean": analyst.observed_checkout_clean,
                    "package_sha256": analyst.code_sources_sha256,
                    "lock_sha256": analyst.dependency_lock_sha256,
                    "python": platform.python_version(),
                    "sqlite": sqlite3.sqlite_version,
                },
            }
            final_source = implementation_binding(analyst_root)
            if (
                final_source.code_sources_sha256 != analyst.code_sources_sha256
                or final_source.dependency_lock_sha256 != analyst.dependency_lock_sha256
                or final_source.observed_git_head != analyst.observed_git_head
            ):
                raise ValueError("analysis source changed during the selected readback")
            ledger.db.commit()
            ledger.db.execute("DETACH DATABASE scratch")
            ledger.actor.cache_clear()
        write_json(stage / "summary.json", result)
        (stage / "report.md").write_text(render(sources, result))
        sources["outputs_sha256"] = {
            name: file_hash(stage / name)
            for name in ("report.md", "summary.json", "evidence.sqlite3")
        }
        write_json(stage / "manifest.json", sources)
    return {
        "directory": str(destination),
        "encounter": cfg["encounter_id"],
        "sequence": selection["last_primary_sequence"],
        "report": str(destination / "report.md"),
    }
