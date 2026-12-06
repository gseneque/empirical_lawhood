# SPDX-License-Identifier: MPL-2.0
"""Focused encounter custody, active composition and continuation controls."""
from copy import deepcopy
import json

import pytest

from empirical_lawhood.execution.operational_encounter import OperationalEncounter
from empirical_lawhood.storage.operational_encounter import ExternalEncounterStore
from tests.test_recursive_public_service import _plane

pytestmark = pytest.mark.conformance


class Bridge:
    def __init__(self):
        self.calls = []
        self.receipt = {'status': 'unknown_effect_do_not_repeat'}

    def submit(self, request):
        self.calls.append(deepcopy(request))
        return {**self.receipt, 'request_id': request['request_id']}

    def reconcile(self, request_id):
        return {**self.receipt, 'request_id': request_id}


def manifest():
    return {'encounter_id': 'quake.fixture', 'world_id': 'world.one', 'actor_id': 'actor.one',
        'purpose': 'disposable-engineering-commissioning',
        'dependence_root': 'root.one', 'source_generation': 1, 'source_revision': 'a' * 40,
        'events_per_segment': 2, 'segments_per_epoch': 3, 'maximum_pending_effects': 4}


def message(sequence, **extra):
    return {'schema': 'el.quake.client.v1', 'type': 'observation', 'channel': 'client_state', 'sequence': sequence,
        'source_clock': sequence / 72, 'position': [sequence, 1.5, 2], **extra}


def request():
    return {'request_id': 'request.one', 'request_sequence': 1, 'bridge_instance': 'bridge.one',
        'world_instance': 'world.boot.a',
        'world_generation': 1, 'connection_generation': 1, 'body_generation': 1,
        'expires_client_time': 20.0, 'expires_server_time': 20.0, 'duration_ms': 32,
        'angles': [0, 15, 0], 'forwardmove': 12, 'sidemove': 12, 'upmove': 0,
        'buttons': 2, 'impulse': 0}


def store_at(tmp_path):
    return ExternalEncounterStore(_plane(tmp_path / 'custody'), 'selected/encounter')


class RecordedOrganization:
    """A runtime protocol fixture, never selected by the public application."""

    def __init__(self, state=None):
        self.state = deepcopy(state or {'observations_consumed': 0, 'last_input_sequence': 0,
            'initiation_status': 'fixture', 'breaks': [], 'contacts': [], 'receipts': [],
            'sensory_inputs': 0, 'selections': 0})
        self.offer = True

    def consume(self, event):
        self.state['observations_consumed'] += 1
        self.state['last_input_sequence'] = event['sequence']
        self.state['sensory_inputs'] += event.get('sensory') is not None

    def propose(self, context):
        self.state['selections'] += 1
        if not self.offer:
            return None
        return {'proposal_id': 'fixture.' + str(self.state['selections']), 'duration_ms': 64,
            'controls': {item['id']: '1' if item['id'] == 'a0' else '0' for item in context['controls']},
            'scientific': {'fixture': True, 'cutoff': self.state['last_input_sequence']}}

    def note_contact(self, proposal, request, receipt=None):
        self.state['contacts'].append({'proposal_id': proposal['proposal_id'], 'request_id': request['request_id']})

    def receipt(self, receipt, event_sequence=None):
        self.state['receipts'].append({'request_id': receipt['request_id'], 'event_sequence': event_sequence})

    def continuity_break(self, reason):
        self.state['breaks'].append(reason)

    def checkpoint(self):
        return deepcopy(self.state)

    def projection(self):
        return {'schema': 'el.online-inquiry-view.v1', 'status': 'fixture', 'questions': [],
            'predictions': [], 'assessments': [], 'regularities': [], 'prerequisites': [], 'actions': []}


def active_manifest(**extra):
    return {**manifest(), 'purpose': 'open-exploratory-encounter', 'auto_respawn': True, **extra}


def native_state(sequence, **extra):
    return {**message(sequence, bridge_instance='bridge.one', world_instance='world.boot.a',
        world_generation=1, connection_generation=1, body_generation=2,
        client_time=sequence / 20, server_time=sequence / 20,
        represented_client_prediction_time=sequence / 20,
        input_view_angles=[0, 0, 0], view_angles=[0, 0, 0], velocity=[0, 0, 0], health=100), **extra}


def advance(owner, *, auto_respawn=True):
    from empirical_lawhood.adapters.quake.observations import control_menu, native_operands
    from empirical_lawhood.api.quake_encounter import _advance_organization
    return _advance_organization(owner, {'bridge_instance': 'bridge.one'},
        {'auto_respawn': auto_respawn}, control_menu, native_operands)


def active_owner(store, bridge, *, resume=False, selected=None, factory=RecordedOrganization):
    from empirical_lawhood.adapters.quake.observations import ordinary_records, receipt_evidence, sensory
    return OperationalEncounter(store=store, manifest=selected or active_manifest(), bridge=bridge,
        organization_factory=factory, sensory_mapper=sensory, receipt_mapper=receipt_evidence,
        ordinary_record_mapper=ordinary_records, resume=resume)


def test_delivered_scene_and_packet_records_survive_without_a_numeric_sample(tmp_path):
    from empirical_lawhood.methods.online_el import OnlineELOrganization
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge, factory=OnlineELOrganization)
        owner.ingest({**message(1), 'channel': 'ordinary_server_packet', 'packet_hex': '00ff'})
        owner.flush()
        assert owner.actor.current is None
        assert owner.actor.received_records['r0']['value'] == '00ff'
        packet_sequence = owner.actor.received_records['r0']['sequence']
        assert packet_sequence == owner.actor.last_input_sequence
        owner.ingest(native_state(2, ordinary_scene={
            'players': [[2, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]], 'players_complete': True,
            'entities': [], 'entities_complete': True,
        }))
        owner.flush()
        assert owner.actor.received_records['r1']['value'][0][0] == 2
        assert owner.actor.received_records['r2']['value'] == []
        owner.ingest(native_state(3, ordinary_scene={
            'players': [], 'players_complete': True, 'entities': None, 'entities_complete': False,
        }))
        owner.flush()
        assert 'r2' not in owner.actor.received_records
        assert owner.actor.received_records['r0']['sequence'] == packet_sequence
        checkpoint = store.cursor()[1]
        assert checkpoint['actor']['received_records'] == owner.actor.checkpoint()['received_records']


