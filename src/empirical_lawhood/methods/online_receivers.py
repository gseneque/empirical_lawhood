# SPDX-License-Identifier: MPL-2.0
"""Typed expressions nominated from delivered observations and tested at a later cutoff."""
from collections import Counter
import math

from empirical_lawhood.methods.online_el import _key

QUESTION_SLOTS = 16
DEFERRED_SLOTS = 16
NOMINATION_INTERVAL = 0.10
LEASE_SECONDS = 6.0
DEFERRED_SECONDS = 10.0
MAX_BLIND_SECONDS = 0.20


def point(obs):
    return {k: obs[k] for k in ('sequence', 'source_time', 'clock_id', 'context_id', 'payload_sha256')}


def scope(obs):
    return [obs['clock_id'], obs['context_id']]


def scalar_expression(source, kind, before, after):
    if before is None or after is None:
        return None
    a, b = float(before), float(after)
    rule = kind['kind']
    if rule == 'periodic':
        period = float(kind['period'])
        delta = (b - a + period / 2) % period - period / 2
    else:
        delta = b - a
    expr = {'source': source, 'kind': rule}
    if rule == 'bitset' and a != b:
        changed = int(a) ^ int(b)
        mask = changed & -changed
        return {**expr, 'test': 'bit-enter' if int(b) & mask else 'bit-leave', 'mask': mask}
    if rule == 'categorical' or delta == 0:
        return {**expr, 'test': 'recurs' if delta == 0 else 'becomes', 'value': after}
    if rule == 'periodic':
        expr['period'] = kind['period']
    return {**expr, 'test': 'increases' if delta > 0 else 'decreases'}


def evaluate(expr, before, after):
    """None denotes an unobservable transition, including an incomplete collection."""
    if before is None or after is None:
        return None
    test = expr['test']
    if test in ('member-enters', 'member-leaves'):
        member = expr['member']
        a, b = member in before, member in after
        return (not a and b) if test == 'member-enters' else (a and not b)
    a, b = float(before), float(after)
    if test in ('enters-range', 'leaves-range'):
        lo, hi = map(float, expr['range'])
        return (not lo <= a <= hi and lo <= b <= hi) if test == 'enters-range' else (lo <= a <= hi and not lo <= b <= hi)
    if test in ('bit-enter', 'bit-leave'):
        mask = expr['mask']
        return (not (int(a) & mask) and bool(int(b) & mask)) if test == 'bit-enter' else (bool(int(a) & mask) and not (int(b) & mask))
    if test in ('becomes', 'recurs'):
        value = float(expr['value'])
        return b == value and (a != value if test == 'becomes' else a == value)
    delta = b - a
    if expr['kind'] == 'periodic':
        period = float(expr['period'])
        delta = (delta + period / 2) % period - period / 2
    return delta > 0 if test == 'increases' else delta < 0


def expressions(receiver):
    return receiver.get('terms', [receiver])


def evaluate_frame(expr, frame):
    pair = frame.get(expr['source'])
    return None if pair is None else evaluate(expr, pair[0], pair[1])


