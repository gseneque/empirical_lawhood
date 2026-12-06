# SPDX-License-Identifier: MPL-2.0
"""Prospective event inquiries in an anonymous world with controlled native delivery."""
from copy import deepcopy

import pytest

from empirical_lawhood.adapters.quake.observations import contact_profile, control_menu, native_operands, receipt_evidence
from empirical_lawhood.api.live_view import validate_learning
from empirical_lawhood.methods.online_igus import MODES, OnlineIGUS
from empirical_lawhood.methods.online_procedures import DURING, WindowHistory
from empirical_lawhood.methods.online_receivers import ReceiverAgenda, advance_window, evaluate, point, start_window


class World:
    def __init__(self):
        self.actor = OnlineIGUS()
        self.seq, self.when, self.request = 0, 0, 0
        self.values = [0., 0.]
        self.channels = ['x', 'y']
        self.context = {'controls': control_menu(), 'contact_profile': contact_profile()}
        self.body = 'anonymous.1'

    def frame(self, seconds=0.1, *, records=()):
        self.seq += 1
        self.when += seconds
        self.actor.consume({'kind': 'ordinary-player-input', 'sequence': self.seq, 'native_sequence': self.seq,
            'payload_sha256': f'{self.seq:064x}', 'ordinary_records': list(records),
            'sensory': {'values': self.values, 'channel_ids': self.channels, 'source_time': self.when,
                        'clock_id': 'observed', 'context_id': self.body}})

    def deliver(self, p, *, dose=None, impulse=None, status=None, dispatch=False, during=None):
        native = native_operands(p, {'type': 'observation', 'channel': 'client_state', 'input_view_angles': [0, 0, 0]})
        self.request += 1
        req = {'request_id': f'r.{self.request}', 'request_sequence': self.request, **native}
        self.actor.note_contact(p, req)
        duration = native['duration_ms']
        applied = duration if dose is None else dose
        if during:
            self.seq += 1
            self.actor.note_acceptance({'request_id': req['request_id'], 'request_sequence': self.request,
                'requested_duration_ms': duration, 'status': 'accepted_by_client', 'terminal': False}, self.seq)
            during()
        self.seq += 1
        clock = 5. + self.request / 2
        self.actor.receipt(receipt_evidence({'type': 'receipt', **{k: req[k] for k in ('request_sequence', 'request_id')},
            'sequence': self.seq, 'terminal': True, 'status': status or ('applied' if applied == duration else 'partially_applied'),
            'requested_ms': duration, 'server_applied_ms': applied, 'requested_impulse': native['impulse'],
            'server_received_impulse': native['impulse'] if impulse is None else impulse, 'control_values_received': applied > 0,
            'ordinary_command_dispatched': dispatch, 'first_integration_server_time': clock, 'last_integration_server_time': clock + 0.02,
            'request_world_instance': 'unit.world'}), self.seq)
        return req

    def outcome(self, trial):
        return next(a for a in self.actor.projection()['assessments'] if a.get('trial_id') == trial)


def scene(rows, frontier):
    return {'id': 'objects', 'kind': 'collection', 'membership_key': 0, 'frontier': frontier,
            'value': rows, 'payload_sha256': f'{frontier:064x}', 'available': rows is not None}


def test_observations_during_hold_open_a_contact_free_prospective_membership_test():
    w = World()
    w.values = [None, None]
    w.frame(records=[scene([], 1)])
    w.frame(records=[scene([[9]], 2)])
    choice = w.actor.propose(w.context)
    plan = deepcopy(choice['scientific']['trial'])
    assert choice['kind'] == 'observation-window' and not plan['steps'] and w.actor.transitions == 0
    assert [p['sequence'] for p in plan['origin']] == [1, 2]
    assert plan['receiver'] == {'source': 'objects', 'kind': 'collection', 'test': 'member-enters', 'member': 9}
    w.actor = OnlineIGUS(w.actor.checkpoint())
    w.frame(records=[scene([], 3)])
    w.frame(records=[scene([[9]], 4)])
    w.frame(records=[scene([[9]], 4)])  # repeated frontier supplies no fresh transition
    assert w.actor.agenda.collections['objects']['point']['sequence'] == 4
    w.frame(records=[scene([[9]], 5)])
    w.frame(records=[scene([[9]], 6)])
    measured = w.outcome(plan['id'])
    assert measured['status'] == 'occurred' and measured['related_requests'] == []
    assert measured['advantage'] == 'no-comparator'
    assert measured['support']['window']['witnesses'][0][-1]['sequence'] == 4
    assert choice['scientific']['trial'] == plan
    validate_learning(w.actor.projection())


