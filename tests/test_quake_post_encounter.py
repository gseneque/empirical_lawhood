# SPDX-License-Identifier: MPL-2.0
"""Offline publication, scientific cutoffs and cross-format acceptance."""

from hashlib import sha256
import json
import sqlite3
import struct
from types import SimpleNamespace

import pytest

from empirical_lawhood.adapters.quake.rolling_store import RollingQuakeStore
from empirical_lawhood.adapters.quake.encounter_demo import native_readout
from empirical_lawhood.adapters.quake.encounter_ledger import Ledger
from empirical_lawhood.api import quake_post_encounter as post
from empirical_lawhood.api.quake_encounter import main
from empirical_lawhood.domains.quake.encounter_forecasts import evaluate
from empirical_lawhood.domains.quake.encounter_motion import (
    MotionWindows,
    motion_summary,
)
from empirical_lawhood.methods.encounter_inquiry_readout import (
    scene_cells,
    verify_return,
)
from empirical_lawhood.storage.artifact_stream_primitives import (
    ArtifactIdentityConflict,
)
from empirical_lawhood.storage.operational_encounter import ExternalEncounterStore
from tests.test_recursive_public_service import _plane

pytestmark = pytest.mark.conformance


def world(kind, tmp, monkeypatch, *, public_role=None, evidence=None):
    source = tmp / "source"
    source.mkdir()
    plane = _plane(source / "artifacts")
    native = source / "native.json"
    native.write_text("{}")
    profile = source / "profile.json"
    profile.write_text("{}")
    config = {
        "encounter_id": "world.fixture",
        "native_build_manifest": str(native),
        "directory": str(source / "artifacts" / "world.fixture"),
        "operator_profile": str(profile),
    }
    movie = source / "demo.mvd"
    movie.write_bytes(b"")
    if kind == "rolling":
        config["rolling_retention"] = {
            "block_seconds": 300,
            "format": "quake-xz6-v1",
            "demo": str(movie),
        }
    cfg = source / "quake.json"
    cfg.write_text(json.dumps(config))
    manifest = {
        "configuration_json": json.dumps(config),
        "encounter_id": "world.fixture",
        "world_id": "world.fixture",
        "actor_id": "participant",
        "dependence_root": "one",
        "independent_units": "one",
        "effect_duration_ms": 64,
        "inherited": {"organization_revision": "el.online-organization.v5"},
        "source_revision": "1" * 40,
        "source_binding_json": "{}",
        "native_build_manifest_sha256": sha256(native.read_bytes()).hexdigest(),
    }
    if public_role:
        manifest["inherited"]["public_mark_observer"] = {"role": public_role}

    def store():
        if kind == "rolling":
            return RollingQuakeStore(
                plane,
                "world.fixture",
                minimum_free_bytes=0,
                work=source,
                retention=config["rolling_retention"],
            )
        return ExternalEncounterStore(plane, "world.fixture")

    monkeypatch.setattr(
        post,
        "_storage",
        lambda cfg, **kwargs: (
            tmp,
            SimpleNamespace(external_root_locator=source),
            plane,
            store(),
        ),
    )
    binding = SimpleNamespace(
        observed_git_head="2" * 40,
        observed_checkout_clean=True,
        code_sources_sha256="3" * 64,
        dependency_lock_sha256="4" * 64,
    )
    monkeypatch.setattr(post, "implementation_binding", lambda root: binding)
    writer = store()
    with writer.owner_lock():
        writer.publish("manifest.json", manifest)
        cp = None
        for idx, ns in ((1, 1), (2, 4)):
            prefix = "epochs/00000001"
            n = {
                "type": "observation",
                "channel": "ordinary_server_packet",
                "sequence": ns,
                "world_instance": "native",
            }
            raw = json.dumps(n)
            h = sha256(raw.encode()).hexdigest()
            e = {
                "sequence": idx,
                "native_sequence": ns,
                "raw_json": raw,
                "payload_sha256": h,
                "infrastructure_exposure": False,
                "continuity_generation": idx - 1,
            }
            gap = (
                []
                if idx == 1
                else [
                    {
                        "after_sequence": 1,
                        "kind": "native-sequence-gap",
                        "detail": "two native records missing",
                    }
                ]
            )
            seg = writer.publish(
                f"{prefix}/segments/{idx:06}.json",
                {"previous_checkpoint": cp, "events": [e], "gaps": gap},
            )
            cp = writer.publish(
                f"{prefix}/checkpoints/{idx:06}.json",
                {
                    "kind": "actor-checkpoint",
                    "actor": {},
                    "epoch": 1,
                    "segment": idx,
                    "sequence": idx,
                    "primary_segment": seg,
                    "previous_checkpoint": cp,
                    "checkpoint_at_utc": "fixture",
                    **({"inquiry_evidence": evidence.get(idx, [])} if evidence is not None else {}),
                    "actor_deliveries": [
                        {
                            "sequence": idx,
                            "payload_sha256": h,
                            "available_monotonic_ns": 100 * idx,
                            "available_at_utc": "fixture",
                            "available_clock_id": "clock",
                        }
                    ],
                },
            )
            if kind == "rolling":
                writer.rotate()
                for job in list(writer.jobs.values()):
                    job.result()
                writer.check_jobs()
            if idx == 1:
                tok = sha256(b"contact").hexdigest()
                writer.publish(
                    f"operations/{tok}/request.json",
                    {
                        "origin": "engineering-commissioning",
                        "actor_checkpoint": cp,
                        "information_cutoff_sequence": idx,
                        "request_json": json.dumps(
                            {
                                "request_id": "contact",
                                "request_sequence": 1,
                                "duration_ms": 64,
                            }
                        ),
                    },
                )
    return cfg, writer