class ReceiverAgenda:
    """Sixteen working slots, a bounded waiting list and one source-clock nomination cadence."""

    def __init__(self, saved=None):
        saved = saved or {}
        self.questions = saved.get('questions', {})
        self.waiting = saved.get('waiting', {})
        self.collections = saved.get('collections', {})
        self.ranges = saved.get('ranges', {})
        self.cursor = saved.get('cursor', 0)
        self.offers = saved.get('offers', 0)
        self.next_time = saved.get('next_time')
        self.previous_event = saved.get('previous_event')
        self.counts = Counter(saved.get('counts', {}))
        if len(self.questions) > QUESTION_SLOTS or len(self.waiting) > DEFERRED_SLOTS or set(self.questions) & set(self.waiting):
            raise ValueError('invalid receiver attention census')
        if len(self.collections) > 16 or len(self.ranges) > 128:
            raise ValueError('receiver source census exceeds its bounds')

    def state(self):
        return {'questions': self.questions, 'waiting': self.waiting, 'collections': self.collections,
                'ranges': self.ranges, 'cursor': self.cursor, 'offers': self.offers, 'next_time': self.next_time,
                'previous_event': self.previous_event, 'counts': dict(self.counts)}

    def interrupt(self, record, reason):
        for group in (self.questions, self.waiting):
            for q in group.values():
                self.counts['expired-scope'] += 1
                record('questions', q['id'], 'expired-scope', 'The originating receiver scope ended.',
                       support={'receiver': q['receiver'], 'origin': q['origin'], 'reason': reason})
            group.clear()
        self.collections.clear()
        self.ranges.clear()
        self.previous_event = self.next_time = None

    def frame(self, current, previous, records):
        """Only fresh row projections enter this frame. A null update breaks its own continuity."""
        now = point(current)
        previous_point = point(previous) if previous else None
        frame = {name: (previous['values'][i] if previous else None, current['values'][i], previous_point, now)
                 for i, name in enumerate(current['channel_ids'])}
        for rec in records:
            if rec.get('kind') != 'collection' or rec.get('membership_key') is None:
                continue
            key, column = rec['id'], rec['membership_key']
            rows = rec.get('value')
            members = None
            if rec.get('available', True) and isinstance(rows, list) and all(
                    isinstance(row, list) and len(row) > column and type(row[column]) is int for row in rows):
                members = sorted({row[column] for row in rows})
                if len(members) != len(rows):
                    members = None
            old = self.collections.get(key)
            frontier = rec.get('frontier')
            if old is not None and frontier is not None and frontier == old['point']['frontier'] and members == old['members']:
                continue
            ref = {**now, 'record_digest': rec.get('payload_sha256'), 'frontier': rec.get('frontier')}
            frame[key] = (old['members'] if old else None, members, old['point'] if old else None, ref)
            opportunity = old.get('opportunity') if old and members is not None else None
            if old and old['members'] is not None and members is not None and old['members'] != members:
                opportunity = list(frame[key])
            self.collections[key] = {'members': members, 'point': ref, 'opportunity': opportunity}
        return frame

    def _maintain(self, now, protected, record):
        for key, q in list(self.waiting.items()):
            if now - float(q['queued_at']) >= DEFERRED_SECONDS:
                self.counts['expired-deferred'] += 1
                del self.waiting[key]
                record('questions', key, 'expired-deferred', 'The deferred receiver reached its source-clock deadline.',
                       support={'receiver': q['receiver'], 'origin': q['origin']})
        for key, q in list(self.questions.items()):
            if key != protected and now - float(q['admitted_at']) >= LEASE_SECONDS and (self.waiting or q['trials']):
                del self.questions[key]
                self.counts['expired-active'] += 1
                record('questions', key, 'expired-active', 'The receiver lease ended.',
                       support={'receiver': q['receiver'], 'origin': q['origin'], 'occurrences': q['occurrences']})
        while self.waiting and len(self.questions) < QUESTION_SLOTS:
            q = min(self.waiting.values(), key=lambda item: (item['origin'][-1]['sequence'], item['id']))
            del self.waiting[q['id']]
            self._admit(q, now, record)

    def _admit(self, q, now, record):
        q['admitted_at'] = repr(now)
        self.questions[q['id']] = q
        self.counts['admitted'] += 1
        record('questions', q['id'], 'opened', 'An observed distinction opened a question about recurrence.',
               support={'receiver': q['receiver'], 'origin': q['origin'], 'horizon_seconds': q['horizon']})

    def offer(self, receiver, origin, horizon, current, record):
        now = float(current['source_time'])
        key = 'receiver.' + _key([scope(current), receiver, horizon])
        existing = self.questions.get(key) or self.waiting.get(key)
        if existing:
            existing['occurrences'] += 1
            existing['latest_occurrence'] = origin
            self.counts['coalesced'] += 1
            record('questions', key, 'coalesced', 'Another occurrence matched the retained receiver and horizon.',
                   support={'origin': origin, 'occurrences': existing['occurrences']})
            return
        q = {'id': key, 'receiver': receiver, 'origin': origin, 'scope': scope(current), 'horizon': horizon,
             'latest_occurrence': origin, 'occurrences': 1, 'last_selected': 0, 'trials': 0, 'frequencies': {}}
        if len(self.questions) < QUESTION_SLOTS:
            self._admit(q, now, record)
        else:
            if len(self.waiting) < DEFERRED_SLOTS:
                q['queued_at'] = repr(now)
                self.waiting[key] = q
                reason = 'deferred-capacity'
            else:
                reason = 'waiting-list-full'
            self.counts[reason] += 1
            record('questions', key, reason, 'This receiver could not enter the occupied working slots.',
                   support={'receiver': receiver, 'origin': origin})

    def nominate(self, current, kinds, frame, protected, record):
        now = float(current['source_time'])
        if self.next_time is not None and now < float(self.next_time):
            return
        self.next_time = repr(now + NOMINATION_INTERVAL)
        self._maintain(now, protected, record)
        sources = current['channel_ids'] + sorted(self.collections) + list(getattr(self, 'relative_sources', ()))
        for offset in range(len(sources)):
            index = (self.cursor + offset) % len(sources)
            source = sources[index]
            pair = (self.collections[source].get('opportunity') if source in self.collections else frame.get(source))
            if pair is None and source in getattr(self, 'relative_sources', ()):
                pair = self.relative_sources[source]
            if not pair or pair[2] is None or pair[0] is None or pair[1] is None:
                continue
            a, b, first, last = pair
            span = float(last['source_time']) - float(first['source_time'])
            if not 0 < span <= MAX_BLIND_SECONDS or now - float(last['source_time']) > MAX_BLIND_SECONDS:
                continue
            origin = [first, last]
            if source in self.collections:
                self.collections[source]['opportunity'] = None
                delta = sorted(set(a) ^ set(b))
                if not delta:
                    continue
                member = delta[self.offers % len(delta)]
                expr = {'source': source, 'kind': 'collection', 'test': 'member-enters' if member in b else 'member-leaves',
                        'member': member}
            else:
                kind = kinds[index] if index < len(kinds) else {'kind': 'numeric'}
                expr = scalar_expression(source, kind, a, b)
                older = self.ranges.get(source)
                self.ranges[source] = {'a': a, 'b': b, 'origin': origin}
                if older and kind['kind'] == 'numeric':
                    lo, hi = sorted((older['a'], older['b']), key=float)
                    if float(lo) != float(hi):
                        for test in ('enters-range', 'leaves-range'):
                            alternative = {'source': source, 'kind': 'numeric', 'test': test, 'range': [lo, hi]}
                            if evaluate(alternative, a, b):
                                expr, origin = alternative, older['origin'] + origin
                                break
            self.cursor = (index + 1) % len(sources)
            self.offers += 1
            horizon = repr(min(2., max(0.25, 4 * span)))
            self.offer(expr, origin, horizon, current, record)
            old = self.previous_event
            if old and old['expression']['source'] != source and self.offers % 4 == 0:
                delay = float(last['source_time']) - float(old['origin'][-1]['source_time'])
                if 0 < delay <= 2 and old['origin'][-1]['sequence'] < origin[-1]['sequence']:
                    chain = {'test': 'followed-by', 'terms': [old['expression'], expr]}
                    self.offer(chain, old['origin'] + origin, repr(min(2., max(0.25, 2 * delay))),
                               current, record)
            self.previous_event = {'expression': expr, 'origin': origin}
            break

    def in_scope(self, q, current):
        return q['scope'] == scope(current) and math.isfinite(float(q['horizon']))