@pytest.mark.parametrize(('records','expected'), [('empty', 'absent'), ('revoked','missing-window-coverage'), ('no-update','missing-window-coverage')])
def test_complete_absence_and_incomplete_observation_have_distinct_outcomes(records, expected):
    w = World()
    w.values = [None, None]
    w.frame(records=[scene([], 1)])
    w.frame(records=[scene([[1]], 2)])
    plan = w.actor.propose(w.context)['scientific']['trial']
    for i in range(3, 10):
        rows = [] if records == 'empty' else None
        w.frame(seconds=.08, records=[] if records == 'no-update' else [scene(rows, i)])
    assert w.outcome(plan['id'])['status'] == expected


def measured_world():
    w = World()
    w.frame()
    # Collect genuine single-channel responses with the same participant and ordinary receipt path.
    # Withhold the expanded profile during this controlled history to isolate its later effect.
    for _ in range(50):
        p = w.actor.propose({'controls': w.context['controls']})
        w.deliver(p, dose=42)
        w.values[0] += float(p['controls']['a0'])
        w.values[1] += float(p['controls']['a2'])
        w.frame(.12)
        if any(s['end']['values'][1] != s['start']['values'][1] for s in w.actor.samples):
            break
    assert any(s['end']['values'][0] != s['start']['values'][0] for s in w.actor.samples)
    assert any(s['end']['values'][1] != s['start']['values'][1] for s in w.actor.samples)
    return w


def choose_mode(w, mode):
    w.actor.service = 2  # exercise a known service turn without changing observations, candidate identities or operands
    w.actor.next_mode = MODES.index(mode)
    p = w.actor.propose(w.context)
    assert p['scientific']['trial']['mode'] == mode
    return p


def test_measured_parents_select_an_unlisted_overlay_and_a_partial_delivery():
    w = measured_world()
    p = choose_mode(w, 'overlay')
    plan = p['scientific']['trial']
    assert len({s['request_id'] for s in plan['parents']}) == 2
    assert all(s['receipt_sequence'] < plan['cutoff_sequence'] and s['applied_ms'] == 42 for s in plan['parents'])
    assert {k for k, v in p['controls'].items() if float(v)} == {'a0', 'a2'}
    assert plan['receiver']['test'] == 'together' and p['duration_ms'] == 84
    req = w.deliver(p, dose=52)
    assert abs(req['forwardmove']) == abs(req['upmove']) == 508
    w.frame()
    for _ in range(7):
        w.values[0] += float(p['controls']['a0'])
        w.values[1] += float(p['controls']['a2'])
        w.frame()
    outcome = w.outcome(plan['id'])
    assert outcome['related_requests'] == [req['request_id']]
    assert outcome['support']['native_deliveries'][0]['applied_duration_ms'] == 52
    assert outcome['status'] in ('occurred', 'absent')
    validate_learning(w.actor.projection())


@pytest.mark.parametrize('ending', ['complete', 'late', 'different-body', 'lost-impulse', 'failed-first-condition'])
def test_ordered_stages_require_measured_delivery_and_a_fresh_opportunity(ending):
    w = measured_world()
    p = choose_mode(w, 'ordered')
    plan = deepcopy(p['scientific']['trial'])
    first = w.deliver(p, dose=30, impulse=255 if ending == 'lost-impulse' else None)
    if ending == 'different-body':
        w.body = 'anonymous.2'
    if ending != 'failed-first-condition':
        w.values[0] += float(p['controls']['a0'])
        w.values[1] += float(p['controls']['a2'])
    w.frame(1.3 if ending == 'late' else .1)
    if ending == 'complete':
        second = w.actor.propose(w.context)
        assert second['scientific']['trial'] == plan and second['scientific']['stage'] == 1
        assert second['scientific']['first_condition_recheck']['met'] is True
        req = w.deliver(second, dose=28)
        for _ in range(8):
            w.frame()
        out = w.outcome(plan['id'])
        assert out['related_requests'] == [first['request_id'], req['request_id']]
        assert out['support']['measured_spacing'] == {'clock': 'server-integration', 'onset_to_onset_seconds': '0.5', 'end_to_onset_seconds': '0.48'}
    else:
        if ending == 'failed-first-condition':
            assert w.actor.propose(w.context) is None
        out = w.outcome(plan['id'])
        assert out['related_requests'] == [first['request_id']]
        assert out['status'] == {'late':'second-stage-expired','different-body':'interrupted','lost-impulse':'undelivered',
                                 'failed-first-condition':'first-condition-failed'}[ending]
    validate_learning(w.actor.projection())


