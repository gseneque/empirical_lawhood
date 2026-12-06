# SPDX-License-Identifier: MPL-2.0
"""Focused released-view contracts and passive HTTP boundary checks."""
import copy
import hashlib
import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from empirical_lawhood.api.live_view import MAX_BYTES, SnapshotPublisher, canonical, prepare, publish_source, quake_snapshot, read_json, validate_learning, validate_snapshot
from empirical_lawhood.workbench.live_viewer import ViewCache, make_server

pytestmark = pytest.mark.conformance
ROOT = Path(__file__).resolve().parents[1]


def released(sequence=1):
    return dict(schema="quake.encounter-view.v1", encounter_id="encounter-one", actor_id="actor-one",
        dependence_root="encounter-one", source_generation="encounter-one-feed", producer_sequence=sequence,
        producing_source_revision="retained-test-source", source_reference="quake:public-record",
        observation_count=3, status="inactive-no-initiation", initiation={"status": "absent"},
        last_source_at={"clock_id": "client-native", "coordinate": 12.5, "unit": "s"},
        last_available_at={"clock_id": "host-monotonic-process-one", "coordinate": 99.0, "unit": "s"},
        last_sampled_at_utc="2026-11-25T10:00:00+00:00", collected_at_utc="2026-11-25T10:00:01+00:00",
        recorder={"healthy": True}, coverage={"from_sequence": 1, "to_sequence": 3, "complete": True, "gaps": []},
        events=[dict(sequence=3, kind="observation-available", source_reference="quake:event:3",
            occurred_at={"clock_id": "client-native", "coordinate": 12.5, "unit": "s"},
            available_at_utc="2026-11-25T10:00:00+00:00", summary="An ordinary participant observation arrived.")],
        worldline=[], media={"youtube_video_id": None, "alignment": "unknown", "camera_tracking": "unknown"})


def snapshot(sequence=1):
    return quake_snapshot(released(sequence), now="2026-11-25T10:00:02+00:00")


def online_learning():
    """Synthetic contract operands; these are not claims about native learning."""
    def record(identifier, status, summary, **values):
        return dict(id=identifier, status=status, summary=summary, source_input_sequence=3, **values)
    return dict(schema="el.online-inquiry-view.v1", version=1, status="active", observations_consumed=3,
        transitions_observed=2, model_updates=2, prospective_assessments=1,
        selection_criterion="Resolve a missing condition of a locally tested response prediction.",
        evidence_ceiling="NON_PROMOTABLE",
        questions=[record("question-1", "open", "Does the retained context support this receiver prediction?")],
        predictions=[record("prediction-1", "sealed", "A prediction was retained before the later receiver sample.",
            proposal_id="proposal-1", predicted={"coordinate-1": "0.123456789012345678901"}, support="2")],
        assessments=[record("assessment-1", "unevaluable", "The later receiver was missing.",
            proposal_id="proposal-1", error=None, observed=None)],
        regularities=[record("regularity-1", "local-candidate", "The selected local candidate lacks sufficient later assessments.", model_id="model-1", support="2")],
        prerequisites=[record("requirement-1", "proposed", "A supplied observation could test this missing condition; joined use is unresolved.", requirement_id="requirement-1")],
        actions=[record("action-1", "selected", "The learner selected an experiment from its retained state.", proposal_id="proposal-1")])


def test_active_inquiry_preserves_exact_owner_records_and_separates_respawn():
    source = released()
    source.update(status="active-online-el", initiation={"status": "online-el-bootstrap"},
        learning=online_learning(), infrastructure={"automatic_respawn": True, "last_action": {
            "purpose": "participant-infrastructure", "id": "automatic-respawn-1", "accepted_at_ns": "123456789123456789"}})
    value = quake_snapshot(source)
    assert value["version"] == "1.2.0"
    assert value["state"]["activity"] == "active"
    assert value["learning"] == source["learning"]
    assert value["learning"]["predictions"][0]["predicted"]["coordinate-1"] == "0.123456789012345678901"
    assert value["learning"]["assessments"][0]["observed"] is None
    assert value["learning"]["assessments"][0]["error"] is None
    assert value["question"] == source["learning"]["questions"][-1]["summary"]
    assert "local evidence limits" in value["state"]["scientific_disposition"]
    assert [item["label"] for item in value["quantities"]] == ["Recorded observations"]
    assert value["infrastructure"]["last_action"]["accepted_at_ns"] == "123456789123456789"
    assert len(value["learning"]["actions"]) == 1
    source["learning"]["questions"][0]["summary"] = "Source was mutated later."
    assert value["learning"]["questions"][0]["summary"] != source["learning"]["questions"][0]["summary"]


