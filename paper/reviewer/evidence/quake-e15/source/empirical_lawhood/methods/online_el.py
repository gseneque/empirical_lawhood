# SPDX-License-Identifier: MPL-2.0
"""A bounded, substrate-independent organisation of an exploratory encounter.

An empty instance has no response coefficients, observations, task rewards or
world model. Its inherited method is explicit: affine response hypotheses,
prospective receiver tests, record-origin questions, retained operations, and
attempted construction of missing conditions of use. No standing information
gain, prediction-loss, survival or capability-count objective selects conduct. This is a candidate EL
implementation, not an assertion of qualified lawhood or universal discovery.
"""
from __future__ import annotations

from collections import deque
from copy import deepcopy
from hashlib import sha256
import json
import math

import numpy as np

from empirical_lawhood.methods.online_question_text import original_question_reason
from empirical_lawhood.methods.online_evidence import (
    changed_record, compare_forecasts, comparison_design, matches_record, validate_distinction, witness,
)
from empirical_lawhood.methods.response_formalization import affine_prediction, fit_affine_operator


SCHEMA = 'el.online-organization.v3'
VIEW_SCHEMA = 'el.online-inquiry-view.v3'
EVIDENCE_CEILING = 'local adaptive single-history evidence; no independent replication or qualified lawhood'
MAX_SAMPLES = 128
MAX_RECORDS = 16
MAX_OPERATIONS = 32
MAX_QUESTIONS = 32
MAX_ANCHORS = 8
MAX_PACKAGE_SEQUENCES = 4 * MAX_SAMPLES + 3 * MAX_ANCHORS + 5
RIDGE = 0.05


def _canonical(value):
    """Scientific custody forbids binary JSON floats; retain round-trip decimals."""
    if value is None or type(value) in (str, int, bool):
        return value
    if isinstance(value, (float, np.floating)):
        if not math.isfinite(float(value)):
            raise ValueError('online inquiry cannot publish a nonfinite number')
        return repr(float(value))
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, dict):
        return {str(key): _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, deque, np.ndarray)):
        return [_canonical(item) for item in value]
    return value