@pytest.mark.parametrize("kind", ["loose", "rolling"])
def test_cli_selects_only_an_authenticated_frontier_and_publishes_atomically(
    kind, tmp_path, monkeypatch
):
    cfg, store = world(kind, tmp_path, monkeypatch)
    key = "--through-block" if kind == "rolling" else "--through-checkpoint"

    def args(out, n):
        return [
            "post-encounter",
            "--config",
            str(cfg),
            key,
            str(n) if kind == "rolling" else f"1:{n}",
            "--output",
            str(out),
        ]

    early, full = tmp_path / "early", tmp_path / "full"
    assert main(args(early, 1)) == 0
    first = json.loads((early / "summary.json").read_text())
    assert (
        first["last_primary_sequence"] == 1
        and first["requests"] == {}
        and first["gap_markers"] == []
    )
    assert main(args(full, 2)) == 0
    data = json.loads((full / "summary.json").read_text())
    assert data["requests"] == {"engineering-commissioning": 1}
    assert data["terminal_dispositions"] == {
        "engineering-commissioning": {"open-at-cutoff": 1}
    }
    assert data["opportunities"] is None and data["inquiries"]["omission"] is None
    assert data["native_sequence_jumps"] == [{"primary": 2, "previous": 1, "next": 4}]
    assert (
        len(data["gap_markers"]) == 1 and data["delivered"] == 2 and data["units"] == 1
    )
    assert main(["post-encounter-verify", "--output", str(full)]) == 0
    manifest = json.loads((full / "manifest.json").read_text())
    case = {
        "encounter": manifest["encounter"],
        "source_commit": manifest["source_commit"],
        "last_checkpoint_sha256": manifest["selection"]["last_checkpoint"]["sha256"],
        "expected": {"last_primary_sequence": 2, "inquiries.omission": None},
    }
    reference = tmp_path / "reference.json"
    reference.write_text(json.dumps({"cases": [case]}))
    assert post.verify(full, reference)["historical_reference_checked"]
    with pytest.raises(ValueError, match="original prefix"):
        post.verify(early, reference)
    case["expected"]["last_primary_sequence"] = 7
    reference.write_text(json.dumps({"cases": [case]}))
    with pytest.raises(ValueError, match="historical reference differs"):
        post.verify(full, reference)
    with sqlite3.connect(full / "evidence.sqlite3") as db:
        assert db.execute(
            "SELECT availability_clock,available_ns FROM inputs WHERE seq=2"
        ).fetchone() == ("clock", 200)
    with pytest.raises(ValueError):
        main(args(full, 2))
    with pytest.raises(ValueError):
        main(args(cfg.parent / "accidental", 2))
    if kind == "rolling":
        path = store.archive / "00000002.qxz"
    else:
        path = store.path("epochs/00000001/segments/000002.json")
    payload = bytearray(path.read_bytes())
    payload[-1] ^= 1
    path.write_bytes(payload)
    with pytest.raises((ValueError, OSError, ArtifactIdentityConflict)):
        main(args(tmp_path / "damaged", 2))
    assert not (tmp_path / "damaged").exists()
    assert main(args(tmp_path / "old-again", 1)) == 0
    for name in ("summary.json", "report.md", "manifest.json", "evidence.sqlite3"):
        assert (early / name).read_bytes() == (
            tmp_path / "old-again" / name
        ).read_bytes()
    (full / "report.md").write_text("changed")
    with pytest.raises(ValueError, match="differs"):
        post.verify(full)