def test_fractional_contact_and_refused_zero_duration_command_keep_their_selected_semantics():
    w = measured_world()
    before = w.actor.checkpoint()
    p = choose_mode(w, 'parameter')
    assert len(p['scientific']['trial']['parents']) == 1
    native = w.deliver(p)
    assert 0 < abs(native['forwardmove']) < 508 and native['forwardmove'] % 4 == 0
    assert native['duration_ms'] == 120
    w.actor = OnlineIGUS(before)
    cmd = choose_mode(w, 'command')
    assert cmd['duration_ms'] == 0 and not any(cmd['controls'].values())
    native = w.deliver(cmd, status='refused')
    assert native['ordinary_command'] and not native['duration_ms']
    outcome = w.outcome(cmd['scientific']['trial']['id'])
    assert outcome['status'] == 'undelivered' and outcome['support']['reason'] == 'refused'
    assert not outcome['support']['native_deliveries'][0]['command_dispatched']


def test_typed_expressions_and_prospective_order_require_new_antecedent_then_consequent():
    assert evaluate({'kind':'periodic','test':'increases','period':360}, 359, 1)
    assert evaluate({'kind':'bitset','test':'bit-leave','mask':8}, 12, 4)
    assert evaluate({'kind':'numeric','test':'enters-range','range':[1, 3]}, 0, 1)
    w = World()
    w.frame()
    a, b = ({'source': k, 'kind':'numeric', 'test':'increases'} for k in ('x', 'y'))
    for opening in (False, True):
        trial = {'plan': {'receiver': {'test': 'followed-by', 'terms':[a, b]}, 'horizon_seconds':'0.3'}}
        start_window(trial, w.actor.current)
        for i in range(8):
            w.values[1] += i in (0, 3)
            w.values[0] += i == 1 and opening
            w.frame(.08)
            frame = w.actor.agenda.frame(w.actor.current, w.actor.previous, [])
            result = advance_window(trial, w.actor.current, frame)
            if result:
                break
        assert result == ('occurred' if opening else 'antecedent-unobserved')
        if opening:
            window = trial['window']
            assert window['witnesses'][1][1]['sequence'] == window['consequent']['sequence'] > window['antecedent']['sequence']


def test_bounded_attention_admits_oldest_waiting_question_and_preserves_protected_trial():
    w = World()
    w.frame()
    agenda = ReceiverAgenda()
    records = []
    def record(*args, **_):
        records.append(args)
    for i in range(34):
        w.frame(.01)
        expr = {'source':'items', 'kind':'collection', 'test':'member-enters', 'member':i}
        agenda.offer(expr, [point(w.actor.current)], '0.5', w.actor.current, record)
    first, oldest_waiting = next(iter(agenda.questions)), next(iter(agenda.waiting))
    assert len(agenda.questions) == len(agenda.waiting) == 16 and agenda.counts['waiting-list-full'] == 2
    agenda._maintain(6.8, first, record)
    assert first in agenda.questions and oldest_waiting in agenda.questions and len(agenda.waiting) == 1
    agenda._maintain(12, first, record)
    assert agenda.counts['expired-deferred'] == 1 and not agenda.waiting


