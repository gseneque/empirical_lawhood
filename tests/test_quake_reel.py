# SPDX-License-Identifier: MPL-2.0
"""Offline reel grammar, evidence boundaries, interruption and presentation controls."""

from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import wave

import pytest

from empirical_lawhood.adapters.quake import reel_demo
from empirical_lawhood.adapters.quake.reel_capture import verify_camera
from empirical_lawhood.api import quake_encounter, quake_reel
from empirical_lawhood.domains.quake.reel import validate_recipe
from empirical_lawhood.storage.operational_encounter import ExternalEncounterStore
from tests.test_recursive_public_service import _plane

pytestmark = pytest.mark.conformance
WORLD = "ab" * 16
EXAMPLE = (
    Path(__file__).resolve().parents[1]
    / "programmes/interactive/quake/workflows/encounter/show-reel.example.json"
)


def message(ms, data):
    return bytes((ms, 6)) + struct.pack("<I", len(data)) + data


def mvd(times):
    data = message(
        0,
        b"\x0bFTEX\0\0\0\0"
        + struct.pack("<II", 28, 1)
        + b"ktx\0"
        + struct.pack("<f", 1.25),
    )
    for delta, server, body in times:
        guard = f"\x09//el_native {WORLD} 1 3 {body} {server} 0 0 0 0 0 0 0 0 0\n\0".encode()
        data += message(delta, guard)
    return data


def test_shared_movie_keeps_camera_clock_separate():
    def guard(user, ms):
        return reel_demo.Guard(WORLD, 1, user, 2, Decimal(ms) / 1000, 0, ms, ms)

    both = [guard(3, 0), guard(4, 45), guard(3, 90), guard(4, 130), guard(3, 180)]
    assert reel_demo.interval_coverage(both, [WORLD, 1, 3], 0, 180)["max_interval_ms"] == 90
    assert reel_demo.interval_coverage(both[:2] + both[3:], [WORLD, 1, 3], 0, 180) is None


def test_mvd_boundaries_and_precise_witness(tmp_path):
    p = tmp_path / "original"
    data = mvd([(0, "10.0000000000000001", 2), (100, "10.1000000000000001", 2)])
    p.write_bytes(data)
    witness = {
        "k": {"identity": [WORLD, 1, 3], "server": "10.0250000000000001", "body": 2}
    }
    origin, end, mapped, windows = reel_demo.scan(p, witness, [(0, 100)])
    assert (origin, end) == (1.25, 100)
    assert Decimal(mapped["k"]["demo_ms"]) == 25
    before, after = mapped["k"]["guards"]
    assert before["server"] == "10.0000000000000001" and before["byte"] < after["byte"]
    assert (
        reel_demo.interval_coverage(windows[0], [WORLD, 1, 3], 0, 100)[
            "max_interval_ms"
        ]
        == 100
    )
    p.write_bytes(data + b"\x06\x06\x0a")
    assert reel_demo.scan(p, witness, prefix=True)[2] == mapped
    with pytest.raises(ValueError, match="partial"):
        reel_demo.scan(p, witness)
    with pytest.raises(ValueError, match="oversized"):
        list(
            reel_demo.frames(
                BytesIO(bytes((0, 6)) + struct.pack("<I", 2**31)), sealed_prefix=True
            )
        )


@pytest.mark.parametrize(
    "times",
    [
        [(0, "10", 2), (121, "10.1", 2)],
        [(0, "10", 2), (100, "10.1", 3)],
        [(0, "10", 2), (100, "10.1", 2), (50, "10", 2), (100, "10.1", 2)],
    ],
)
def test_gap_body_change_and_repeated_clock_are_unavailable(tmp_path, times):
    p = tmp_path / "test.mvd"
    p.write_bytes(mvd(times))
    witnesses = {"k": {"server": "10.05", "identity": [WORLD, 1, 3], "body": 2}}
    assert reel_demo.scan(p, witnesses)[2] == {}


@pytest.mark.parametrize(
    "change", ["duplicate", "negative", "typo", "coordinate", "untyped", "unsealed"]
)
def test_recipe_rejects_ambiguous_edits(change):
    recipe = json.loads(EXAMPLE.read_text())
    s = recipe["chapters"][0]["scenes"][0]
    if change == "duplicate":
        recipe["chapters"][0]["scenes"].append(deepcopy(s))
    elif change == "negative":
        s["frames"] = -1
    elif change == "typo":
        s["framse"] = 7
    elif change == "coordinate":
        s["start_ms"] = 10
    elif change == "untyped":
        s["evidence"] = ["trial.1"]
    else:
        recipe["sources"]["e07"]["demo"] = {"closed": 1}
    with pytest.raises(ValueError):
        validate_recipe(recipe)