def test_stopping_height_is_available_only_from_an_earlier_local_stop():
    w = MotionWindows()

    def obs(i, z, vz, x=-1, body=1, assisted=False, epoch=0):
        e = {
            "sequence": i,
            "payload_sha256": f"{i:064x}",
            "continuity_generation": epoch,
            "infrastructure_exposure": assisted,
        }
        n = {
            "world_instance": "w",
            "world_generation": 1,
            "connection_generation": 1,
            "bridge_instance": "b",
            "body_generation": body,
            "represented_client_prediction_time": i / 32,
            "position": [x, 0, z],
            "velocity": [0, 0, vz],
            "health": 100,
        }
        w.observe(e, n)

    obs(0, 13, -32)
    obs(1, 10, 0)
    obs(2, 20, -120)
    for i in range(3, 11):
        obs(i, 10, 0)
    (r,) = w.rows
    assert r["start"] == 2 and r["local_stop"] == (1, 10) and r["end"] == 10
    assert r["predictions"]["stopping_height"] == r["observed"] == -10
    obs(11, 30, -200, x=1)
    obs(12, 20, 0, x=1)
    for i in range(13, 20):
        obs(i, 20, 0, x=1)
    assert w.rows[-1]["local_stop"] is None
    obs(20, 20, -150)
    obs(21, 20, 0, assisted=True)
    assert w.rows[-1]["status"].startswith("assistance")
    obs(22, 20, -150, body=2, epoch=1)
    for i in range(23, 31):
        obs(i, 15, 0, body=2, epoch=1)
    assert w.rows[-1]["local_stop"] is None
    for r in w.rows:
        r["forward_evaluation"] = False
    result = motion_summary(w.rows)
    assert result["assigned"] == 4
    assert (
        result["stopping_height"]["closer"] == 1
        and result["stopping_height"]["without_witness"] == 2
    )


def test_issued_forecast_requires_positive_attested_dose_and_separates_adequacy():
    p = {
        "controls": {"a4": -1},
        "scientific": {
            "model_id": "m",
            "comparison": {
                "receiver": "s7",
                "scale": "360",
                "tolerance": "0.01",
                "eligibility_relative_factor": "0.8",
                "minimum_horizon": "0.05",
                "maximum_horizon": "0.5",
                "comparator_rate": "0",
            },
        },
    }
    a = {
        "status": "passed",
        "source_input_sequence": 10,
        "model_id": "m",
        "observed": [0] * 7 + [-150],
        "predicted": [0] * 7 + [-100],
        "error": 5 / 360,
        "support": {
            "observed_horizon": 0.1,
            "actual_duration_ms": 50,
            "receipt_sequence": 9,
            "context_admitted": True,
            "horizon_admitted": True,
        },
    }
    row = evaluate(p, a, (9, 50), None, 15)
    assert (
        row["actor_error"] == 5
        and row["baseline_error"] == 0
        and row["actor_error"] > row["tolerance"]
    )
    assert evaluate(p, {}, None, None, 15)["status"] == "unassessed"
    with pytest.raises(ValueError, match="exposure"):
        evaluate(p, a, (9, 44), None, 15)