def advance_window(trial, current, frame):
    """Assess observed transitions only within the sealed window; censored intervals stay explicit."""
    plan, window = trial['plan'], trial['window']
    receiver = plan['receiver']
    terms = expressions(receiver)
    now = float(current['source_time'])
    if current['sequence'] <= window['start_sequence'] or now <= float(window['start_time']):
        return None
    deadline = float(window['deadline'])
    hits = []
    for i, term in enumerate(terms):
        pair = frame.get(term['source'])
        value = evaluate_frame(term, frame)
        last = float(window['coverage'][i])
        if pair is None:
            if now - last > MAX_BLIND_SECONDS:
                window['missing'] = True
            hits.append(False)
            continue
        if value is None or now - last > MAX_BLIND_SECONDS:
            window['missing'] = True
        window['coverage'][i] = current['source_time']
        hit = value is True and now <= deadline and pair[2]['sequence'] >= window['start_sequence']
        hits.append(hit)
        if value is True and now <= deadline and pair[2]['sequence'] < window['start_sequence']:
            window['missing'] = True
        eligible_witness = receiver['test'] != 'together' and (receiver['test'] != 'followed-by' or i == 0 or window['antecedent'] is not None)
        if hit and eligible_witness and window['witnesses'][i] is None:
            window['witnesses'][i] = [pair[2], pair[3]]
    mode = receiver['test']
    if mode == 'followed-by':
        if window['antecedent'] is not None:
            if hits[1] and current['sequence'] > window['antecedent']['sequence']:
                window['observed'] = True
                if window.get('consequent') is None:
                    window['consequent'] = point(current)
        elif hits[0]:
            window['antecedent'] = point(current)
            deadline = now + float(plan['horizon_seconds'])
            window['deadline'] = repr(deadline)
    elif all(hits):
        window['observed'] = True
        if window.get('joint_witness') is None:
            window['joint_witness'] = point(current)
            if mode == 'together':
                window['witnesses'] = [[frame[t['source']][2], frame[t['source']][3]] for t in terms]
    if now < deadline:
        return None
    if now - deadline > MAX_BLIND_SECONDS or window['missing'] or any(deadline - float(t) > MAX_BLIND_SECONDS for t in window['coverage']):
        return 'missing-window-coverage'
    if mode == 'followed-by' and window['antecedent'] is None:
        return 'antecedent-unobserved'
    return 'occurred' if window['observed'] else 'absent'


def start_window(trial, current):
    qty = len(expressions(trial['plan']['receiver']))
    trial['phase'] = 'observing'
    trial['window'] = {'start_sequence': current['sequence'], 'start_time': current['source_time'],
                       'deadline': repr(float(current['source_time']) + float(trial['plan']['horizon_seconds'])),
                       'coverage': [current['source_time']] * qty, 'missing': False, 'observed': False,
                       'witnesses': [None] * qty, 'antecedent': None}