def test_inquiry_does_not_hide_failure_or_relabel_native_video_alignment():
    source = released()
    source.update(status="recorder-failed", recorder={"healthy": False}, learning=online_learning())
    source["media"]["youtube_video_id"] = "AbCdEf123_-"
    value = quake_snapshot(source)
    assert value["state"]["activity"] == "interrupted"
    assert "Primary recording failed" in value["activity_detail"]
    assert value["media"]["alignment"] == "unknown"
    assert value["learning"]["prerequisites"][0]["status"] == "proposed"
    assert value["learning"]["regularities"][0]["status"] == "local-candidate"


def online_organisation():
    """Released v2 operands exercise presentation, not an encounter outcome."""
    value = online_learning()
    value.update(schema="el.online-inquiry-view.v2", version=2,
        repertoire=[dict(id="operation-1", status="local-candidate", summary="A retained relation needs its observed condition.",
            source_input_sequence=3, related_ids=["record-1"], support={"receiver_channels": ["s0"], "uses": 1})],
        operative_records=[dict(id="record-1", status="available", summary="An earlier received distinction is retained.",
            source_input_sequence=3, related_ids=["operation-1"], support={"role": "observation", "record_sequences": [1, 3], "required_by": ["operation-1"]})],
        active_work=dict(id="work-1", kind="ordinary-contact", status="selected", question_id=None,
            operation_id=None, requirement_id=None, source_input_sequence=3, record_sequences=[1, 3],
            reason="An inherited bounded contact is selected without a scientific question."))
    return value


def test_interrupted_historical_reopenings_keep_source_identity_and_public_bounds():
    from hashlib import sha256
    from empirical_lawhood.api.live_view import canonical
    source = released()
    source.update(status='source-disconnected', intake_status='stopped', learning=online_organisation())
    item = source['learning']['questions'][0]
    prefix = 'Re-establish an interrupted question in fresh context: '
    item['summary'] = prefix * 102 + 'Which condition is missing?'
    original = canonical(source)
    result = quake_snapshot(source)
    assert canonical(source) == original and result['identity']['source_sha256'] == sha256(original).hexdigest()
    assert result['learning']['questions'][0]['summary'] == prefix + 'Which condition is missing?'
    assert result['state']['activity'] == 'interrupted' and result['state']['recording'] == 'Primary recording interrupted'
    item['summary'] = prefix * 102 + 'q' * 2049
    with pytest.raises(ValueError):
        quake_snapshot(source)


def test_organisation_view_preserves_use_dependencies_and_absent_question():
    source = released()
    source.update(status="active-online-el", learning=online_organisation())
    value = quake_snapshot(source)
    assert value["learning"] == source["learning"]
    assert value["learning"]["active_work"]["question_id"] is None
    assert value["question"] == "What happens when an EL actor encounters a continuing Quake world?"
    assert value["learning"]["repertoire"][0]["related_ids"] == ["record-1"]
    assert value["learning"]["operative_records"][0]["support"]["record_sequences"] == [1, 3]
    assert all("model updates" not in item["label"].lower() for item in value["quantities"])
    source["learning"]["active_work"]["question_id"] = "question-1"
    assert quake_snapshot(source)["question"] == source["learning"]["questions"][0]["summary"]
    source["learning"]["active_work"] = None
    assert quake_snapshot(source)["learning"]["active_work"] is None


