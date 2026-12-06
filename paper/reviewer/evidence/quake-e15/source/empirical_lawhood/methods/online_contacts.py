# SPDX-License-Identifier: MPL-2.0
"""Construct ordinary contacts from measured parent responses and frozen receiver questions."""
from empirical_lawhood.methods.online_receivers import evaluate, expressions, point, scalar_expression, scope


def validate_profile(profile, declarations):
    low, high = profile['held_ms']
    commands = profile['commands']
    alphabet = profile['alphabet']
    if (type(low) is not int or type(high) is not int or not 1 <= low <= high <= 250
            or not set(profile['continuous']) <= {d['id'] for d in declarations}
            or len(commands) > 256 or len({c['id'] for c in commands}) != len(commands)
            or any(not isinstance(c['id'], str) or c['argument'] not in ('literal', 'none') for c in commands)
            or not isinstance(alphabet, str) or not 2 <= len(set(alphabet)) == len(alphabet) <= 128
            or type(profile['maximum_literal']) is not int or not 0 <= profile['maximum_literal'] <= 32):
        raise ValueError('invalid bounded contact profile')


def initial_contacts(declarations):
    neutral = {item['id']: 0 for item in declarations}
    # Four rounds of the channel census. A large categorical vocabulary gets one place per round.
    yield neutral
    choices = [[v for v in decl['values'] if float(v)] for decl in declarations]
    for turn in range(4):
        for decl, values in zip(declarations, choices, strict=True):
            if turn < len(values):
                yield {**neutral, decl['id']: values[turn]}


def sample_match(sample, expr):
    source = expr['source']
    if expr['kind'] == 'collection':
        return any(expr == item['expression'] for item in sample.get('membership_changes', ()))
    if source not in sample['start']['channel_ids']:
        return any(row['source'] == source and evaluate(expr, row['before'], row['after']) is True
                   for row in sample.get('scene_changes', ()))
    i = sample['start']['channel_ids'].index(source)
    return evaluate(expr, sample['start']['values'][i], sample['end']['values'][i]) is True


def parent(sample, expr):
    refs = [point(sample['start']), point(sample['end'])]
    if expr['kind'] == 'collection':
        refs = next(item['origin'] for item in sample['membership_changes'] if item['expression'] == expr)
    elif expr['source'] not in sample['start']['channel_ids']:
        refs = next(row['origin'] for row in sample.get('scene_changes', ()) if row['source'] == expr['source'])
    return {'proposal_id': sample['proposal_id'], 'request_id': sample['request_id'], 'expression': expr,
            'observations': refs, 'receipt_sequence': sample['receipt_event_sequence'],
            'applied_ms': sample['actual_duration_ms'], 'requested_ms': sample['requested_duration_ms']}


def step(sample, duration=None):
    return {'controls': sample['controls'], 'duration_ms': duration or sample['actual_duration_ms']}


def construct(mode, q, samples, current, kinds, controls, profile, ordinal, *, situated=False):
    receiver = q['receiver']
    if mode == 'command':
        available = profile['commands']
        if not available:
            return None
        spec = available[ordinal % len(available)]
        literal = ''
        if spec['argument'] == 'literal':
            # Encode a delivered occurrence index in the inherited alphabet. No supplied utterances.
            index, alphabet = q['latest_occurrence'][-1]['sequence'], profile['alphabet']
            while index and len(literal) < profile['maximum_literal']:
                index, digit = divmod(index, len(alphabet))
                literal = alphabet[digit] + literal
        return receiver, [{'controls': {d['id']: 0 for d in controls}, 'duration_ms': 0,
                           'command': {'id': spec['id'], 'argument': literal}}], []
    if mode == 'observe':
        return receiver, [], []
    term = expressions(receiver)[0]
    local = [s for s in reversed(samples) if scope(s['start']) == scope(current)
             and any(float(v) for v in s['controls'].values())]
    first = next((s for s in local if sample_match(s, term)), None)
    if first is None:
        return None
    if mode == 'parameter':
        varied = dict(first['controls'])
        decl = controls[ordinal % len(controls)]
        key = decl['id']
        if key in profile['continuous']:
            ratio = first['actual_duration_ms'] / first['requested_duration_ms']
            varied[key] = repr((1 if float(varied[key]) >= 0 else -1) * ratio / 2)
        else:
            varied[key] = decl['values'][q['latest_occurrence'][-1]['sequence'] % len(decl['values'])]
        low, high = profile['held_ms']
        duration = min(high, max(low, round(1000 * float(first['elapsed']))))
        return receiver, [{'controls': varied, 'duration_ms': duration}], [parent(first, term)]
    if 'terms' in receiver:
        return None
    for second in local:
        def same_controls(left, right):
            return all(float(left[k]) == float(right[k]) for k in left) if situated else left == right
        if same_controls(first['controls'], second['controls']):
            continue
        union = dict(first['controls'])
        if mode == 'overlay':
            if any(float(value) and float(union[k]) not in (0, float(value)) for k, value in second['controls'].items()):
                continue
            union.update({k: v for k, v in second['controls'].items() if float(v)})
            if same_controls(union, first['controls']) or same_controls(union, second['controls']):
                continue
        other = None
        for j in range(len(kinds)):
            i = (j + ordinal) % len(kinds)
            source = current['channel_ids'][i]
            a, b = second['start']['values'][i], second['end']['values'][i]
            if a is not None and b is not None and float(a) != float(b) and source != term['source']:
                other = scalar_expression(source, kinds[i], a, b)
                if evaluate(other, a, b):
                    break
                other = None
        if other is None:
            other = next((item['expression'] for item in second.get('membership_changes', ())
                          if item['expression']['source'] != term['source']), None)
        if other is None and situated:
            for row in second.get('scene_changes', ()):
                if row['source'] != term['source']:
                    other = scalar_expression(row['source'], {'kind': 'numeric'}, row['before'], row['after'])
                    break
        if other is None:
            continue
        parents = [parent(first, term), parent(second, other)]
        if mode == 'ordered':
            return other, [step(first), step(second)], parents
        duration = min(profile['held_ms'][1], max(profile['held_ms'][0], first['actual_duration_ms'] + second['actual_duration_ms']))
        return {'test': 'together', 'terms': [term, other]}, [{'controls': union, 'duration_ms': duration}], parents
    return None
