# SPDX-License-Identifier: MPL-2.0
"""Persistent operational intake and once-only contacts for an injected organization.

The store owns I/O. A bridge owns native contact. The actor sees only delivered
ordinary-player messages. Administrative epochs preserve the same dependence
root and cannot make frames or lives independent experimental units.
"""
from __future__ import annotations

from collections import OrderedDict, deque
from copy import deepcopy
from hashlib import sha256
import json
import time
from datetime import datetime, timezone

_RECEIVER_FIELDS = ('raw_delivered_hex', 'received_monotonic_ns', 'received_at_utc')


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def exact_json(value):
    """Keep native JSON numbers in original serialized bytes, not scientific floats."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def terminal_native_receipt(receipt):
    """A partial integrated prefix is not completion without a native terminal fact."""
    status = str(receipt.get('status', '')).lower()
    if receipt.get('terminal') is False:
        return False
    if status in ('expired', 'refused', 'rejected', 'not_applied'):
        return True
    if receipt.get('terminal') is True and status in ('applied', 'partially_applied', 'observed'):
        return True
    requested, consumed = receipt.get('requested_ms'), receipt.get('server_applied_ms')
    return (status == 'applied' and type(requested) is int and type(consumed) is int
            and requested > 0 and consumed >= requested)


def _retires_effect(pending, receipt):
    if not terminal_native_receipt(receipt):
        return False
    if pending is None or pending['origin'] != 'online-el':
        return True
    request = json.loads(pending['request_json'])
    return (type(receipt.get('request_sequence')) is int and type(receipt.get('requested_ms')) is int
            and receipt['request_sequence'] == request['request_sequence'] and receipt['requested_ms'] == request['duration_ms'])


class CommissioningOrganization:
    """Recorder-only disposable fixture; never the final encounter organization."""

    def __init__(self, state=None):
        self.state = deepcopy(state or {
            'schema': 'el.quake.commissioning-organization.v1',
            'initiation_status': 'engineering-fixture', 'observations_consumed': 0,
            'last_input_sequence': 0, 'last_input_sha256': None,
            'retained_input_references': [], 'models': [], 'questions': [],
            'random_state': None, 'selection_criterion': None,
        })
        if self.state['schema'] != 'el.quake.commissioning-organization.v1':
            raise ValueError('unsupported disposable commissioning state')
        if len(self.state['retained_input_references']) > 128:
            raise ValueError('actor bookkeeping memory exceeds its declared bound')

    def consume(self, event):
        if event['kind'] != 'ordinary-player-input':
            raise ValueError('actor accepts only delivered ordinary-player input')
        self.state['observations_consumed'] += 1
        self.state['last_input_sequence'] = event['sequence']
        self.state['last_input_sha256'] = event['payload_sha256']
        self.state['retained_input_references'] = (
            self.state['retained_input_references'] + [event['sequence']])[-128:]
        # No question, prediction, HOLD decision or native request is fabricated.
        return None

    def checkpoint(self):
        return deepcopy(self.state)

    def continuity_break(self, reason):
        return None

    def receipt(self, receipt, event_sequence=None):
        return None

    def projection(self):
        return None


class OperationalEncounter:
    """One live owner with bounded batches and immutable continuation checkpoints."""

    def __init__(self, *, store, manifest, bridge, organization_factory=None,
                 sensory_mapper=None, receipt_mapper=None, ordinary_record_mapper=None,
                 resume=False, clock_ns=time.monotonic_ns, observation_port=None):
        self.store, self.manifest, self.bridge = store, deepcopy(manifest), bridge
        if organization_factory is None:
            if manifest.get('purpose') != 'disposable-engineering-commissioning':
                raise ValueError('a final encounter requires an explicitly composed scientific organization')
            organization_factory = CommissioningOrganization
        self.organization_factory, self.sensory_mapper = organization_factory, sensory_mapper
        self.ordinary_record_mapper = ordinary_record_mapper
        self.observation_port = observation_port
        self.receipt_mapper = receipt_mapper
        self.clock_ns = clock_ns
        self.maximum_events = manifest.get('events_per_segment', 32)
        self.maximum_segments = manifest.get('segments_per_epoch', 128)
        self.maximum_pending = manifest.get('maximum_pending_effects', 16)
        if (not 1 <= self.maximum_events <= 64 or not 1 <= self.maximum_segments <= 1024
                or not 1 <= self.maximum_pending <= 64):
            raise ValueError('encounter operational profile exceeds declared bounded capacities')
        self.epoch, self.segment, self.sequence = 1, 0, 0
        self.previous = None
        self.pending = {}
        self.effect_receipt_references = OrderedDict()
        self.next_request_sequence = 1
        self.events = []
        self.event_bytes = 0
        self.last_native_sequence = None
        self.last_input = None
        self.last_available_utc = None
        self.last_available_ns = None
        self.native_identity = None
        self.native_world_generation = None
        self.native_world_instance = None
        self.healthy, self.stopped = True, False
        self.status = 'commissioning' if manifest.get('purpose') == 'disposable-engineering-commissioning' else 'active-online-el'
        self.recent = deque(maxlen=64)
        self.worldline = deque(maxlen=256)
        self.gaps = deque(maxlen=64)
        self.gap_count = 0
        self.started_ns = clock_ns()
        self.persistence_ns = 0
        self.peak_delivery_age_ns = 0
        self.stale_state_deliveries = 0
        self.published_bytes = 0
        self.released = None
        self.retained_sequence = 0
        self.authenticated_actor_bytes = None
        self.authenticated_cutoff = 0
        self.projection_key = None
        self.retained_view = None
        self.actor = organization_factory()
        self.latest_context = None
        self.latest_context_sequence = 0
        self.latest_context_arrival_ns = None
        self.latest_sensory_sequence = 0
        self.last_decision_sequence = 0
        self.continuity_ready = False
        self.undelivered_gaps = []
        self.delivered_receipts = deque(maxlen=128)
        self.scientific_proposal_count = 0
        self.scientific_contact_count = 0
        self.infrastructure_contact_count = 0
        self.last_infrastructure_action = None
        self.last_respawn = None
        self._exposed_respawn_id = None
        self.indexed_outcomes = {}
        self.stale_decision_count = 0
        self.opportunity_ordinal = 0
        self.inquiry_evidence = []
        self.last_inhibited = None
        if resume:
            original = store.read('manifest.json')
            if original != self.manifest:
                raise ValueError('resume cannot change original encounter manifest')
            saved = store.cursor()
            if saved is None:
                saved = store.rebuild_cursor()
            if saved is None:
                raise ValueError('resume needs an original completed checkpoint; use read to inspect incomplete startup')
            cursor, checkpoint = saved
            self.epoch = checkpoint['epoch'] + 1
            self.sequence = checkpoint['sequence']
            self.previous = cursor['checkpoint']
            self.actor = organization_factory(checkpoint['actor'])
            self.pending = deepcopy(checkpoint['pending_effects'])
            self.effect_receipt_references = OrderedDict(checkpoint.get('effect_receipt_references', {}).items())
            self.next_request_sequence = checkpoint['next_request_sequence']
            self.gap_count = checkpoint.get('gap_count', 0)
            self.native_world_generation = checkpoint.get('native_world_generation')
            self.native_world_instance = checkpoint.get('native_world_instance')
            self.last_decision_sequence = checkpoint.get('last_decision_sequence', 0)
            self.stale_decision_count = checkpoint.get('stale_decision_count', 0)
            self.opportunity_ordinal = checkpoint.get('opportunity_ordinal', 0)
            self.indexed_outcomes = self._outcome_records(checkpoint['actor'])
            self.delivered_receipts.extend(checkpoint.get('delivered_receipts', []))
            self.scientific_proposal_count = checkpoint.get('scientific_proposal_count', 0)
            self.scientific_contact_count = checkpoint.get('scientific_contact_count', 0)
            self.infrastructure_contact_count = checkpoint.get('infrastructure_contact_count', 0)
            self.last_infrastructure_action = checkpoint.get('last_infrastructure_action')
            self.last_respawn = checkpoint.get('last_respawn')
            if checkpoint.get('infrastructure_interval_open') and self.last_infrastructure_action:
                self._exposed_respawn_id = self.last_infrastructure_action['request_id']
            for original in store.uncheckpointed_requests(self.next_request_sequence):
                request = json.loads(original['request_json'])
                self.pending[request['request_id']] = {'request_json': original['request_json'],
                    'origin': original.get('origin', 'unresolved-original-contact'),
                    'status': 'UNKNOWN_EFFECT_DO_NOT_REPEAT'}
                self.next_request_sequence = max(self.next_request_sequence, request['request_sequence'] + 1)
            for request_id, item in self.pending.items():
                if item.get('origin') == 'runtime_auto_respawn':
                    self._exposed_respawn_id = request_id
            while store.exists(f'epochs/{self.epoch:08}/epoch.json'):
                self._gap('interrupted-epoch', f'Preserved incomplete epoch {self.epoch}; no unacknowledged input is replayed.')
                self.epoch += 1
            # No unacknowledged input is replayed from an investigator archive.
            # New primary source messages have fresh actor availability.
            self._gap('process-restart', 'Restored last published actor checkpoint; interrupted delivery and elapsed native interval remain unobserved.')
        else:
            if store.exists('manifest.json'):
                raise FileExistsError('fresh encounter requires a new destination')
            store.publish('manifest.json', self.manifest)
        self.host_generation = f"host.monotonic.{self.epoch}.{self.started_ns}"
        self.question_activity = []
        if hasattr(self.actor, 'question_recorder'):
            self.actor.question_recorder = self.question_activity.append
        if hasattr(self.actor, 'evidence_recorder'):
            self.actor.evidence_recorder = self.inquiry_evidence.append
        self.receipt_timing = bool(manifest.get('source_generation') == 14 or
                                   (observation_port is not None and hasattr(observation_port, 'receipts')))
        if self.receipt_timing:
            if hasattr(self.actor, 'evidence_recorder'):
                self.actor.evidence_recorder = self._receipt_evidence
            self.bridge.write_clock = self._write_clock
        self._start_epoch('process-resume' if resume else 'fresh')
        self.flush(force=True)

    @property
    def infrastructure_interval_open(self):
        return self._exposed_respawn_id is not None

    def _receipt_evidence(self, entry):
        if entry['kind'] == 'public-mark-transfer-receipt-forecast':
            entry['forecast_ns'] = self.clock_ns()
        self.inquiry_evidence.append(entry)

    def _write_clock(self, request_id, begin, end, sent):
        self.inquiry_evidence.append({'kind':'public-mark-clock-write','cutoff':self.authenticated_cutoff,
                                      'request_id':request_id,'begin_ns':begin,'end_ns':end,'complete':sent})

    def opportunity(self, disposition, *, proposal=None, contact_available=None, inhibited=False):
        """Bind one eligible choice or inhibited durable frontier to its original pre-decision checkpoint."""
        if not hasattr(self.actor, 'evidence_recorder'):
            return
        key = (self.latest_context_sequence, self.actor.last_input_sequence, disposition)
        if inhibited and key == self.last_inhibited:
            return
        self.last_inhibited = key if inhibited else None
        self.opportunity_ordinal += 1
        self.inquiry_evidence.append({
            'kind': 'decision-opportunity', 'ordinal': self.opportunity_ordinal, 'continuity': self.actor.breaks,
            'cutoff': self.actor.last_input_sequence, 'context_sequence': self.latest_context_sequence,
            'predecision': self.previous, 'disposition': disposition, 'contact_available': contact_available,
            'pending_requests': list(self.pending), 'mode_search': [] if inhibited else self.actor.attempted_modes,
            'proposal_id': (proposal or {}).get('proposal_id'),
            'proposal_sha256': sha256(exact_json(proposal).encode()).hexdigest() if proposal else None,
            'question_id': (proposal or {}).get('scientific', {}).get('question_id')})

    def _start_epoch(self, reason):
        self.store.publish(f'epochs/{self.epoch:08}/epoch.json', {
            'kind': 'administrative-epoch', 'epoch': self.epoch, 'reason': reason,
            'encounter_id': self.manifest['encounter_id'], 'world_id': self.manifest['world_id'],
            'actor_id': self.manifest['actor_id'], 'dependence_root': self.manifest['dependence_root'],
            'source_generation': self.manifest['source_generation'],
            'previous_checkpoint': self.previous, 'first_sequence': self.sequence + 1,
            'started_at_utc': utc_now(), 'native_world_reset': False,
            'actor_state': self.actor.checkpoint(), 'pending_effects': deepcopy(self.pending),
            'host_clock_id': self.host_generation,
        })
        self.segment = 0

    def _gap(self, kind, detail):
        self.gap_count += 1
        gap = {'kind': kind, 'after_sequence': self.sequence, 'detail': detail}
        self.gaps.append(gap)
        self.undelivered_gaps.append(gap)
        self.continuity_ready = False
        self.latest_context = None

    def ingest(self, message, *, raw_bytes=None):
        if not self.healthy or self.stopped:
            raise RuntimeError('encounter intake is stopped or primary recording failed')
        raw = raw_bytes if raw_bytes is not None else exact_json(message).encode()
        if type(raw) is not bytes or not 0 < len(raw) <= 262144:
            self.fail('native-message-bound', 'Native message exceeds the declared 256 KiB input bound.')
            raise ValueError('native message is outside the bounded input profile')
        parsed = json.loads(raw, parse_constant=lambda value: (_ for _ in ()).throw(ValueError('nonfinite native JSON')))
        delivered = {key: value for key, value in message.items() if key not in _RECEIVER_FIELDS}
        if parsed != delivered:
            raise ValueError('native message interpretation differs from original delivered bytes')
        # The raw wire bytes are authoritative; projected values cannot silently
        # replace them. Extra local receipt metadata is kept outside that body.
        arrival_ns = message.get('received_monotonic_ns', self.clock_ns())
        arrival_utc = message.get('received_at_utc') or utc_now()
        kind = message.get('type', 'unknown')
        world = message.get('world_generation')
        if type(world) is not int or world <= 0:
            world = None
        instance = message.get('world_instance') or None
        changed_world = (world is not None and self.native_world_generation is not None and world != self.native_world_generation) or (instance is not None and self.native_world_instance is not None and instance != self.native_world_instance)
        if instance is not None and self.native_world_instance is None:
            self.native_world_instance = instance
        if world is not None and self.native_world_generation is None:
            self.native_world_generation = world
        identity = (message.get('bridge_instance'), message.get('connection_generation'), message.get('body_generation'))
        if self.native_identity is not None and identity[0] is not None and identity[0] != self.native_identity[0]:
            self._gap('native-client-restart', 'Native client instance changed; prior effects remain uncertain.')
        if identity[0] is not None:
            self.native_identity = identity
        source_sequence = message.get('sequence')
        if type(source_sequence) is int:
            if self.last_native_sequence is not None and source_sequence != self.last_native_sequence + 1:
                self._gap('native-sequence-gap', f'Expected {self.last_native_sequence + 1}; received {source_sequence}.')
            self.last_native_sequence = source_sequence
        self.sequence += 1
        event = {'sequence': self.sequence, 'kind': 'ordinary-player-input',
            'native_kind': str(kind), 'native_sequence': source_sequence,
            'raw_json': raw.decode('utf-8'), 'payload_sha256': sha256(raw).hexdigest(),
            'channel_arrival_at_utc': arrival_utc, 'channel_arrival_clock_id': self.host_generation,
            'channel_arrival_monotonic_ns': arrival_ns, 'available_at_utc': None,
            'available_monotonic_ns': None, 'native_occurrence_alignment': 'unavailable',
            'native_occurrence': None, 'continuity_generation': self.gap_count,
            'infrastructure_exposure': self.infrastructure_interval_open,
            'causal_parent': self.sequence - 1 if self.sequence > 1 else None}
        # Ordinary-client receipt messages describe contacts; they are primary
        # operational evidence and are not an actor observation by invention.
        if kind != 'observation' or message.get('channel') not in ('client_state', 'ordinary_server_packet') or changed_world:
            event['kind'] = 'native-control-evidence'
        self.events.append(event)
        self.event_bytes += len(raw)
        self.last_input = {key: message.get(key) for key in ('connection_generation', 'body_generation')}
        if kind == 'gap':
            self._gap('native-bridge-loss', str(message.get('reason', 'Native bridge reports dropped delivery.')))
        if kind == 'receipt':
            request_id = message.get('request_id')
            pending = self.pending.get(request_id)
            if pending is not None:
                pending['last_native_receipt_json'] = exact_json(message)
                pending['status'] = str(message.get('status', 'UNKNOWN_EFFECT_DO_NOT_REPEAT'))
            if _retires_effect(pending, message):
                self.pending.pop(request_id, None)
                # Determine exposure in wire order. Later observations can share
                # this receipt's segment even when its synchronous reply came first.
                if request_id == self._exposed_respawn_id:
                    self._exposed_respawn_id = None
        if changed_world:
            self.fail('authoritative-world-generation-changed', 'The selected world ended; a new world requires a new encounter identity.')
            raise RuntimeError('authoritative world continuity ended')
        if len(self.events) >= self.maximum_events or self.event_bytes >= 2 * 1024 * 1024:
            self.flush()
        return event

    def flush(self, *, force=False):
        if not self.events and not force:
            return
        if not self.healthy:
            raise RuntimeError('primary recorder has failed')
        if self.segment >= self.maximum_segments:
            self.epoch += 1
            self._start_epoch('retention-rollover')
        self.segment += 1
        relative = f'epochs/{self.epoch:08}/segments/{self.segment:06}.json'
        value = {'kind': 'primary-event-segment', 'encounter_id': self.manifest['encounter_id'],
            'dependence_root': self.manifest['dependence_root'], 'epoch': self.epoch,
            'segment': self.segment, 'previous_checkpoint': self.previous,
            'events': self.events, 'gaps': list(self.gaps), 'gap_count': self.gap_count,
            'sealed_at_utc': utc_now()}
        began = self.clock_ns()
        try:
            # Publish lookup hints before their segment. A reader authenticates
            # the actual segment and event before reporting a terminal outcome.
            expected_primary = None
            for event in self.events:
                if event['native_kind'] != 'receipt':
                    continue
                receipt = json.loads(event['raw_json'])
                if isinstance(receipt.get('request_id'), str) and terminal_native_receipt(receipt):
                    token = sha256(receipt['request_id'].encode()).hexdigest()
                    if expected_primary is None:
                        expected_primary = self.store.primary_reference(relative, value)
                    self.store.publish(f"operations/{token}/terminal-{self.epoch:08}-{event['sequence']:016}.json",
                        {'request_id': receipt['request_id'], 'event_sequence': event['sequence'], 'primary': expected_primary})
            primary = self.store.publish(relative, value)
            # Primary recording precedes actor delivery. Only this permitted
            # input list crosses into the actor; archive/store/native port do not.
            deliveries = []
            for event in self.events:
                event = deepcopy(event)
                self._deliver_continuity_breaks(event['sequence'])
                native = json.loads(event['raw_json'])
                if self.observation_port is not None:
                    self.observation_port.locate(event, native)
                if event['kind'] == 'ordinary-player-input':
                    event['available_monotonic_ns'] = self.clock_ns()
                    event['available_at_utc'] = utc_now()
                    event['available_clock_id'] = self.host_generation
                    if self.ordinary_record_mapper is not None and not event['infrastructure_exposure']:
                        event['ordinary_records'] = [
                            {**record, 'source_input_sequence': event['sequence']}
                            for record in self.ordinary_record_mapper(native)
                        ]
                    if event['infrastructure_exposure']:
                        event['sensory'] = None
                    elif self.sensory_mapper is not None and native.get('channel') == 'client_state':
                        event['sensory'] = self.sensory_mapper(native)
                    delivered = event
                    if self.observation_port is not None:
                        delivered = self.observation_port.present(event, native, self.inquiry_evidence)
                    self.actor.consume(delivered)
                    if native.get('channel') == 'client_state':
                        age = event['available_monotonic_ns'] - event['channel_arrival_monotonic_ns']
                        self.peak_delivery_age_ns = max(self.peak_delivery_age_ns, age)
                        self.stale_state_deliveries += int(age > 500_000_000)
                        self.latest_context = native
                        self.latest_context_sequence = event['sequence']
                        self.latest_context_arrival_ns = event['channel_arrival_monotonic_ns']
                        sensory = event.get('sensory')
                        observed_collection = any(r.get('kind') == 'collection' and r.get('available') for r in event.get('ordinary_records', ()))
                        if isinstance(sensory, dict) and (observed_collection or any(value is not None for value in sensory.get('values', ()))):
                            self.latest_sensory_sequence = event['sequence']
                        self.continuity_ready = True
                    self.last_available_ns = event['available_monotonic_ns']
                    self.last_available_utc = event['available_at_utc']
                    deliveries.append({key: event[key] for key in ('sequence', 'payload_sha256', 'available_monotonic_ns', 'available_at_utc', 'available_clock_id')})
                self.recent.append({'sequence': event['sequence'], 'kind': event['native_kind'],
                    'source_reference': f"quake:{self.manifest['encounter_id']}:{self.epoch}:{self.segment}:{event['sequence']}",
                    'available_at_utc': event['available_at_utc'], 'channel_arrival_at_utc': event['channel_arrival_at_utc'], 'occurred_at': None,
                    'summary': 'Ordinary client delivery' if event['kind'] == 'ordinary-player-input' else 'Native control evidence'})
                self._position(event, native)
                if native.get('type') == 'receipt':
                    self._deliver_receipt(native, event['sequence'])
                if native.get('type') == 'receipt' and native.get('request_id') and terminal_native_receipt(native):
                    self.effect_receipt_references[native['request_id']] = {
                        'primary': primary, 'event_sequence': event['sequence']}
                    self.effect_receipt_references.move_to_end(native['request_id'])
                    while len(self.effect_receipt_references) > 64:
                        self.effect_receipt_references.popitem(last=False)
            self._deliver_continuity_breaks()
            if self.status == 'stopped' and hasattr(self.actor, 'close_window'):
                self.actor.close_window(self.closure_reason)
            checkpoint = {'kind': 'actor-checkpoint', 'epoch': self.epoch, 'segment': self.segment,
                'sequence': self.sequence, 'primary_segment': primary, 'previous_checkpoint': self.previous,
                'actor': getattr(self.actor, 'checkpoint_fields', self.actor.checkpoint)(),
                'pending_effects': deepcopy(self.pending),
                'next_request_sequence': self.next_request_sequence, 'gap_count': self.gap_count,
                'native_world_generation': self.native_world_generation, 'native_world_instance': self.native_world_instance, 'actor_deliveries': deliveries,
                'effect_receipt_references': dict(self.effect_receipt_references),
                'last_decision_sequence': self.last_decision_sequence,
                'stale_decision_count': self.stale_decision_count,
                'delivered_receipts': list(self.delivered_receipts),
                'scientific_proposal_count': self.scientific_proposal_count,
                'scientific_contact_count': self.scientific_contact_count,
                'infrastructure_contact_count': self.infrastructure_contact_count,
                'last_infrastructure_action': deepcopy(self.last_infrastructure_action),
                'last_respawn': deepcopy(self.last_respawn),
                'infrastructure_interval_open': self.infrastructure_interval_open,
                'status': self.status, 'checkpoint_at_utc': utc_now()}
            if self.question_activity:
                checkpoint['question_activity'] = list(self.question_activity)
            if getattr(self, 'commissioning_load_state', None) is not None:
                if self.manifest['purpose'] != 'disposable-engineering-commissioning':
                    raise PermissionError('a populated load standard requires a disposable recorder')
                checkpoint['actor']['commissioning_load_state'] = self.commissioning_load_state
                self.commissioning_load_state = None
            if hasattr(self.actor, 'evidence_recorder') or self.observation_port is not None:
                checkpoint['opportunity_ordinal'] = self.opportunity_ordinal
                if self.observation_port is not None:
                    self.observation_port.anchor(self.inquiry_evidence)
                checkpoint['inquiry_evidence'] = list(self.inquiry_evidence)
                if hasattr(self.store, 'write_timing'):
                    checkpoint['rolling_write_timing_through_primary'] = dict(self.store.write_timing)
            reference = self.store.publish(f'epochs/{self.epoch:08}/checkpoints/{self.segment:06}.json', checkpoint)
            self._index_outcomes(checkpoint['actor'], reference)
            self.store.set_cursor({'epoch': self.epoch, 'segment': self.segment, 'checkpoint': reference})
            self.previous = reference
            if self.observation_port is not None:
                self.observation_port.committed(reference, self.inquiry_evidence)
            self.question_activity.clear()
            self.inquiry_evidence.clear()
            self.last_flush_ns = self.clock_ns()
            self.persistence_ns += self.last_flush_ns - began
            self.published_bytes += sum(len(event['raw_json'].encode()) for event in self.events)
            self.retained_sequence = self.sequence
            self.authenticated_actor_bytes = self.store.last_actor_bytes
            self.authenticated_cutoff = checkpoint['actor']['last_input_sequence']
            self.retained_view = {
                'ordinal': (self.epoch - 1) * self.maximum_segments + self.segment,
                'native': deepcopy(self.last_input or {}),
                'epoch': self.epoch, 'sequence': self.sequence,
                'status': self.status, 'healthy': self.healthy, 'stopped': self.stopped,
                'last_available_ns': self.last_available_ns, 'last_available_utc': self.last_available_utc,
                'gaps': list(self.gaps), 'gap_count': self.gap_count,
                'events': list(self.recent), 'worldline': list(self.worldline),
                'infrastructure_action': deepcopy(self.last_infrastructure_action),
                'resources': {'persistence_ns': self.persistence_ns, 'input_bytes_retained': self.published_bytes,
                              'stale_decisions': self.stale_decision_count,
                              'elapsed_ns': self.clock_ns() - self.started_ns}}
            self.released = None
            self.events.clear()
            self.event_bytes = 0
        except Exception:
            self.healthy = False
            self.status = 'recorder-failed'
            raise

    @staticmethod
    def _outcome_records(actor):
        return {(group, record['id']): record for group in ('assessments', 'prerequisites', 'questions')
                for record in actor.get(group, ()) if record.get('request_id') or record.get('supplier_request_id') or record.get('trial_id')}

    def _index_outcomes(self, actor, checkpoint):
        current = self._outcome_records(actor)
        changed = {}
        for key, record in current.items():
            if record == self.indexed_outcomes.get(key):
                continue
            requests = {record.get('request_id'), record.get('supplier_request_id'), *record.get('related_requests', ())} - {None}
            for request_id in requests:
                changed.setdefault(('operations', 'request_id', request_id), []).append(list(key))
            if record.get('trial_id'):
                changed.setdefault(('inquiries', 'trial_id', record['trial_id']), []).append(list(key))
        for (directory, field, identity), keys in changed.items():
            token = sha256(identity.encode()).hexdigest()
            self.store.publish(f'{directory}/{token}/outcomes-{self.epoch:08}-{self.segment:06}.json',
                               {field: identity, 'checkpoint': checkpoint, 'records': keys})
        self.indexed_outcomes = current

    def _deliver_continuity_breaks(self, before_sequence=None):
        remaining = []
        for gap in self.undelivered_gaps:
            if before_sequence is not None and gap['after_sequence'] >= before_sequence:
                remaining.append(gap)
                continue
            self.actor.continuity_break(gap['kind'])
            self.continuity_ready = False
            self.latest_context = None
        self.undelivered_gaps = remaining

    def _position(self, event, message):
        if event['kind'] != 'ordinary-player-input':
            return
        if message.get('channel') != 'client_state':
            return
        position = message.get('position', message.get('origin'))
        own = message.get('own_state')
        if position is None and isinstance(own, dict):
            position = own.get('position', own.get('origin'))
        if isinstance(position, list) and len(position) == 3 and all(type(v) in (int, float) for v in position):
            self.worldline.append({'sequence': event['sequence'], 'position': position,
                'source_reference': f"quake:{self.manifest['encounter_id']}:{self.epoch}:{self.segment}:{event['sequence']}",
                'sampled_at_utc': event['available_at_utc'], 'origin': 'ordinary-client-predicted',
                'native_time': message.get('server_time'), 'units': 'quake-units'})

    def _seal_receiver(self, proposal):
        scientific = proposal['scientific']
        trial = scientific.get('trial')
        if trial is None:
            return
        token = sha256(trial['id'].encode()).hexdigest()
        relative = f'inquiries/{token}/selection.json'
        if scientific['information_cutoff_sequence'] != self.authenticated_cutoff:
            raise ValueError('receiver choice differs from the delivered cutoff')
        if scientific['stage'] == 0:
            if trial['cutoff_sequence'] != self.authenticated_cutoff:
                raise ValueError('receiver trial selected outside its sealed cutoff')
            self.store.publish(relative, {'trial_id': trial['id'], 'plan_json': exact_json(trial),
                'actor_checkpoint': self.previous, 'encounter_id': self.manifest['encounter_id']})
        elif self.store.read(relative)['plan_json'] != exact_json(trial):
            raise ValueError('conditional stage changed its original receiver or operands')

    def observe(self, proposal):
        """Commit an observation-only window before delivering its first eligible input."""
        if (not self.healthy or self.stopped or self.events or self.pending or self.infrastructure_interval_open
                or proposal.get('kind') != 'observation-window' or proposal['scientific']['trial']['steps']):
            raise PermissionError('observation window requires its own contact-free delivered frontier')
        self._seal_receiver(proposal)
        self.scientific_proposal_count += 1
        self.last_decision_sequence = self.latest_context_sequence
        self.flush(force=True)

    def submit(self, request, *, proposal=None, origin='engineering-commissioning'):
        """Record original prospective authority before a single native contact."""
        if not self.healthy or self.stopped:
            raise PermissionError('primary recording is not healthy and active')
        if origin not in ('online-el', 'runtime_auto_respawn', 'engineering-commissioning'):
            raise ValueError('native contact requires an explicit admitted origin')
        if (origin == 'online-el') != (proposal is not None):
            raise ValueError('scientific contacts require their exact prospective EL proposal')
        if origin == 'engineering-commissioning' and self.manifest.get('purpose') != 'disposable-engineering-commissioning':
            raise PermissionError('engineering fixture contacts cannot enter the final encounter')
        if origin == 'runtime_auto_respawn' and not self.manifest.get('auto_respawn', True):
            raise PermissionError('automatic respawn is disabled in the selected original configuration')
        if proposal is not None and self.events:
            raise PermissionError('scientific selection must follow the completed delivery frontier, without intervening intake')
        self.flush()
        request = deepcopy(request)
        request_id = request['request_id']
        token = sha256(request_id.encode()).hexdigest()
        relative = f'operations/{token}/request.json'
        original_json = exact_json(request)
        if self.store.exists(relative):
            original = self.store.read(relative)
            if original['request_json'] != original_json:
                raise ValueError('request ID reused with changed operands')
            return {'request_id': request_id, 'status': 'UNKNOWN_EFFECT_DO_NOT_REPEAT',
                    'reason': 'Original possible contact exists; inspect or reconcile without replay.'}
        if self.gap_count and not self.continuity_ready:
            raise PermissionError('new effects await fresh context after the retained continuity break')
        if origin != 'engineering-commissioning' and self.pending:
            raise PermissionError('an unresolved native contact blocks further contacts; never replay it')
        if len(self.pending) >= self.maximum_pending:
            raise RuntimeError('pending effect census is full; reconcile existing contacts')
        if request.get('request_sequence') != self.next_request_sequence:
            raise ValueError('request must retain its next original monotone sequence')
        proposal_reference = None
        seal_start = self.clock_ns() if self.receipt_timing else None
        try:
            if proposal is not None:
                self._seal_receiver(proposal)
                proposal_reference = self.store.publish(f'operations/{token}/scientific-proposal.json', {
                    'kind': 'prospective-el-proposal', 'proposal_json': exact_json(proposal),
                    'information_cutoff_sequence': self.authenticated_cutoff,
                    'actor_checkpoint': self.previous, 'recorded_at_utc': utc_now()})
            self.store.publish(relative, {'kind': 'ordinary-operational-request',
                'request_json': original_json, 'actor_id': self.manifest['actor_id'],
                'encounter_id': self.manifest['encounter_id'], 'information_cutoff_sequence': self.authenticated_cutoff,
                'origin': origin, 'scientific_proposal': proposal_reference,
                'ordered_terminal_index': 'primary-event-v1',
                'actor_checkpoint': self.previous, 'contact_status': 'POSSIBLE_CONTACT_DO_NOT_REPEAT',
                'recorded_at_utc': utc_now()})
        except Exception:
            self.healthy, self.status = False, 'recorder-failed'
            raise
        if seal_start is not None:
            self.inquiry_evidence.append({'kind':'public-mark-clock-publication','cutoff':self.authenticated_cutoff,
                'request_id':request_id,'begin_ns':seal_start,'end_ns':self.clock_ns(),
                'expires_client_time':request['expires_client_time'],'expires_server_time':request['expires_server_time']})
        self.next_request_sequence += 1
        self.pending[request_id] = {'request_json': original_json, 'origin': origin,
                                   'status': 'UNKNOWN_EFFECT_DO_NOT_REPEAT'}
        self.last_decision_sequence = self.latest_context_sequence
        if proposal is not None:
            self.actor.note_contact(proposal, request)
            self.scientific_proposal_count += 1
            self.scientific_contact_count += 1
        elif origin == 'runtime_auto_respawn':
            self.actor.continuity_break('inherited-automatic-respawn-contact')
            self._exposed_respawn_id = request_id
            self.infrastructure_contact_count += 1
            self.last_infrastructure_action = {'source': origin, 'request_id': request_id,
                'input_sequence': self.latest_context_sequence, 'body_generation': request['body_generation'],
                'status': 'possible-contact', 'scientific_selection': False}
            self.last_respawn = {'body_generation': request['body_generation'],
                'world_instance': request['world_instance'], 'request_id': request_id,
                'connection_generation': request['connection_generation'],
                'client_time': str((self.latest_context or {}).get('client_time')),
                'server_time': str((self.latest_context or {}).get('server_time'))}
        # Preserve request state across rollover/restart before any native call.
        self.flush(force=True)
        try:
            receipt = self.bridge.submit(request)
        except Exception:
            return {'request_id': request_id, 'status': 'UNKNOWN_EFFECT_DO_NOT_REPEAT'}
        self._receipt(request_id, receipt, 'initial')
        return receipt

    def _receipt(self, request_id, receipt, suffix):
        token = sha256(request_id.encode()).hexdigest()
        try:
            self.store.publish(f'operations/{token}/receipt-{suffix}.json', {
                'kind': 'native-effect-receipt', 'request_id': request_id,
                'receipt_json': exact_json(receipt), 'received_at_utc': receipt.get('received_at_utc') or utc_now()})
        except Exception:
            self.healthy, self.status = False, 'recorder-failed'
            raise
        # The synchronous reply can precede already queued ordinary messages.
        # Scientific receipt delivery follows the original ordered source event
        # in flush(), never this contact-return shortcut.
        status = str(receipt.get('status', 'UNKNOWN_EFFECT_DO_NOT_REPEAT'))
        if _retires_effect(self.pending.get(request_id), receipt):
            self.pending.pop(request_id, None)
        else:
            self.pending[request_id]['status'] = status
        # The receipt already has independent durable custody. The next ordered
        # intake checkpoint carries this disposition and the actor's delivery.

    def _deliver_receipt(self, receipt, event_sequence=None):
        """An ordered client acknowledgement can delimit observation. Only terminal facts close delivery."""
        if not terminal_native_receipt(receipt):
            if (receipt.get('status') == 'accepted_by_client' and receipt.get('terminal') is False and self.receipt_mapper is not None
                    and hasattr(self.actor, 'note_acceptance')):
                evidence = self.receipt_mapper(receipt)
                if evidence is not None:
                    self.actor.note_acceptance(evidence, event_sequence)
            return
        key = sha256(exact_json({key: value for key, value in receipt.items()
            if key not in _RECEIVER_FIELDS}).encode()).hexdigest()
        if key in self.delivered_receipts:
            return
        evidence = self.receipt_mapper(receipt) if self.receipt_mapper is not None else None
        if evidence is not None:
            self.actor.receipt(evidence, event_sequence=event_sequence)
        self.delivered_receipts.append(key)
        if self.last_infrastructure_action and receipt.get('request_id') == self.last_infrastructure_action['request_id']:
            self.last_infrastructure_action['status'] = str(receipt.get('status', 'unknown'))
            self.last_infrastructure_action['server_applied_ms'] = receipt.get('server_applied_ms')
            self.last_infrastructure_action['server_prethink_contacts'] = receipt.get('server_prethink_contacts')

    def reconcile(self, request_id):
        if request_id not in self.pending:
            raise ValueError('read-only reconciliation needs an original pending contact')
        receipt = self.bridge.reconcile(request_id)
        if receipt is not None:
            self._receipt(request_id, receipt, f'reconcile-{self.clock_ns()}')
        return receipt

    def fail(self, reason, detail):
        if self.stopped:
            return
        self._gap(reason, detail)
        self.status = 'source-disconnected'
        self.stopped = True
        if self.healthy:
            self.flush(force=True)
        self.stopped = True

    def stop(self, reason='operator-stop'):
        if self.stopped:
            return
        self.status = 'stopped'
        self.closure_reason = reason
        self.stopped = True
        self.flush(force=True)
        try:
            self.store.publish(f'epochs/{self.epoch:08}/closure.json', {
                'kind': 'encounter-stop', 'reason': reason, 'checkpoint': self.previous,
                'pending_effects': deepcopy(self.pending), 'stopped_at_utc': utc_now(),
                'world_continuity': 'not-asserted-by-client', 'source_reset': False})
        except Exception:
            self.healthy, self.status = False, 'recorder-failed'
            raise
        self.stopped = True

    def projection(self):
        retained = self.retained_view
        if retained is None:
            raise ValueError('a public view requires an authenticated original checkpoint')
        emergency = not self.healthy
        # A failed primary write cannot mint a successful checkpoint. Reserve
        # one presentation ordinal for the emergency recorder-health notice;
        # all scientific and sensory fields still select the last checkpoint.
        key = retained['ordinal'] * 2 + int(emergency)
        if self.released is not None and self.projection_key == key:
            return deepcopy(self.released)
        native = retained['native']
        actor_state = json.loads(self.authenticated_actor_bytes)
        healthy = retained['healthy'] and not emergency
        stopped = retained['stopped'] or emergency
        value = {'schema': 'quake.encounter-view.v1', 'encounter_id': self.manifest['encounter_id'],
            'actor_id': self.manifest['actor_id'], 'dependence_root': self.manifest['dependence_root'],
            'source_generation': f"{self.manifest['encounter_id']}.{self.manifest['source_generation']}",
            'producer_sequence': key,
            'publication_sequence_basis': 'checkpoint-with-emergency-slot',
            'native_producer_sequence': retained['sequence'],
            'projection_origin': 'emergency-recorder-health-over-last-checkpoint' if emergency else 'authenticated-actor-checkpoint',
            'producing_source_revision': self.manifest['source_revision'],
            'source_reference': 'quake:' + self.manifest['encounter_id'],
            'native_connection_generation': native.get('connection_generation'),
            'body_generation': native.get('body_generation'), 'observation_count': actor_state['observations_consumed'],
            'status': 'recorder-failed' if emergency else retained['status'],
            'intake_status': 'recording' if healthy and not stopped else 'stopped',
            'initiation': {'status': actor_state.get('initiation_status', 'online-el-bootstrap'),
                           'source_reference': 'source:quake-startup-audit'},
            'learning': self.organization_factory(actor_state).projection(),
            'infrastructure': {'automatic_respawn': self.manifest.get('auto_respawn', True),
                               'last_action': deepcopy(retained['infrastructure_action'])},
            'last_source_at': None, 'last_sampled_at_utc': None,
            'last_available_at_utc': retained['last_available_utc'],
            'last_available_at': None if retained['last_available_ns'] is None else {
                'clock_id': self.host_generation, 'coordinate': str(retained['last_available_ns']), 'unit': 'ns'},
            'collected_at_utc': retained['last_available_utc'], 'published_at_utc': utc_now(),
            'recorder': {'healthy': healthy, 'frontier': actor_state['last_input_sequence'], 'epoch': retained['epoch']},
            'coverage': {'from_sequence': 1, 'to_sequence': retained['sequence'],
                         'complete': retained['gap_count'] == 0 and healthy,
                         'gap_count': retained['gap_count'], 'gaps': retained['gaps'], 'scope': 'retained client deliveries only'},
            'events': retained['events'], 'worldline': retained['worldline'],
            'media': {'youtube_video_id': self.manifest.get('youtube_video_id'), 'alignment': 'unknown', 'camera_tracking': 'unknown',
                      'camera': self.manifest.get('camera_reference') or 'Selected spectator camera; tracking unverified',
                      'capture_segment': self.manifest.get('capture_segment'),
                      'represented_interval': self.manifest.get('represented_interval')},
            'resources': retained['resources'],
            'evidence_scope': 'one dependent exploratory history; no scientific or agency qualification'}
        self.released, self.projection_key = value, key
        return deepcopy(value)