def test_complete_record_dependencies_are_preserved_with_an_explicit_bound():
    value = online_organisation()
    sequences = list(range(1, 2049))
    value["active_work"].update(source_input_sequence=4096, record_sequences=sequences.copy())
    record = value["operative_records"][0]
    record["source_input_sequence"] = 4096
    record["support"]["record_sequences"] = sequences.copy()
    validated = validate_learning(value)
    assert validated["active_work"]["record_sequences"] == sequences
    assert validated["operative_records"][0]["support"]["record_sequences"] == sequences
    for target in (value["active_work"], record["support"]):
        target["record_sequences"] = sequences + [2049]
        with pytest.raises(ValueError, match="bound|availability"):
            validate_learning(value)
        target["record_sequences"] = [4097]
        with pytest.raises(ValueError, match="availability"):
            validate_learning(value)
        target["record_sequences"] = sequences.copy()


@pytest.mark.parametrize("mutate", [
    lambda v: v["active_work"].update(record_sequences=[4]),
    lambda v: v["operative_records"][0]["support"].update(record_sequences=[4]),
    lambda v: v["operative_records"][0]["support"].update(required_by="operation-1"),
    lambda v: v["active_work"].update(reason="/workspace/private/record"),
    lambda v: v["active_work"].pop("question_id"),
    lambda v: v["repertoire"][0].update(related_ids="record-1"),
    lambda v: v.update(operative_records=v["operative_records"] * 17),
])
def test_organisation_projection_rejects_unavailable_or_unselected_records(mutate):
    value = online_organisation()
    mutate(value)
    with pytest.raises(ValueError):
        validate_learning(value)


@pytest.mark.parametrize("mutate", [
    lambda v: v.update(schema="el.online-inquiry-view.v99"),
    lambda v: v["questions"][0].update(summary="/workspace/private/result"),
    lambda v: v.update(actions=v["actions"] * 17),
    lambda v: v["questions"].append(copy.deepcopy(v["questions"][0])),
    lambda v: v["predictions"][0].update(predicted={"coordinate-1": "NaN"}),
    lambda v: v["predictions"][0].update(predicted={"coordinate-1": 0.125}),
    lambda v: v["questions"][0].pop("source_input_sequence"),
    lambda v: v.update(model_updates=2**53),
    lambda v: v["questions"][0].update(private_state={"arbitrary": "not selected"}),
])
def test_invalid_or_unselected_inquiry_details_do_not_enter_public_view(mutate):
    learning = online_learning()
    mutate(learning)
    with pytest.raises(ValueError):
        validate_learning(learning)


@pytest.mark.parametrize("revision", ["1.0.0", "1.1.0"])
def test_retained_v1_windows_remain_readable_without_fabricated_learning(tmp_path, revision):
    historical = snapshot()
    historical["version"] = revision
    if revision == "1.0.0":
        historical.pop("learning")
        historical.pop("infrastructure")
    else:
        historical["learning"] = online_learning()
    historical["publication"].pop("sequence_basis")
    assert validate_snapshot(historical)
    publisher = SnapshotPublisher(tmp_path)
    assert publisher.publish(historical)
    current = snapshot(2)
    current["learning"] = online_learning()
    assert publisher.publish(current)
    cache = ViewCache(tmp_path)
    cache.refresh()
    served = json.loads(cache.get_snapshot("quake")[1])
    assert served["learning"]["assessments"][0]["status"] == "unevaluable"
    assert len(cache.histories["quake"]) == 2
    if revision == "1.0.0":
        assert "learning" not in historical
    else:
        assert historical["learning"]["schema"] == "el.online-inquiry-view.v1"
        assert "active_work" not in historical["learning"]


