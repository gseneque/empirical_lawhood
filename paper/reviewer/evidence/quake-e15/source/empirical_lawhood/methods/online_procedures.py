# SPDX-License-Identifier: MPL-2.0
"""Bounded experience of measured pairs and independently witnessed consumer contacts."""
from hashlib import sha256
import json
import math

from empirical_lawhood.methods.online_contacts import parent, sample_match, step
from empirical_lawhood.methods.online_el import _canonical
from empirical_lawhood.methods.online_receivers import point, scope

AFTER = 'after-terminal'
DURING = 'accepted-until-terminal'
STAGE_WINDOW = 1.25
PROCEDURE_LIMIT = 12
HISTORY_LIMIT = 256
RECENT_USES = 4


def identity(kind, definition):
    raw = json.dumps(_canonical(definition), sort_keys=True, separators=(',', ':')).encode()
    return kind + '.' + sha256(raw).hexdigest()


def exposure(mode, receiver, horizon, body, steps, phase, gate=None, consumer=None):
    return identity('exposure', [mode, receiver, horizon, body, steps, phase, gate, consumer])


class WindowHistory:
    """Freeze the comparator at selection, then match its cell on realized delivery."""

    def __init__(self, cells):
        self.cells = cells
        if len(cells) > HISTORY_LIMIT or any(k != identity('delivery', [v['exposure'], v['delivery']]) for k, v in cells.items()):
            raise ValueError('invalid retained receiver history')

    def prior(self, exposure_key):
        return {k: [v['occurred'], v['absent']] for k, v in self.cells.items()
                if v['exposure'] == exposure_key and v['occurred'] + v['absent']}

    def record(self, key, delivery, status, trial_id, sequence):
        index = identity('delivery', [key, delivery])
        evicted = None
        if index not in self.cells:
            local = [k for k, v in self.cells.items() if v['exposure'] == key]
            victims = local if len(local) >= 8 else self.cells if len(self.cells) == HISTORY_LIMIT else ()
            if victims:
                evicted = min(victims, key=lambda k: (self.cells[k]['last_sequence'], k))
                del self.cells[evicted]
        cell = self.cells.setdefault(index, {'exposure': key, 'delivery': delivery, 'occurred': 0, 'absent': 0,
                                            'censored': {}, 'last_trial': None, 'last_sequence': 0})
        if status in ('occurred', 'absent'):
            cell[status] += 1
        else:
            cell['censored'][status] = cell['censored'].get(status, 0) + 1
        cell.update(last_trial=trial_id, last_sequence=sequence)
        return index, evicted


def pair_definition(plan, trial):
    """The originating pair, including native facts and the observed output, is immutable."""
    return {'revision': 1, 'original_trial': plan['id'], 'origin_scope': plan['scope'],
            'origin_question': plan['question_id'], 'origin': plan['origin'], 'latest_occurrence': plan['latest_occurrence'],
            'selection': plan['start'], 'cutoff': plan['cutoff_sequence'], 'original_baseline': plan['second_stage_rule']['baseline'],
            'gate_met_at_selection': plan['gate_met_at_selection'],
            'steps': plan['steps'], 'parents': plan['parents'], 'gate': plan['second_stage_rule']['predicate'],
            'maximum_stage_seconds': plan['second_stage_rule']['maximum_elapsed_from_first_decision'],
            'receiver': plan['receiver'], 'horizon': plan['horizon_seconds'], 'observation_phase': plan['observation_phase'],
            'window_rule': plan['window_rule'], 'sampling_gap_limit_seconds': plan['sampling_gap_limit_seconds'],
            'entry_rule': 'fresh question for the gate in the current clock and body, with observable gate and output',
            'stop_rule': 'end on lost scope, failed gate, missed deadline, unconfirmed delivery or inadequate coverage',
            'original_requests': trial['requests'][:2], 'original_receipts': trial['receipts'][:2],
            'first_recheck': trial['first_recheck'], 'spacing': trial['spacing'], 'output': trial['output']}


