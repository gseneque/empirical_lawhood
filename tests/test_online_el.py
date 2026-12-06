# SPDX-License-Identifier: MPL-2.0
"""Focused implementation checks for the exploratory organisation protocol.

The fixture dynamics below belong to the test universe. They are never supplied
to the organisation. These controls establish software behaviour, not Quake
learning, independent replication, superiority, or qualified scientific laws.
"""
from copy import deepcopy
import json
import math

import numpy as np
import pytest

from empirical_lawhood.methods.online_el import MAX_OPERATIONS, MAX_SAMPLES, OnlineELOrganization
from empirical_lawhood.methods.online_evidence import changed_record, compare_forecasts, witness

pytestmark = pytest.mark.conformance
MENU = [{'id': 'a0', 'values': [-1, 0, 1]}, {'id': 'a1', 'values': [-1, 0, 1]}]
MENU_CONTROLS = {'a0': 1.0, 'a1': 0.0}


class Universe:
    def __init__(self, gains=(0.8, 0.2), channels=1):
        self.actor = OnlineELOrganization()
        self.gains, self.channels = gains, channels
        self.context_id = 'fixture-context'
        self.x, self.time, self.sequence = 0.0, 0.0, 0
        self.proposals, self.prerequisites = [], {}
        self.observe()

    def observe(self, values=None, **extra):
        self.sequence += 1
        self.actor.consume({'kind': 'ordinary-player-input', 'sequence': self.sequence,
            'native_sequence': self.sequence, 'payload_sha256': 'a' * 64,
            'sensory': {'values': [self.x * (index + 1) for index in range(self.channels)] if values is None else values,
                'channel_ids': [f's{index}' for index in range(self.channels)], 'source_time': self.time,
                'clock_id': 'fixture-clock', 'context_id': self.context_id, **extra}})

    def step(self, *, actual_ms=56, outcome_offset=0.0, values=None, before_observation=None):
        proposal = self.actor.propose({'controls': MENU, 'duration_ms': 64})
        assert proposal is not None
        self.proposals.append(deepcopy(proposal))
        request_id = 'request.' + str(len(self.proposals))
        self.actor.note_contact(proposal, {'request_id': request_id, 'request_sequence': len(self.proposals), 'duration_ms': 64})
        self.sequence += 1
        self.actor.receipt({'request_id': request_id, 'request_sequence': len(self.proposals), 'sequence': self.sequence,
            'status': 'partially_applied' if actual_ms < 64 else 'applied', 'terminal': True,
            'control_values_received': True, 'requested_duration_ms': 64, 'applied_duration_ms': actual_ms}, event_sequence=self.sequence)
        self.x += (float(proposal['controls']['a0']) * self.gains[0]
                   + float(proposal['controls']['a1']) * self.gains[1]) * actual_ms / 56.0 + outcome_offset
        self.time += 0.1
        if before_observation:
            before_observation()
        self.observe(values)
        for item in self.actor.projection()['prerequisites']:
            self.prerequisites[item['id']] = deepcopy(item)
        return proposal

    def run(self, count):
        for _ in range(count):
            self.step()
        return self


def test_reopened_question_keeps_original_reason_and_latest_reestablishment():
    world = Universe()
    question = world.actor._open_question(MENU_CONTROLS, 0, 'Check the original contact.')
    question['reason'] = 'Re-establish an interrupted question in fresh context: ' * 40 + question['reason']
    for _ in range(105):
        world.actor.continuity_break('new body')
        world.observe()
        reopened = world.actor.work_questions[question['id']]
        assert reopened['reason'] == 'Check the original contact.'
        assert reopened['reestablished_at_sequence'] == world.sequence


def advance_to_prediction(world):
    for _ in range(100):
        preview = OnlineELOrganization(world.actor.checkpoint()).propose({'controls': MENU})
        if preview['scientific']['sealed_response_function'] is not None:
            return preview
        world.step()
    raise AssertionError('fixture did not reach a predicted operation')