def test_later_use_requires_same_question_parent_mode_and_prior_receipt():
    e = {
        "reservation": {
            "phase": "return",
            "blocked": "q",
            "request": "p",
            "mode": "overlay",
            "nomination": 3,
            "receipt": 5,
        }
    }
    p = {
        "question_id": "q",
        "mode": "overlay",
        "parents": [{"request_id": "p"}],
        "cutoff_sequence": 6,
    }
    assert verify_return(e, p)["request"] == "p"
    for edit in (
        {"question_id": "other"},
        {"mode": "ordered"},
        {"parents": []},
        {"cutoff_sequence": 4},
    ):
        with pytest.raises(ValueError):
            verify_return(e, {**p, **edit})


def test_scene_cells_keep_unevaluable_and_open_assignments_in_their_original_cells():
    rows = [
        ("some absent", False, "unevaluable"),
        ("all present", True, "absent"),
        ("all present", True, "open-at-cutoff"),
        ("unresolved", False, "occurred"),
    ]
    assert scene_cells(rows) == [
        {"membership": "some absent", "fresh": False, "selected": 1, "scored": 0},
        {"membership": "all present", "fresh": True, "selected": 2, "scored": 1},
        {"membership": "unresolved", "fresh": False, "selected": 1, "scored": 1},
    ]


def test_demo_counter_needs_the_matching_native_user_and_two_world_guards(tmp_path):
    ledger = Ledger(tmp_path / "evidence", tmp_path / "scratch", MotionWindows(), {})
    world_id = "a" * 32
    ledger.native_worlds.add(world_id)
    issued = {
        "world_instance": world_id,
        "world_generation": 1,
        "body_generation": 3,
        "buttons": 1,
    }
    ledger.db.execute(
        "INSERT INTO requests(id,ordinal,origin,record) VALUES(?,?,?,?)",
        ("el.7", 7, "online-el", json.dumps(issued)),
    )
    guard = (
        b"\x09//el_native "
        + world_id.encode()
        + b" 1 21 3 6.25 7 0 0 0 0 0 0 0 0\n\x00"
    )

    def user(slot, uid):
        return b"\x28" + bytes([slot]) + struct.pack("<i", uid) + b"\\name\\player\x00"

    payload = (
        user(0, 21)
        + user(1, 22)
        + guard
        + b"\x09//wps 0 rl 1 0\n\x00\x09//wps 1 rl 1 0\n\x00"
        + guard
    )
    movie = tmp_path / "world.mvd"
    movie.write_bytes(
        bytes([1, 6]) + struct.pack("<I", len(payload)) + payload + b"\x01"
    )
    try:
        data = native_readout(ledger, movie, True, None, None, None)["demo"]
        assert data["trailing_bytes"] == 1 and data["weapon_counter_changes"] == {
            "rl": 2
        }
        assert data["participant_counter_changes"] == {"rl": 1}
        rows = [
            json.loads(r)
            for (r,) in ledger.db.execute(
                "SELECT result FROM demo_events ORDER BY rowid"
            )
        ]
        assert rows[0]["bracketed_request"]["id"] == "el.7"
        assert "bracketed_request" not in rows[1]
    finally:
        ledger.db.close()