def test_reserved_emergency_publication_does_not_invent_missing_checkpoints(tmp_path):
    def window(sequence, emergency=False):
        source = released(sequence)
        source["publication_sequence_basis"] = "checkpoint-with-emergency-slot"
        if emergency:
            source.update(status="recorder-failed", recorder={"healthy": False},
                projection_origin="emergency-health-last-authenticated-checkpoint")
        return quake_snapshot(source, now="2026-11-25T10:00:02+00:00")

    publisher = SnapshotPublisher(tmp_path)
    assert publisher.publish(window(2))
    assert publisher.publish(window(4))
    normal, _ = read_json(tmp_path / "quake.json")
    assert normal["coverage"]["gaps"] == []
    emergency = window(5, emergency=True)
    assert publisher.publish(emergency)
    assert not publisher.publish(emergency)
    assert "last authenticated checkpoint" in emergency["activity_detail"]
    assert emergency["state"]["activity"] == "interrupted"
    assert emergency["quantities"] == normal["quantities"]
    assert publisher.publish(window(10))
    skipped, _ = read_json(tmp_path / "quake.json")
    assert skipped["coverage"]["gaps"] == ["Presentation checkpoint gap: 3–4; primary recording status is independent"]
    assert not publisher.publish(window(10))
    changed_meaning = window(12)
    changed_meaning["publication"]["sequence_basis"] = "publication-ordinal"
    with pytest.raises(ValueError, match="replacement"):
        publisher.publish(changed_meaning, replace_selection=True)


def test_real_released_rubisco_uses_exact_source_bytes_and_retains_limits(tmp_path):
    manifest = prepare(tmp_path, ROOT)
    value, _ = read_json(tmp_path / "rubisco.json")
    original_path = ROOT / "programmes/biology/photosynthesis/records/gp-precursor-release.json"
    original = json.loads(original_path.read_text())
    assert manifest["evidence"][original_path.name]["sha256"] == hashlib.sha256(original_path.read_bytes()).hexdigest()
    assert value["quantities"][0]["value"] == original["accounting"]["native_calls"] == 132
    assert value["quantities"][2]["value"] is None
    assert value["visual"]["atoms"] == []
    assert len(value["visual"]["series"]) == 8
    for series in value["visual"]["series"]:
        assert series["points"] == [[frame[0], frame[1]] for frame in original["trajectories"][series["label"]]["frames"]]
    assert value["time"]["observation_utc_interval"] is None
    assert value["state"]["activity"] == "recorded"
    assert "not recorded" in value["identity"]["source_revision"]
    assert len(value["identity"]["materials"]) == 4
    assert any("FTR-01" in row["label"] for row in value["evidence"])


def test_quake_adapter_retains_separate_native_availability_publication_and_inactivity():
    value = snapshot()
    assert value["time"]["source"]["coordinate"] == 12.5
    assert value["time"]["available"]["coordinate"] == 99
    assert value["time"]["sampled_at_utc"] != value["time"]["published_at_utc"]
    assert value["state"]["activity"] == "idle"
    assert value["state"]["initiation"] == "No initiating mechanism supplied"
    assert value["media"] is None
    assert value["events"][0]["origin"] == "observed"


def test_duplicate_conflict_regression_identity_substitution_and_forward_gap(tmp_path):
    publisher = SnapshotPublisher(tmp_path)
    one = snapshot()
    assert publisher.publish(one)
    initial_bytes = (tmp_path / "quake.json").read_bytes()
    assert not publisher.publish(one)
    assert (tmp_path / "quake.json").read_bytes() == initial_bytes
    conflict = copy.deepcopy(one)
    conflict["findings"] = ["Substituted result"]
    with pytest.raises(ValueError, match="conflicting"):
        publisher.publish(conflict)
    with pytest.raises(ValueError, match="regressed"):
        publisher.publish(snapshot(0))
    wrong = snapshot(2)
    wrong["identity"]["actor_id"] = "other-actor"
    with pytest.raises(ValueError, match="replacement"):
        publisher.publish(wrong, replace_selection=True)
    assert publisher.publish(snapshot(4))
    four, _ = read_json(tmp_path / "quake.json")
    assert "2–3" in four["coverage"]["gaps"][-1]
    assert not publisher.publish(snapshot(4))
    replacement = snapshot(0)
    replacement["identity"]["publisher_generation"] = "new-feed"
    replacement["identity"]["actor_id"] = "new-actor"
    with pytest.raises(ValueError, match="replacement"):
        publisher.publish(replacement)
    assert publisher.publish(replacement, replace_selection=True)


