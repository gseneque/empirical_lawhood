# SPDX-License-Identifier: MPL-2.0
"""Evidence bindings and prospective numeric comparisons for the online EL method."""


def witness(record):
    return {key: value for key, value in record.items() if key != 'value'}


def changed_record(before, after):
    for key in sorted(before):
        left = before[key]
        right = after.get(key)
        if (left['available'] and right and right['available'] and left['digest'] != right['digest']
                and left['sequence'] < right['sequence'] and left['kind'] == right['kind']
                and left['scope'] == right['scope'] and all(left['scope'].values())):
            return {'id': key, 'before': witness(left), 'after': witness(right),
                    'predicate': 'exact-observation' if left['kind'] == 'bytes' else 'same-content'}
    return None


def matches_record(distinction, record, scope):
    if not record or not record['available'] or record['scope'] != scope:
        return False
    exemplar = distinction['after']
    if (record['sequence'] < exemplar['sequence'] or record['id'] != exemplar['id']
            or record['kind'] != exemplar['kind'] or record['digest'] != exemplar['digest']):
        return False
    if distinction['predicate'] == 'same-content':
        return True
    return distinction['predicate'] == 'exact-observation' and witness(record) == exemplar


def validate_distinction(distinction, cutoff):
    if distinction is None:
        return
    left, right = distinction['before'], distinction['after']
    if (distinction['predicate'] not in ('exact-observation', 'same-content')
            or not 0 < left['sequence'] < right['sequence'] <= cutoff
            or left['id'] != distinction['id'] or right['id'] != distinction['id']
            or left['digest'] == right['digest'] or left['kind'] != right['kind']
            or left['scope'] != right['scope'] or not all(left['scope'].values())
            or not (left['available'] is True and right['available'] is True)):
        raise ValueError('invalid originating ordinary-record distinction')


def comparison_design(model, current, cutoff, requested_ms):
    receiver = model['valid_outputs'].index(True)
    return {'receiver': current['channel_ids'][receiver], 'receiver_index': receiver,
            'clock_id': current['clock_id'], 'context_id': current['context_id'],
            'start_sequence': current['sequence'], 'cutoff_sequence': cutoff,
            'candidate_model_id': model['id'], 'comparator': 'persistence', 'comparator_rate': '0',
            'scale': model['scale'][receiver], 'loss': 'absolute-normalized-increment-error',
            'tolerance': '0.01', 'tolerance_use': 'local receiver increment',
            'minimum_horizon': str(0.5 * float(model['minimum_horizon'])),
            'maximum_horizon': str(2.0 * float(model['maximum_horizon'])),
            'receiver_rule': 'first strictly later sensory observation after terminal delivery, including missing receiver',
            'dose_rule': 'same measured delivered control and duration', 'requested_duration_ms': requested_ms,
            'eligibility_relative_factor': '0.8'}


def compare_forecasts(design, candidate_rate, observed_rate, elapsed, context_ok):
    scale = float(design['scale'])
    loss = abs((candidate_rate - observed_rate) * elapsed / scale)
    reference = abs((float(design['comparator_rate']) - observed_rate) * elapsed / scale)
    gain = reference - loss
    horizon_ok = float(design['minimum_horizon']) <= elapsed <= float(design['maximum_horizon'])
    eligible = context_ok and horizon_ok
    tolerance = float(design['tolerance'])
    provisional = loss <= max(tolerance, float(design['eligibility_relative_factor']) * reference)
    return {'error': loss, 'persistence_error': reference, 'gain': gain,
            'adequacy': ('within-tolerance' if loss <= tolerance else 'outside-tolerance') if eligible else 'out-of-scope',
            'advantage': ('better' if gain > 0 else 'worse' if gain < 0 else 'tied') if eligible else 'out-of-scope',
            'tolerance': design['tolerance'], 'horizon_admitted': horizon_ok, 'context_admitted': context_ok,
            'observed_horizon': elapsed, 'status': ('passed' if provisional else 'failed') if eligible else 'outside-declared-support'}
