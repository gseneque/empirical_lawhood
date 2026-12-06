# SPDX-License-Identifier: MPL-2.0
"""Quake-specific archive equivalence, crash and live read-through controls."""

from pathlib import Path
import json

import pytest

from empirical_lawhood.adapters.quake import rolling_blocks as blocks
from empirical_lawhood.adapters.quake.rolling_export import (
    finalize_demo,
    restore,
    restore_demo,
)
from empirical_lawhood.adapters.quake.rolling_store import RollingQuakeStore
from empirical_lawhood.storage.operational_encounter import ExternalEncounterStore
from tests.test_recursive_public_service import _plane

pytestmark = pytest.mark.conformance


@pytest.mark.parametrize("local_staging", [False, True])
def test_live_archive_restores_standard_publications_and_ordered_demo(
    tmp_path, local_staging
):
    root = tmp_path / "data"
    plane = _plane(root)
    name = "selected-quake"
    demo = tmp_path / "world.mvd"
    guard = b"\x09//el_native " + b"ab" * 16 + b" 1" * 13 + b"\n\x00"
    demo.write_bytes(b"original" + guard)
    demo.with_suffix(".txt").write_bytes(b"original companion")

    stage = tmp_path / "local-stage"
    if local_staging:
        stage.mkdir(mode=0o700)

    def selected():
        return RollingQuakeStore(
            plane,
            name,
            minimum_free_bytes=0,
            work=tmp_path,
            retention={
                "format": "quake-xz6-v1",
                "block_seconds": 300,
                "demo": str(demo),
                **({"staging_directory": str(stage)} if local_staging else {}),
            },
        )

    store = selected()
    wire = (
        '{"channel":"ordinary_server_packet","packet_hex":"'
        + guard.hex()
        + '","sequence":12,"x":0.015625}'
    )
    event = {"raw_json": wire, "payload_sha256": blocks.digest(wire.encode())}
    segment = {
        "kind": "primary-event-segment",
        "epoch": 1,
        "segment": 1,
        "events": [event],
    }
    req = {"request_json": '{"request_sequence":9}', "kind": "test"}
    key = "operations/token/request.json"
    cp = {
        "kind": "actor-checkpoint",
        "epoch": 1,
        "segment": 1,
        "actor": {"text": "0" * 20000},
    }
    docs = {
        "manifest.json": {"test": True},
        "epochs/00000001/segments/000001.json": segment,
        key: req,
    }
    with store.owner_lock():
        for path, val in docs.items():
            store.publish(path, val)
        reference = store.primary_reference(
            "epochs/00000001/segments/000001.json", segment
        )
        cp["primary_segment"] = reference
        checkpoint = store.publish("epochs/00000001/checkpoints/000001.json", cp)
        hint = {"epoch": 1, "segment": 1, "checkpoint": checkpoint}
        store.set_cursor(hint)
        store.rotate()
        for job in store.jobs.values():
            job.result()
        store.check_jobs()
        assert store.read_ref(reference) == segment
        assert store.read_ref(checkpoint) == cp
        assert store.uncheckpointed_requests(9) == (req,)
        assert store.uncheckpointed_requests(10) == ()
        assert list(store.matching("operations/token", "request*.json")) == [
            "request.json"
        ]
        store.publish(
            "operations/token/terminal-00000002-0000000000000005.json", {"later": True}
        )
        with pytest.raises(ValueError, match="conflicting immutable"):
            store.publish(key, {"request_json": '{"request_sequence":10}'})
        assert store.publish(key, req)["path"] == key
        with demo.open("ab") as f:
            f.write(b"tail" + guard)
    # A lost rebuildable cursor selects the original archived bytes including compressed actor state.
    store.path("cursor.json").unlink()
    if local_staging:
        (stage / "cursor.json").unlink()
    later = selected()
    with later.owner_lock():
        assert later.rebuild_cursor() == (hint, cp)
        assert len(list(later.matching("operations/token", "*.json"))) == 2
    with demo.open("ab") as f:
        f.write(b"after recorder")
    original = demo.read_bytes()
    selection = selected()
    with pytest.raises(BlockingIOError):
        from empirical_lawhood.storage.file_locks import exclusive_file_lock

        with exclusive_file_lock(tmp_path / "server.lock"):
            finalize_demo(selection)
    assert demo.exists()
    final = finalize_demo(selected())
    assert not demo.exists() and final["sha256"] == blocks.digest(original)
    assert finalize_demo(selected()) == final
    if local_staging:
        stage.rename(tmp_path / "detached-stage")
    # Restore to a separate, caller-selected root and use the ordinary typed reader on it.
    import tempfile

    with tempfile.TemporaryDirectory(dir=tmp_path.parent) as work:
        standalone = Path(work) / "original.mvd"
        assert restore_demo(selected(), standalone)["sha256"] == final["sha256"]
        assert standalone.read_bytes() == original
        dest = Path(work) / "restore"
        restore(selected(), dest)
        assert (dest / "demos/world.mvd").read_bytes() == original
        assert (dest / "demos/world.txt").read_bytes() == b"original companion"
        from dataclasses import replace
        from empirical_lawhood.storage.artifacts import (
            ExternalArtifactPlane,
            GuardedExternalRoot,
        )

        contract = replace(
            plane.root.contract,
            canonical_path=str(dest / "artifacts"),
            required_mount_path=str(dest / "artifacts"),
        )
        restored_plane = ExternalArtifactPlane(
            GuardedExternalRoot(contract, plane.root.inspector),
            validators=plane.validators,
        )
        original_store = ExternalEncounterStore(restored_plane, name)
        assert original_store.read_ref(checkpoint) == cp
        assert (
            original_store.bounded_records(epoch=1, first=1, count=1)["records"][0][
                "primary"
            ]
            == segment
        )
        row = (dest / "artifacts" / name / key).read_bytes()
        marker = json.loads(
            (dest / "artifacts" / name / (key + ".manifest.json")).read_bytes()
        )["value"]["commit_marker_relative_path"]
        assert (dest / "artifacts" / marker).is_file() and json.loads(row)[
            "value"
        ] == req
        assert original_store.read("manifest.json") == docs["manifest.json"]
        assert (
            dest / "artifacts" / name / "epochs/00000001/checkpoints/000001.json"
        ).read_bytes() == selection.find(checkpoint["path"]).original(
            checkpoint["path"]
        )[1]