def test_disposable_engineering_recorder_preserves_inputs_across_bounded_epochs(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        for i in range(1, 141):
            owner.ingest(message(i))
        owner.flush()
        assert owner.actor.state['observations_consumed'] == 140
        assert len(owner.actor.state['retained_input_references']) == 128
        assert owner.epoch > 1
        assert owner.actor.state['questions'] == owner.actor.state['models'] == []
        assert bridge.calls == []
        cursor, checkpoint = store.cursor()
        assert checkpoint['actor'] == owner.actor.state
        assert checkpoint['pending_effects'] == {}
        primary = store.read_ref(checkpoint['primary_segment'])
        assert primary['dependence_root'] == 'root.one'
        assert json.loads(primary['events'][-1]['raw_json'])['position'] == [140, 1.5, 2]
        assert owner.projection()['initiation']['status'] == 'engineering-fixture'
        assert owner.projection()['last_source_at'] is None
        owner.stop()


def test_unknown_effect_survives_rollover_restart_without_native_replay(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest(message(1))
        first = owner.submit(request())
        assert first['status'] == 'unknown_effect_do_not_repeat'
        for i in range(2, 15):
            owner.ingest(message(i))
        owner.flush()
        before = owner.actor.checkpoint()
        epoch = owner.epoch
    with store.owner_lock():
        restored = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge, resume=True)
        assert restored.epoch > epoch and restored.actor.checkpoint() == before
        assert 'request.one' in restored.pending
        repeated = restored.submit(request())
        assert repeated['status'] == 'UNKNOWN_EFFECT_DO_NOT_REPEAT'
        assert len(bridge.calls) == 1
        bridge.receipt = {'status': 'expired'}
        assert restored.reconcile('request.one')['status'] == 'expired'
        assert restored.pending == {}
        assert restored.gap_count == 1


def test_primary_failure_precedes_actor_delivery_and_prevents_contact(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        publish = store.publish
        def broken(relative, value):
            if '/segments/' in relative:
                raise OSError('selected disk unavailable')
            return publish(relative, value)
        store.publish = broken
        owner.ingest(message(1))
        with pytest.raises(OSError, match='disk unavailable'):
            owner.flush()
        assert owner.actor.state['observations_consumed'] == 0
        assert not owner.healthy
        with pytest.raises(PermissionError):
            owner.submit(request())
        assert bridge.calls == []


def test_read_window_preserves_gap_and_original_checkpoint_without_replay(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest(message(1))
        owner.ingest(message(3))
        owner.stop()
    result = store.bounded_records(epoch=1, first=1, count=3)
    assert len(result['records']) == 3
    assert result['records'][1]['primary']['gap_count'] == 1
    assert result['whole_encounter_complete'] is False
    assert bridge.calls == []
    with pytest.raises(ValueError):
        store.bounded_records(epoch=1, first=1, count=17)


def test_changed_duplicate_request_refuses_and_acceptance_is_not_application(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    bridge.receipt = {'status': 'accepted'}
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.submit(request())
        assert owner.pending['request.one']['status'] == 'accepted'
        changed = request()
        changed['buttons'] = 1
        with pytest.raises(ValueError, match='changed operands'):
            owner.submit(changed)
        assert len(bridge.calls) == 1


def test_viewer_projection_failure_is_outside_primary_owner(tmp_path, monkeypatch):
    from empirical_lawhood.api import quake_encounter
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        def failed(*_):
            raise OSError('viewer unavailable')
        monkeypatch.setattr(quake_encounter, 'atomic_projection', failed)
        assert quake_encounter._publish_view({'released_projection': str(tmp_path / 'view.json')}, owner) is False
        owner.ingest(message(1))
        owner.flush()
        assert owner.healthy and owner.actor.state['observations_consumed'] == 1


def test_actor_availability_follows_primary_publication_and_unknown_channels_stay_private(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    counter = [100]
    def clock():
        counter[0] += 1
        return counter[0]
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge, clock_ns=clock)
        source = message(1)
        raw = json.dumps(source).encode()
        owner.ingest(source, raw_bytes=raw)
        owner.ingest({'type': 'privileged_telemetry', 'sequence': 2, 'hidden': 'not actor input', 'position': [999,999,999]})
        assert owner.actor.state['observations_consumed'] == 1
        _, checkpoint = store.cursor()
        primary = store.read_ref(checkpoint['primary_segment'])
        original = primary['events'][0]
        delivery = checkpoint['actor_deliveries'][0]
        assert original['available_monotonic_ns'] is None
        assert delivery['available_monotonic_ns'] > original['channel_arrival_monotonic_ns']
        assert delivery['payload_sha256'] == original['payload_sha256']
        assert primary['events'][1]['kind'] == 'native-control-evidence'
        assert all(row['position'] != [999,999,999] for row in owner.projection()['worldline'])
        altered = message(3)
        with pytest.raises(ValueError, match='original delivered bytes'):
            owner.ingest(altered, raw_bytes=json.dumps(message(4)).encode())


def test_interrupted_rollover_keeps_orphan_epoch_and_missing_cursor_rebuilds(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest(message(1))
        owner.flush()
        before = owner.actor.checkpoint()
        orphan = owner.epoch + 1
        store.publish(f'epochs/{orphan:08}/epoch.json', {'kind': 'interrupted-epoch', 'epoch': orphan})
        store.path('cursor.json', write=True).unlink()
    with store.owner_lock():
        restored = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge, resume=True)
        assert restored.epoch == orphan + 1
        assert restored.actor.checkpoint() == before
        assert restored.gap_count == 2
        assert store.read(f'epochs/{orphan:08}/epoch.json')['kind'] == 'interrupted-epoch'
        assert store.cursor()[1]['actor'] == before


def test_terminal_receipt_retires_pending_and_world_restart_ends_continuity(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest(message(1, world_generation=1, world_instance='world.boot.a'))
        owner.submit(request())
        owner.ingest({'type': 'receipt', 'sequence': 2, 'request_id': 'request.one', 'status': 'expired'})
        owner.flush()
        assert not owner.pending
        assert store.cursor()[1]['pending_effects'] == {}
        with pytest.raises(RuntimeError, match='world continuity ended'):
            owner.ingest(message(3, world_generation=1, world_instance='world.boot.b'))
        assert owner.stopped and owner.gap_count == 1
        with pytest.raises(PermissionError):
            owner.submit({**request(), 'request_id': 'request.new', 'request_sequence': 2})
        assert len(bridge.calls) == 1


def test_released_projection_is_stable_until_next_authenticated_checkpoint(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        first = owner.projection()
        owner.ingest(message(1))
        assert owner.projection() == first
        owner.flush()
        current = owner.projection()
        assert current['producer_sequence'] > first['producer_sequence']
        assert current['source_generation'] == first['source_generation']
        assert current['native_producer_sequence'] == 1
        assert current == owner.projection()
        assert isinstance(current['last_available_at']['coordinate'], str)


def test_first_native_binding_is_not_a_world_restart_and_prefix_is_not_completion(tmp_path):
    from empirical_lawhood.api.quake_encounter import _application_complete
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest({'type': 'hello', 'sequence': 1, 'world_generation': 0, 'world_instance': None})
        owner.ingest(message(2, world_generation=1, world_instance='boot.one'))
        assert owner.gap_count == 0 and not owner.stopped
        owner.submit(request())
        prefix = {'type': 'receipt', 'sequence': 3, 'request_id': 'request.one', 'request_sequence': 1, 'status': 'partially_applied',
                  'terminal': False, 'requested_ms': 32, 'server_applied_ms': 14, 'control_values_received': True,
                  'requested_impulse': 0, 'server_received_impulse': 0}
        owner.ingest(prefix)
        owner.flush()
        assert 'request.one' in owner.pending and not _application_complete(prefix, request())
        terminal = {**prefix, 'sequence': 4, 'terminal': True, 'server_applied_ms': 28}
        owner.ingest(terminal)
        owner.flush()
        assert not owner.pending and _application_complete(terminal, request())
        assert not _application_complete({**terminal, 'server_applied_ms': 34}, request())


def test_quake_projection_validates_in_actual_viewer_adapter(tmp_path):
    from empirical_lawhood.api.live_view import quake_snapshot
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest(message(1))
        owner.flush()
        projection = owner.projection()
        view = quake_snapshot(projection)
        assert view['identity']['actor_id'] == 'actor.one'
        assert view['state']['initiation']
        assert view['identity']['publisher_generation'] == 'quake.fixture.1'
        assert view['time']['available']['coordinate'] == projection['last_available_at']['coordinate']


def test_public_run_commissions_actual_receipt_and_records_failures_before_unlock(tmp_path, monkeypatch):
    import time
    from empirical_lawhood.api import quake_encounter
    from empirical_lawhood.adapters.quake import client_bridge
    store = store_at(tmp_path)
    selected = manifest()
    selected.update({'native_build_manifest_sha256': 'a' * 64, 'purpose': 'disposable-engineering-commissioning', 'source_binding_json': 'fixture-source-binding'})
    config = {'socket_path': '/fixture/socket', 'duration_seconds': 0.5,
        'flush_seconds': 0.05, 'maximum_silence_seconds': 1}
    monkeypatch.setattr(quake_encounter, '_storage', lambda *_args, **_kwargs: (tmp_path, None, store.plane, store))
    monkeypatch.setattr(quake_encounter, '_manifest', lambda *_args, **_kwargs: selected)
    def wire(value):
        raw = json.dumps(value).encode()
        return {**value, 'raw_delivered_hex': raw.hex(), 'received_monotonic_ns': time.monotonic_ns()}
    class NativeFixture:
        def __init__(self, _):
            self.pending = [wire(native_state(2, world_instance='boot.one'))]
            self.sequence, self.position = 3, 0.0
            self.stop_after_delivery = False
        def connect(self):
            return wire({'type': 'hello', 'sequence': 1, 'bridge_instance': 'bridge.one',
                         'world_generation': 0, 'world_instance': None})
        def receive(self, timeout=0):
            if self.pending:
                message = self.pending.pop(0)
                if self.stop_after_delivery and message.get('request_id') == 'el.2' and message.get('terminal') is True:
                    final_store.path('stop.request.json', write=True).write_text('{"operation":"stop-local-recorder"}')
                return message
            time.sleep(0.001)
            return None
        def submit(self, value):
            assert value['world_instance'] == 'boot.one'
            self.stop_after_delivery = value['request_id'] == 'el.2'
            accepted = wire({'type': 'receipt', 'sequence': self.sequence, 'request_id': value['request_id'], 'status': 'accepted_by_client'})
            self.pending.append(accepted)
            self.sequence += 1
            is_fixture = value['request_id'].startswith('commission.')
            applied = 28 if is_fixture else value['duration_ms']
            self.pending.append(wire({'type': 'receipt', 'sequence': self.sequence,
                'request_id': value['request_id'], 'request_sequence': value['request_sequence'],
                'status': 'partially_applied' if is_fixture else 'applied', 'terminal': True,
                'requested_ms': value['duration_ms'], 'server_applied_ms': applied,
                'control_values_received': True, 'requested_impulse': value['impulse'],
                'server_received_impulse': value['impulse']}))
            self.sequence += 1
            self.position += value['forwardmove'] * applied / 1000
            self.pending.append(wire(native_state(self.sequence, world_instance='boot.one', position=[self.position, 0, 0])))
            self.sequence += 1
            if not is_fixture:
                # The ordinary world keeps delivering frames while the participant observes without a contact.
                for _ in range(16):
                    self.pending.append(wire(native_state(self.sequence, world_instance='boot.one', position=[self.position, 0, 0])))
                    self.sequence += 1
            return accepted
        def close(self):
            pass
    monkeypatch.setattr(client_bridge, 'QuakeClientBridge', NativeFixture)
    report = quake_encounter.run(config, commissioning=True)
    assert report['status'] == 'PASS'
    assert report['commissioning_application_observed']
    assert report['gap_count'] == 0
    assert report['pending_effects'] == []
    assert quake_encounter._verify_commissioning_receipt(store, report)['status'] == 'partially_applied'
    with pytest.raises(ValueError, match='differs from original'):
        quake_encounter._verify_commissioning_receipt(store, {**report, 'commissioning_request': {**report['commissioning_request'], 'duration_ms': 100}})
    _, checkpoint = store.cursor()
    assert checkpoint['status'] == 'stopped'
    assert store.read(f"epochs/{checkpoint['epoch']:08}/closure.json")['reason'] == 'selected-duration-completed'
    # The final route selects original guarded commissioning custody, not the
    # editable report copy. Corrupt that copy to demonstrate the distinction.
    from pathlib import Path
    Path(report['report_path']).write_text('{"status":"FABRICATED_COPY"}')
    commissioning_config = tmp_path / 'commissioning-config.json'
    commissioning_config.write_text(json.dumps({'role': 'commissioning'}))
    final_store = ExternalEncounterStore(store.plane, 'selected/final-encounter')
    final_config = {**config, 'role': 'final', 'duration_seconds': 10, 'commissioning_config': str(commissioning_config)}
    final_manifest = {**selected, 'encounter_id': 'final.fixture', 'purpose': 'open-exploratory-encounter'}
    def storage_for(current, **_):
        chosen = store if current.get('role') == 'commissioning' else final_store
        return tmp_path, None, chosen.plane, chosen
    monkeypatch.setattr(quake_encounter, '_storage', storage_for)
    monkeypatch.setattr(quake_encounter, '_manifest', lambda *_args, **_kwargs: dict(final_manifest))
    final_report = quake_encounter.run(final_config)
    assert final_report['ordinary_inputs_observed']
    assert final_report['scientific_contacts'] >= 2
    assert not final_report['commissioning_request_contacted']
    assert final_store.read('manifest.json')['commissioning_encounter'] == 'quake.fixture'
    final_actor = final_store.cursor()[1]['actor']
    assert final_actor['schema'] == 'el.online-organization.v5'
    assert final_actor['transitions_observed'] >= 1
    assert final_actor['samples'][0]['proposal_id'] == 'online-el.1'
    readout = quake_encounter.read_operation(final_config, request_id='el.1')
    assert readout['outcome_status'] == 'recorded'
    outcome, = readout['scientific_outcomes']
    assert outcome['record']['adequacy'] == 'no-forecast'
    assert outcome['record']['request_id'] == 'el.1'
    assert outcome['record'] in final_store.read_ref(outcome['checkpoint'])['actor']['assessments']
    # A newly changed source cannot use the original commissioning report.
    changed = {**final_manifest, 'source_binding_json': 'different-implementation'}
    monkeypatch.setattr(quake_encounter, '_manifest', lambda *_args, **_kwargs: changed)
    with pytest.raises(ValueError, match='another original source'):
        quake_encounter.run(final_config)


def test_read_reconstructs_actor_delivery_and_prospective_request_cutoff(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        owner.ingest(message(1))
        owner.submit(request())
        selected = store.cursor()[1]
        readout = store.bounded_records(epoch=selected['epoch'], first=selected['segment'], count=1)
        checkpoint = readout['records'][0]['delivery_checkpoint']
        assert 'request.one' in checkpoint['pending_effects']
        assert readout['prehistory_checkpoint']['actor']['last_input_sequence'] == 1
        assert len(bridge.calls) == 1


def test_interrupted_delivery_checkpoint_keeps_primary_tail_inspectable(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=manifest(), bridge=bridge)
        publish = store.publish
        def lose_checkpoint(relative, value):
            if '/checkpoints/' in relative:
                raise OSError('interrupted checkpoint publication')
            return publish(relative, value)
        store.publish = lose_checkpoint
        owner.ingest(message(1))
        with pytest.raises(OSError, match='interrupted checkpoint'):
            owner.flush()
        original = store.bounded_records(epoch=1, first=2, count=1)
        assert original['missing_delivery_checkpoint_indices'] == [2]
        assert original['records'][0]['delivery_status'] == 'UNCONFIRMED'
        assert json.loads(original['records'][0]['primary']['events'][0]['raw_json'])['sequence'] == 1
        assert store.cursor()[1]['actor']['observations_consumed'] == 0


def test_final_encounter_requires_an_explicit_scientific_organization(tmp_path):
    store = store_at(tmp_path)
    with store.owner_lock(), pytest.raises(ValueError, match='explicitly composed'):
        OperationalEncounter(store=store, manifest=active_manifest(), bridge=Bridge())


def test_scientific_proposal_and_actor_contact_are_durable_before_native_contact(tmp_path):
    from hashlib import sha256
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge)
        def contact(value):
            token = sha256(value['request_id'].encode()).hexdigest()
            original = store.read(f'operations/{token}/request.json')
            scientific = store.read_ref(original['scientific_proposal'])
            assert original['origin'] == 'online-el'
            assert original['information_cutoff_sequence'] == 1
            assert json.loads(scientific['proposal_json'])['scientific']['cutoff'] == 1
            assert store.cursor()[1]['actor']['contacts'][-1]['request_id'] == value['request_id']
            bridge.calls.append(deepcopy(value))
            return {'request_id': value['request_id'], 'status': 'accepted_by_client'}
        bridge.submit = contact
        owner.ingest(native_state(1))
        owner.flush()
        advance(owner)
        assert len(bridge.calls) == 1 and bridge.calls[0]['forwardmove'] == 508
        assert owner.scientific_contact_count == 1 and owner.actor.state['sensory_inputs'] == 1
        assert owner.pending and not owner.actor.state['receipts']
        # More information cannot cause a second effect while the first outcome
        # is unknown, and never causes replay of its original request.
        owner.ingest(native_state(2))
        owner.flush()
        assert advance(owner) is None and len(bridge.calls) == 1
        owner.ingest({'type': 'receipt', 'sequence': 3, 'request_id': 'el.1',
            'request_sequence': 1, 'status': 'applied', 'terminal': True,
            'requested_ms': 64, 'server_applied_ms': 64, 'control_values_received': True,
            'requested_impulse': 0, 'server_received_impulse': 0})
        owner.flush()
        assert len(owner.actor.state['receipts']) == 1 and not owner.pending
        assert owner.projection()['learning']['schema'] == 'el.online-inquiry-view.v1'


def test_prospective_scientific_publication_failure_prevents_native_contact(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge)
        owner.ingest(native_state(1))
        owner.flush()
        publish = store.publish
        def fail_proposal(relative, value):
            if relative.endswith('scientific-proposal.json'):
                raise OSError('scientific custody unavailable')
            return publish(relative, value)
        store.publish = fail_proposal
        with pytest.raises(OSError, match='scientific custody'):
            advance(owner)
        assert not bridge.calls and not owner.healthy


def test_recovery_keeps_scientific_organization_but_requires_fresh_context(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge)
        owner.actor.offer = False
        for sequence in range(1, 10):
            owner.ingest(native_state(sequence))
        owner.flush()
        assert owner.epoch > 1
        count = owner.actor.state['observations_consumed']
    with store.owner_lock():
        recovered = active_owner(store, bridge, resume=True)
        assert recovered.actor.state['observations_consumed'] == count
        assert 'process-restart' in recovered.actor.state['breaks']
        assert advance(recovered) is None and not bridge.calls
        recovered.ingest(native_state(10))
        recovered.flush()
        advance(recovered)
        assert len(bridge.calls) == 1 and recovered.gap_count == 1
        assert store.cursor()[1]['actor']['observations_consumed'] == count + 1


def test_automatic_respawn_is_tagged_and_excluded_from_scientific_attribution(tmp_path):
    from hashlib import sha256
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge)
        owner.ingest(native_state(1, health=0, body_generation=3))
        owner.flush()
        advance(owner)
        assert len(bridge.calls) == 1 and bridge.calls[0]['request_id'] == 'respawn.1'
        assert bridge.calls[0]['buttons'] == 1 and owner.scientific_contact_count == 0
        assert owner.infrastructure_contact_count == 1 and not owner.actor.state['contacts']
        original = store.read('operations/' + sha256(b'respawn.1').hexdigest() + '/request.json')
        assert original['origin'] == 'runtime_auto_respawn' and original['scientific_proposal'] is None
        owner.ingest(native_state(2, health=0, body_generation=3))
        owner.flush()
        assert owner.actor.state['sensory_inputs'] == 1
        assert 'inherited-automatic-respawn-contact' in owner.actor.state['breaks']
        assert advance(owner) is None and len(bridge.calls) == 1
        assert owner.projection()['infrastructure']['last_action']['scientific_selection'] is False
    with store.owner_lock():
        restored = active_owner(store, bridge, resume=True)
        restored.ingest(native_state(3, health=0, body_generation=3))
        restored.flush()
        assert advance(restored) is None and len(bridge.calls) == 1


def test_disabled_automatic_respawn_preserves_ordinary_el_button_access(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge, selected=active_manifest(auto_respawn=False))
        owner.ingest(native_state(1, health=0, body_generation=3))
        owner.flush()
        advance(owner, auto_respawn=False)
        assert bridge.calls[0]['request_id'] == 'el.1'
        assert owner.scientific_contact_count == 1 and owner.infrastructure_contact_count == 0
        assert owner.projection()['infrastructure']['automatic_respawn'] is False


def test_initialization_and_manifest_disclose_exact_selected_inheritance(monkeypatch):
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from empirical_lawhood.api import quake_encounter, recursive_authoring
    from empirical_lawhood.adapters.quake import installation
    from empirical_lawhood.storage.operational_encounter import document_bytes
    project = Path.cwd().resolve()
    with tempfile.TemporaryDirectory(prefix='quake-config-control-', dir=project.parent) as selected:
        result = quake_encounter.initialize(project_root=project, work_root=selected,
            socket_path=Path(selected) / 'client.sock', encounter_id='fixture.configuration')
        config = json.loads(Path(result['config']).read_text())
        assert config['auto_respawn'] is True and config['effect_duration_ms'] == 64
        assert config['initiation_status'] == 'exploratory-el-organisation'
        native = Path(selected) / 'native.json'
        native.write_text('{"fixture":true}')
        config['native_build_manifest'] = str(native)
        config['auto_respawn'] = False
        monkeypatch.setattr(installation, 'verify_installation', lambda _: {'fixture': True})
        monkeypatch.setattr(recursive_authoring, 'implementation_binding', lambda _: SimpleNamespace(
            observed_git_head='f' * 40, to_document=lambda: {'fixture': True}))
        original = quake_encounter._manifest(config, project)
        assert original['source_revision'] == 'f' * 40
        assert original['inherited']['automatic_respawn']['enabled'] is False
        assert len(original['inherited']['sensory_interface']['coordinates']) == 20
        assert len(original['inherited']['actuator_interface']['coordinates']) == 11
        assert original['inherited']['actor_models'] == []
        assert original['inherited']['organization_revision'] == 'el.online-organization.v5'
        assert original['inherited']['sensory_interface']['schema'] == 'el.quake.sensory-interface.v4'
        assert original['inherited']['sensory_interface']['ordinary_records']['r1']
        assert document_bytes(original)


def test_actual_online_el_retains_organisation_across_rollovers_and_resume(tmp_path):
    from empirical_lawhood.methods.online_el import OnlineELOrganization
    store, bridge = store_at(tmp_path), Bridge()
    bridge.receipt = {'status': 'accepted_by_client'}
    sequence, coordinate = 1, 0.0
    with store.owner_lock():
        owner = active_owner(store, bridge, factory=OnlineELOrganization)
        owner.ingest(native_state(sequence, position=[coordinate, 0, 0]))
        owner.flush()
        for iteration in range(8):
            advance(owner)
            contacted = bridge.calls[-1]
            # A queued older source observation after synchronous contact-return
            # must not become the response before its actual terminal receipt.
            sequence += 1
            owner.ingest(native_state(sequence, position=[coordinate, 0, 0]))
            owner.flush()
            assert owner.actor.state['transitions_observed'] == iteration
            sequence += 1
            applied = 52 if iteration % 2 else 64
            owner.ingest({'type': 'receipt', 'sequence': sequence,
                'request_id': contacted['request_id'], 'request_sequence': contacted['request_sequence'],
                'status': 'partially_applied' if applied < 64 else 'applied',
                'terminal': True, 'requested_ms': 64, 'server_applied_ms': applied,
                'control_values_received': True, 'requested_impulse': contacted['impulse'],
                'server_received_impulse': contacted['impulse']})
            sequence += 1
            coordinate += contacted['forwardmove'] * applied / 1000
            owner.ingest(native_state(sequence, position=[coordinate, 0, 0]))
            owner.flush()
            assert owner.actor.state['transitions_observed'] == iteration + 1
        state = owner.actor.checkpoint()
        assert state['model_updates'] > 0 and state['prospective_assessments'] > 0
        assert len(state['samples']) == 8 and len(bridge.calls) == 8
        assert state['samples'][-1]['actual_duration_ms'] == 52
        assert state['samples'][-1]['requested_duration_ms'] == 64
        assert state['samples'][-1]['receipt']['status'] == 'partially_applied'
        assert state['questions'] and state['predictions'] and state['assessments']
        assert owner.epoch > 2 and owner.projection()['learning']['regularities']
        checkpoint = store.cursor()[1]
        assert checkpoint['actor'] == state
        assert checkpoint['scientific_contact_count'] == 8
        assert owner.projection()['initiation']['status'] == 'exploratory-el-organisation'
    with store.owner_lock():
        recovered = active_owner(store, bridge, factory=OnlineELOrganization, resume=True)
        assert recovered.actor.state['samples'] == state['samples']
        restored_packages = recovered.actor.state['repertoire']
        assert set(restored_packages) == set(state['repertoire'])
        for identity, package in state['repertoire'].items():
            restored = restored_packages[identity]
            assert restored['model'] == package['model']
            assert restored['anchors'] == package['anchors']
            assert restored['record_conditions'] == package['record_conditions']
            assert restored['status'] == 'needs-fresh-context'
        assert set(recovered.actor.state['work_questions']) == set(state['work_questions'])
        assert recovered.actor.state['current'] is None
        assert advance(recovered) is None and len(bridge.calls) == 8
        sequence += 1
        recovered.ingest(native_state(sequence, position=[coordinate, 0, 0]))
        recovered.flush()
        advance(recovered)
        assert len(bridge.calls) == 9
        assert bridge.calls[-1]['request_id'] == 'el.9'
        assert recovered.actor.state['proposal_sequence'] == 9
        assert recovered.gap_count == 1


def test_no_scientific_selection_from_a_new_record_with_missing_sensory_time(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge)
        owner.ingest(native_state(1))
        owner.flush()
        missing = native_state(2)
        missing.pop('represented_client_prediction_time')
        owner.ingest(missing)
        owner.flush()
        assert advance(owner) is None and not bridge.calls
        assert owner.actor.state['selections'] == 0


def test_unpublished_intake_cannot_change_a_selected_scientific_cutoff(tmp_path):
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge)
        owner.ingest(native_state(1))
        owner.flush()
        owner.ingest(native_state(2))
        assert advance(owner) is None
        assert not bridge.calls and owner.actor.state['selections'] == 0
        owner.flush()
        advance(owner)
        assert len(bridge.calls) == 1
        assert owner.actor.state['last_input_sequence'] == 2


def test_emergency_recorder_failure_publishes_new_ordinal_over_original_checkpoint(tmp_path):
    from empirical_lawhood.api.live_view import SnapshotPublisher, quake_snapshot
    from empirical_lawhood.workbench.live_viewer import ViewCache
    from empirical_lawhood.methods.online_el import OnlineELOrganization
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge, factory=OnlineELOrganization)
        owner.ingest(native_state(1))
        owner.flush()
        original = owner.projection()
        publisher = SnapshotPublisher(tmp_path / 'emergency-view')
        assert publisher.publish(quake_snapshot(original))
        publish = store.publish
        def fail_proposal(relative, value):
            if relative.endswith('scientific-proposal.json'):
                raise OSError('failed primary scientific record')
            return publish(relative, value)
        store.publish = fail_proposal
        with pytest.raises(OSError):
            advance(owner)
        failed = owner.projection()
        assert failed['producer_sequence'] == original['producer_sequence'] + 1
        assert failed['native_producer_sequence'] == original['native_producer_sequence']
        assert failed['learning'] == original['learning']
        assert failed['recorder']['healthy'] is False
        assert failed == owner.projection()
        second = quake_snapshot(failed)
        assert publisher.publish(second)
        cache = ViewCache(tmp_path / 'emergency-view')
        cache.refresh()
        served = json.loads(cache.get_snapshot('quake')[1])
        assert served['state']['activity'] == 'interrupted'
        assert not publisher.publish(second)


def test_synchronous_terminal_receipt_cannot_jump_ahead_of_queued_source_inputs(tmp_path):
    from empirical_lawhood.methods.online_el import OnlineELOrganization
    store, bridge = store_at(tmp_path), Bridge()
    terminal = {'type': 'receipt', 'sequence': 4, 'request_sequence': 1,
        'status': 'applied', 'terminal': True, 'requested_ms': 64, 'server_applied_ms': 64,
        'control_values_received': True, 'requested_impulse': 0, 'server_received_impulse': 0}
    bridge.receipt = terminal
    with store.owner_lock():
        owner = active_owner(store, bridge, factory=OnlineELOrganization)
        owner.ingest(native_state(1))
        owner.flush()
        advance(owner)
        assert not owner.pending
        assert owner.actor.state['pending']['terminal'] is False
        owner.ingest(native_state(2))
        owner.flush()
        assert owner.actor.state['transitions_observed'] == 0
        advance(owner)
        assert len(bridge.calls) == 1
        owner.ingest(native_state(3))
        owner.ingest({**terminal, 'request_id': 'el.1'})
        owner.flush()
        assert owner.actor.state['transitions_observed'] == 0
        owner.ingest(native_state(5))
        owner.flush()
        assert owner.actor.state['transitions_observed'] == 1


def test_helper_exposure_ends_only_at_original_ordered_terminal_receipt(tmp_path):
    from empirical_lawhood.methods.online_el import OnlineELOrganization
    store, bridge = store_at(tmp_path), Bridge()
    terminal = {'type': 'receipt', 'sequence': 4, 'request_sequence': 1,
        'status': 'partially_applied', 'terminal': True, 'requested_ms': 64, 'server_applied_ms': 0,
        'server_prethink_contacts': 1, 'control_values_received': False,
        'requested_impulse': 0, 'server_received_impulse': 0}
    bridge.receipt = terminal
    with store.owner_lock():
        owner = active_owner(store, bridge, factory=OnlineELOrganization)
        owner.ingest(native_state(1, health=0, body_generation=3))
        owner.flush()
        advance(owner)
        assert not owner.pending and owner.infrastructure_interval_open
        owner.ingest(native_state(2, health=0, body_generation=3, client_time=1.0, server_time=1.0))
        owner.flush()
        assert owner.actor.state['current'] is None
        assert advance(owner) is None and len(bridge.calls) == 1
        owner.ingest(native_state(3, health=0, body_generation=3))
        owner.ingest({**terminal, 'request_id': 'respawn.1'})
        owner.flush()
        assert not owner.infrastructure_interval_open
        owner.ingest(native_state(5, health=100, body_generation=4))
        owner.flush()
        assert owner.actor.state['current']['sequence'] == 5
        assert owner.actor.state['samples'] == []
        advance(owner)
        assert bridge.calls[-1]['request_id'] == 'el.2'
        assert bridge.calls[-1]['body_generation'] == 4


@pytest.mark.parametrize('immediate_terminal', [False, True])
def test_dead_observation_after_terminal_in_same_batch_allows_new_respawn(tmp_path, monkeypatch, immediate_terminal):
    from empirical_lawhood.api import quake_encounter
    store, bridge = store_at(tmp_path), Bridge()
    terminal = {'type': 'receipt', 'sequence': 4, 'request_id': 'respawn.1',
                'status': 'partially_applied', 'terminal': True, 'requested_ms': 64,
                'server_applied_ms': 54, 'server_prethink_contacts': 3}
    if immediate_terminal:
        bridge.receipt = terminal
    with store.owner_lock():
        owner = active_owner(store, bridge, selected=active_manifest(events_per_segment=32))
        owner.ingest(native_state(1, health=-99, body_generation=5))
        owner.flush()
        advance(owner)
        owner.ingest(native_state(2, health=-99, body_generation=5))
        owner.ingest({**terminal, 'sequence': 3, 'terminal': False})
        owner.ingest(terminal)
        owner.ingest(native_state(5, health=-99, body_generation=5, client_time=1, server_time=1))
        owner.flush()
        primary = store.read_ref(store.cursor()[1]['primary_segment'])
        assert [e['infrastructure_exposure'] for e in primary['events']] == [True, True, True, False]
        assert not owner.infrastructure_interval_open and not owner.pending
        assert owner.actor.state['sensory_inputs'] == 2
        advance(owner)
        assert [x['request_id'] for x in bridge.calls] == ['respawn.1', 'respawn.2']
        assert owner.scientific_contact_count == 0
    monkeypatch.setattr(quake_encounter, '_storage', lambda config: (None, None, None, store))
    receipts = quake_encounter.read_operation({}, request_id='respawn.1')['receipts']
    assert len(receipts) == (1 if immediate_terminal else 2)
    assert receipts[-1]['kind'] == 'native-effect-receipt'
    assert receipts[-1]['event_sequence'] == 4 and json.loads(receipts[-1]['receipt_json']) == terminal
    selected = quake_encounter.read_operation({}, request_id='respawn.1', count=1)
    assert selected['receipts'] == receipts[-1:] and selected['omitted_receipt_count'] == len(receipts) - 1
    assert store.read_ref(receipts[-1]['primary'])['events'][2]['sequence'] == 4
    current_read = store.read
    def historical_request(relative, **kwargs):
        record = current_read(relative, **kwargs)
        if relative.endswith('/request.json'):
            record.pop('ordered_terminal_index', None)
        return record
    monkeypatch.setattr(store, 'read', historical_request)
    assert quake_encounter.read_operation({}, request_id='respawn.1')['receipts'] == receipts


def test_no_proposal_has_no_empty_checkpoint_and_stop_preserves_cutoff(tmp_path):
    store = store_at(tmp_path)
    with store.owner_lock():
        owner = active_owner(store, Bridge())
        owner.actor.offer = False
        owner.ingest(native_state(1))
        owner.flush()
        before = store.cursor()[0]
        assert advance(owner) is None and advance(owner) is None
        assert store.cursor()[0] == before
        owner.stop()
        state = store.cursor()[1]
        assert state['last_decision_sequence'] == 1 and state['actor']['selections'] == 1


def test_unbound_refusal_blocks_contact_until_its_bound_original_arrives(tmp_path):
    from empirical_lawhood.methods.online_el import OnlineELOrganization
    store, bridge = store_at(tmp_path), Bridge()
    with store.owner_lock():
        owner = active_owner(store, bridge, factory=OnlineELOrganization)
        owner.ingest(native_state(1))
        owner.flush()
        advance(owner)
        refusal = {'type': 'receipt', 'status': 'refused', 'request_id': 'el.1',
                   'terminal': True, 'server_applied_ms': 0}
        owner.ingest({**refusal, 'sequence': 2})
        owner.flush()
        assert 'el.1' in owner.pending and owner.actor.pending['request_id'] == 'el.1'
        owner.ingest({**refusal, 'sequence': 3, 'requested_ms': 64, 'request_sequence': 1})
        owner.flush()
        assert not owner.pending and owner.actor.pending is None and not owner.actor.samples
        owner.ingest(native_state(4))
        owner.flush()
        advance(owner)
        assert [item['request_id'] for item in bridge.calls] == ['el.1', 'el.2']


def test_recorder_cli_reports_disconnect_without_traceback(tmp_path, monkeypatch, capsys):
    from empirical_lawhood.api import quake_encounter
    config = tmp_path / 'quake.json'
    config.write_text('{}')
    def disconnected(*args, **kwargs):
        raise ConnectionError('native bridge closed')
    monkeypatch.setattr(quake_encounter, 'run', disconnected)
    assert quake_encounter.main(['run', '--config', str(config)]) == 1
    error = capsys.readouterr().err
    assert 'native bridge closed' in error and 'status --config' in error and 'Traceback' not in error


def test_full_checkpoint_archive_roundtrip_preserves_exact_actor_state(tmp_path):
    store = store_at(tmp_path)
    state = {'samples': [{'rate': '0.123456789012345678901', 'sequence': i} for i in range(3000)]}
    value = {'kind': 'actor-checkpoint', 'actor': state, 'epoch': 1, 'segment': 1}
    with store.owner_lock():
        reference = store.publish('epochs/00000001/checkpoints/000001.json', value)
    packed = store.path(reference['path']).read_bytes()
    assert b'actor_archive' in packed and len(packed) < len(json.dumps(value)) // 4
    assert store.read_ref(reference) == value


def test_later_checkpoints_restore_from_one_full_base_and_verify_range_identity(tmp_path):
    from hashlib import sha256
    from empirical_lawhood.storage.artifact_stream_primitives import ArtifactIdentityConflict
    from empirical_lawhood.storage.encounter_checkpoint import restore_ranges
    store = store_at(tmp_path)
    rows = [{'value': sha256(str(i).encode()).hexdigest(), 'test': 'literal }, and escaped "'} for i in range(900)]
    actor = {'samples': rows, 'flag': True}
    with store.owner_lock():
        def publish(n):
            return store.publish(f'epochs/00000001/checkpoints/{n:06}.json',
                {'kind': 'actor-checkpoint', 'actor': actor, 'epoch': 1, 'segment': n})
        base = publish(1)
        actor['samples'] = rows[1:] + [{'value': '0.1250'}]
        actor['flag'] = 1
        first = publish(2)
        expected = deepcopy(actor)
        actor['samples'][5] = {'different': None}
        second = publish(3)
        next_base = publish(33)
    for ref in (first, second):
        packed = json.loads(store.path(ref['path']).read_bytes())['value']
        assert packed['actor_delta']['base'] == base
        assert store.path(ref['path']).stat().st_size < store.path(base['path']).stat().st_size // 4
    assert json.dumps(store.read_ref(first)['actor'], sort_keys=True) == json.dumps(expected, sort_keys=True)
    assert store.read_ref(second)['actor'] == actor
    assert 'actor_archive' in json.loads(store.path(next_base['path']).read_bytes())['value']
    for ranges, size in (([[0, 5]], 10), ([[0, 1]], 1), (['ab'], 2)):
        with pytest.raises(ValueError):
            restore_ranges(b'aaa', ranges, size, '0' * 64, 10)
    store.path(base['path']).write_bytes(b'changed')
    with pytest.raises(ArtifactIdentityConflict, match='artifact bytes differ'):
        store.read_ref(second)


def test_inquiry_reader_authenticates_a_hold_and_an_expired_second_native_stage(tmp_path, monkeypatch):
    from empirical_lawhood.api import quake_encounter
    from empirical_lawhood.adapters.quake.observations import receipt_evidence
    from empirical_lawhood.methods.online_igus import OnlineIGUS
    store, bridge = store_at(tmp_path), Bridge()
    bridge.receipt = {'status': 'accepted_by_client'}
    config = {'encounter_id': manifest()['encounter_id']}
    monkeypatch.setattr(quake_encounter, '_storage', lambda _: (tmp_path, None, store.plane, store))
    def sensory(msg):
        return {'values': msg['position'][:2], 'channel_ids': ['x', 'y'], 'source_time': msg['represented_client_prediction_time'],
                'clock_id': 'client', 'context_id': 'body'}
    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=active_manifest(), bridge=bridge,
            organization_factory=OnlineIGUS, sensory_mapper=sensory, receipt_mapper=receipt_evidence)
        position, seq, clock = [0., 0., 0.], 0, 0.
        def observe(dt=.12):
            nonlocal seq, clock
            seq += 1
            clock += dt
            owner.ingest(native_state(seq, position=list(position), represented_client_prediction_time=clock))
            owner.flush()
        def confirm():
            nonlocal seq
            req = bridge.calls[-1]
            seq += 1
            owner.ingest({'type':'receipt', 'sequence':seq, 'status':'partially_applied', 'terminal':True,
                'request_id':req['request_id'], 'request_sequence':req['request_sequence'], 'requested_ms':req['duration_ms'],
                'server_applied_ms': min(32, req['duration_ms']), 'requested_impulse':req['impulse'],
                'control_values_received':True, 'server_received_impulse':req['impulse']})
            owner.flush()
            position[0] += req['forwardmove'] / 508
            position[1] += req['upmove'] / 508
        observe()
        for _ in range(24):
            owner.actor.service = 0
            advance(owner)
            confirm()
            observe()
            if position[0] and position[1]:
                break
        assert position[0] and position[1]
        owner.actor.service = 1
        count = len(bridge.calls)
        advance(owner)
        hold = owner.actor.trial['plan']['id']
        for _ in range(7):
            observe(.09)
        held = quake_encounter.read_inquiry(config, trial_id=hold)
        assert len(bridge.calls) == count and not held['plan']['steps']
        assert held['outcomes'][0]['record']['related_requests'] == []
        owner.actor.service, owner.actor.next_mode = 2, 1
        advance(owner)
        trial = owner.actor.trial['plan']['id']
        assert owner.actor.trial['plan']['mode'] == 'ordered'
        first = bridge.calls[-1]
        confirm()
        observe(1.3)
        retained = quake_encounter.read_inquiry(config, trial_id=trial)
        assert retained['outcomes'][0]['record']['status'] == 'second-stage-expired'
        assert retained['outcomes'][0]['record']['related_requests'] == [first['request_id']]
        linked = quake_encounter.read_operation(config, request_id=first['request_id'])
        assert retained['outcomes'][0] in linked['scientific_outcomes'] and len(bridge.calls) == count + 1
        assert len(retained['plan']['steps']) == 2 and retained['plan']['parents'][0]['receipt_sequence']


def test_public_readers_trace_during_delivery_supplier_and_independently_frozen_third_contact(tmp_path, monkeypatch):
    from empirical_lawhood.adapters.quake.observations import contact_profile, control_menu, native_operands, receipt_evidence
    from empirical_lawhood.api import quake_encounter
    from empirical_lawhood.methods.online_igus import OnlineIGUS
    from tests.test_online_igus import perform_pair, prepare_supply, procedure_world

    store, bridge = store_at(tmp_path), Bridge()
    bridge.receipt = {'status': 'accepted_by_client'}
    monkeypatch.setattr(quake_encounter, '_storage', lambda _: (tmp_path, None, store.plane, store))
    config = {'encounter_id': manifest()['encounter_id']}
    def sensory(msg):
        return {'values': msg['position'], 'channel_ids': ['x', 'y', 'z'], 'source_time': msg['represented_client_prediction_time'],
                'clock_id': 'observed', 'context_id': 'anonymous.1'}

    class NativeWorld:
        context = {'controls': control_menu(), 'contact_profile': contact_profile()}
        when = 0.
        seq = 0

        @property
        def actor(self):
            return owner.actor

        @actor.setter
        def actor(self, restored):
            owner.actor = restored
            restored.question_recorder = owner.question_activity.append

        def intake(self, wire):
            self.seq += 1
            owner.ingest({**wire, 'sequence': self.seq})
            owner.flush()

        def frame(self, seconds=.1):
            self.when += seconds
            self.intake(native_state(self.seq + 1, position=list(self.values), represented_client_prediction_time=self.when))

        def deliver(self, proposal, *, dose=None, during=None, status=None):
            operands = native_operands(proposal, owner.latest_context)
            req = quake_encounter._operational_request(owner.latest_context, {'bridge_instance':'bridge.one'},
                                                        owner.next_request_sequence, operands, prefix='el')
            owner.submit(req, proposal=proposal, origin='online-el')
            fields = {'type':'receipt','request_id':req['request_id'],'request_sequence':req['request_sequence'],
                      'requested_ms':req['duration_ms'],'request_world_instance':req['world_instance']}
            if during:
                assert self.actor.trial.get('accepted_at') is None
            self.intake({**fields, 'status':'accepted_by_client','terminal':False})
            if during:
                assert self.actor.trial['accepted_at'] == self.seq
                during()
            applied = operands['duration_ms'] if dose is None else dose
            self.intake({**fields,'status':status or ('applied' if dose is None else 'partially_applied'), 'terminal':True,
                         'server_applied_ms':applied,'control_values_received':True,'requested_impulse':req['impulse'],
                         'server_received_impulse':req['impulse'],'first_integration_server_time':self.when,
                         'last_integration_server_time':self.when + .01})
            return req

    with store.owner_lock():
        owner = OperationalEncounter(store=store, manifest=active_manifest(), bridge=bridge, organization_factory=OnlineIGUS,
                                     sensory_mapper=sensory, receipt_mapper=receipt_evidence)
        w, first = procedure_world(world=NativeWorld(), within=True)
        supply = prepare_supply(w, first)
        plan = perform_pair(w, supply)
        third = w.actor.propose(w.context)
        assert third['scientific']['trial'] == plan and third['scientific']['stage'] == 2
        last = w.deliver(third)
        for _ in range(16):
            w.frame(.08)
        owner.stop()
        read = quake_encounter.read_inquiry(config, trial_id=plan['id'])
        assert read['plan'] == plan
        assessments = [row for row in read['outcomes'] if row['collection'] == 'assessments']
        supplier, consumer = [r['record'] for r in assessments]
        assert supplier['status'] == 'occurred' and len(supplier['related_requests']) == 2
        assert consumer['consumer_id'] == plan['consumer']['id'] and consumer['related_requests'][-1] == last['request_id']
        assert consumer['status'] in ('occurred','absent') and len(consumer['related_requests']) == 3
        for stage, req in enumerate(consumer['related_requests']):
            record = quake_encounter.read_operation(config, request_id=req)
            selected = json.loads(record['scientific_proposal']['proposal_json'])['scientific']
            assert selected['stage'] == stage and selected['trial'] == plan
            assert assessments[-1] in record['scientific_outcomes']
            assert sum(bool(json.loads(r['receipt_json']).get('terminal')) for r in record['receipts']) == 1