@pytest.mark.parametrize("mutate", [
    lambda v: v.update(version="9.0.0"),
    lambda v: v.update(programme="other"),
    lambda v: v["identity"].update(source_reference="/home/private/run"),
    lambda v: v["time"]["source"].update(coordinate=float("nan")),
    lambda v: v["time"].update(observation_utc_interval={"earliest":"2026-11-25T10:00:10Z","latest":"2026-11-25T10:00:00Z"}),
    lambda v: v.update(evidence=[{"label":"private link","url":"javascript:alert(1)","sha256":None}]),
    lambda v: v.update(media={"youtube_video_id":"not-valid","encounter_id":"encounter-one","camera":"camera","camera_tracking":"unknown","alignment":"unknown","capture_segment":None,"represented_interval":None}),
    lambda v: v.update(events=v["events"]*65),
    lambda v: v.update(secret="not a released field"),
])
def test_invalid_inputs_are_rejected(mutate):
    value = snapshot()
    mutate(value)
    with pytest.raises((ValueError, TypeError)):
        validate_snapshot(value, "quake")


def test_duplicate_source_watch_does_not_freshen_original_sample_or_publication(tmp_path):
    source_path = tmp_path / "source.json"
    source_path.write_bytes(canonical(released()))
    destination = tmp_path / "cache"
    assert publish_source(destination, source_path)
    before = (destination / "quake.json").read_bytes()
    assert not publish_source(destination, source_path)
    assert (destination / "quake.json").read_bytes() == before


def test_history_bound_and_expired_release(tmp_path):
    publisher = SnapshotPublisher(tmp_path)
    for sequence in range(40):
        publisher.publish(snapshot(sequence))
    assert len(list((tmp_path / "history" / "quake").glob("*.json"))) == 32
    current = snapshot(40)
    current["publication"]["expires_at_utc"] = "2020-01-01T00:00:00Z"
    publisher.publish(current)
    cache = ViewCache(tmp_path)
    cache.refresh()
    assert cache.get_snapshot("quake")[0] == 410


def test_cache_rejects_changed_bytes_without_selected_publication(tmp_path):
    SnapshotPublisher(tmp_path).publish(snapshot())
    cache = ViewCache(tmp_path)
    cache.refresh()
    assert cache.get_snapshot("quake")[0] == 200
    changed = snapshot()
    changed["identity"]["actor_id"] = "substituted-actor"
    (tmp_path / "quake.json").write_bytes(canonical(changed))
    cache.refresh()
    assert cache.get_snapshot("quake")[0] == 503


def test_http_is_cache_only_read_only_and_navigation_survives_inactive_sources(tmp_path, monkeypatch):
    prepare(tmp_path, ROOT)
    server, cache = make_server(tmp_path, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_port}"
    try:
        # No filesystem call is needed by any HTTP request once the cache is prepared.
        def forbidden(*args, **kwargs):
            raise AssertionError("visitor request attempted file I/O")
        monkeypatch.setattr(Path, "open", forbidden)
        for route in ("/rubisco", "/quake", "/api/snapshots/rubisco", "/api/snapshots/quake", "/api/history/rubisco", "/evidence/gp-precursor-release.json", "/health"):
            with urlopen(root + route) as response:
                assert response.status == 200
                assert response.headers["X-Content-Type-Options"] == "nosniff"
                assert response.read()
        with pytest.raises(HTTPError) as error:
            urlopen(Request(root + "/api/snapshots/quake", data=b"{}", method="POST"))
        assert error.value.code == 405
        with pytest.raises(HTTPError) as error:
            urlopen(root + "/evidence/../../pyproject.toml")
        assert error.value.code == 404
        raw = json.loads(urlopen(root + "/health").read())
        assert raw["native_calls"] == raw["scientific_reconstruction_calls"] == 0
        assert cache.reloads == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_snapshot_size_limit_and_wrong_endpoint():
    value = snapshot()
    with pytest.raises(ValueError, match="wrong programme"):
        validate_snapshot(value, "rubisco")
    value["question"] = "x" * (MAX_BYTES + 1)
    with pytest.raises(ValueError):
        validate_snapshot(value)


def test_preparation_refuses_existing_cache_before_mutation(tmp_path):
    (tmp_path / "keep.txt").write_text("existing")
    with pytest.raises(ValueError, match="empty"):
        prepare(tmp_path, ROOT)
    assert list(tmp_path.iterdir()) == [tmp_path / "keep.txt"]