def test_interrupted_seal_keeps_evidence_and_rejects_corruption(tmp_path):
    demo = tmp_path / "test.mvd"
    demo.write_bytes(b"demo")
    st = demo.stat()
    hot = tmp_path / "00000001.hot"
    cut = {"scope": "test", "identity": [st.st_dev, st.st_ino], "start": 0, "end": 4}
    hot.with_suffix(".cut").write_bytes(blocks.document(cut))
    hot.write_bytes(blocks.JOURNAL + b"abc")
    receipt = blocks.seal_block(hot, demo)
    with hot.with_suffix(".qxz").open("rb") as f:
        original, data, head = blocks.decode(f, lambda row: None)
    assert (
        original == receipt["journal_sha256"]
        and data == b"demo"
        and head["tail"] == "YWJj"
    )
    # Interrupted between verified pack publication and retiring the original hot file.
    hot.write_bytes(blocks.JOURNAL + b"abc")
    assert blocks.seal_block(hot, demo) == receipt
    hot.write_bytes(blocks.JOURNAL + b"abc")
    archive = hot.with_suffix(".qxz")
    archive.write_bytes(archive.read_bytes()[:-3])
    with pytest.raises((ValueError, EOFError)):
        blocks.seal_block(hot, demo)
    assert hot.read_bytes() == blocks.JOURNAL + b"abc"


def test_disk_floor_preserves_hot_bytes(tmp_path):
    demo = tmp_path / "world.mvd"
    demo.write_bytes(b"native")
    st = demo.stat()
    hot = tmp_path / "00000001.hot"
    raw = blocks.JOURNAL
    hot.write_bytes(raw)
    hot.with_suffix(".cut").write_bytes(
        blocks.document(
            {
                "scope": "test",
                "identity": [st.st_dev, st.st_ino],
                "start": 0,
                "end": 6,
                "minimum_free_bytes": 2**60,
            }
        )
    )
    with pytest.raises(OSError, match="reserve"):
        blocks.seal_block(hot, demo)
    assert hot.read_bytes() == raw and not hot.with_suffix(".receipt").exists()