def test_operator_plan_reads_primary_and_publishes_omissions(
    tmp_path, monkeypatch, capsys
):
    primary = tmp_path / "custody"
    store = ExternalEncounterStore(_plane(primary), "encounter", minimum_free_bytes=0)
    with store.owner_lock():
        raw = (
            '{"world_instance":"%s","world_generation":1,"connection_generation":3,"body_generation":2,"server_time":10.05}'
            % WORLD
        )
        event = {
            "raw_json": raw,
            "payload_sha256": sha256(raw.encode()).hexdigest(),
            "sequence": 17,
            "continuity_generation": 0,
            "infrastructure_exposure": False,
        }
        store.publish(
            "epochs/00000001/segments/000001.json",
            {"epoch": 1, "segment": 1, "events": [event], "gap_count": 0},
        )
    manifest = {
        k: k
        for k in (
            "source_revision",
            "actor_id",
            "world_id",
            "encounter_id",
            "dependence_root",
            "native_build_manifest_sha256",
        )
    }
    manifest.update(
        configuration_json=json.dumps(
            {
                "directory": str(primary / "encounter"),
                "operator_profile": str(primary / "profile"),
            }
        ),
        native_build_manifest_json=json.dumps(
            {
                "game_directory": str(primary / "assets"),
                "files": {k: {"sha256": "a" * 64} for k in ("pak0", "pak1")},
            }
        ),
    )
    monkeypatch.setattr(
        quake_reel,
        "_select",
        lambda *args: (
            primary,
            SimpleNamespace(external_root_locator=primary),
            store,
            manifest,
        ),
    )
    data = mvd([(0, "10", 2), (40, "10.04", 2), (40, "10.08", 2), (40, "10.12", 2)])
    (tmp_path / "world.mvd").write_bytes(data)
    recipe = json.loads(EXAMPLE.read_text())
    recipe["sources"]["e07"]["demo"] = {
        "path": "world.mvd",
        "sha256": sha256(data).hexdigest(),
    }
    s = recipe["chapters"][0]["scenes"][0]
    s.update(
        evidence=[{"event": [1, 1, 17]}],
        lead_ms=20,
        frames=3,
        cues=[{"witness": 0, "text": "Primary observation"}],
    )
    recipe["chapters"][0]["scenes"].append(
        dict(s, id="missing", evidence=[{"trial": "absent"}])
    )
    path = tmp_path / "recipe.json"
    path.write_text(json.dumps(recipe))
    output = tmp_path / "plan"
    args = ["reel-plan", "--recipe", str(path), "--output", str(output)]
    assert quake_encounter.main(args) == 0
    assert json.loads(capsys.readouterr().out)["omitted"] == ["missing"]
    plan = json.loads((output / "plan.json").read_text())
    accepted, omitted = plan["chapters"][0]["scenes"]
    assert accepted["start_ms"] == 30 and accepted["cues"][0]["frame"] == 1
    assert accepted["evidence"][0]["clock"]["sequence"] == 17
    with store.owner_lock():
        first = accepted["evidence"][0]["clock"]["primary"]
        cp = store.publish(
            "epochs/00000001/checkpoints/000001.json",
            {"epoch": 1, "segment": 1, "primary_segment": first},
        )
        store.publish(
            "epochs/00000001/segments/000002.json",
            {
                "epoch": 1,
                "segment": 2,
                "previous_checkpoint": cp,
                "events": [],
                "gap_count": 0,
            },
        )
    with pytest.raises(quake_reel.Unavailable):
        quake_reel._witness(store, manifest, {"event": [1, 2, 17]})
    assert (
        omitted["status"] == "omitted" and "no original selection" in omitted["reason"]
    )
    with pytest.raises(FileExistsError):
        quake_encounter.main(args)
    plan["title"] = "Changed after validation"
    (output / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="differs from the selected reel plan"):
        quake_reel.render_reel(output, tmp_path / "no-binary", tmp_path / "no-film")
    (tmp_path / "world.mvd").write_bytes(data[:-1])
    with pytest.raises(ValueError, match="digest"):
        quake_reel.plan_reel(path, tmp_path / "bad-plan")
    assert not (tmp_path / "bad-plan").exists()
    assert not (tmp_path / "no-film").exists()


def test_interrupted_and_competing_publication_leave_prior_work(tmp_path):
    out = tmp_path / "film"
    with pytest.raises(KeyboardInterrupt), quake_reel._destination(out, set()) as stage:
        (stage / "partial").write_text("incomplete")
        raise KeyboardInterrupt
    assert not out.exists() and list(tmp_path.iterdir()) == []
    with pytest.raises(FileExistsError), quake_reel._destination(out, set()) as stage:
        (stage / "ours").write_text("incomplete")
        out.mkdir()
        (out / "other").write_text("complete")
    assert list(out.iterdir()) == [out / "other"]


def test_camera_rejects_wrong_map_and_accepts_stationary_frames(tmp_path):
    gd = reel_demo.Guard(WORLD, 1, 3, 2, Decimal("10"), 0, 200, 108)
    rows = [
        [
            str(i),
            str(0.2 + i / 30),
            "0",
            "3",
            "maps/dm6.bsp",
            WORLD,
            "1",
            "3",
            "2",
            "10",
            "0",
        ]
        for i in range(3)
    ]
    scene = {
        "id": "quiet",
        "frames": 3,
        "start_ms": 200,
        "evidence": [{"clock": {"identity": [WORLD, 1, 3]}}],
    }
    assert len(verify_camera(scene, {"slot": 0, "map": "dm6"}, rows, [gd])[1]) == 3
    with pytest.raises(ValueError, match="wrong camera"):
        verify_camera(scene, {"slot": 0, "map": "another"}, rows, [gd])
    from empirical_lawhood.adapters.quake.reel_render import audio_cut

    with wave.open(str(tmp_path / "audio.wav"), "wb") as stream:
        stream.setparams((2, 2, 11025, 0, "NONE", "not compressed"))
        stream.writeframes(b"\0" * (1103 * 4))
    with wave.open(str(tmp_path / "joined.wav"), "wb") as out:
        out.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
        report = audio_cut(tmp_path, 0, 3, 3, out)
    assert report["output_samples"] == 4800 and report["rms"] == 0