def procedure_world(*, within=False, changing_gate=False, world=None):
    w = world or World()
    w.channels, w.values = ['x', 'y', 'z'], [-1. if changing_gate else 0., 1., 0.]
    w.frame()
    if changing_gate:
        w.values[0] = 0.
        w.frame(.11)
    for _ in range(25):
        p = w.actor.propose({'controls': w.context['controls']})
        w.deliver(p, dose=42)
        controls = p['controls']
        w.values[0] += bool(controls['a0'])
        w.values[1] -= bool(controls['a2'])
        w.values[2] += bool(controls['a1'])
        w.frame(.12)
        if controls['a2']:
            break
    if changing_gate:
        w.values = [1., 2., 0.]
    else:
        w.values[1:] = [1., 0.]
    w.frame(.04)
    if within:
        w.actor.mode_uses['ordered'] = 1
    first = choose_mode(w, 'ordered')
    return w, first


def perform_pair(w, first, *, refuse=False, restore=False, undo=False, output=True):
    plan = first['scientific']['trial']
    gate = plan['second_stage_rule']['predicate']
    receiver = plan['receiver']
    assert gate['test'] in ('recurs', 'increases') and receiver['test'] in ('increases', 'decreases')
    w.deliver(first)
    if gate['test'] == 'increases':
        w.values[w.channels.index(gate['source'])] += 1
    w.frame(.05)
    second = w.actor.propose(w.context)
    assert second['scientific']['stage'] == 1 and second['scientific']['trial'] == plan
    def change():
        if output:
            w.values[w.channels.index(receiver['source'])] += 1 if receiver['test'] == 'increases' else -1
        if undo:
            w.values[w.channels.index(gate['source'])] = 17.
        w.frame(.05)
    def while_held():
        w.frame(.02)
        change()
        if restore:
            assert w.actor.trial['phase'] == 'awaiting-receipt' and w.actor.trial['window']['observed']
            w.actor = OnlineIGUS(w.actor.checkpoint())
            assert w.actor.propose(w.context) is None
    if plan['observation_phase'] == DURING:
        w.deliver(second, during=while_held, status='refused' if refuse else None)
        w.frame(.04)
    else:
        w.deliver(second, status='refused' if refuse else None)
        w.frame(.04)
        change()
        for _ in range(12):
            if not w.actor.trial or w.actor.trial['phase'] == 'awaiting-consumer':
                break
            w.frame(.08)
    return plan


def prepare_supply(w, first):
    original = perform_pair(w, first)
    key, = w.actor.procedures.records
    retained = w.actor.procedures.records[key]['definition']
    assert retained['original_trial'] == original['id']
    assert w.actor._choose_trial('procedure-supply') is None
    source = w.channels.index(original['receiver']['source'])
    w.values[source] = 0.
    w.frame(.05)
    test = choose_mode(w, 'procedure-test')
    assert test['scientific']['operation_id'] == key
    perform_pair(w, test)
    assert w.actor.procedures.records[key]['tested_output']['trial_id'] == test['scientific']['trial']['id']
    w.values[source] = 0.
    w.frame(.05)
    w.actor = OnlineIGUS(w.actor.checkpoint())
    supply = choose_mode(w, 'procedure-supply')
    plan = supply['scientific']['trial']
    assert plan['consumer_proof']['trial_id'] == test['scientific']['trial']['id']
    assert len(plan['steps']) == 3 and plan['consumer']['definition']['question_id'] != original['question_id']
    assert [r['met'] for r in plan['consumer_at_selection']] == [False, True]
    assert plan['gate_met_at_selection'] is True
    return supply