def assert_no_float(value):
    assert not isinstance(value, float)
    if isinstance(value, dict):
        for item in value.values():
            assert_no_float(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_float(item)


def test_empty_organisation_has_no_model_reward_or_universe_parameters():
    actor = OnlineELOrganization()
    assert actor.propose({'controls': MENU}) is None
    state = actor.checkpoint()
    assert state['samples'] == [] and state['last_model'] is None and state['action_statistics'] == {}
    actor.consume({'kind': 'ordinary-player-input', 'sequence': 1, 'payload_sha256': 'f' * 64})
    assert actor.propose({'controls': MENU}) is None
    world = Universe()
    first = world.actor.propose({'controls': MENU})
    assert first['scientific']['task_reward'] is None
    assert first['scientific']['prediction_rate'] is None
    assert first['scientific']['model_fit_samples'] == 0
    assert all(float(value) == 0 for value in first['controls'].values())


def test_records_inform_scoped_relations_without_per_contact_refitting():
    first, second = Universe().run(45), Universe(gains=(0.15, 0.9)).run(45)
    assert first.actor.transitions == second.actor.transitions == 45
    assert 0 < first.actor.model_updates < first.actor.transitions
    assert first.actor.prospective_assessments > 0
    assert all(item['scientific']['information_score'] is None for item in first.proposals)
    assert any(item['scientific']['question_id'] is None for item in first.proposals)
    assert any(item['scientific']['purpose'] == 'ordinary-reuse' for item in first.proposals)
    assert any(any(float(value) for value in proposal['controls'].values()) for proposal in first.proposals)
    assert first.actor.last_model['operator'] != second.actor.last_model['operator']
    # Different universes need not produce a mandated difference in conduct.
    assert first.proposals != second.proposals
    assert any(item['status'] == 'passed' for item in first.actor.projection()['assessments'])
    assert any(operation['passed'] for operation in first.actor.repertoire.values())
    assert 'no independent replication' in first.actor.projection()['evidence_ceiling']


def test_sealed_function_precedes_outcome_and_uses_actual_partial_dose():
    world = Universe().run(20)
    advance_to_prediction(world)
    before = world.actor.checkpoint()
    control = OnlineELOrganization(before)
    proposal = world.actor.propose({'controls': MENU, 'duration_ms': 64})
    twin_proposal = control.propose({'controls': MENU, 'duration_ms': 64})
    assert proposal == twin_proposal
    sealed = deepcopy(proposal['scientific']['sealed_response_function'])
    for actor, outcome in ((world.actor, world.x + 100.0), (control, world.x - 100.0)):
        actor.note_contact(proposal, {'request_id': 'contrast', 'request_sequence': 999, 'duration_ms': 64})
        actor.receipt({'request_id': 'contrast', 'request_sequence': 999, 'status': 'partially_applied', 'terminal': True,
                       'control_values_received': True, 'requested_duration_ms': 64, 'applied_duration_ms': 32}, event_sequence=world.sequence + 1)
        actor.consume({'kind': 'ordinary-player-input', 'sequence': world.sequence + 2, 'payload_sha256': 'b' * 64,
            'sensory': {'values': [outcome], 'channel_ids': ['s0'], 'source_time': world.time + 0.1,
                'clock_id': 'fixture-clock', 'context_id': 'fixture-context'}})
    left, right = world.actor.projection()['assessments'][-1], control.projection()['assessments'][-1]
    assert left['predicted'] == right['predicted']
    assert left['observed'] != right['observed']
    assert proposal['scientific']['sealed_response_function'] == sealed
    sample = world.actor.checkpoint()['samples'][-1]
    assert sample['actual_duration_ms'] == 32 and sample['requested_duration_ms'] == 64
    assert left['support']['actual_duration_ms'] == 32
    assert left['status'] != 'passed'


def test_unknown_zero_and_unordered_effects_never_become_nominal_samples():
    world = Universe()
    proposal = world.actor.propose({'controls': MENU})
    world.actor.note_contact(proposal, {'request_id': 'r', 'request_sequence': 1, 'duration_ms': 64})
    world.actor.receipt({'request_id': 'r', 'request_sequence': 1, 'status': 'unknown_effect_do_not_repeat'})
    world.time = 0.1
    world.observe()
    assert not world.actor.samples and world.actor.propose({'controls': MENU}) is None
    world.actor.receipt({'request_id': 'r', 'request_sequence': 1, 'status': 'partially_applied', 'terminal': True,
                        'control_values_received': True, 'requested_duration_ms': 64, 'applied_duration_ms': 0})
    assert not world.actor.samples and world.actor.pending is None
    assert world.actor.projection()['assessments'][-1]['status'] == 'unevaluable'
    proposal = world.actor.propose({'controls': MENU})
    world.actor.note_contact(proposal, {'request_id': 'r2', 'request_sequence': 2, 'duration_ms': 64})
    world.actor.receipt({'request_id': 'r2', 'request_sequence': 2, 'status': 'applied', 'terminal': True,
                        'control_values_received': True, 'requested_duration_ms': 64, 'applied_duration_ms': 64}, event_sequence=100)
    world.time += 0.1
    world.observe()
    assert not world.actor.samples


def test_missing_predicted_receiver_cannot_pass_or_supply_a_condition():
    world = Universe(channels=2).run(25)
    before = sum(stat['passed'] for stat in world.actor.stats.values())
    preview = advance_to_prediction(world)
    values = [world.x, world.x * 2]
    receiver = int(preview['scientific']['predicted_channels'][0][1:])
    values[receiver] = None
    proposal = world.step(values=values)
    assert len(proposal['scientific']['predicted_channels']) == 1
    assert world.actor.projection()['assessments'][-1]['status'] == 'unevaluable-missing-receiver'
    assert sum(stat['passed'] for stat in world.actor.stats.values()) == before
    assert math.isinf(world.actor._target_distance([1.0, None], [1.0, 2.0], [1.0, 1.0]))
    assert_no_float(world.actor.checkpoint())


def test_learned_supplier_constructs_condition_and_reuses_frozen_downstream_model():
    world = Universe().run(35)
    # Select an existing consumer in a fixture context to exercise the join
    # protocol. The open encounter has no requirement to produce this witness.
    world.x, world.time = -0.6, world.time + 0.1
    world.observe()
    downstream = next(operation for operation in world.actor.repertoire.values()
                      if world.actor._construct_for(operation) is not None)
    question = deepcopy(world.actor.work_questions[downstream['question_id']])
    question.update(status='open', operation_id=downstream['id'])
    world.actor.work_questions = {question['id']: question}
    world.actor.activity_cursor = 0
    world.actor.next_joined = None
    world.step()
    world.step()
    constructed = {item['requirement_id'] for item in world.prerequisites.values() if item['status'] == 'constructed'}
    joined = {item['requirement_id'] for item in world.prerequisites.values() if item['status'] == 'joined-use-assessed'}
    assert constructed & joined
    supplied = {proposal['scientific']['requirement']['id']: proposal for proposal in world.proposals
                if proposal['scientific']['purpose'] == 'condition-supply'}
    uses = [proposal for proposal in world.proposals if proposal['scientific']['purpose'] == 'joined-assessment']
    assert uses
    for proposal in uses:
        requirement = proposal['scientific']['requirement']
        original = supplied[requirement['id']]['scientific']['requirement']['downstream_model']
        assert proposal['scientific']['model_id'] == original['id']
        function = proposal['scientific']['sealed_response_function']
        for field in ('centre', 'scale', 'categories', 'operator', 'valid_outputs', 'history_enabled'):
            assert function[field] == original[field]
        assert proposal['scientific']['support']['frozen_requirement_id'] == requirement['id']


def test_discontinuity_preserves_learning_but_revokes_current_applicability():
    world = Universe().run(35)
    count = len(world.actor.samples)
    world.actor.continuity_break('body-replaced')
    assert len(world.actor.samples) == count
    assert world.actor.current is None and world.actor.propose({'controls': MENU}) is None
    assert all(stat['recent_passes'] == 0 for stat in world.actor.stats.values())
    assert all(item['status'] == 'needs-fresh-context' for item in world.actor.projection()['regularities'])
    world.time += 0.1
    world.observe(context_id='new-body')
    assert world.actor.propose({'controls': MENU}) is not None
    assert len(world.actor.samples) == count


def test_bounded_checkpoint_roundtrip_preserves_deterministic_next_choice():
    world = Universe().run(MAX_SAMPLES + 8)
    saved = world.actor.checkpoint()
    assert len(saved['samples']) == MAX_SAMPLES
    assert len(saved['action_statistics']) <= 256
    assert all(len(world.actor.projection()[name]) <= 16 for name in
               ('questions', 'predictions', 'assessments', 'prerequisites', 'actions', 'regularities'))
    assert_no_float(saved)
    restored = OnlineELOrganization(json.loads(json.dumps(saved, allow_nan=False)))
    assert restored.checkpoint() == saved
    assert restored.propose({'controls': MENU}) == world.actor.propose({'controls': MENU})
    oversized = deepcopy(saved)
    oversized['samples'].append(oversized['samples'][0])
    with pytest.raises(ValueError, match='bounds'):
        OnlineELOrganization(oversized)


def test_competing_history_description_is_local_to_its_operation():
    world = Universe(channels=2).run(20)
    old = deepcopy(world.actor.repertoire)
    question = world.actor._open_question(MENU_CONTROLS, 1, 'Fixture selects an alternative interval description.', family=2)
    world.actor.work_questions = {question['id']: question}
    world.actor.activity_cursor = 0
    world.actor.next_joined = None
    proposal = world.step(outcome_offset=0.3)
    assert proposal['scientific']['sealed_response_function']['history_enabled'] is True
    operator = np.array(proposal['scientific']['sealed_response_function']['operator'], dtype=float)
    assert operator.shape[1] == 2
    assert any(not item['model']['history_enabled'] for item in world.actor.repertoire.values())
    assert all(world.actor.repertoire[key]['model'] == value['model'] for key, value in old.items())
    assert world.actor.pending is None
    assert_no_float(world.actor.checkpoint())


def test_unbound_or_undelivered_control_cannot_train_a_response():
    world = Universe()
    proposal = world.actor.propose({'controls': MENU})
    world.actor.note_contact(proposal, {'request_id': 'guarded', 'request_sequence': 9, 'duration_ms': 64})
    base = {'request_id': 'guarded', 'request_sequence': 8, 'status': 'applied', 'terminal': True,
            'requested_duration_ms': 64, 'applied_duration_ms': 64, 'control_values_received': True}
    world.actor.receipt(base)
    assert world.actor.pending is not None and not world.actor.samples
    assert world.actor.projection()['assessments'][-1]['id'].endswith('.unbound-receipt')
    world.actor.receipt({**base, 'request_sequence': 9, 'control_values_received': False})
    assert world.actor.pending is None and not world.actor.samples
    assert world.actor.projection()['assessments'][-1]['status'] == 'unevaluable'


def test_newly_available_sensor_never_creates_infinite_applicability():
    world = Universe(channels=2)
    for index in range(8):
        world.step(values=[world.x, None] if index % 2 == 0 else None)
    proposal = world.actor.propose({'controls': MENU})
    assert proposal is not None
    json.dumps(world.actor.checkpoint(), allow_nan=False)
    support = proposal['scientific']['support']
    if support is not None:
        assert math.isfinite(float(support['radius']))


def test_ordinary_contacts_do_not_fabricate_questions_or_predictions():
    world = Universe()
    proposal = world.actor.propose({'controls': MENU})
    assert proposal['scientific']['question_id'] is None
    assert proposal['scientific']['sealed_response_function'] is None
    assert proposal['scientific']['receiver'] is None
    assert not world.actor.projection()['questions']


def test_repertoire_preserves_committed_function_after_sample_eviction():
    world = Universe().run(35)
    operations = deepcopy(world.actor.repertoire)
    world.actor.samples.clear()
    world.actor.work_questions.clear()
    world.actor.next_joined = None
    world.actor.activity_cursor = 1
    available = next(operation for operation in world.actor.repertoire.values()
                     if operation['status'] == 'available' and not operation['model']['history_enabled'])
    world.time += 0.1
    world.observe(values=available['anchors'][0]['start']['values'])
    available['last_used'] = -1
    proposal = world.actor.propose({'controls': MENU})
    assert proposal['scientific']['purpose'] == 'ordinary-reuse'
    assert proposal['scientific']['sealed_response_function'] == operations[available['id']]['model']
    assert world.actor.model_updates > 0
    assert not world.actor.samples


@pytest.mark.parametrize('revision', [1, 2])
def test_checkpoint_refuses_old_schema_and_display_ids_are_unique(revision):
    with pytest.raises(ValueError, match='original typed checkpoint'):
        OnlineELOrganization({'schema': f'el.online-organization.v{revision}'})
    world = Universe().run(20)
    for group in ('questions', 'predictions', 'assessments', 'prerequisites', 'actions', 'repertoire', 'operative_records'):
        records = world.actor.projection()[group]
        assert len({record['id'] for record in records}) == len(records)


def test_packet_only_records_are_operative_and_explicit_loss_revokes_scope():
    world = Universe().run(20)
    operation = next(item for item in world.actor.repertoire.values() if not item['model']['history_enabled'])
    world.time += 0.1
    world.observe(values=operation['anchors'][0]['start']['values'])
    world.sequence += 1
    world.actor.consume({'kind': 'ordinary-player-input', 'sequence': world.sequence,
        'ordinary_records': [{'id': 'r1', 'kind': 'collection', 'value': [[7, 8, 9]]}]})
    record = world.actor.checkpoint()['received_records']['r1']
    assert record['value'] == [[7, 8, 9]]
    assert record['sequence'] == world.sequence
    before = {**witness(record), 'sequence': record['sequence'] - 1, 'digest': 'a' * 64}
    operation['record_distinction'] = changed_record({'r1': before}, {'r1': record})
    operation['record_conditions'] = {'r1': witness(record)}
    assert world.actor._support(operation)['record_conditions_met']
    world.sequence += 1
    world.actor.consume({'kind': 'ordinary-player-input', 'sequence': world.sequence,
        'ordinary_records': [{'id': 'r1', 'kind': 'collection', 'value': None}]})
    assert 'r1' not in world.actor.received_records
    assert not world.actor._support(operation)['admitted']
    assert world.actor.projection()['operative_records'][-1]['status'] == 'unresolved'


def test_periodic_target_and_interval_support_use_declared_types_and_time():
    actor = OnlineELOrganization()
    actor.consume({'kind': 'ordinary-player-input', 'sequence': 1,
        'sensory': {'values': [359], 'channel_ids': ['s0'], 'channel_kinds': [{'kind': 'periodic', 'period': 360}],
                    'source_time': 1, 'clock_id': 'c', 'context_id': 'b'}})
    assert actor._target_distance([359], [1], [360]) == pytest.approx(2 / 360)
    world = Universe().run(12)
    question = world.actor._open_question(MENU_CONTROLS, 0, 'Retained interval fixture.', family=2)
    operation = world.actor._operation_for_question(question)
    anchor = next(item for item in operation['anchors'] if item['previous'] is not None)
    world.actor.current = deepcopy(anchor['start'])
    world.actor.previous = deepcopy(anchor['previous'])
    assert world.actor._support(operation)['admitted']
    world.actor.previous['source_time'] = str(float(world.actor.current['source_time']) - 10)
    assert not world.actor._support(operation)['admitted']


def test_clock_context_change_does_not_pool_old_fit_rows():
    world = Universe().run(12)
    old_count = len(world.actor.samples)
    world.time += 0.1
    world.observe(clock_id='new-clock', context_id='new-context')
    assert len(world.actor.samples) == old_count
    assert world.actor._fit(0, 0) is None
    assert all(not world.actor._support(operation)['admitted'] for operation in world.actor.repertoire.values())


def deliver_record(world, kind, value):
    world.sequence += 1
    world.actor.consume({'kind': 'ordinary-player-input', 'sequence': world.sequence,
        'native_sequence': world.sequence, 'payload_sha256': f'{world.sequence:064x}',
        'ordinary_records': [{'id': 'r', 'kind': kind, 'value': value}]})
    return witness(world.actor.received_records['r'])


@pytest.mark.parametrize('kind', ['bytes', 'collection'])
def test_failed_use_freezes_both_exemplars_before_a_later_record(kind):
    world = Universe()
    for _ in range(50):
        advance_to_prediction(world)
        preview = OnlineELOrganization(world.actor.checkpoint()).propose({'controls': MENU})
        if preview['scientific']['support']['admitted']:
            break
        world.step()
    first = deliver_record(world, kind, 'A')
    world.step(outcome_offset=100, before_observation=lambda: deliver_record(world, kind, 'B'))
    actor = world.actor
    q = next(item for item in actor.work_questions.values() if item['record_distinction'])
    distinction = deepcopy(q['record_distinction'])
    assert distinction['before'] == first and distinction['after'] == witness(actor.received_records['r'])
    installed_at_b = actor._operation_for_question(q)
    assert installed_at_b and actor._records_met(installed_at_b)
    deliver_record(world, kind, 'C')
    assert not actor._records_met(installed_at_b)
    assert actor._operation_for_question(q) is None
    assert q['deferral'] == 'required-observation-unavailable'
    actor = world.actor = OnlineELOrganization(actor.checkpoint())
    actor.continuity_break('reconnect')
    world.observe()
    q = actor.work_questions[q['id']]
    assert q['record_distinction'] == distinction
    recurrence = deliver_record(world, kind, 'B')
    result = actor._operation_for_question(q)
    if kind == 'bytes':
        assert result is None
    else:
        assert result['record_conditions']['r'] == recurrence
        assert result['record_distinction'] == distinction
        assert {first['sequence'], distinction['after']['sequence'], recurrence['sequence']} <= set(result['record_sequences'])
        q['status'] = 'open'
        actor.work_questions = {q['id']: q}
        actor.activity_cursor = 0
        proposal = actor.propose({'controls': MENU})['scientific']
        assert proposal['record_distinction'] == distinction
        assert all(w['sequence'] in proposal['operative_record_sequences'] for w in (first, distinction['after'], recurrence))


def test_replacement_at_capacity_preserves_references_until_install():
    world = Universe().run(12)
    actor = world.actor
    template = next(iter(actor.repertoire.values()))
    protected = deepcopy(template)
    protected.update(id='protected', status='refuted', last_used=-2)
    actor.repertoire[protected['id']] = protected
    while len(actor.repertoire) < MAX_OPERATIONS:
        item = {**deepcopy(template), 'id': f'spare.{len(actor.repertoire)}', 'status': 'refuted', 'last_used': -1}
        actor.repertoire[item['id']] = item
    actor.requirement = {'downstream_operation_id': 'protected', 'supplier_operation_id': template['id']}
    left = deliver_record(world, 'collection', 'A')
    right = deliver_record(world, 'collection', 'B')
    distinction = changed_record({'r': left}, {'r': right})
    q = actor._open_question(template['controls'], 0, 'Compare the frozen record.', record_distinction=distinction)
    original = deepcopy(actor.repertoire)
    pointers = {k: v['operation_id'] for k, v in actor.work_questions.items()}
    deliver_record(world, 'collection', 'C')
    assert actor._operation_for_question(q) is None
    assert actor.repertoire == original
    assert {k: v['operation_id'] for k, v in actor.work_questions.items()} == pointers
    deliver_record(world, 'collection', 'B')
    result = actor._operation_for_question(q)
    assert result and len(actor.repertoire) == MAX_OPERATIONS
    removed, = original.keys() - actor.repertoire.keys()
    assert removed != 'protected' and template['id'] in actor.repertoire
    assert [r['operation_id'] for r in actor.records['prerequisites'] if r['status'] == 'evicted'] == [removed]
    assert OnlineELOrganization(actor.checkpoint()).repertoire == actor.repertoire


@pytest.mark.parametrize(('candidate', 'observed', 'context', 'adequacy', 'advantage'),
                         [(0, 0, True, 'within-tolerance', 'tied'), (0.005, 0, True, 'within-tolerance', 'worse'),
                          (1, 1, True, 'within-tolerance', 'better'), (0.8, 1, True, 'outside-tolerance', 'better'),
                          (1, 1, False, 'out-of-scope', 'out-of-scope')])
def test_matched_comparison_keeps_tolerance_and_gain_separate(candidate, observed, context, adequacy, advantage):
    design = {'scale': '1', 'comparator_rate': '0', 'minimum_horizon': '0.9', 'maximum_horizon': '1.1',
              'tolerance': '0.01', 'eligibility_relative_factor': '0.8'}
    result = compare_forecasts(design, candidate, observed, 1, context)
    assert (result['adequacy'], result['advantage']) == (adequacy, advantage)
    assert result['gain'] == result['persistence_error'] - result['error']
    assert compare_forecasts(design, candidate, observed, 3, context)['adequacy'] == 'out-of-scope'


def test_supplier_forecast_changes_admission_and_stable_consumer_is_actually_used():
    world = Universe().run(35)
    actor = world.actor
    world.x, world.time = -0.6, world.time + 0.1
    world.observe()
    consumer = next(op for op in actor.repertoire.values() if actor._construct_for(op))
    # A retained candidate for stability. The fixture then delivers that stable outcome.
    consumer['model']['operator'] = [['0' for _ in row] for row in consumer['model']['operator']]
    q = {**actor.work_questions[consumer['question_id']], 'status': 'open', 'operation_id': consumer['id']}
    actor.work_questions = {q['id']: q}
    actor.activity_cursor = 0
    actor.next_joined = None
    supply = world.step()['scientific']
    assert supply['decision']['selection_used_forecast_value']
    contrast = supply['requirement']['decision']
    assert contrast['forecast_changed_admission'] and not contrast['persistence_would_admit_selected']
    assert contrast['options_examined_in_service_order'][-1]['operation_id'] == supply['operation_id']
    joined = world.step(values=[world.x])['scientific']
    assert joined['purpose'] == 'joined-assessment'
    assert not joined['decision']['selection_used_forecast_value']
    result = actor.records['assessments'][-1]
    assert (result['adequacy'], result['advantage'], float(result['error'])) == ('within-tolerance', 'tied', 0)
    use = actor.records['prerequisites'][-1]
    assert use['status'] == 'joined-use-assessed' and use['consumer_id'] == consumer['id']
    assert result['request_id'] == use['request_id'] != use['supplier_request_id']
    assert any(item.get('advantage') == 'better' and not item['use']['selection_used_forecast_value']
               for item in actor.records['assessments'])


def test_transferred_function_retains_original_pair_and_new_scope_witness():
    world = Universe().run(10)
    actor = world.actor
    neutral = actor.samples[0]['controls']
    first = deliver_record(world, 'collection', 'A')
    second = deliver_record(world, 'collection', 'B')
    distinction = changed_record({'r': first}, {'r': second})
    question = actor._open_question(neutral, 0, 'Retest this record.', record_distinction=distinction)
    source = actor._operation_for_question(question)
    source['passed'] = 1  # an eligible source package in this transfer fixture
    world.context_id = 'second-body'
    world.time += 0.1
    world.observe()
    for _ in range(2):
        actor.activity_cursor, actor.contact_cursor = 2, 0
        world.step()
    fresh = deliver_record(world, 'collection', 'B')
    target = actor._operation_for_question(actor.work_questions[question['id']])
    assert target['transfer_from'] == source['id'] and target['model'] == source['model']
    assert target['record_distinction'] == distinction and target['record_conditions']['r'] == fresh
    assert fresh['scope'] != second['scope'] and target['current_passes'] == 0
    saved = actor.checkpoint()
    assert OnlineELOrganization(saved).repertoire[target['id']] == target
    saved['repertoire'][target['id']]['record_distinction']['before']['digest'] = 'f' * 64
    with pytest.raises(ValueError, match='originating question'):
        OnlineELOrganization(saved)