def test_geometry_requires_finite_coordinates_bound_to_explicit_atoms():
    value = snapshot()
    value["visual"].update(kind="geometry", atoms=[dict(id="Mg1", element="Mg", residue="site1", position=[1., 2., 3.], source_reference="original:atom1")], bonds=[["Mg1", "missing"]])
    with pytest.raises(ValueError, match="bond"):
        validate_snapshot(value)
    value["visual"]["bonds"] = []
    assert validate_snapshot(value)
    value["visual"]["atoms"][0]["position"][0] = float("inf")
    with pytest.raises(ValueError, match="nonfinite"):
        validate_snapshot(value)


def test_actual_actor_projection_passes_publisher_and_cache_without_clock_or_identity_loss(tmp_path):
    from empirical_lawhood.execution.operational_encounter import OperationalEncounter
    from tests.test_quake_encounter import Bridge, manifest, message, store_at
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest(message(1))
        owner.ingest(message(2))
        owner.flush()
        first = owner.projection()
        assert first == owner.projection()
        projected = quake_snapshot(first, now="2026-11-25T11:00:00Z")
        assert projected["identity"]["actor_id"] == first["actor_id"]
        assert projected["time"]["available"]["coordinate"] == first["last_available_at"]["coordinate"]
        assert isinstance(projected["time"]["available"]["coordinate"], str)
        assert projected["time"]["source"] is None
        assert projected["time"]["freshness_basis"] == "actor-availability"
        assert projected["visual"]["series"][0]["points"] == [[1, 1.5], [2, 1.5]]
        publisher = SnapshotPublisher(tmp_path / "view")
        assert publisher.publish(projected)
        assert not publisher.publish(projected)
        cache = ViewCache(tmp_path / "view")
        cache.refresh()
        assert cache.get_snapshot("quake")[0] == 200
        owner.ingest(message(3))
        owner.flush()
        second = quake_snapshot(owner.projection())
        assert second["identity"]["sequence"] > projected["identity"]["sequence"]
        assert publisher.publish(second)
        cache.refresh()
        served = json.loads(cache.get_snapshot("quake")[1])
        assert served["quantities"][0]["value"] == 3
        assert not bridge.calls