def _key(controls):
    return sha256(json.dumps(_canonical(controls), sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:16]


def _question_identity(controls, receiver, family, origin, distinction):
    return f'question.{_key(controls)}.r{receiver}.d{family}.{_key([origin, distinction])}'


def _numbers(values):
    return [None if value is None else float(value) for value in values]



class OnlineELOrganization:
    """Organise only explicitly delivered records, operations and effect evidence.

    ``consume`` receives a normalised sensory projection supplied by the external
    adapter. Control identities and sensor identities are opaque. No domain,
    archive, native bridge, privileged state or wall-clock API is available here.
    """

    schema = SCHEMA
    proposal_schema = 'el.online-inquiry-proposal.v3'
    view_schema = VIEW_SCHEMA
    view_version = 3
    question_limit = MAX_QUESTIONS
    defer_unavailable_records = False

    def __init__(self, state=None):
        if state is not None and state.get('schema') != self.schema:
            raise ValueError('online EL requires its original typed checkpoint')
        saved = deepcopy(state or {})
        if (len(saved.get('samples', [])) > MAX_SAMPLES or len(saved.get('receipts_seen', [])) > 128
                or len(saved.get('action_statistics', {})) > 256
                or len(saved.get('repertoire', {})) > MAX_OPERATIONS
                or len(saved.get('work_questions', {})) > MAX_QUESTIONS
                or len(saved.get('operative_records', [])) > MAX_RECORDS
                or any(len(saved.get(name, [])) > MAX_RECORDS for name in
                       ('questions', 'predictions', 'assessments', 'prerequisites', 'actions'))):
            raise ValueError('restored online checkpoint exceeds declared resource bounds')
        self.observations_consumed = int(saved.get('observations_consumed', 0))
        self.last_input_sequence = int(saved.get('last_input_sequence', 0))
        self.last_input_sha256 = saved.get('last_input_sha256')
        self.current = saved.get('current')
        self.previous = saved.get('previous')
        self.pending = saved.get('pending')
        self.requirement = saved.get('requirement')
        self.next_joined = saved.get('next_joined')
        self.samples = deque(saved.get('samples', []), maxlen=MAX_SAMPLES)
        self.records = {name: deque(saved.get(name, []), maxlen=MAX_RECORDS)
                        for name in ('questions', 'predictions', 'assessments', 'prerequisites', 'actions')}
        self.stats = saved.get('action_statistics', {})
        self.controls = saved.get('control_declarations', [])
        self.serial = int(saved.get('proposal_sequence', 0))
        self.transitions = int(saved.get('transitions_observed', 0))
        self.model_updates = int(saved.get('model_updates', 0))
        self.prospective_assessments = int(saved.get('prospective_assessments', 0))
        self.breaks = int(saved.get('continuity_breaks', 0))
        self.repertoire = saved.get('repertoire', {})
        self.work_questions = saved.get('work_questions', {})
        self.contact_cursor = int(saved.get('contact_cursor', 0))
        self.activity_cursor = int(saved.get('activity_cursor', 0))
        self.active_work = saved.get('active_work')
        self.operative_records = deque(saved.get('operative_records', []), maxlen=MAX_RECORDS)
        self.received_records = saved.get('received_records', {})
        self.channel_kinds = saved.get('channel_kinds', [])
        self.channel_ids = saved.get('channel_ids', [])
        self.reestablish_pending = bool(saved.get('reestablish_pending', False))
        self.receipts_seen = deque(saved.get('receipts_seen', []), maxlen=128)
        self.last_choice = saved.get('last_choice')
        self.last_model = saved.get('last_model')
        self.deferrals = saved.get('deferrals', {})
        self._validate_checkpoint()

    def _validate_checkpoint(self):
        if len(self.samples) > MAX_SAMPLES or any(len(items) > MAX_RECORDS for items in self.records.values()):
            raise ValueError('online checkpoint exceeds declared resource bounds')
        if len(self.controls) > 32:
            raise ValueError('too many inherited control channels')
        if len(self.received_records) > MAX_RECORDS:
            raise ValueError('restored ordinary records exceed declared resource bounds')
        for operation in self.repertoire.values():
            if len(operation['anchors']) > MAX_ANCHORS:
                raise ValueError('restored operation exceeds declared anchor bounds')
            if len(operation['record_sequences']) > MAX_PACKAGE_SEQUENCES:
                raise ValueError('restored operation exceeds its evidence bound')
            distinction = operation['record_distinction']
            validate_distinction(distinction, operation['source_input_sequence'])
            receiver = operation['model']['valid_outputs'].index(True)
            if operation['question_id'] != _question_identity(operation['controls'], receiver, operation['model']['family'],
                                                              operation['question_origin'], distinction):
                raise ValueError('restored operation changed its originating question')
            bindings = operation['record_conditions']
            expected_keys = {distinction['id']} if distinction else set()
            if set(bindings) != expected_keys:
                raise ValueError('restored operation differs from its frozen record condition')
            if distinction:
                binding = bindings[distinction['id']]
                if (not matches_record(distinction, binding, operation['scope'])
                        or not {distinction['before']['sequence'], distinction['after']['sequence'], binding['sequence']}
                        <= set(operation['record_sequences'])):
                    raise ValueError('restored operation lacks its original evidence')
        for question in self.work_questions.values():
            validate_distinction(question['record_distinction'], self.last_input_sequence)
            if question['id'] != _question_identity(question['controls'], question['receiver'], question['family'],
                                                    question['origin'], question['record_distinction']):
                raise ValueError('restored question changed its evidence identity')
            operation_id = question['operation_id']
            if operation_id and (operation_id not in self.repertoire or self.repertoire[operation_id]['question_id'] != question['id']):
                raise ValueError('restored question selects a missing or different operation')
        for record in self.received_records.values():
            encoded = json.dumps(record['value'], sort_keys=True, separators=(',', ':')).encode()
            if len(encoded) > 196608 or sha256(encoded).hexdigest() != record['digest']:
                raise ValueError('restored ordinary record violates value bound or identity')
        for sample in self.samples:
            if float(sample['elapsed']) <= 0:
                raise ValueError('response sample must preserve a positive source-clock horizon')

    @property
    def state(self):
        return self.checkpoint()

    def _record(self, group, identity, status, summary, **extra):
        value = {'id': identity, 'status': status, 'summary': summary,
                 'source_input_sequence': self.last_input_sequence, **extra}
        self.records[group] = deque((item for item in self.records[group] if item['id'] != identity), maxlen=MAX_RECORDS)
        self.records[group].append(_canonical(value))
        return value

    @staticmethod
    def _use_evidence(pending):
        requirement = pending.get('requirement') or {}
        return {'proposal_id': pending['proposal_id'], 'request_id': pending['request_id'],
                'operation_id': pending['operation_id'], 'use': pending['proposal']['scientific']['decision'],
                'supplier_request_id': requirement.get('supplier_request_id')}

    def consume(self, event):
        if event.get('kind') != 'ordinary-player-input':
            raise ValueError('online EL accepts only causally delivered ordinary input')
        self.observations_consumed += 1
        self.last_input_sequence = int(event['sequence'])
        self.last_input_sha256 = event.get('payload_sha256')
        sensory = event.get('sensory')
        if sensory is not None and self.current is not None:
            if (str(sensory['clock_id']) != self.current['clock_id'] or
                    str(sensory['context_id']) != self.current['context_id'] or
                    float(sensory['source_time']) < float(self.current['source_time'])):
                self.continuity_break('sensory clock or body continuity changed')
        for record in event.get('ordinary_records', [])[:MAX_RECORDS]:
            identity = str(record.get('id', f'input.{self.last_input_sequence}'))
            value = _canonical(record.get('value'))
            encoded = json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
            if len(encoded) > 196608:
                raise ValueError('ordinary record exceeds declared 192 KiB working value bound')
            if value is None or record.get('available') is False:
                self.received_records.pop(identity, None)
            else:
                context = sensory or self.current or {}
                self.received_records[identity] = {'id': identity, 'kind': str(record.get('kind', 'ordinary')),
                    'value': value, 'digest': sha256(encoded).hexdigest(), 'sequence': self.last_input_sequence,
                    'native_sequence': event.get('native_sequence'), 'source_sha256': self.last_input_sha256,
                    'scope': record.get('scope', {key: context.get(key) for key in ('clock_id', 'context_id')}),
                    'available': True, 'available_at_utc': event.get('available_at_utc')}
            while len(self.received_records) > MAX_RECORDS:
                del self.received_records[next(iter(self.received_records))]
            self.operative_records = deque((item for item in self.operative_records if item['id'] != identity), maxlen=MAX_RECORDS)
            self.operative_records.append(_canonical({'id': identity,
                'status': 'available' if identity in self.received_records else 'unresolved', 'summary': 'Ordinary record availability delivered without an assigned world meaning.',
                'source_input_sequence': self.last_input_sequence, 'related_ids': [],
                'support': {'role': 'ordinary-contact', 'kind': str(record.get('kind', 'ordinary')),
                            'payload_sha256': record.get('payload_sha256'), 'required_by': []}}))
        sensory = event.get('sensory')
        if sensory is None:
            return None
        values = _numbers(sensory['values'])
        if not values or len(values) > 128 or any(value is not None and not math.isfinite(value) for value in values):
            raise ValueError('sensory vector is outside the declared finite interface')
        source_time = float(sensory['source_time'])
        if not math.isfinite(source_time):
            raise ValueError('sensory source time must be finite')
        kinds = sensory.get('channel_kinds', [{'kind': 'numeric'} for _ in values])
        if len(kinds) != len(values) or any(item.get('kind') not in ('numeric', 'periodic', 'categorical', 'bitset') for item in kinds):
            raise ValueError('sensory kinds must describe every declared coordinate')
        if any(item.get('kind') == 'periodic' and (not math.isfinite(float(item.get('period', 0))) or float(item.get('period', 0)) <= 0) for item in kinds):
            raise ValueError('periodic sensory coordinates require a positive finite period')
        if self.channel_kinds and _canonical(kinds) != self.channel_kinds:
            raise ValueError('sensory kinds changed inside an organisation')
        self.channel_kinds = _canonical(kinds)
        if self.channel_ids and self.channel_ids != list(sensory['channel_ids']):
            raise ValueError('receiver changed without a new organisation identity')
        self.channel_ids = list(sensory['channel_ids'])
        observation = _canonical({'values': values, 'source_time': source_time,
            'clock_id': str(sensory['clock_id']), 'context_id': str(sensory['context_id']),
            'channel_ids': list(sensory['channel_ids']), 'sequence': self.last_input_sequence,
            'native_sequence': event.get('native_sequence'),
            'payload_sha256': self.last_input_sha256})
        if len(observation['channel_ids']) != len(values):
            raise ValueError('sensory channel identity does not match its values')
        if self.current is not None:
            if observation['channel_ids'] != self.current['channel_ids']:
                raise ValueError('receiver changed without a new organisation identity')
            if (observation['clock_id'] != self.current['clock_id'] or
                    observation['context_id'] != self.current['context_id'] or
                    source_time < float(self.current['source_time'])):
                self.continuity_break('sensory clock or body continuity changed')
        self.previous, self.current = self.current, observation
        if self.reestablish_pending:
            self.reestablish_pending = False
            interrupted = [deepcopy(item) for item in self.work_questions.values() if item['status'] == 'awaiting-fresh-context']
            for question in interrupted:
                reopened = self._open_question(question['controls'], int(question['receiver']),
                    original_question_reason(question['reason']),
                    family=int(question['family']), origin=question['origin'],
                    record_distinction=question.get('record_distinction'))
                if reopened is not None:
                    reopened['reestablished_at_sequence'] = self.last_input_sequence
            for operation in self.repertoire.values():
                if operation['passed'] > 0:
                    receiver = next(index for index, valid in enumerate(operation['model']['valid_outputs']) if valid)
                    self._open_question(operation['controls'], receiver,
                        'Fresh delivered context follows a continuity break; re-establish the scope of a retained relation.',
                        family=int(operation['model']['family']), origin=operation['question_origin'],
                        record_distinction=operation['record_distinction'])
        if self.pending is not None and self.pending.get('terminal'):
            self._complete(observation)
        return None

    def continuity_break(self, reason):
        self.breaks += 1
        for statistics in self.stats.values():
            statistics['recent_passes'] = 0
        if self.pending is not None:
            self._record('assessments', self.pending['proposal_id'] + '.gap', 'unevaluable',
                         'Transition not joined across a source/history discontinuity: ' + str(reason),
                         **self._use_evidence(self.pending), adequacy='unevaluable', advantage='unevaluable',
                         support={'reason': str(reason)})
        if self.next_joined:
            joined = self.next_joined
            self._record('prerequisites', joined['id'] + '.expired', 'expired',
                         'Continuity ended before the later consumer could use the observed condition.',
                         requirement_id=joined['id'], supplier_request_id=joined['supplier_request_id'],
                         supplier_id=joined['supplier_operation_id'], consumer_id=joined['downstream_operation_id'])
        self.pending = None
        self.current = None
        self.previous = None
        self.next_joined = None
        self.requirement = None
        self.active_work = None
        self.reestablish_pending = True
        for record in self.received_records.values():
            record['available'] = False
        for record in self.operative_records:
            if record['support'].get('role') == 'ordinary-contact':
                record['status'] = 'unresolved'
        for operation in self.repertoire.values():
            operation['current_passes'] = 0
            operation['status'] = 'needs-fresh-context'
        for question in self.work_questions.values():
            if question['status'] == 'open':
                question['status'] = 'awaiting-fresh-context'
        self._record('questions', f'continuity.{self.breaks}', 'unresolved',
                     'Re-establish applicability from fresh delivered observations; old samples remain scoped evidence.')

    def close_window(self, reason):
        if self.pending is not None:
            self._record('assessments', self.pending['proposal_id'] + '.closure', 'unresolved-at-close',
                         'The recording window ended before the response could be assessed.',
                         **self._use_evidence(self.pending), adequacy='unevaluable', advantage='unevaluable',
                         support={'reason': reason, 'terminal_delivery_observed': self.pending['terminal']})
        if self.next_joined:
            joined = self.next_joined
            self._record('prerequisites', joined['id'] + '.closure', 'not-consumed-at-close',
                         'The window ended after the condition was supplied and before the later contact.',
                         requirement_id=joined['id'], supplier_request_id=joined['supplier_request_id'],
                         supplier_id=joined['supplier_operation_id'], consumer_id=joined['downstream_operation_id'])

    def _candidate_controls(self):
        """Finite inherited contact grammar; no information or reward ranking."""
        neutral = {item['id']: 0.0 for item in self.controls}
        candidates = [neutral]
        for declaration in self.controls:
            for value in declaration['values']:
                if float(value):
                    candidates.append({**neutral, declaration['id']: float(value)})
        # Simultaneous contacts are available immediately. Their operands are
        # ordinary body choices, not movement recipes or learned objectives.
        nonzero = [item for item in self.controls if any(float(v) for v in item['values'])]
        for left, right in zip(nonzero[::2], nonzero[1::2], strict=False):
            candidate = dict(neutral)
            candidate[left['id']] = float(next(v for v in left['values'] if float(v)))
            candidate[right['id']] = float(next(v for v in right['values'] if float(v)))
            candidates.append(candidate)
        return candidates

    def _receiver_order(self, indices):
        return indices

    def _delta(self, after, before, index):
        value = float(after) - float(before)
        kind = self.channel_kinds[index]
        if kind['kind'] == 'periodic':
            period = float(kind['period'])
            value = (value + period / 2) % period - period / 2
        return value

    def _features(self, observation, controls, centre, scale, categories, previous=None,
                  dose_ms=64.0, history_enabled=False, input_channels=None, sensor_categories=None):
        indices = list(range(len(observation['values']))) if input_channels is None else input_channels
        sensor_categories = sensor_categories or {}
        state, history = [], []
        for index in indices:
            value = observation['values'][index]
            missing = value is None
            kind = self.channel_kinds[index]
            if kind['kind'] == 'periodic':
                angle = 0.0 if missing else 2 * math.pi * float(value) / float(kind['period'])
                state += [0.0 if missing else math.sin(angle), 0.0 if missing else math.cos(angle)]
            elif kind['kind'] == 'categorical':
                vocabulary = sensor_categories.get(str(index), [])
                state += [float(not missing and float(value) == float(item)) for item in vocabulary]
                state += [float(not missing and float(value) not in [float(item) for item in vocabulary])]
            elif kind['kind'] == 'bitset':
                state += [0.0 if missing else float((int(float(value)) >> bit) & 1) for bit in range(32)]
            else:
                state.append(0.0 if missing else (float(value) - float(centre[index])) / float(scale[index]))
            state.append(float(missing))
            if history_enabled:
                before = None if previous is None else previous['values'][index]
                unavailable = missing or before is None
                if kind['kind'] in ('categorical', 'bitset'):
                    difference = 0.0 if unavailable else float(float(value) != float(before))
                else:
                    difference = 0.0 if unavailable else self._delta(value, before, index) / float(scale[index])
                history += [difference, float(unavailable)]
        if history_enabled:
            interval = None if previous is None else float(observation['source_time']) - float(previous['source_time'])
            history += [0.0 if interval is None else interval, float(interval is None)]
        action = []
        for declaration in self.controls:
            value = float(controls.get(declaration['id'], 0))
            if declaration['id'] in categories:
                vocabulary = [float(item) for item in categories[declaration['id']]]
                action.extend(float(value == choice) for choice in vocabulary if choice != 0)
                action.append(float(value not in vocabulary))
            else:
                extent = max(abs(float(item)) for item in declaration['values']) or 1.0
                action.append(value / extent)
        dose = float(dose_ms) / 64.0
        return np.array(state + history + action + [dose] + [item * dose for item in action])

    def _fit(self, receiver=0, family=0, *, rows=None, indices=None, history_enabled=None):
        """Estimate one selected receiver relation for an actual open question."""
        if len(self.samples) < 2 or self.current is None:
            return None
        rows = [sample for sample in (self.samples if rows is None else rows) if all(sample['start'][key] == self.current[key]
                for key in ('clock_id', 'context_id'))]
        if len(rows) < 2:
            return None
        dimension = len(self.current['values'])
        if indices is None:
            indices = [receiver] if family == 0 else list(range(dimension))
        observed = np.array([[np.nan if item is None else float(item) for item in sample['start']['values']] for sample in rows])
        ends = np.array([[np.nan if item is None else float(item) for item in sample['end']['values']] for sample in rows])
        counts = np.isfinite(observed).sum(axis=0)
        centre = np.divide(np.nansum(observed, axis=0), counts, out=np.zeros(dimension), where=counts > 0)
        scale = np.ones(dimension)
        for column in range(dimension):
            present = np.concatenate((observed[:, column], ends[:, column]))
            present = present[np.isfinite(present)]
            span = float(np.ptp(present)) if present.size else 0.0
            if span > 1e-9:
                scale[column] = span
            if self.channel_kinds[column]['kind'] == 'periodic':
                scale[column] = float(self.channel_kinds[column]['period'])
        categories = {item['id']: sorted({float(sample['controls'].get(item['id'], 0)) for sample in rows} | {0.0})
                      for item in self.controls if item.get('kind') == 'categorical'}
        sensor_categories = {str(index): sorted({float(sample['start']['values'][index]) for sample in rows
                            if sample['start']['values'][index] is not None})[-32:]
                            for index in indices if self.channel_kinds[index]['kind'] == 'categorical'}
        if history_enabled is None:
            history_enabled = family == 2
        design = np.array([self._features(sample['start'], sample['controls'], centre, scale, categories,
            sample.get('previous'), float(sample['actual_duration_ms']), history_enabled, indices, sensor_categories) for sample in rows])
        valid = np.isfinite(observed[:, receiver]) & np.isfinite(ends[:, receiver])
        if valid.sum() < 2:
            return None
        elapsed = np.array([float(sample['elapsed']) for sample in rows])
        target = np.array([0.0 if not valid[i] else self._delta(ends[i, receiver], observed[i, receiver], receiver)
                           / elapsed[i] / scale[receiver] for i in range(len(rows))])
        operator = np.zeros((design.shape[1] + 1, dimension))
        operator[:, receiver] = fit_affine_operator(design[valid], target[valid, None], ridge=RIDGE)[:, 0]
        valid_outputs = [index == receiver for index in range(dimension)]
        model = {'centre': centre, 'scale': scale, 'categories': categories, 'sensor_categories': sensor_categories,
                 'operator': operator, 'valid_outputs': valid_outputs, 'input_channels': indices,
                 'elapsed': float(np.median(elapsed)), 'minimum_horizon': float(np.min(elapsed)),
                 'maximum_horizon': float(np.max(elapsed)), 'family': family,
                 'id': f'response.{self.transitions}.r{receiver}.d{family}', 'rows': len(rows),
                 'history_enabled': history_enabled, 'fit_cutoff_sequence': self.last_input_sequence,
                 'record_sequences': sorted({sequence for sample in rows for sequence in
                     [sample['start']['sequence'], sample['end']['sequence'],
                      None if not history_enabled or sample.get('previous') is None else sample['previous']['sequence'],
                      sample.get('receipt_event_sequence')] if sequence is not None})}
        return model

    def _model_previous(self, model):
        return self.previous

    def _prediction(self, model, controls, duration_ms=64):
        features = self._features(self.current, controls, model['centre'], model['scale'], model['categories'],
            self._model_previous(model), duration_ms, history_enabled=model['history_enabled'], input_channels=model['input_channels'],
            sensor_categories=model['sensor_categories'])
        prediction = affine_prediction(np.array(model['operator'], dtype=float), features[None, :])[0] * np.array(model['scale'], dtype=float)
        return [float(value) if valid and self.current['values'][index] is not None else None
                for index, (value, valid) in enumerate(zip(prediction, model['valid_outputs'], strict=True))], None

    def _context_distance(self, current, previous, anchor, model):
        distances = []
        for index in model['input_channels']:
            left, right = current['values'][index], anchor['start']['values'][index]
            if left is None and right is None:
                continue  # the frozen missingness distinction matches
            if left is None or right is None:
                return math.inf
            kind = self.channel_kinds[index]['kind']
            distances.append(float(float(left) != float(right)) if kind in ('categorical', 'bitset')
                             else self._delta(left, right, index) / float(model['scale'][index]))
            if model['history_enabled']:
                older = anchor.get('previous')
                if previous is None or older is None or previous['values'][index] is None or older['values'][index] is None:
                    return math.inf
                if kind in ('categorical', 'bitset'):
                    actual = float(float(left) != float(previous['values'][index]))
                    retained = float(float(right) != float(older['values'][index]))
                    distances.append(actual - retained)
                else:
                    distances.append((self._delta(left, previous['values'][index], index)
                                      - self._delta(right, older['values'][index], index)) / float(model['scale'][index]))
        if model['history_enabled']:
            if previous is None or anchor.get('previous') is None:
                return math.inf
            interval = float(current['source_time']) - float(previous['source_time'])
            retained = float(anchor['start']['source_time']) - float(anchor['previous']['source_time'])
            if interval <= 0 or retained <= 0 or not 0.5 * retained <= interval <= 2 * retained:
                return math.inf
            distances.append((interval - retained) / retained)
        return float(np.sqrt(np.mean(np.square(distances)))) if distances else math.inf

    def _target_distance(self, values, target, scale):
        differences = []
        for index, required in enumerate(target):
            if required is None:
                continue
            if values[index] is None:
                return math.inf
            kind = self.channel_kinds[index]['kind']
            differences.append(float(float(values[index]) != float(required)) if kind in ('categorical', 'bitset')
                               else self._delta(values[index], required, index) / float(scale[index]))
        return float(np.sqrt(np.mean(np.square(differences)))) if differences else math.inf

    def _support(self, operation):
        model = operation['model']
        previous = self._model_previous(model)
        pairs = [(self._context_distance(self.current, previous, anchor, model), anchor)
                 for anchor in operation['anchors']]
        if not pairs:
            return None
        distance, nearest = min(pairs, key=lambda pair: pair[0])
        context_ok = all(operation['scope'][key] == self.current[key] for key in ('clock_id', 'context_id'))
        records_ok = self._records_met(operation)
        target = [value if index in model['input_channels'] else None
                  for index, value in enumerate(nearest['start']['values'])]
        return {'anchor': target, 'distance': distance if math.isfinite(distance) else None,
                'radius': operation['radius'], 'admitted': distance <= float(operation['radius']) + 1e-9 and records_ok and context_ok,
                'context_identity_met': context_ok,
                'record_conditions_met': records_ok, 'sample_count': len(operation['anchors']),
                'description': ('retained-interval' if model['history_enabled'] else 'current-observation'),
                'required_channels': [self.current['channel_ids'][index] for index in model['input_channels']]}

    def _records_met(self, package):
        distinction = package['record_distinction']
        if distinction is None:
            return True
        scope = {key: self.current[key] for key in ('clock_id', 'context_id')}
        return matches_record(distinction, self.received_records.get(distinction['id']), scope)

    def _defer(self, reason, question_id, **detail):
        self.deferrals[reason] = self.deferrals.get(reason, 0) + 1
        contact = self._use_evidence(self.pending) if self.pending and self.pending['request_id'] else {}
        self._record('questions', question_id + '.deferred', 'deferred', reason.replace('-', ' '),
                     question_id=question_id, support={'reason': reason, **detail}, **contact)

    def _open_question(self, controls, receiver, reason, *, family=0, source_sequence=None, origin=None, record_distinction=None):
        validate_distinction(record_distinction, self.last_input_sequence)
        if origin is None:
            origin = {'sequence': source_sequence or self.last_input_sequence, 'source_sha256': self.last_input_sha256,
                      'scope': {key: self.current[key] for key in ('clock_id', 'context_id')}}
        identity = _question_identity(controls, receiver, family, origin, record_distinction)
        if identity in self.work_questions and self.work_questions[identity]['status'] == 'open':
            return self.work_questions[identity]
        question = _canonical({'id': identity, 'status': 'open', 'controls': controls, 'receiver': receiver,
            'family': family, 'reason': reason, 'source_input_sequence': origin['sequence'], 'origin': origin,
            'last_selected': 0, 'operation_id': None, 'attempts': 0, 'record_distinction': record_distinction})
        if identity not in self.work_questions and len(self.work_questions) >= self.question_limit:
            closed = min((item for item in self.work_questions.values() if item['status'] not in ('open', 'awaiting-fresh-context')),
                         key=lambda item: (item['last_selected'], item['source_input_sequence'], item['id']), default=None)
            if closed is None:
                self._defer('question-capacity', identity, origin=origin, record_distinction=record_distinction)
                return None
            del self.work_questions[closed['id']]
        self.work_questions[identity] = question
        self._record('questions', identity, 'opened', reason, related_ids=[],
                     support={'receiver_channel': self.current['channel_ids'][receiver], 'origin': origin,
                              'description_family': family, 'record_distinction': record_distinction})
        return question

    def _fit_question(self, question):
        return self._fit(int(question['receiver']), int(question['family']))

    def _anchor_previous(self, question, sample):
        return sample['previous']

    def _transferable(self, model, question):
        return model['family'] == int(question['family'])

    def _operation_for_question(self, question):
        def deferred(reason):
            question['deferral'] = reason
            self._defer(reason, question['id'], origin=question['origin'], record_distinction=question['record_distinction'])

        scope = {key: self.current[key] for key in ('clock_id', 'context_id')}
        distinction = question['record_distinction']
        if not self._records_met(question):
            return deferred('required-observation-unavailable')
        existing = self.repertoire.get(question.get('operation_id'))
        if existing is not None and existing['scope'] == scope and existing['status'] not in ('refuted', 'unresolved'):
            question.pop('deferral', None)
            return existing
        control_key = _key(question['controls'])
        anchors = [{**{key: sample[key] for key in ('start', 'end', 'proposal_id')},
                    'previous': self._anchor_previous(question, sample)}
                   for sample in self.samples if _key(sample['controls']) == control_key
                   and all(sample['start'][key] == scope[key] for key in scope)][-MAX_ANCHORS:]
        if not anchors:
            return deferred('missing-scoped-anchors')
        transfer = min((item for item in self.repertoire.values()
            if _key(item['controls']) == control_key and item['record_distinction'] == distinction
            and self._transferable(item['model'], question)
            and item['model']['valid_outputs'][int(question['receiver'])]
            and item['passed'] > 0 and item['scope'] != scope),
            key=lambda item: (item['source_input_sequence'], item['id']), default=None)
        model = transfer['model'] if transfer else self._fit_question(question)
        if model is None:
            return deferred('insufficient-fit-observations')
        movements = [self._context_distance(anchor['end'], None, anchor, {**model, 'history_enabled': False})
                     for anchor in anchors]
        movements = [value for value in movements if math.isfinite(value)]
        if not movements:
            return deferred('missing-anchor-receiver')
        conditions = {} if distinction is None else {distinction['id']: witness(self.received_records[distinction['id']])}
        revision = _key([question['id'], scope, self.last_input_sequence])
        identity = f'operation.{control_key}.r{question["receiver"]}.d{question["family"]}.{self.transitions}.{revision}'
        victim = None
        if identity in self.repertoire:
            return deferred('operation-version-already-retained')
        if len(self.repertoire) >= MAX_OPERATIONS:
            protected = {self.pending.get('operation_id')} if self.pending else set()
            for requirement in (self.requirement, self.next_joined, (self.pending or {}).get('requirement')):
                if requirement:
                    protected.update((requirement['downstream_operation_id'], requirement['supplier_operation_id']))
            victim = min((item for item in self.repertoire.values() if item['id'] not in protected),
                         key=lambda item: (item['status'] not in ('refuted', 'unresolved'), item['last_used'], item['id']),
                         default=None)
            if victim is None:
                return deferred('no-evictable-operation')
        evidence = {question['origin']['sequence']}
        if distinction:
            evidence.update((distinction['before']['sequence'], distinction['after']['sequence']))
        if transfer:
            evidence.add(transfer['source_input_sequence'])
        operation = _canonical({'id': identity, 'status': 'candidate', 'controls': question['controls'],
            'model': model, 'anchors': anchors, 'radius': max(float(np.median(movements)), 1e-6),
            'record_conditions': conditions, 'record_distinction': distinction, 'question_id': question['id'],
            'question_origin': question['origin'], 'scope': scope,
            'transfer_from': None if transfer is None else transfer['id'], 'source_input_sequence': self.last_input_sequence,
            'record_sequences': sorted(set(model['record_sequences']) | evidence |
                {sequence for anchor in anchors for sequence in
                 [anchor['start']['sequence'], anchor['end']['sequence'],
                  None if not model['history_enabled'] or anchor.get('previous') is None else anchor['previous']['sequence']] if sequence is not None} |
                {record['sequence'] for record in conditions.values()}),
            'current_passes': 0, 'passed': 0, 'failed': 0, 'uses': 0, 'last_used': 0})
        if len(operation['record_sequences']) > MAX_PACKAGE_SEQUENCES:
            return deferred('operation-evidence-capacity')
        if victim is not None:
            del self.repertoire[victim['id']]
            for other in self.work_questions.values():
                if other.get('operation_id') == victim['id']:
                    other['operation_id'] = None
            self._record('prerequisites', victim['id'] + '.retention', 'evicted',
                         'A validated replacement occupied this repertoire slot.',
                         operation_id=victim['id'], related_ids=[identity])
        self.repertoire[identity] = operation
        question['operation_id'] = identity
        question.pop('deferral', None)
        if transfer is None:
            self.model_updates += 1
            self.last_model = operation['model']
        return operation

    def _construct_for(self, downstream, duration_ms=64):
        support = self._support(downstream)
        if not support or support['admitted']:
            return None
        model = downstream['model']
        missing = [reason for absent, reason in ((not support['context_identity_met'], 'different-clock-or-body'),
                   (not support['record_conditions_met'], 'required-observation-unavailable'),
                   (model['history_enabled'], 'retained-interval-required'),
                   (support['distance'] is None, 'missing-receiver-or-interval')) if absent]
        if missing:
            self._record('prerequisites', downstream['id'] + '.missing', 'unresolved',
                         'A prerequisite for the proposed consumer is unavailable.',
                         operation_id=downstream['id'], support={'reasons': missing})
            return None
        required = model['input_channels']
        considered = []
        for supplier in sorted(self.repertoire.values(), key=lambda value: (value['last_used'], value['id'])):
            option = {'operation_id': supplier['id'], 'candidate_admitted': False, 'comparator_admitted': False}
            considered.append(option)
            supplier_support = self._support(supplier)
            if supplier['current_passes'] < 1 or not supplier_support or not supplier_support['admitted']:
                option['reason'] = 'no-current-supported-use'
                continue
            rate, _ = self._prediction(supplier['model'], supplier['controls'], duration_ms)
            if any(rate[index] is None for index in required):
                option['reason'] = 'missing-required-receiver'
                continue
            horizon = float(supplier['model']['elapsed'])
            predicted = [None if index not in required else float(value) + rate[index] * horizon
                         for index, value in enumerate(self.current['values'])]
            after = self._target_distance(predicted, support['anchor'], model['scale'])
            persistence = self._target_distance(self.current['values'], support['anchor'], model['scale'])
            limit = float(support['radius']) + 1e-9
            option.update(candidate_distance=after, comparator_distance=persistence,
                          candidate_admitted=after <= limit, comparator_admitted=persistence <= limit,
                          horizon=horizon, reason='tested-entry-condition')
            if after > limit:
                continue
            requirement = _canonical({'id': f'requirement.{self.serial + 1}.{downstream["id"]}',
                'target': support['anchor'], 'scale': model['scale'], 'radius': support['radius'],
                'decision': {'role': 'supplier-selection', 'cutoff_sequence': self.last_input_sequence,
                             'options_examined_in_service_order': considered, 'selected': supplier['id'],
                             'unexamined_options': len(self.repertoire) - len(considered),
                             'persistence_would_admit_selected': option['comparator_admitted'],
                             'forecast_changed_admission': not option['comparator_admitted'],
                             'requested_duration_ms': duration_ms, 'distance_slack': '1e-9'},
                'record_distinction': downstream['record_distinction'],
                'downstream': downstream['controls'], 'before_distance': support['distance'],
                'downstream_model': deepcopy(model), 'downstream_operation_id': downstream['id'],
                'supplier_operation_id': supplier['id'], 'record_sequences': downstream['record_sequences'],
                'record_conditions': deepcopy(downstream['record_conditions']), 'scope': deepcopy(downstream['scope'])})
            self.requirement = requirement
            self._record('prerequisites', requirement['id'], 'proposed',
                         'A retained operation lacks an observed condition; attempt a supported supplier before unchanged use.',
                         requirement_id=requirement['id'], operation_id=downstream['id'], related_ids=[supplier['id'], downstream['id']],
                         supplier_id=supplier['id'], consumer_id=downstream['id'], model_id=downstream['model']['id'],
                         support={'required_condition': support['anchor'], 'required_radius': support['radius'],
                                  'forecast_changed_admission': not option['comparator_admitted']})
            return supplier, requirement
        self._record('prerequisites', downstream['id'] + '.no-supplier', 'deferred',
                     'No examined supplier forecast entry into the required region with sufficient support.',
                     operation_id=downstream['id'], support={'options_examined': len(considered)})
        return None

    @staticmethod
    def _question_order(item):
        return item['last_selected'], item['source_input_sequence'], item['id']

    def _select_work(self, candidates, duration_ms=64):
        if self.next_joined is not None:
            joined, self.next_joined = self.next_joined, None
            if (self._target_distance(self.current['values'], joined['target'], joined['scale']) <= float(joined['radius']) + 1e-9
                    and all(joined['scope'][key] == self.current[key] for key in ('clock_id', 'context_id'))
                    and self._records_met(joined)):
                operation = self.repertoire.get(joined['downstream_operation_id'])
                if operation is not None:
                    return operation['controls'], 'joined-assessment', operation, joined, None
            self._record('prerequisites', joined['id'] + '.expired', 'expired',
                         'The supplied condition was unavailable at the subsequent decision; joined use was refused.', requirement_id=joined['id'],
                         supplier_id=joined['supplier_operation_id'], consumer_id=joined['downstream_operation_id'], model_id=joined['downstream_model']['id'],
                         supplier_request_id=joined['supplier_request_id'])
        # Bounded fair service of actual work types. This is disclosed scheduling
        # inheritance, not a learned value, information objective or success score.
        for offset in range(3):
            category = (self.activity_cursor + offset) % 3
            if category == 0:
                questions = sorted((item for item in self.work_questions.values() if item['status'] == 'open'),
                                   key=self._question_order)
                for question in questions:
                    question['last_selected'] = self.serial + 1
                    question['attempts'] += 1
                    operation = self._operation_for_question(question)
                    self.activity_cursor = 1
                    if operation is not None:
                        support = self._support(operation)
                        if support and not support['admitted']:
                            construction = self._construct_for(operation, duration_ms)
                            if construction:
                                supplier, requirement = construction
                                return supplier['controls'], 'condition-supply', supplier, requirement, question
                        return operation['controls'], 'investigate-recorded-relation', operation, None, question
                    if self.defer_unavailable_records and question.get('deferral') == 'required-observation-unavailable':
                        continue
                    return question['controls'], 'observe-recorded-relation', None, None, question
            if category == 1:
                operations = sorted((item for item in self.repertoire.values() if item['status'] in ('available', 'needs-fresh-context')
                                     and item['passed'] > 0),
                                    key=lambda item: (item['last_used'], item['id']))
                for operation in operations:
                    support = self._support(operation)
                    if support and support['admitted']:
                        self.activity_cursor = 2
                        return operation['controls'], 'ordinary-reuse', operation, None, None
                    construction = self._construct_for(operation, duration_ms)
                    if construction:
                        supplier, requirement = construction
                        self.activity_cursor = 2
                        return supplier['controls'], 'condition-supply', supplier, requirement, None
                    receiver = next(index for index, valid in enumerate(operation['model']['valid_outputs']) if valid)
                    self._open_question(operation['controls'], receiver,
                        'An attempted retained use lacks its context; investigate whether a fresh scoped relation or condition supplier is available.',
                        family=int(operation['model']['family']), origin=operation['question_origin'],
                        record_distinction=operation['record_distinction'])
            if category == 2 and self.contact_cursor < len(candidates):
                # Contacts need no fictitious scientific question or prediction.
                controls = candidates[self.contact_cursor]
                self.contact_cursor += 1
                self.activity_cursor = 0
                return controls, 'ordinary-contact', None, None, None
        return None

    def _declare_controls(self, declarations):
        if self.controls and declarations == self.controls:
            return True
        if not declarations or len(declarations) > 32:
            return False
        for item in declarations:
            if (not isinstance(item['id'], str) or not item['values'] or len(item['values']) > 1024
                    or not all(math.isfinite(float(value)) for value in item['values'])
                    or 0.0 not in [float(value) for value in item['values']]):
                raise ValueError('controls require opaque identities and finite declared choices including neutral')
        if self.controls and _canonical(declarations) != _canonical(self.controls):
            raise ValueError('actuator interface cannot change inside an organisation')
        if len({item['id'] for item in declarations}) != len(declarations):
            raise ValueError('actuator identities must be distinct')
        self.controls = _canonical(declarations)
        return True

    def propose(self, context):
        if self.pending is not None or self.current is None or not any(value is not None for value in self.current['values']):
            return None
        if not self._declare_controls(context.get('controls', self.controls)):
            return None
        duration = int(context.get('duration_ms', 64))
        if not 1 <= duration <= 250:
            raise ValueError('finite method intervention duration is outside the installed profile')
        selected = self._select_work(self._candidate_controls(), duration)
        if selected is None:
            self.active_work = None
            return None
        controls, purpose, operation, requirement, question = selected
        model = None if operation is None else deepcopy(operation['model'])
        if purpose == 'joined-assessment':
            model = deepcopy(requirement['downstream_model'])
        self.serial += 1
        proposal_id = f'online-el.{self.serial}'
        if operation is not None:
            operation['last_used'] = self.serial
        rate, _ = self._prediction(model, controls, duration) if model is not None else (None, None)
        support = self._support(operation) if operation is not None else None
        if purpose == 'joined-assessment':
            support = {'anchor': requirement['target'], 'radius': requirement['radius'],
                'distance': self._target_distance(self.current['values'], requirement['target'], requirement['scale']),
                'admitted': True, 'frozen_requirement_id': requirement['id']}
        question_id = None if question is None else question['id']
        operation_id = None if operation is None else operation['id']
        dependencies = {self.current['sequence']}
        if operation is not None:
            dependencies.update(operation['record_sequences'])
            if self._records_met(operation):
                dependencies.update(self.received_records[key]['sequence'] for key in operation['record_conditions'])
        model_previous = self._model_previous(model) if model is not None and model['history_enabled'] else None
        if model_previous is not None:
            dependencies.add(model_previous['sequence'])
        if question is not None:
            dependencies.add(question['source_input_sequence'])
            if question['record_distinction']:
                dependencies.update(question['record_distinction'][side]['sequence'] for side in ('before', 'after'))
            if question.get('reestablished_at_sequence') is not None:
                dependencies.add(question['reestablished_at_sequence'])
        if requirement is not None:
            dependencies.update(requirement['record_sequences'])
            if purpose == 'joined-assessment':
                dependencies.update((requirement['decision']['cutoff_sequence'], requirement['supplied_at_sequence']))
                dependencies.update(self.received_records[key]['sequence'] for key in requirement['record_conditions'])
        record_sequences = sorted(dependencies)
        self.active_work = _canonical({'id': proposal_id, 'kind': purpose, 'status': 'selected',
            'question_id': question_id, 'operation_id': operation_id,
            'requirement_id': None if requirement is None else requirement['id'],
            'source_input_sequence': self.last_input_sequence, 'record_sequences': record_sequences,
            'reason': 'Inherited bounded contact procedure.' if operation is None and question is None else
                      (question['reason'] if question else 'Use an available retained operation or supply its missing condition.')})
        decision = {'role': purpose, 'cutoff_sequence': self.last_input_sequence,
                    'selection_used_forecast_value': purpose == 'condition-supply',
                    'selection_basis': {'condition-supply': 'forecast-entry-into-required-region',
                        'joined-assessment': 'observed-condition-rechecked', 'ordinary-reuse': 'support-and-service-order',
                        'investigate-recorded-relation': 'open-question', 'observe-recorded-relation': 'open-question',
                        'ordinary-contact': 'inherited-contact-service'}[purpose],
                    'requirement_id': None if requirement is None else requirement['id']}
        if requirement:
            decision.update(supplier_operation_id=requirement['supplier_operation_id'],
                            consumer_operation_id=requirement['downstream_operation_id'],
                            supplier_forecast_changed_admission=requirement['decision']['forecast_changed_admission'])
        lineage = question if question is not None and purpose != 'condition-supply' else operation
        scientific = _canonical({'schema': self.proposal_schema,
            'comparison': None if model is None else comparison_design(model, self.current, self.last_input_sequence, duration),
            'decision': decision, 'deferral': None if question is None else question.get('deferral'),
            'record_distinction': None if lineage is None else lineage['record_distinction'],
            'question_origin': None if lineage is None else lineage.get('origin', lineage.get('question_origin')),
            'record_witnesses': {} if operation is None else {
                key: witness(self.received_records[key]) for key in operation['record_conditions'] if self._records_met(operation)},
 'question_id': question_id,
            'operation_id': operation_id, 'purpose': purpose, 'criterion': 'causal-work-and-bounded-contact-service',
            'operative_record_sequences': record_sequences, 'information_cutoff_sequence': self.last_input_sequence,
            'receiver': None if model is None else 'first strictly later selected sensory receiver after the terminal applied contact receipt',
            'response': None if model is None else 'selected receiver increment per elapsed source-clock time',
            'prediction_kind': None if model is None else 'sealed selected-receiver function conditional on measured delivered duration',
            'sealed_response_function': model, 'predicted_channels': [] if rate is None else
                [self.current['channel_ids'][index] for index, value in enumerate(rate) if value is not None],
            'horizon_support_rule': None if model is None else 'measured horizon within one half to twice retained empirical horizon interval',
            'prediction_rate': rate, 'model_id': None if model is None else model['id'],
            'model_fit_samples': 0 if model is None else model['rows'], 'support': support,
            'expected_horizon': None if model is None else model['elapsed'],
            'horizon_support': None if model is None else [model['minimum_horizon'], model['maximum_horizon']],
            'information_score': None, 'requirement': requirement, 'evidence_ceiling': EVIDENCE_CEILING, 'task_reward': None,
            'prospective_accuracy_rule': None if model is None else
                'selected-receiver normalized increment error <= max(0.01, 0.8 * persistence error); method tolerance, not calibrated coverage'})
        proposal = _canonical({'proposal_id': proposal_id, 'controls': controls, 'duration_ms': duration, 'scientific': scientific})
        self.pending = {'proposal_id': proposal_id, 'proposal': proposal, 'start': deepcopy(self.current),
            'previous': deepcopy(self.previous), 'request_id': None, 'terminal': False,
            'prediction_rate': _canonical(rate), 'conditional_model': scientific['sealed_response_function'],
            'scale': None if model is None else _canonical(model['scale']), 'support': _canonical(support),
            'requirement': requirement, 'purpose': purpose, 'operation_id': operation_id, 'question_id': question_id,
            'ordinary_records': {key: witness(record) for key, record in self.received_records.items() if record['available']}}
        self.last_choice = proposal
        if model is not None and model.get('lookback_seconds') is not None:
            self.pending['model_previous'] = deepcopy(model_previous)
        if question is not None:
            self._record('questions', question['id'], 'selected', question['reason'], proposal_id=proposal_id,
                         operation_id=operation_id, related_ids=[] if operation_id is None else [operation_id],
                         support={'origin': question['origin'], 'record_distinction': question['record_distinction'],
                                  'deferral': question.get('deferral')})
        self._record('actions', proposal_id, 'proposed', purpose.replace('-', ' '), proposal_id=proposal_id,
                     operation_id=operation_id, question_id=question_id,
                     predicted={'controls': proposal['controls'], 'duration_ms': duration})
        if rate is not None:
            self._record('predictions', proposal_id + '.prediction', 'sealed-before-contact',
                         'The retained receiver relation is fixed before contact; actual dose and receiver availability govern assessment.',
                         proposal_id=proposal_id, model_id=model['id'], operation_id=operation_id, predicted=rate,
                         support={**(support or {}), 'requested_duration_ms': duration, 'conditional_on_delivered_duration': True,
                                  'comparison': scientific['comparison'], 'decision': decision})
        return deepcopy(proposal)

    def note_contact(self, proposal, request, receipt=None):
        if self.pending is None or proposal['proposal_id'] != self.pending['proposal_id']:
            raise ValueError('contact must belong to the original pending scientific proposal')
        if self.pending['request_id'] not in (None, request['request_id']):
            raise ValueError('scientific proposal cannot acquire a second native contact')
        if type(request.get('request_sequence')) is not int or request['request_sequence'] <= 0:
            raise ValueError('contact requires its original positive request sequence')
        if request.get('duration_ms') != proposal['duration_ms']:
            raise ValueError('contact changed the prospectively selected duration')
        self.pending['request_id'] = request['request_id']
        if self.pending['purpose'] == 'condition-supply':
            # The sealed proposal remains byte-identical. Only the subsequent use acquires a request identity.
            self.pending['requirement'] = {**self.pending['requirement'], 'supplier_request_id': request['request_id']}
            self.requirement = self.pending['requirement']
        self.pending['request_sequence'] = request['request_sequence']
        self.pending['requested_duration_ms'] = request['duration_ms']
        if receipt is not None:
            self.receipt(receipt)

    def receipt(self, receipt, event_sequence=None):
        if self.pending is None or receipt.get('request_id') != self.pending.get('request_id'):
            return
        digest = sha256(json.dumps(receipt, sort_keys=True, default=str).encode()).hexdigest()
        if digest in self.receipts_seen:
            return
        self.receipts_seen.append(digest)
        if (receipt.get('request_sequence') != self.pending.get('request_sequence') or
                receipt.get('requested_duration_ms') != self.pending.get('requested_duration_ms')):
            self._record('assessments', self.pending['proposal_id'] + '.unbound-receipt', 'unevaluable',
                'Receipt identity or requested duration does not match the original contact; the effect remains unresolved.',
                **self._use_evidence(self.pending), adequacy='unevaluable', advantage='unevaluable',
                support={'reason': 'unbound-receipt', 'receipt_sequence': event_sequence})
            return
        status = str(receipt.get('status', '')).lower()
        terminal = receipt.get('terminal') is True or status in ('expired', 'refused', 'rejected', 'not_applied')
        requested, applied = receipt.get('requested_duration_ms'), receipt.get('applied_duration_ms')
        positive_application = (status in ('applied', 'partially_applied') and type(requested) is int and type(applied) is int
                                and requested > 0 and 0 < applied <= requested
                                and receipt.get('control_values_received') is True)
        if status == 'applied' and positive_application and applied == requested and receipt.get('terminal') is not False:
            terminal = True
        if not terminal:
            return
        if not positive_application:
            self._record('assessments', self.pending['proposal_id'] + '.delivery', 'unevaluable',
                         'A positive measured duration and the required delivered control values were not established; no nominal-action training example was created.',
                         **self._use_evidence(self.pending), adequacy='unevaluable', advantage='unevaluable',
                         support={'delivery_status': status, 'receipt_sequence': event_sequence,
                                  'requested_duration_ms': requested, 'actual_duration_ms': applied,
                                  'controls_received': receipt.get('control_values_received')})
            self._record('questions', self.pending['proposal_id'] + '.delivery-question', 'unresolved',
                         'Determine whether the declared delivery prerequisite can be supplied.', proposal_id=self.pending['proposal_id'])
            self.pending = None
            self.requirement = None
            return
        self.pending['terminal'] = True
        self.pending['receipt_event_sequence'] = event_sequence
        self.pending['receipt'] = _canonical(receipt)
        self.pending['actual_duration_ms'] = applied
        self.pending['requested_duration_ms'] = requested

    def _complete(self, observation):
        pending = self.pending
        start = pending['start']
        if observation['clock_id'] != start['clock_id'] or observation['context_id'] != start['context_id']:
            self.continuity_break('effect response crossed source or body identity')
            return
        elapsed = float(observation['source_time']) - float(start['source_time'])
        if elapsed <= 0 or observation['sequence'] <= start['sequence']:
            return
        receipt_sequence = pending.get('receipt_event_sequence')
        if receipt_sequence is not None and observation['sequence'] <= receipt_sequence:
            return
        native_receipt_sequence = pending.get('receipt', {}).get('sequence')
        if (type(native_receipt_sequence) is int and type(observation.get('native_sequence')) is int
                and observation['native_sequence'] <= native_receipt_sequence):
            return
        controls = pending['proposal']['controls']
        identity = _key(controls)
        statistics = self.stats.setdefault(identity, {'samples': 0, 'assessed': 0, 'passed': 0, 'failed': 0,
                                                     'controls': controls, 'last_sequence': 0, 'recent_passes': 0, 'unsupported': 0})
        description = bool((pending.get('conditional_model') or {}).get('history_enabled', False))
        if statistics.get('history_enabled') != description:
            statistics['recent_passes'] = 0
        statistics['history_enabled'] = description
        statistics['samples'] += 1
        statistics['last_sequence'] = self.last_input_sequence
        rate = [None if before is None or after is None else self._delta(after, before, index) / elapsed
                for index, (before, after) in enumerate(zip(start['values'], observation['values'], strict=True))]
        prediction = pending['prediction_rate']
        conditional = pending.get('conditional_model')
        if prediction is not None and conditional is not None:
            features = self._features(start, controls, np.array(_numbers(conditional['centre'])),
                np.array(_numbers(conditional['scale'])),
                {key: _numbers(values) for key, values in conditional['categories'].items()},
                pending.get('model_previous', pending['previous']), pending['actual_duration_ms'], history_enabled=conditional['history_enabled'],
                input_channels=conditional['input_channels'], sensor_categories=conditional['sensor_categories'])
            predicted_rate = affine_prediction(np.array(conditional['operator'], dtype=float), features[None, :])[0]
            prediction = [None if original is None else float(value) * float(scale)
                          for original, value, scale in zip(prediction, predicted_rate, conditional['scale'], strict=True)]
        assessment_status = 'unpredicted-acquisition'
        scientific = pending['proposal']['scientific']
        design = scientific['comparison']
        evidence = self._use_evidence(pending)
        if design is not None:
            receiver = design['receiver_index']
            if prediction[receiver] is not None and rate[receiver] is not None:
                result = compare_forecasts(design, float(prediction[receiver]), rate[receiver], elapsed,
                                           bool(pending['support'] and pending['support']['admitted']))
                assessment_status = result['status']
                self.prospective_assessments += 1
                statistics['assessed'] += 1
                statistics['passed' if assessment_status == 'passed' else ('failed' if assessment_status == 'failed' else 'unsupported')] += 1
                statistics['recent_passes'] = statistics.get('recent_passes', 0) + 1 if assessment_status == 'passed' else 0
                self._record('assessments', pending['proposal_id'] + '.assessment', assessment_status,
                             'The local forecast and persistence were assessed on the same measured contact and receiver.',
                             **evidence, model_id=scientific['model_id'], error=result['error'], predicted=prediction, observed=rate,
                             adequacy=result['adequacy'], advantage=result['advantage'], gain=result['gain'],
                             support={**result, 'receipt_sequence': receipt_sequence, 'receiver': design['receiver'],
                                      'actual_duration_ms': pending['actual_duration_ms'],
                                      'requested_duration_ms': pending['requested_duration_ms']})
            else:
                assessment_status = 'unevaluable-missing-receiver'
                statistics['recent_passes'] = 0
                self._record('assessments', pending['proposal_id'] + '.coverage', assessment_status,
                    'The declared receiver was unavailable at the start or at the first eligible subsequent observation.',
                    **evidence, adequacy='unevaluable', advantage='unevaluable',
                    support={'receiver': design['receiver'], 'receipt_sequence': receipt_sequence,
                             'actual_duration_ms': pending['actual_duration_ms'], 'requested_duration_ms': pending['requested_duration_ms']})
        else:
            self._record('assessments', pending['proposal_id'] + '.acquisition', assessment_status,
                         'The observed contact had no prospectively sealed forecast.', **evidence,
                         adequacy='no-forecast', advantage='no-forecast',
                         support={'deferral': scientific['deferral'], 'receipt_sequence': receipt_sequence,
                                  'actual_duration_ms': pending['actual_duration_ms'], 'requested_duration_ms': pending['requested_duration_ms']})
        operation = self.repertoire.get(pending.get('operation_id'))
        if operation is not None:
            operation['uses'] += 1
            if assessment_status == 'passed':
                operation['passed'] += 1
                operation['current_passes'] += 1
                operation['status'] = 'available' if operation['current_passes'] >= 1 else 'candidate'
                if operation['status'] == 'available':
                    question = self.work_questions.get(operation['question_id'])
                    if question is not None and question.get('operation_id') == operation['id']:
                        question['status'] = 'locally-addressed'
                    self._record('questions', operation['question_id'], 'locally-addressed',
                        'Prospective use supports this scoped receiver relation; no universal law or calibrated coverage is asserted.',
                        operation_id=operation['id'])
            elif assessment_status == 'failed':
                operation['failed'] += 1
                operation['current_passes'] = 0
                operation['status'] = 'refuted'
                old_question = self.work_questions.get(operation['question_id'])
                if old_question is not None and old_question.get('operation_id') == operation['id']:
                    old_question['status'] = 'failed-use'
                receiver = next(index for index, valid in enumerate(operation['model']['valid_outputs']) if valid)
                distinction = changed_record(pending['ordinary_records'], self.received_records)
                self._open_question(controls, receiver,
                    'A scoped prospective use failed; compare a competing description and any changed ordinary-record distinction.',
                    family=min(2, int(operation['model']['family']) + 1),
                    origin={'sequence': observation['sequence'], 'source_sha256': observation['payload_sha256'],
                            'scope': operation['scope'], 'parent_operation_id': operation['id']},
                    record_distinction=distinction or operation['record_distinction'])
            elif assessment_status in ('unevaluable-missing-receiver', 'outside-declared-support'):
                operation['current_passes'] = 0
                if operation['status'] == 'available':
                    operation['status'] = 'needs-fresh-context'
                if assessment_status == 'outside-declared-support':
                    question = self.work_questions.get(operation['question_id'])
                    if question is not None and question.get('operation_id') == operation['id']:
                        question['status'] = 'outside-declared-context'
                    receiver = next(index for index, valid in enumerate(operation['model']['valid_outputs']) if valid)
                    self._open_question(controls, receiver,
                        'A received response was outside the retained package scope; investigate a separately versioned local description.',
                        family=int(operation['model']['family']), origin=operation['question_origin'],
                        record_distinction=operation['record_distinction'])
            self.operative_records.append(_canonical({'id': pending['proposal_id'] + '.use',
                'status': 'available' if assessment_status == 'passed' else 'unresolved',
                'summary': 'Retained distinctions participated in a scoped operation; its outcome has a separate assessment.',
                'source_input_sequence': self.last_input_sequence, 'related_ids': [operation['id']],
                'support': {'role': 'operation-use', 'record_sequences': operation['record_sequences'],
                            'required_by': [operation['id']], 'assessment': assessment_status}}))
        # A received response can originate a specific question. The question is
        # retained before any later work selection; ordinary contacts themselves
        # do not acquire retrospective hypotheses.
        if operation is None:
            numeric = [index for index, value in enumerate(rate) if value is not None
                       and self.channel_kinds[index]['kind'] in ('numeric', 'periodic')]
            changed = [index for index in numeric if abs(rate[index]) > 1e-12]
            control_key = _key(controls)
            matching_controls = [item for item in self.repertoire.values()
                                 if item['model']['family'] == 0 and _key(item['controls']) == control_key]
            for receiver in self._receiver_order(changed or numeric[:1]):
                retained = [q for q in self.work_questions.values() if q['family'] == 0 and q['receiver'] == receiver
                            and q['controls'] == controls and q['record_distinction'] is None]
                matching = [item for item in matching_controls if item['model']['valid_outputs'][receiver]]
                outside = matching and all(any(item['scope'][key] != start[key] for key in ('clock_id', 'context_id'))
                    or min(self._context_distance(start, pending['previous'], anchor, item['model'])
                    for anchor in item['anchors']) > float(item['radius']) + 1e-9 for item in matching)
                if not retained or (outside and all(q['status'] != 'open' for q in retained)):
                    self._open_question(controls, receiver,
                        'A delivered contact produced an observed receiver relation; test whether it can support another use.',
                        source_sequence=observation['sequence'])
                    break
        self.samples.append(_canonical({'start': start, 'end': observation, 'previous': pending['previous'],
            'controls': controls, 'elapsed': elapsed, 'actual_duration_ms': pending['actual_duration_ms'],
            'requested_duration_ms': pending['requested_duration_ms'], 'receipt': pending['receipt'], 'request_id': pending['request_id'],
            'proposal_id': pending['proposal_id'], 'assessment': assessment_status,
            'receipt_event_sequence': pending.get('receipt_event_sequence')}))
        self.transitions += 1
        requirement = pending.get('requirement')
        if requirement is not None:
            if pending['purpose'] == 'condition-supply':
                distance = self._target_distance(observation['values'], requirement['target'], requirement['scale'])
                supplied = (distance <= float(requirement['radius']) + 1e-9
                    and all(requirement['scope'][key] == observation[key] for key in ('clock_id', 'context_id'))
                    and self._records_met(requirement))
                self._record('prerequisites', requirement['id'] + '.result', 'constructed' if supplied else ('failed' if math.isfinite(distance) else 'unresolved-missing-receiver'),
                    'Actual later observations tested against the previously sealed downstream condition; joined use remains a separate assessment.',
                    **evidence, requirement_id=requirement['id'], error=distance if math.isfinite(distance) else None,
                    supplier_id=requirement['supplier_operation_id'], consumer_id=requirement['downstream_operation_id'],
                    model_id=requirement['downstream_model']['id'],
                    support={'actual_condition': observation['values'], 'required_condition': requirement['target'], 'required_radius': requirement['radius'], 'numerical_comparison_slack': '1e-9'})
                if supplied:
                    self.next_joined = {**requirement, 'supplied_at_sequence': observation['sequence']}
            elif pending['purpose'] == 'joined-assessment':
                self._record('prerequisites', requirement['id'] + '.joined',
                    'joined-use-assessed' if assessment_status == 'passed' else 'joined-use-not-established',
                    'Downstream prospective prediction was separately assessed after the observed condition supply; no qualified composition is asserted.',
                    requirement_id=requirement['id'], **evidence,
                    supplier_id=requirement['supplier_operation_id'], consumer_id=requirement['downstream_operation_id'],
                    model_id=requirement['downstream_model']['id'])
        self.requirement = None
        self.pending = None
        if self.active_work is not None:
            self.active_work['status'] = 'observed'
        if len(self.stats) > 256:
            retained = {_key(sample['controls']) for sample in self.samples}
            for obsolete in sorted(self.stats, key=lambda key: self.stats[key]['last_sequence']):
                if len(self.stats) <= 256:
                    break
                if obsolete not in retained:
                    del self.stats[obsolete]

    def checkpoint(self):
        return _canonical(self.checkpoint_fields())

    def checkpoint_fields(self):
        """Borrow canonical fields for synchronous encoding; checkpoint() owns a copy."""
        return {'schema': self.schema, 'initiation_status': 'exploratory-el-organisation',
            'observations_consumed': self.observations_consumed, 'last_input_sequence': self.last_input_sequence,
            'last_input_sha256': self.last_input_sha256, 'current': self.current, 'previous': self.previous,
            'pending': self.pending, 'requirement': self.requirement, 'next_joined': self.next_joined,
            'samples': list(self.samples), 'action_statistics': self.stats, 'control_declarations': self.controls,
            'proposal_sequence': self.serial, 'transitions_observed': self.transitions,
            'model_updates': self.model_updates, 'prospective_assessments': self.prospective_assessments,
            'continuity_breaks': self.breaks, 'receipts_seen': list(self.receipts_seen),
            'last_choice': self.last_choice, 'last_model': self.last_model, 'channel_kinds': self.channel_kinds,
            'channel_ids': self.channel_ids, 'reestablish_pending': self.reestablish_pending,
            'repertoire': self.repertoire, 'work_questions': self.work_questions,
            'contact_cursor': self.contact_cursor, 'activity_cursor': self.activity_cursor,
            'active_work': self.active_work, 'operative_records': list(self.operative_records),
            'received_records': self.received_records, 'deferrals': self.deferrals,
            **{name: list(values) for name, values in self.records.items()}}

    def projection(self):
        repertoire = []
        for operation in sorted(self.repertoire.values(), key=lambda item: (item['last_used'], item['id']), reverse=True)[:MAX_RECORDS]:
            model = operation['model']
            current_support = None if self.current is None else self._support(operation)
            status = operation['status']
            if status == 'available' and (current_support is None or not current_support['admitted']):
                status = 'missing-condition'
            repertoire.append({'id': operation['id'], 'status': status,
                'summary': 'A retained receiver relation with explicit context and evidence; use and condition supply remain distinct.',
                'source_input_sequence': operation['source_input_sequence'],
                'related_ids': [operation['question_id']] + ([] if operation['transfer_from'] is None else [operation['transfer_from']]),
                'support': {'controls': operation['controls'], 'receiver_channels':
                    [index for index, valid in enumerate(model['valid_outputs']) if valid],
                    'history_required': model['history_enabled'], 'uses': operation['uses'],
                    'passed': operation['passed'], 'failed': operation['failed'], 'model_id': model['id'],
                    'description_family': model['family'], 'required_record_ids': list(operation['record_conditions']),
                    'context_scope': operation['scope'], 'transfer_from': operation['transfer_from'],
                    'record_distinction': operation['record_distinction'], 'installed_witnesses': operation['record_conditions'],
                    'current_applicability': bool(current_support and current_support['admitted'])}})
        regularities = [{**item, 'status': 'local-prospectively-supported' if item['status'] == 'available' else item['status']}
                        for item in repertoire]
        return _canonical({'schema': self.view_schema, 'version': self.view_version, 'deferrals': self.deferrals,
            'status': 'awaiting-first-sensory-observation' if self.current is None else
                      ('awaiting-effect-response' if self.pending is not None else 'encountering'),
            'observations_consumed': self.observations_consumed, 'transitions_observed': self.transitions,
            'model_updates': self.model_updates, 'prospective_assessments': self.prospective_assessments,
            'selection_criterion': 'retained operations, record-origin questions, missing conditions and declared bounded contact service',
            'evidence_ceiling': EVIDENCE_CEILING, 'regularities': regularities, 'repertoire': repertoire,
            'operative_records': list(self.operative_records), 'active_work': self.active_work,
            **{name: list(values) for name, values in self.records.items()}})