def test_assessed_scene_displacement_uses_both_later_ordinary_frontiers(tmp_path):
    from empirical_lawhood.adapters.quake.encounter_scene import scene_consequences
    from empirical_lawhood.adapters.quake.observations import situated_records

    ledger = Ledger(tmp_path / "evidence", tmp_path / "scratch", MotionWindows(), {})
    db = ledger.db
    tid = "trial.9"
    src = "r1.2.8.0"
    segment = "epochs/00000001/segments/000002.json"
    events, witnesses = [], []
    for seq, other_x, own_x in ((11, 12.0, 3.0), (13, 15.0, 4.0)):
        native = {
            "type": "observation",
            "channel": "client_state",
            "bridge_instance": "b",
            "world_instance": "w",
            "world_generation": 1,
            "connection_generation": 2,
            "body_generation": 3,
            "ordinary_scene": {
                "players_complete": True,
                "player_packet": seq + 100,
                "players": [[2, other_x, 0, 0, 0, 0, 0, 0, 0, 0, 0]],
            },
        }
        raw = json.dumps(native)
        digest = sha256(raw.encode()).hexdigest()
        e = {
            "sequence": seq,
            "raw_json": raw,
            "payload_sha256": digest,
            "infrastructure_exposure": False,
        }
        events.append(e)
        record = next(r for r in situated_records(native) if r["id"] == "r1")
        witnesses.append(
            {
                **record["scope"],
                "record_digest": record["payload_sha256"],
                "frontier": seq + 100,
                "sequence": seq,
                "own_position_sequence": seq,
                "row_key": 2,
                "payload_sha256": digest,
            }
        )
        db.execute(
            "INSERT INTO inputs(seq,segment,digest,kind,available_ns,assisted,context,body) VALUES(?,?,?,'client_state',1,0,1,3)",
            (seq, segment, digest),
        )
        db.execute("INSERT INTO poses(seq,x,y,z) VALUES(?,?,0,0)", (seq, own_x))
    cp = segment.replace("/segments/", "/checkpoints/")
    db.execute(
        "INSERT INTO checkpoints(path,primary_digest) VALUES(?,?)", (cp, "sealed")
    )
    for trial, status, pair in (
        (tid, "occurred", witnesses),
        ("trial.10", "absent", None),
    ):
        plan = {"cutoff_sequence": 9, "receiver": {"source": src}}
        db.execute(
            "INSERT INTO trials(id,cutoff,plan) VALUES(?,9,?)",
            (trial, json.dumps(plan)),
        )
        db.execute("INSERT INTO scenes VALUES(?,'{}')", (trial,))
        assessment = {
            "status": status,
            "source_input_sequence": 14,
            "support": {"window": {"witnesses": [pair]}},
        }
        db.execute(
            "INSERT INTO outcomes VALUES('assessments',?,'x',?)",
            (trial + ".outcome", json.dumps(assessment)),
        )

    def read(name, *, expected_sha256):
        assert (name, expected_sha256) == (segment, "sealed")
        return {"events": events}

    try:
        result = scene_consequences(db, SimpleNamespace(read=read))
        assert result["dispositions"] == {
            "both frontiers measured": 1,
            "no paired outcome witness": 1,
        }
        row = json.loads(
            db.execute(
                "SELECT result FROM scene_consequences WHERE trial=?", (tid,)
            ).fetchone()[0]
        )
        assert row["delta"] == {"other_received": 3, "self_predicted": 1, "relative": 2}
        assert row["cutoff"] == 9 and [s["sequence"] for s in row["sides"]] == [11, 13]
        broken = json.loads(
            db.execute(
                "SELECT record FROM outcomes WHERE id=?", (tid + ".outcome",)
            ).fetchone()[0]
        )
        broken["support"]["window"]["witnesses"][0][1]["row_key"] = 7
        db.execute(
            "UPDATE outcomes SET record=? WHERE id=?",
            (json.dumps(broken), tid + ".outcome"),
        )
        with pytest.raises(ValueError, match="original delivered collection"):
            scene_consequences(db, SimpleNamespace(read=read))
    finally:
        db.close()