def test_actual_online_learner_roundtrip_preserves_prospective_records_and_delivery_scope(tmp_path):
    """Real learner/owner composition with disclosed synthetic sensory inputs."""
    from empirical_lawhood.adapters.quake.observations import control_menu, native_operands, receipt_evidence, sensory
    from empirical_lawhood.execution.operational_encounter import OperationalEncounter
    from empirical_lawhood.methods.online_el import OnlineELOrganization
    from tests.test_quake_encounter import Bridge, manifest, message, store_at

    store, bridge = store_at(tmp_path), Bridge()
    bridge.receipt = {"status": "partially_applied", "terminal": True, "requested_ms": 64,
        "server_applied_ms": 52, "control_values_received": True}
    selected = {**manifest(), "purpose": "initial-open-encounter", "auto_respawn": False}

    def observation(sequence, position):
        return message(sequence, bridge_instance="bridge.viewer-fixture", world_instance="world.viewer-fixture",
            world_generation=1, connection_generation=1, body_generation=2,
            client_time=sequence * 0.1, server_time=sequence * 0.1,
            represented_client_prediction_time=sequence * 0.1,
            position=[position, 1.5, 2.0], velocity=[0.0, 0.0, 0.0],
            view_angles=[0.0, 0.0, 0.0], input_view_angles=[0.0, 0.0, 0.0], health=100)

    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=selected, bridge=bridge,
            organization_factory=OnlineELOrganization, sensory_mapper=sensory, receipt_mapper=receipt_evidence)
        position = 0.0
        current = observation(1, position)
        owner.ingest(current)
        owner.flush()
        for step in range(5):
            proposal = owner.actor.propose({"controls": control_menu(), "duration_ms": 64})
            assert proposal is not None
            request = {"request_id": f"viewer-fixture.{step + 1}", "request_sequence": owner.next_request_sequence,
                "bridge_instance": current["bridge_instance"], "world_instance": current["world_instance"],
                "world_generation": 1, "connection_generation": 1, "body_generation": 2,
                "expires_client_time": current["client_time"] + 1.0,
                "expires_server_time": current["server_time"] + 1.0,
                **native_operands(proposal, current)}
            receipt = owner.submit(request, proposal=proposal, origin="online-el")
            # The contact-return shortcut is not the ordered sensory channel.
            # Retain the original receipt event before a later receiver sample.
            owner.ingest({**receipt, "schema": "el.quake.client.v1", "type": "receipt",
                "sequence": current["sequence"] + 1, "bridge_instance": current["bridge_instance"],
                "world_instance": current["world_instance"], "world_generation": 1,
                "connection_generation": 1, "body_generation": 2, "request_sequence": request["request_sequence"],
                "requested_impulse": request["impulse"], "server_received_impulse": request["impulse"]})
            owner.flush()
            position += 0.05 + 0.1 * float(proposal["controls"]["a0"])
            current = observation(current["sequence"] + 2, position)
            owner.ingest(current)
            owner.flush()
        source = owner.projection()
        actual = owner.actor.projection()
        assert source["learning"] == actual
        value = quake_snapshot(source)
        assert value["learning"] == actual
        assert value["state"]["activity"] == "active"
        assert value["learning"]["transitions_observed"] == 5
        assert value["learning"]["prospective_assessments"] > 0
        assert value["learning"]["questions"] and value["learning"]["predictions"]
        assert value["learning"]["assessments"] and value["learning"]["regularities"]
        compared = [record for record in value["learning"]["assessments"] if "gain" in record]
        assert compared and compared[-1]["support"]["actual_duration_ms"] == 52
        assert compared[-1]["support"]["requested_duration_ms"] == 64
        assert compared[-1]["advantage"] in {"better", "tied", "worse", "out-of-scope"}
        assert compared[-1]["use"]["role"]
        assert value["infrastructure"] == {"automatic_respawn": False, "last_action": None}
        assert value["time"]["source"] is None
        assert value["time"]["freshness_basis"] == "actor-availability"
        publisher = SnapshotPublisher(tmp_path / "active-view")
        assert publisher.publish(value)
        cache = ViewCache(tmp_path / "active-view")
        cache.refresh()
        served = json.loads(cache.get_snapshot("quake")[1])
        assert served["learning"] == actual
        assert len(bridge.calls) == 5


def test_missing_native_time_does_not_turn_actor_delivery_into_native_sample_time():
    source = released()
    source["last_sampled_at_utc"] = None
    source["last_source_at"] = None
    source["last_available_at_utc"] = "2026-11-25T10:00:00Z"
    source["last_available_at"]["coordinate"] = "123456789123456789"
    value = quake_snapshot(source)
    assert value["time"]["sampled_at_utc"] is None
    assert value["time"]["source"] is None
    assert value["time"]["available"]["coordinate"] == "123456789123456789"
    assert value["time"]["freshness_basis"] == "actor-availability"
    assert value["time"]["observation_utc_interval"]["earliest"] == source["last_available_at_utc"]


def test_withdrawal_clears_public_windows_and_selected_evidence_without_touching_source(tmp_path):
    from empirical_lawhood.api.live_view import main
    prepare(tmp_path, ROOT)
    cache = ViewCache(tmp_path)
    cache.refresh()
    assert cache.evidence
    original = (ROOT / "programmes/biology/photosynthesis/records/gp-precursor-release.json").read_bytes()
    main(["withdraw", "--directory", str(tmp_path), "--programme", "rubisco", "--reason", "Released fields withdrawn."])
    cache.refresh()
    displayed = json.loads(cache.get_snapshot("rubisco")[1])
    assert displayed["state"]["activity"] == "unavailable"
    assert displayed["identity"]["run_id"] == "source-withdrawn"
    assert cache.evidence == {}
    assert len(cache.histories["rubisco"]) == 1
    assert (ROOT / "programmes/biology/photosynthesis/records/gp-precursor-release.json").read_bytes() == original