def verify_consumer(c, definition):
    entry = c['definition']
    if (c['id'] != identity('consumer', entry) or entry['question_id'] == definition['origin_question']
            or entry['receiver'] in (definition['gate'], definition['receiver']) or 'terms' in entry['receiver']
            or entry['parent']['request_id'] in {p['request_id'] for p in definition['parents']}
            or entry['parent']['expression'] != entry['receiver'] or not entry['requirements']
            or entry['requirements'][0]['term'] != definition['receiver'] or len(entry['requirements']) > 2
            or (len(entry['requirements']) == 2 and entry['requirements'][1]['term'] != definition['gate'])):
        raise ValueError('consumer identity, requirements or leaf dependencies differ from the sealed procedure')
    for req in entry['requirements']:
        if 'interval' in req:
            low, high = map(float, req['interval'])
            bracket = req['bracket']
            if (not all(map(math.isfinite, (low, high))) or not low < 0 < high or len(bracket) != 2
                    or len({p['request_id'] for p in bracket}) != 2
                    or any(p['request_id'] in {r['request_id'] for r in definition['parents']}
                           or p['window_evidence']['receiver'] != entry['receiver']
                           or p['window_evidence']['horizon'] != entry['horizon']
                           or p['window_evidence']['status'] != 'occurred' for p in bracket)):
                raise ValueError('range requires two independent, measured downstream windows')


class ProcedureMemory:
    def __init__(self, records):
        self.records = records
        if len(records) > PROCEDURE_LIMIT:
            raise ValueError('retained procedures exceed their bound')
        for key, record in records.items():
            d = record['definition']
            if (key != identity('procedure', d) or len(d['steps']) != 2 or len(d['parents']) != 2
                    or len(set(d['original_requests'])) != 2 or len(d['original_receipts']) != 2
                    or len({p['request_id'] for p in d['parents']}) != 2 or d['observation_phase'] not in (AFTER, DURING)
                    or len(record['recent']) > RECENT_USES):
                raise ValueError('invalid measured pair or changed procedure identity')
            proof = record['tested_output']
            if proof and (proof['id'] != identity('measurement', {k: v for k, v in proof.items() if k != 'id'})
                          or proof['status'] != 'occurred' or len(proof['deliveries']) != 2):
                raise ValueError('invalid retained prospective measurement')

    def retain(self, definition, sequence):
        key = identity('procedure', definition)
        evicted = None
        if key not in self.records:
            if len(self.records) == PROCEDURE_LIMIT:
                evicted = min(self.records, key=lambda k: (self.records[k]['last_selected'], self.records[k]['formed'], k))
                del self.records[evicted]
            self.records[key] = {'definition': definition, 'formed': sequence, 'last_selected': 0,
                                 'tally': {}, 'recent': [], 'tested_output': None}
        return key, evicted

    def assessed(self, key, role, result):
        record = self.records[key]
        label = role + '/' + result['status']
        record['tally'][label] = record['tally'].get(label, 0) + 1
        record['recent'] = (record['recent'] + [{'role': role, **result}])[-RECENT_USES:]
        if role == 'retest' and result['status'] == 'occurred':
            record['tested_output'] = {'id': identity('measurement', result), **result}

    def projected(self):
        rows = []
        for key, record in self.records.items():
            d = record['definition']
            rows.append({'id': key, 'status': 'prospectively-witnessed' if record['tested_output'] else 'candidate',
                         'summary': 'A measured pair retained for prospective testing and possible condition supply.',
                         'source_input_sequence': record['formed'], 'support': {'original_trial': d['original_trial'],
                         'phase': d['observation_phase'], 'receiver': d['receiver'], 'outcomes': record['tally'],
                         'last_trial': record['recent'][-1]['trial_id'] if record['recent'] else None}})
        return rows


def entry_matches(requirement, measured):
    if measured is None:
        return None
    if 'interval' not in requirement:
        return measured == requirement['value']
    centre = float(requirement['value'])
    delta = float(measured) - centre
    if 'period' in requirement:
        period = float(requirement['period'])
        delta = (delta + period / 2) % period - period / 2
    low, high = map(float, requirement['interval'])
    return low <= delta <= high


def sample_entry(sample, term):
    if term['kind'] == 'collection':
        for item in sample.get('membership_changes', ()):
            expr = item['expression']
            if expr['source'] == term['source'] and expr['member'] == term['member']:
                return ([term['member']] if expr['test'] == 'member-leaves' else []), item['origin'][0]
        return None, None
    start = sample['start']
    if term['source'] not in start['channel_ids']:
        for row in sample.get('scene_changes', ()):
            if row['source'] == term['source']:
                return row['before'], row['origin'][0]
        return None, None
    return start['values'][start['channel_ids'].index(term['source'])], point(start)