@pytest.mark.parametrize('ending', ['occurs', 'consumer-fails', 'gate-lost', 'output-absent', 'body-changes', 'refused', 'expires'])
def test_retained_pair_prospectively_supplies_a_distinct_frozen_inquiry(ending):
    w, first = procedure_world()
    supply = prepare_supply(w, first)
    p = supply['scientific']['trial']
    c = p['consumer']['definition']
    perform_pair(w, supply, undo=ending == 'gate-lost', output=ending != 'output-absent', refuse=ending == 'refused')
    if ending == 'body-changes':
        w.body = 'another-body'
        w.frame()
    if ending == 'expires':
        w.frame(1.4)
    if ending in ('occurs', 'consumer-fails', 'gate-lost'):
        w.actor = OnlineIGUS(w.actor.checkpoint())
        third = w.actor.propose(w.context)
        if ending == 'gate-lost':
            assert third is None
        else:
            sci = third['scientific']
            assert sci['stage'] == 2 and sci['trial'] == p and sci['operation_id'] == p['consumer']['id']
            assert all(r['met'] for r in sci['consumer_recheck']['requirements'])
            assert sci['question_id'] == c['question_id'] and third['controls'] == c['step']['controls']
            w.deliver(third)
            w.frame(.05)
            term = c['receiver']
            axis = w.channels.index(term['source'])
            if term['test'] == 'recurs':
                w.values[axis] = float(term['value']) + (ending == 'consumer-fails')
            else:
                assert term['test'] in ('increases', 'decreases')
                if ending == 'occurs':
                    w.values[axis] += 1 if term['test'] == 'increases' else -1
            for _ in range(12):
                w.frame(.08)
    results = {r['id'].split('.')[-1]: r for r in w.actor.records['assessments'] if r.get('trial_id') == p['id']}
    assert results['supplier']['status'] == {'output-absent':'absent','refused':'undelivered'}.get(ending,'occurred')
    assert results['outcome']['status'] == {'occurs':'occurred','consumer-fails':'absent','gate-lost':'consumer-condition-failed',
        'output-absent':'consumer-not-reached','body-changes':'interrupted','refused':'consumer-not-reached','expires':'consumer-witness-expired'}[ending]
    assert len(results['outcome']['related_requests']) == (3 if ending in ('occurs','consumer-fails') else 2)
    assert results['outcome']['consumer_id'] == p['consumer']['id']
    assert w.actor.trial is None and p['procedure_id'] in w.actor.procedures.records
    validate_learning(w.actor.projection())


@pytest.mark.parametrize('refuse', [False, True])
def test_early_only_pair_output_requires_a_terminal_measured_delivery(refuse):
    w, first = procedure_world(within=True)
    assert first['scientific']['trial']['observation_phase'] == DURING
    plan = perform_pair(w, first, refuse=refuse, restore=True)
    outcome = w.outcome(plan['id'])
    assert outcome['status'] == ('undelivered' if refuse else 'occurred')
    assert bool(w.actor.procedures.records) is (not refuse)
    ack = outcome['support']['acceptance_sequence']
    before, after = outcome['support']['window']['witnesses'][0]
    assert ack < before['sequence'] < after['sequence'] < outcome['support']['native_deliveries'][-1]['event_sequence']
    validate_learning(w.actor.projection())


def test_re_admitted_question_uses_only_earlier_matched_completed_windows():
    w = World()
    w.frame()
    w.frame(.125)
    first = w.actor.propose(w.context)['scientific']['trial']
    for _ in range(5):
        w.frame(.125)
    assert w.outcome(first['id'])['status'] == 'occurred'
    w.frame(6.5)
    for _ in range(16):
        w.frame(.125)
    q = w.actor.agenda.questions[first['question_id']]
    assert q['origin'] != first['origin'] and q['trials'] == 0
    w.actor = OnlineIGUS(w.actor.checkpoint())
    # Multiple receiver questions are eligible. Traverse the ordinary passive service until this one returns.
    for _ in range(12):
        p = w.actor.propose({**w.context, 'contact_available': False})['scientific']['trial']
        for _ in range(5):
            w.frame(.125)
        if p['question_id'] == first['question_id']:
            break
    assert p['question_id'] == first['question_id'] and first['history_by_delivery'] == {}
    assert list(p['history_by_delivery'].values()) == [[1, 0]]
    out = w.outcome(p['id'])
    assert out['support']['history_counts'] == [1, 0] and out['advantage'] == 'tied'
    h = WindowHistory({})
    h.record('exposure', [42], 'occurred', 'trial.1', 1)
    h.record('exposure', [42], 'absent', 'trial.2', 2)
    h.record('exposure', [42], 'interrupted', 'trial.3', 3)
    frozen = h.prior('exposure')
    h.record('exposure', [20], 'absent', 'trial.4', 4)
    assert list(frozen.values()) == [[1, 1]] and h.prior('different-phase') == {}
    assert next(v for v in h.cells.values() if v['delivery'] == [42])['censored'] == {'interrupted': 1}
    for i in range(300):
        h.record(str(i), [42], 'absent', 'trial.5', i+5)
    assert len(h.cells) == 256 and not h.prior('exposure')