def choose_consumer(record, questions, samples, current, value, *, continuous=()):
    """A distinct question tests a measured leaf at its witnessed entry coordinates."""
    d, proof = record['definition'], record['tested_output']
    if not proof or proof['scope'] != scope(current):
        return None
    output, gate = d['receiver'], d['gate']
    original = {p['request_id'] for p in d['parents']}
    leaves = {True: [], False: []}
    for sample in reversed(samples):
        if (scope(sample['start']) != scope(current) or sample['request_id'] in original
                or not any(float(v) for v in sample['controls'].values())):
            continue
        entry, origin = sample_entry(sample, output)
        if entry is None or entry != proof['output']['value']:
            continue
        requirements = [{'term': output, 'value': entry, 'origin': origin, 'role': 'pair-output-at-use'}]
        gate_value, gate_origin = sample_entry(sample, gate)
        joint = gate_value is not None and gate_value == proof['gate_value']
        if joint:
            requirements.append({'term': gate, 'value': gate_value, 'origin': gate_origin, 'role': 'also-required-at-use'})
        if all(value(r['term']) is not None for r in requirements):
            leaves[joint].append((sample, requirements))
    ordered = sorted(questions, key=lambda q: (q['last_selected'], q['origin'][-1]['sequence'], q['id']))
    def bind(q, sample, requirements):
        term = q['receiver']
        leaf = {'question_id': q['id'], 'origin': q['origin'], 'latest_occurrence': q['latest_occurrence'],
                'scope': q['scope'], 'receiver': term, 'horizon': q['horizon'], 'observation_phase': AFTER,
                'step': step(sample), 'parent': (window_parent(sample, term) if 'interval' in requirements[0] else parent(sample, term)),
                'requirements': requirements,
                'maximum_witness_age_seconds': repr(STAGE_WINDOW), 'comparison': 'same procedure, scope, operands, dose and spacing'}
        c = {'id': identity('consumer', leaf), 'definition': leaf}
        verify_consumer(c, d)
        return c

    eligible = [q for q in ordered if q['scope'] == scope(current) and q['id'] != d['origin_question']
                and 'terms' not in q['receiver'] and q['receiver'] not in (output, gate)]
    for group in (leaves[True], leaves[False]):
        for q in eligible:
            term = q['receiver']
            for sample, requirements in group:
                if sample_match(sample, term):
                    return bind(q, sample, requirements)
    if output['source'] not in continuous or value(output) is None or proof['output']['value'] is None:
        return None
    target = proof['output']['value']
    period = continuous[output['source']]
    for q in eligible:
        groups = {}
        for sample in samples:
            outcome = sample.get('window_evidence')
            if (not outcome or outcome['phase'] != AFTER or outcome['status'] not in ('occurred', 'absent')
                    or outcome['receiver'] != q['receiver'] or outcome['horizon'] != q['horizon']
                    or sample['request_id'] in original or scope(sample['start']) != scope(current)
                    or not any(map(float, sample['controls'].values()))):
                continue
            raw, origin = sample_entry(sample, output)
            if raw is None:
                continue
            delta = float(raw) - float(target)
            if period:
                delta = (delta + period / 2) % period - period / 2
            key = (tuple(sorted(sample['controls'].items())), sample['requested_duration_ms'], sample['actual_duration_ms'])
            groups.setdefault(key, []).append((delta, sample, origin, raw))
        candidates = []
        for rows in groups.values():
            positive = [r for r in rows if r[1]['window_evidence']['status'] == 'occurred']
            left = max((r for r in positive if r[0] < 0), key=lambda r: r[0], default=None)
            right = min((r for r in positive if r[0] > 0), key=lambda r: r[0], default=None)
            if not left or not right or (period and right[0] - left[0] >= period / 2):
                continue
            if any(left[0] <= r[0] <= right[0] and r[1]['window_evidence']['status'] == 'absent' for r in rows):
                continue
            candidates.append((right[0]-left[0], left, right))
        if candidates:
            _, left, right = min(candidates, key=lambda c: (c[0], c[1][1]['end']['sequence'], c[2][1]['end']['sequence']))
            req = {'term': output, 'value': target, 'origin': proof['output']['witness'][-1], 'role': 'pair-output-at-use',
                   'interval': [repr(left[0]), repr(right[0])], 'bracket_values': [left[3], right[3]],
                   'bracket': [window_parent(r[1], q['receiver']) for r in (left, right)]}
            if period:
                req['period'] = repr(period)
            return bind(q, left[1], [req])
    return None


def window_parent(sample, term):
    return {'proposal_id': sample['proposal_id'], 'request_id': sample['request_id'], 'expression': term,
            'observations': [point(sample['start']), point(sample['end'])],
            'receipt_sequence': sample['receipt_event_sequence'], 'applied_ms': sample['actual_duration_ms'],
            'requested_ms': sample['requested_duration_ms'], 'window_evidence': sample['window_evidence']}