def test_sealed_procedure_and_consumer_dependencies_survive_restore_and_reject_substitution():
    w, first = procedure_world()
    supply = prepare_supply(w, first)
    p = supply['scientific']['trial']
    saved = w.actor.checkpoint()
    definition = saved['receiver_engine']['procedures'][p['procedure_id']]['definition']
    definition['parents'][0]['applied_ms'] += 1
    with pytest.raises(ValueError, match='procedure identity'):
        OnlineIGUS(saved)
    saved = w.actor.checkpoint()
    saved['receiver_engine']['trial']['plan']['consumer']['definition']['parent']['request_id'] = 'substitute'
    with pytest.raises(ValueError, match='consumer identity'):
        OnlineIGUS(saved)


def test_postterminal_pair_keeps_its_absence_when_the_output_only_occurred_during_delivery():
    w, first = procedure_world()
    w.deliver(first)
    w.frame(.05)
    second = w.actor.propose(w.context)
    axis = w.channels.index(first['scientific']['trial']['receiver']['source'])
    def early():
        w.frame(.03)
        w.values[axis] += 1
        w.frame(.03)
    w.deliver(second, during=early)
    for _ in range(12):
        w.frame(.08)
    assert w.outcome(first['scientific']['trial']['id'])['status'] == 'absent'
    assert not w.actor.procedures.records


def test_second_contact_can_undo_a_condition_actually_supplied_by_the_first():
    w, first = procedure_world(changing_gate=True)
    original = perform_pair(w, first)
    assert original['gate_met_at_selection'] is False
    w.values = [1., 2., 0.]
    w.frame(.05)
    perform_pair(w, choose_mode(w, 'procedure-test'))
    w.values = [1., 2., 0.]
    w.frame(.05)
    supply = choose_mode(w, 'procedure-supply')
    plan = supply['scientific']['trial']
    assert [r['met'] for r in plan['consumer_at_selection']] == [False, False]
    perform_pair(w, supply, undo=True)
    assert w.actor.propose(w.context) is None
    result = next(r for r in w.actor.records['assessments'] if r['id'] == plan['id'] + '.outcome')
    assert result['status'] == 'consumer-condition-failed'
    assert result['support']['first_condition']['value'] == '2.0'
    recheck = result['support']['consumer_recheck']['requirements']
    assert [r['met'] for r in recheck] == [True, False] and recheck[1]['measured'] == '17.0'


def test_existing_consumer_entry_and_same_body_interruption_have_explicit_dispositions():
    w, first = procedure_world()
    plan = perform_pair(w, first)
    axis = w.channels.index(plan['receiver']['source'])
    w.values[axis] = 0.
    w.frame(.05)
    perform_pair(w, choose_mode(w, 'procedure-test'))
    saved = w.actor.checkpoint()
    choice = choose_mode(w, 'procedure-supply')
    sci = choice['scientific']
    assert sci['decision']['output_already_at_entry'] is True
    assert all(r['met'] for r in sci['trial']['consumer_at_selection'])
    w.actor = OnlineIGUS(saved)
    w.actor.continuity_break('same body, recorder interval interrupted')
    for _ in range(12):
        w.frame(.125)
    assert w.actor.procedures.records and w.actor.agenda.questions
    assert w.actor._choose_trial('procedure-supply') is None


@pytest.mark.parametrize('contact', ['no-ordered-acceptance', 'one-sample'])
def test_within_delivery_without_a_measurable_interval_is_censored(contact):
    w, first = procedure_world(within=True)
    w.deliver(first)
    w.frame(.05)
    second = w.actor.propose(w.context)
    w.deliver(second, during=(lambda: w.frame(.02)) if contact == 'one-sample' else None)
    assert w.outcome(first['scientific']['trial']['id'])['status'] == 'missing-window-coverage'
    assert w.actor.propose(w.context) is None  # a fresh ordinary decision frontier must follow the terminal event
    assert not w.actor.procedures.records
