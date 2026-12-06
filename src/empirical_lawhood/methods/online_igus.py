# SPDX-License-Identifier: MPL-2.0
"""The exploratory participant with observation-origin questions and constructed contacts."""
from copy import deepcopy
from decimal import Decimal

from empirical_lawhood.methods.online_contacts import construct, initial_contacts, validate_profile
from empirical_lawhood.methods.online_el import OnlineELOrganization, _canonical, _question_identity
from empirical_lawhood.methods.online_procedures import (
    AFTER, DURING, STAGE_WINDOW, ProcedureMemory, WindowHistory, choose_consumer, entry_matches, exposure, pair_definition, verify_consumer,
)
from empirical_lawhood.methods.online_receivers import (
    DEFERRED_SECONDS, MAX_BLIND_SECONDS, ReceiverAgenda, advance_window, evaluate, expressions, point, scope, start_window,
)

SCHEMA = 'el.online-organization.v5'
MODES = ('overlay', 'ordered', 'parameter', 'command', 'procedure-test', 'procedure-supply')
PAIR_MODES = ('ordered', 'procedure-test', 'procedure-supply', 'component-pair')


class OnlineIGUS(OnlineELOrganization):
    schema = SCHEMA
    proposal_schema = 'el.online-inquiry-proposal.v5'
    view_schema = 'el.online-inquiry-view.v5'
    view_version = 5
    question_limit = 16
    defer_unavailable_records = True

    def __init__(self, state=None):
        self.question_recorder = None
        super().__init__(state)
        saved = deepcopy((state or {}).get('receiver_engine', {}))
        self.agenda = ReceiverAgenda(saved.get('agenda'))
        self.numeric_waiting = saved.get('numeric_waiting', {})
        self.attention = saved.get('attention', 0)
        self.service = saved.get('service', 0)
        self.next_mode = saved.get('next_mode', 0)
        self.mode_uses = saved.get('mode_uses', {})
        self.profile = saved.get('profile')
        self.trial = saved.get('trial')
        self.history = WindowHistory(saved.get('history', {}))
        self.procedures = ProcedureMemory(saved.get('procedures', {}))
        self.decision_after_sequence = saved.get('decision_after_sequence', 0)
        self.contact_collections = saved.get('contact_collections', {})
        if len(self.numeric_waiting) > 16 or len(self.work_questions) > self.question_limit:
            raise ValueError('numeric attention exceeds its bounded slots')
        if self.profile is not None:
            validate_profile(self.profile, self.controls)
        if self.trial:
            plan = self.trial['plan']
            consumer = plan.get('consumer')
            if (len(plan['steps']) > 3 or self.trial['stage'] not in range(max(1, len(plan['steps'])))
                    or len(self.trial['receipts']) > len(self.trial['requests']) or len(self.trial['requests']) > len(plan['steps'])
                    or self.trial['phase'] not in ('selected', 'awaiting-receipt', 'awaiting-observation', 'awaiting-second', 'awaiting-consumer', 'observing')
                    or not self._has_trial_question(plan) or self.pending):
                raise ValueError('invalid pending receiver trial or contact closure')
            if plan.get('procedure_id'):
                record = self.procedures.records[plan['procedure_id']]
                definition = record['definition']
                if (plan['steps'][:2] != definition['steps'] or plan['parents'] != definition['parents']
                        or plan['receiver'] != definition['receiver'] or plan['observation_phase'] != definition['observation_phase']
                        or plan['second_stage_rule']['predicate'] != definition['gate']):
                    raise ValueError('restored trial changed its retained procedure')
                if consumer:
                    verify_consumer(consumer, definition)
                    if plan['steps'][2:] != [consumer['definition']['step']] or plan['consumer_proof'] != record['tested_output']:
                        raise ValueError('restored supply changed its consumer or tested evidence')
            if (bool(consumer) != (plan['mode'] == 'procedure-supply')
                    or (self.trial['phase'] == 'awaiting-consumer' or self.trial['stage'] == 2)
                    and (not consumer or self.trial.get('supplier_assessed') != 'occurred' or not self.trial.get('supplier_output'))):
                raise ValueError('third stage lacks a confirmed supplier and a frozen consumer')

    def _has_trial_question(self, plan):
        return plan['question_id'] in self.agenda.questions

    def checkpoint_fields(self):
        return {**super().checkpoint_fields(), 'receiver_engine': {'agenda': self.agenda.state(),
            'numeric_waiting': self.numeric_waiting, 'attention': self.attention, 'service': self.service,
            'next_mode': self.next_mode, 'mode_uses': self.mode_uses, 'profile': self.profile,
            'trial': self.trial, 'contact_collections': self.contact_collections,
            'history': self.history.cells, 'procedures': self.procedures.records, 'decision_after_sequence': self.decision_after_sequence}}

    def projection(self):
        view = super().projection()
        view['receiver_counts'] = dict(self.agenda.counts)
        view['procedures'] = self.procedures.projected()
        return view

    def _record(self, group, identity, status, summary, **extra):
        if group == 'questions' and self.question_recorder is not None:
            self.question_recorder(_canonical({'id': identity, 'status': status, 'source_input_sequence': self.last_input_sequence,
                                               'summary': summary, **extra}))
        if status != 'coalesced':
            return super()._record(group, identity, status, summary, **extra)

    def _candidate_controls(self):
        return list(initial_contacts(self.controls))

    def _receiver_order(self, indices):
        n = len(self.channel_ids)
        result = sorted(indices, key=lambda i: (i - self.attention) % n)
        if result:
            self.attention = (result[0] + 1) % n
        return result

    def _open_question(self, controls, receiver, reason, *, family=0, source_sequence=None, origin=None, record_distinction=None):
        q = super()._open_question(controls, receiver, reason, family=family, source_sequence=source_sequence,
                                   origin=origin, record_distinction=record_distinction)
        if q is not None:
            q.setdefault('admitted_at', self.current['source_time'])
            return q
        if origin is None:
            origin = {'sequence': source_sequence or self.last_input_sequence, 'source_sha256': self.last_input_sha256,
                      'scope': {k: self.current[k] for k in ('clock_id', 'context_id')}}
        key = _question_identity(controls, receiver, family, origin, record_distinction)
        if key in self.numeric_waiting:
            self.numeric_waiting[key]['occurrences'] += 1
        elif len(self.numeric_waiting) < 16:
            self.numeric_waiting[key] = {'controls': controls, 'receiver': receiver, 'reason': reason, 'family': family,
                'origin': origin, 'record_distinction': record_distinction, 'queued_at': self.current['source_time'],
                'occurrences': 1}
        else:
            self._defer('numeric-waiting-full', key, origin=origin)
        return None

    def _service_numeric_queue(self):
        now = float(self.current['source_time'])
        for key, q in list(self.numeric_waiting.items()):
            if now - float(q['queued_at']) >= DEFERRED_SECONDS:
                del self.numeric_waiting[key]
                self._defer('numeric-deferred-expired', key, occurrences=q['occurrences'])
        if not self.numeric_waiting:
            return
        if len(self.work_questions) >= self.question_limit:
            eligible = [q for q in self.work_questions.values() if q['status'] != 'open'
                        or now - float(q['admitted_at']) >= 6]
            if not eligible:
                return
            victim = min(eligible, key=lambda q: (q['source_input_sequence'], q['id']))
            del self.work_questions[victim['id']]
            self._record('questions', victim['id'], 'expired-active', 'A serviced numeric question yielded its slot to waiting work.')
        key, q = min(self.numeric_waiting.items(), key=lambda kv: (kv[1]['origin']['sequence'], kv[0]))
        del self.numeric_waiting[key]
        self._open_question(**{k: q[k] for k in ('controls', 'receiver', 'reason', 'family', 'origin', 'record_distinction')})

    def consume(self, event):
        transitions = self.transitions
        super().consume(event)
        if not event.get('sensory'):
            return
        cur = self.current
        frame = self.agenda.frame(cur, self.previous, event.get('ordinary_records', []))
        if self.transitions > transitions:
            self.samples[-1]['membership_changes'] = self._membership_changes(self.contact_collections, cur)
            self.contact_collections = {}
        if self.trial:
            self._observe_trial(cur, frame)
        protected = self.trial['plan']['question_id'] if self.trial else None
        self.agenda.nominate(cur, self.channel_kinds, frame, protected, self._record)

    @staticmethod
    def _spec(t):
        if t['stage'] == 2:
            c = t['plan']['consumer']['definition']
            return {'receiver': c['receiver'], 'horizon_seconds': c['horizon']}
        return t['plan']

    def _open_window(self, t, cur):
        view = {'plan': self._spec(t)}
        start_window(view, cur)
        t['window'] = view['window']
        for term in expressions(view['plan']['receiver']):
            if self._value(term, cur) is None:
                t['window']['missing'] = True

    def _track_window(self, t, cur, frame):
        spec = self._spec(t)
        w = t['window']
        observed = w['observed']
        result = advance_window({'plan': spec, 'window': w}, cur, frame)
        if not observed and w['observed'] and t['stage'] == 1:
            t['output'] = {'witness': w['witnesses'][0], 'value': self._baseline(spec['receiver'])}
        return result

    def _observe_trial(self, cur, frame):
        t = self.trial
        if t['phase'] == 'awaiting-receipt' and t.get('accepted_at') is not None and cur['sequence'] > t['accepted_at']:
            if 'window' not in t:
                self._open_window(t, cur)
                t['delivery_samples'] = 0
                t['observed_sources'] = {}
            if 'provisional' not in t:
                t['delivery_samples'] += 1
                t['last_delivery_sample'] = point(cur)
                for term in expressions(self._spec(t)['receiver']):
                    pair = frame.get(term['source'])
                    if (pair and pair[2] and pair[2]['sequence'] >= t['window']['start_sequence']
                            and pair[0] is not None and pair[1] is not None
                            and float(pair[2]['source_time']) < float(pair[3]['source_time']) <= float(t['window']['deadline'])):
                        t['observed_sources'][term['source']] = True
                verdict = self._track_window(t, cur, frame)
                if verdict:
                    t['provisional'] = verdict
            return
        if t['phase'] == 'awaiting-observation' and cur['sequence'] > t['receipts'][-1]['event_sequence']:
            if t['plan']['mode'] in PAIR_MODES and t['stage'] == 0:
                t['phase'] = 'awaiting-second'
            else:
                self._open_window(t, cur)
                t['phase'] = 'observing'
        if t['phase'] == 'awaiting-second' and float(cur['source_time']) > float(t['stage_deadline']):
            self._finish('second-stage-expired')
        elif t['phase'] == 'awaiting-consumer' and float(cur['source_time']) > float(t['consumer_deadline']):
            self._finish('consumer-witness-expired')
        elif t['phase'] == 'observing':
            verdict = self._track_window(t, cur, frame)
            if verdict:
                self._finish(verdict)

    def _membership_changes(self, before_collections, cur):
        changes = []
        for key, before in before_collections.items():
            after = self.agenda.collections.get(key)
            if (not after or after['members'] is None or before['members'] is None
                    or float(cur['source_time']) - float(after['point']['source_time']) > MAX_BLIND_SECONDS
                    or after['point']['sequence'] <= before['point']['sequence']):
                continue
            members = sorted(set(before['members']) ^ set(after['members']))
            for member in members[:4]:
                expr = {'source': key, 'kind': 'collection', 'member': member,
                        'test': 'member-enters' if member in after['members'] else 'member-leaves'}
                changes.append({'expression': expr, 'origin': [before['point'], after['point']]})
        return changes

    def _value(self, term, observation):
        source = term['source']
        if term['kind'] == 'collection':
            item = self.agenda.collections.get(source)
            if item and float(observation['source_time']) - float(item['point']['source_time']) <= MAX_BLIND_SECONDS:
                return item['members']
            return None
        if source in self.channel_ids:
            return observation['values'][self.channel_ids.index(source)]
        pair = getattr(self.agenda, 'relative_sources', {}).get(source)
        if pair and 0 <= float(observation['source_time']) - float(pair[3]['source_time']) <= MAX_BLIND_SECONDS:
            return pair[1]
        return None

    def _assess(self, t, status, reason, *, consumer=False, supplier=False):
        plan = t['plan']
        c = plan['consumer']['definition'] if consumer else None
        key = plan['consumer_exposure'] if consumer else plan['exposure_key']
        priors = plan['consumer_histories'] if consumer else plan['history_by_delivery']
        receipts = t['receipts']
        doses = [r.get('applied_duration_ms') for r in receipts]
        span = t.get('supplier_sample_span') if consumer else t.get('sample_span')
        delivery = [doses, t.get('spacing'), span]
        if consumer:
            delivery.append(t.get('consumer_spacing'))
        index, evicted = self.history.record(key, delivery, status, plan['id'], self.last_input_sequence)
        if evicted:
            self.agenda.counts['frequency-cell-evicted'] += 1
        history = priors.get(index, [0, 0])
        yes, no = history
        timed = plan['mode'] not in PAIR_MODES or (t.get('spacing') and (not consumer or t.get('consumer_spacing')))
        prior = repr(yes / (yes + no)) if yes + no and timed else None
        matched = status in ('occurred', 'absent')
        actual = int(status == 'occurred')
        error = (1 - actual) ** 2 if matched else None
        gain = (float(prior) - actual) ** 2 - error if matched and prior is not None else None
        advantage = ('unevaluable' if not matched else 'no-comparator' if gain is None else
                     'better' if gain > 0 else 'worse' if gain < 0 else 'tied')
        self.agenda.counts[('supplier/' if supplier else '') + status] += 1
        requests = list(t['requests'])
        support = {'mode': plan['mode'], 'reason': reason or status, 'receiver': c['receiver'] if c else plan['receiver'],
                   'scope': plan['scope'], 'cutoff_sequence': plan['cutoff_sequence'], 'window': t.get('window'),
                   'observation_phase': AFTER if c else plan['observation_phase'], 'acceptance_sequence': t.get('accepted_at'),
                   'sample_span': span, 'provisional_verdict': t.get('provisional'),
                   'native_deliveries': list(receipts), 'measured_spacing': t.get('spacing'),
                   'selected_steps': len(plan['steps']), 'stages_contacted': len(requests),
                   'first_condition': t.get('first_recheck'), 'gate_met_at_selection': plan.get('gate_met_at_selection'),
                   'historical_frequency': prior, 'history_counts': history, 'applied_ms': doses}
        if c:
            support.update(consumer_recheck=t.get('consumer_recheck'), consumer_spacing=t.get('consumer_spacing'),
                           at_selection=plan['consumer_at_selection'], supplied_witness=t.get('supplier_output'))
            if t['stage'] < 2:
                support['window'] = None
        self._record('assessments', plan['id'] + ('.supplier' if supplier else '.outcome'), status,
            'The sealed procedure output was assessed.' if supplier else 'The sealed inquiry reached its recorded disposition.',
            proposal_id=t['proposal_id'], question_id=c['question_id'] if c else plan['question_id'], trial_id=plan['id'],
            operation_id=plan.get('procedure_id'), consumer_id=plan['consumer']['id'] if plan.get('consumer') else None,
            related_requests=requests, request_id=requests[-1] if requests else None,
            adequacy=('within-tolerance' if actual else 'outside-tolerance') if matched else 'unevaluable',
            advantage=advantage, gain=gain, error=error, support=support)

    def _finish(self, status, reason=None):
        t = self.trial
        p = t['plan']
        has_consumer = p.get('consumer') is not None
        if not t.get('supplier_assessed'):
            if p['mode'] in PAIR_MODES and status == 'occurred' and not t.get('spacing'):
                status = 'unmeasured-spacing'
            self._assess(t, status, reason, supplier=has_consumer)
            if p['mode'] == 'ordered' and status == 'occurred':
                key, evicted = self.procedures.retain(pair_definition(p, t), self.last_input_sequence)
                self.agenda.counts['procedure-retained'] += 1
                self._record('prerequisites', p['id'] + '.retained', 'candidate', 'This witnessed pair can be selected again.',
                             operation_id=key, trial_id=p['id'], related_requests=list(t['requests']), support={'evicted': evicted})
            if p.get('procedure_id'):
                self.procedures.assessed(p['procedure_id'], 'supplier' if has_consumer else 'retest',
                    {'trial_id': p['id'], 'status': status, 'scope': p['scope'], 'continuity': self.breaks, 'output': t.get('output'),
                     'gate_value': (t.get('first_recheck') or {}).get('value'), 'requests': list(t['requests']),
                     'gate_observation': (t.get('first_recheck') or {}).get('observation'), 'spacing': t.get('spacing'),
                     'deliveries': [{k: r.get(k) for k in ('request_id', 'event_sequence', 'applied_duration_ms')} for r in t['receipts']],
                     'sequence': self.last_input_sequence})
            if has_consumer:
                t['supplier_assessed'] = status
                if status == 'occurred':
                    t['supplier_output'] = t['output']
                    t['supplier_sample_span'] = t.get('sample_span')
                    when = Decimal(t['output']['witness'][-1]['source_time'])
                    t['consumer_deadline'] = str(when + Decimal(p['consumer']['definition']['maximum_witness_age_seconds']))
                    t['phase'] = 'awaiting-consumer'
                    return
                reason, status = status, 'consumer-not-reached'
        if has_consumer:
            if t['stage'] == 2 and status in ('occurred', 'absent') and not t.get('consumer_spacing'):
                status = 'unmeasured-consumer-spacing'
            self._assess(t, status, reason, consumer=True)
            self.procedures.assessed(p['procedure_id'], 'consumer', {'trial_id': p['id'], 'status': status,
                'consumer_id': p['consumer']['id'], 'requests': list(t['requests']), 'sequence': self.last_input_sequence})
        self.trial = None
        if self.active_work:
            self.active_work['status'] = status

    def continuity_break(self, reason):
        if self.trial:
            self._finish('interrupted', str(reason))
        self.agenda.interrupt(self._record, str(reason))
        for key in self.numeric_waiting:
            self._defer('numeric-deferred-scope-ended', key)
        self.numeric_waiting.clear()
        self.contact_collections = {}
        super().continuity_break(reason)

    def close_window(self, reason):
        if self.trial:
            self._finish('unresolved-at-close', reason)
        super().close_window(reason)

    @property
    def construction_samples(self):
        return self.samples

    def _consumer(self, record, questions):
        return choose_consumer(record, questions, self.construction_samples, self.current, self._baseline)

    def _construct(self, mode, question, ordinal):
        return construct(mode, question, self.construction_samples, self.current, self.channel_kinds,
                         self.controls, self.profile, ordinal)

    def _choose_trial(self, mode):
        qs = sorted(self.agenda.questions.values(), key=lambda q: (q['last_selected'], q['origin'][-1]['sequence'], q['id']))
        if mode in ('procedure-test', 'procedure-supply'):
            records = self.procedures.records
            def order(key):
                record = records[key]
                proof = record['tested_output']
                already = bool(proof and self._baseline(record['definition']['receiver']) == proof['output']['value'])
                return (already if mode == 'procedure-supply' else False, record['last_selected'], record['formed'], key)
            for key in sorted(records, key=order):
                record = records[key]
                d = record['definition']
                q = next((q for q in qs if q['receiver'] == d['gate'] and self.agenda.in_scope(q, self.current)), None)
                if q is None or self._baseline(d['gate']) is None or self._baseline(d['receiver']) is None:
                    continue
                consumer = None
                if mode == 'procedure-supply':
                    if not record['tested_output'] or record['tested_output']['continuity'] != self.breaks:
                        continue
                    consumer = self._consumer(record, qs)
                    if consumer is None:
                        continue
                record['last_selected'] = self.last_input_sequence
                return self._seal_trial(mode, q, d['receiver'], d['steps'], d['parents'], d['horizon'], d['observation_phase'],
                                        procedure_id=key, consumer=consumer)
            return None
        ordinal = self.mode_uses.get(mode, 0)
        for q in qs:
            if not self.agenda.in_scope(q, self.current):
                continue
            design = self._construct(mode, q, ordinal)
            if design is None:
                continue
            receiver, steps, parents = design
            phase = DURING if (mode in ('ordered', 'parameter', 'overlay') and ordinal % 2
                               and receiver['test'] != 'followed-by') else AFTER
            return self._seal_trial(mode, q, receiver, steps, parents, q['horizon'], phase)
        return None

    def _seal_trial(self, mode, q, receiver, steps, parents, horizon, phase, *, procedure_id=None, consumer=None,
                    component_comparison=None):
        self.serial += 1
        self.mode_uses[mode] = self.mode_uses.get(mode, 0) + 1
        q['last_selected'], q['trials'] = self.serial, q['trials'] + 1
        rule = None
        gate_met = None
        if mode in PAIR_MODES:
            gate = parents[0]['expression']
            baseline = self._baseline(gate)
            rule = {'predicate': gate, 'baseline': baseline, 'maximum_elapsed_from_first_decision': repr(STAGE_WINDOW)}
            gate_met = evaluate(gate, baseline, baseline)
        key = exposure('ordered' if rule else mode, receiver, horizon, q['scope'], steps, phase, rule)
        plan = {'id': f'trial.{self.serial}', 'mode': mode, 'question_id': q['id'],
                'receiver': receiver, 'origin': q['origin'], 'latest_occurrence': q['latest_occurrence'],
                'scope': q['scope'], 'cutoff_sequence': self.last_input_sequence, 'start': point(self.current),
                'horizon_seconds': horizon, 'sampling_gap_limit_seconds': repr(MAX_BLIND_SECONDS),
                'observation_phase': phase, 'window_rule': ('transitions strictly after ordered acceptance and before terminal receipt, '
                    'from the first fresh sample to the last or the source-clock horizon, whichever comes first'
                    if phase == DURING else 'fresh transitions through the inclusive source-clock deadline, starting at selection for '
                    'a passive window or the first later sample after terminal delivery'),
                'forecast_probability': '1', 'loss': 'Brier', 'tolerance': '0', 'exposure_key': key,
                'history_by_delivery': self.history.prior(key), 'comparison_rule': 'prior complete windows matched on receiver, '
                    'scope, horizon, phase, operands, gate, realized doses, within-delivery span and ordered spacing',
                'steps': list(steps), 'parents': parents, 'second_stage_rule': rule, 'gate_met_at_selection': gate_met,
                'procedure_id': procedure_id, 'consumer': consumer}
        if component_comparison is not None:
            plan['component_comparison'] = component_comparison
        if procedure_id:
            plan['procedure_origin'] = self.procedures.records[procedure_id]['definition']['original_trial']
        if consumer:
            c = consumer['definition']
            cq = self.agenda.questions[c['question_id']]
            cq['last_selected'], cq['trials'] = self.serial, cq['trials'] + 1
            plan['steps'].append(c['step'])
            plan['consumer_proof'] = self.procedures.records[procedure_id]['tested_output']
            plan['consumer_at_selection'] = self._entry_checks(c)
            ck = exposure(mode, c['receiver'], c['horizon'], q['scope'], plan['steps'], AFTER, key, consumer['id'])
            plan.update(consumer_exposure=ck, consumer_histories=self.history.prior(ck))
        self.trial = {'plan': _canonical(plan), 'stage': 0, 'phase': 'selected', 'requests': [], 'receipts': [],
                      'stage_deadline': repr(float(self.current['source_time']) + STAGE_WINDOW)}
        if not steps:
            self._open_window(self.trial, self.current)
            self.trial['phase'] = 'observing'
        return self._proposal()

    def _entry_checks(self, consumer):
        results = []
        for req in consumer['requirements']:
            measured = self._baseline(req['term'])
            source = (self.agenda.collections.get(req['term']['source']) or {}).get('point') if req['term']['kind'] == 'collection' else point(self.current)
            relative = getattr(self.agenda, 'relative_sources', {}).get(req['term']['source'])
            if relative:
                source = relative[3]
            results.append({'role': req['role'], 'source': req['term']['source'], 'required': req['value'],
                            'measured': measured, 'observation': source, 'met': entry_matches(req, measured)})
            if 'interval' in req:
                results[-1].update(interval=req['interval'], exact_met=measured == req['value'] if measured is not None else None)
        return results

    def _baseline(self, term):
        value = self._value(term, self.current)
        if term['kind'] == 'collection' and value is not None:
            return [term['member']] if term['member'] in value else []
        return value

    def _proposal(self):
        t, cur = self.trial, self.current
        p = t['plan']
        proposal_id = f'online-el.{self.serial}'
        t['proposal_id'] = proposal_id
        refs = {cur['sequence'], self.last_input_sequence, p['cutoff_sequence']}
        for ref in p['origin'] + p['latest_occurrence']:
            refs.add(ref['sequence'])
        for parent in p['parents']:
            refs.update(ref['sequence'] for ref in parent['observations'])
            if parent['receipt_sequence'] is not None:
                refs.add(parent['receipt_sequence'])
        refs.update(r['event_sequence'] for r in t['receipts'] if r['event_sequence'] is not None)
        key = p.get('procedure_id')
        if key:
            d = self.procedures.records[key]['definition']
            refs.update(r['event_sequence'] for r in d['original_receipts'])
            refs.update(ref['sequence'] for ref in d['origin'] + d['latest_occurrence'] + d['output']['witness'])
            refs.add(d['first_recheck']['observation']['sequence'])
        component = p.get('component_comparison')
        if component:
            refs.update(component['evidence_sequences'])
        c = p.get('consumer')
        if c:
            leaf = c['definition']
            refs.update(r['sequence'] for r in leaf['origin'] + leaf['latest_occurrence'] + leaf['parent']['observations'])
            refs.add(leaf['parent']['receipt_sequence'])
            refs.update(r['origin']['sequence'] for r in leaf['requirements'])
            for req in leaf['requirements']:
                for bracket in req.get('bracket', ()):
                    refs.update(pt['sequence'] for pt in bracket['observations'])
                    refs.add(bracket['receipt_sequence'])
            refs.update(r['sequence'] for r in p['consumer_proof']['output']['witness'])
            refs.add(p['consumer_proof']['gate_observation']['sequence'])
            refs.update(r['event_sequence'] for r in p['consumer_proof']['deliveries'])
        if t.get('supplier_output'):
            refs.update(r['sequence'] for r in t['supplier_output']['witness'])
        purpose = 'receiver-' + p['mode']
        question = c['definition']['question_id'] if t['stage'] == 2 else p['question_id']
        operation = c['id'] if t['stage'] == 2 else key
        scientific = {'schema': self.proposal_schema, 'purpose': purpose, 'trial': p, 'stage': t['stage'],
            'question_id': question, 'operation_id': operation, 'information_cutoff_sequence': self.last_input_sequence,
            'operative_record_sequences': sorted(refs), 'first_condition_recheck': t.get('first_recheck'),
            'consumer_recheck': t.get('consumer_recheck'),
            'decision': {'role': purpose, 'selection_basis': ('retained pair supplying the frozen consumer entry'
                         if c else 'prospective retest of the retained pair' if key else 'bounded service of an observed receiver question'),
                         'selection_used_forecast_value': False, 'used_measured_procedure': bool(c),
                         'evidence_trial_id': p['consumer_proof']['trial_id'] if c else None,
                         'output_already_at_entry': p['consumer_at_selection'][0]['met'] if c else None}, 'comparison': None}
        if component:
            scientific['decision'].update(selection_basis=component['role'], comparison_id=component['id'],
                                          omitted_component=component['component'], arm=component['arm'])
        proposal = {'proposal_id': proposal_id, 'scientific': scientific}
        if p['steps']:
            proposal.update(p['steps'][t['stage']])
        else:
            proposal['kind'] = 'observation-window'
        self.active_work = {'id': proposal_id, 'kind': purpose, 'status': t['phase'], 'question_id': question,
            'operation_id': operation, 'requirement_id': c['id'] if c else None, 'source_input_sequence': self.last_input_sequence,
            'record_sequences': sorted(refs), 'reason': 'Test the nominated receiver on a later source-clock window.'}
        self._record('predictions', proposal_id + '.prediction', 'sealed-before-observation', 'Test this observed distinction on a fresh window.',
            trial_id=p['id'], proposal_id=proposal_id, question_id=question, operation_id=operation,
            support={'receiver': self._spec(t)['receiver'], 'mode': p['mode'], 'horizon_seconds': self._spec(t)['horizon_seconds'],
                     'history_by_delivery': p['consumer_histories'] if t['stage'] == 2 else p['history_by_delivery'],
                     'stage': t['stage'] + 1})
        if p['steps']:
            self._record('actions', proposal_id, 'proposed', 'A contact selected for the recorded receiver inquiry.',
                trial_id=p['id'], proposal_id=proposal_id, question_id=question, operation_id=operation,
                support={'mode': p['mode'], 'stage': t['stage'] + 1, 'operands': p['steps'][t['stage']]})
        self.last_choice = _canonical(proposal)
        return deepcopy(self.last_choice)

    def propose(self, context):
        if self.current is None or self.pending is not None or self.current['sequence'] <= self.decision_after_sequence:
            return None
        if self.trial:
            t = self.trial
            if t['phase'] == 'awaiting-consumer':
                if not context.get('contact_available', True) or self.current['sequence'] <= t['receipts'][-1]['event_sequence']:
                    return None
                c = t['plan']['consumer']['definition']
                checks = self._entry_checks(c)
                remaining = Decimal(t['consumer_deadline']) - Decimal(self.current['source_time'])
                t['consumer_recheck'] = {'observation': point(self.current), 'requirements': checks,
                    'remaining_seconds': str(remaining), 'measured_output_matches_entry':
                        entry_matches(c['requirements'][0], t['supplier_output']['value'])}
                if 'interval' in c['requirements'][0]:
                    t['consumer_recheck']['exact_supplier_output_match'] = t['supplier_output']['value'] == c['requirements'][0]['value']
                if remaining <= 0 or scope(self.current) != c['scope']:
                    self._finish('consumer-witness-expired' if remaining <= 0 else 'consumer-scope-ended')
                    return None
                if (not t['consumer_recheck']['measured_output_matches_entry'] or any(r['met'] is not True for r in checks)):
                    self._finish('consumer-condition-unavailable' if any(r['met'] is None for r in checks) else 'consumer-condition-failed')
                    return None
                self.serial += 1
                for name in ('window', 'accepted_at', 'provisional', 'sample_span', 'output'):
                    t.pop(name, None)
                t.update(stage=2, phase='selected')
                return self._proposal()
            if t['phase'] != 'awaiting-second' or not context.get('contact_available', True):
                return None
            rule = t['plan']['second_stage_rule']
            after = self._baseline(rule['predicate'])
            if float(self.current['source_time']) >= float(t['stage_deadline']):
                self._finish('second-stage-expired')
                return None
            met = evaluate(rule['predicate'], rule['baseline'], after)
            t['first_recheck'] = {'observation': point(self.current), 'value': after, 'met': met,
                                  'remaining_seconds': str(Decimal(t['stage_deadline']) - Decimal(self.current['source_time']))}
            if met is not True or scope(self.current) != t['plan']['scope']:
                self._finish('missing-stage-prerequisite' if met is None else 'first-condition-failed')
                return None
            self.serial += 1
            t.update(stage=1, phase='selected')
            return self._proposal()
        self._service_numeric_queue()
        if not self._declare_controls(context.get('controls', self.controls)):
            return None
        profile = context.get('contact_profile')
        if self.profile is None and profile is not None:
            validate_profile(profile, self.controls)
            self.profile = _canonical(profile)
        elif profile is not None and self.profile != profile:
            raise ValueError('constructed-contact interface changed inside this actor')
        if not context.get('contact_available', True):
            return self._choose_trial('observe') if self.profile else None
        turn = 1 if self.serial == 0 and self.agenda.questions else self.service % 3
        self.service += 1
        if self.controls and self.profile and not self.next_joined and turn:
            mode = 'observe' if turn == 1 else MODES[self.next_mode % len(MODES)]
            if turn == 2:
                self.next_mode += 1
            choice = self._choose_trial(mode)
            if choice:
                return choice
        return super().propose(context)

    def note_contact(self, proposal, request, receipt=None):
        if self.trial is None:
            self.contact_collections = {key: {'members': val['members'], 'point': val['point']} for key, val in self.agenda.collections.items()
                if float(self.current['source_time']) - float(val['point']['source_time']) <= MAX_BLIND_SECONDS}
            return super().note_contact(proposal, request, receipt)
        t = self.trial
        if (t['phase'] != 'selected' or t['proposal_id'] != proposal['proposal_id']
                or request['duration_ms'] != t['plan']['steps'][t['stage']]['duration_ms']
                or type(request.get('request_sequence')) is not int or request['request_sequence'] <= 0
                or request['request_id'] in t['requests']):
            raise ValueError('trial contact differs from the sealed stage')
        t['requests'].append(request['request_id'])
        t.update(phase='awaiting-receipt', request_sequence=request['request_sequence'])
        if receipt is not None:
            self.receipt(receipt)

    @staticmethod
    def _during_stage(t):
        return t['plan']['observation_phase'] == DURING and t['stage'] == (1 if t['plan']['mode'] in PAIR_MODES else 0)

    def note_acceptance(self, receipt, event_sequence):
        """Only the ordered primary acknowledgement can open the provisional observation phase."""
        t = self.trial
        if (not t or t['phase'] != 'awaiting-receipt' or t.get('accepted_at') is not None
                or not self._during_stage(t)
                or receipt.get('terminal') is not False or receipt.get('status') != 'accepted_by_client'
                or receipt.get('request_id') != t['requests'][-1] or receipt.get('request_sequence') != t['request_sequence']
                or receipt.get('requested_duration_ms') != t['plan']['steps'][t['stage']]['duration_ms']
                or type(event_sequence) is not int or event_sequence <= t['plan']['cutoff_sequence']):
            return
        t['accepted_at'] = event_sequence

    def receipt(self, receipt, event_sequence=None):
        if self.trial is None:
            return super().receipt(receipt, event_sequence)
        t = self.trial
        if t['phase'] != 'awaiting-receipt' or receipt.get('request_id') != t['requests'][-1]:
            return
        duration = t['plan']['steps'][t['stage']]['duration_ms']
        if (receipt.get('terminal') is not True or receipt.get('request_sequence') != t['request_sequence']
                or receipt.get('requested_duration_ms') != duration):
            return
        if event_sequence is not None:
            self.decision_after_sequence = max(self.decision_after_sequence, event_sequence)
        evidence = {**receipt, 'event_sequence': event_sequence}
        t['receipts'].append(evidence)
        status = receipt['status']
        if duration == 0:
            valid = status == 'applied' and receipt.get('command_dispatched') is True and receipt.get('applied_duration_ms') == 0
        else:
            actual = receipt.get('applied_duration_ms')
            valid = (status in ('applied', 'partially_applied') and type(actual) is int
                     and 0 < actual <= duration and receipt.get('control_values_received') is True)
        if not valid or event_sequence is None:
            self._finish('undelivered', status)
            return
        if t['stage'] >= 1:
            first, second = t['receipts'][-2:]
            start, end, next_start = first.get('first_integration_server_time'), first.get('last_integration_server_time'), second.get('first_integration_server_time')
            if (start is not None and end is not None and next_start is not None and first.get('request_world_instance')
                    and first['request_world_instance'] == second.get('request_world_instance')
                    and Decimal(start) <= Decimal(end) <= Decimal(next_start)):
                t['spacing' if t['stage'] == 1 else 'consumer_spacing'] = {
                                'clock': 'server-integration', 'onset_to_onset_seconds': str(Decimal(next_start) - Decimal(start)),
                                'end_to_onset_seconds': str(Decimal(next_start) - Decimal(end))}
        if self._during_stage(t):
            window = t.get('window')
            sources = {term['source'] for term in expressions(self._spec(t)['receiver'])}
            if not window or t.get('delivery_samples', 0) < 2 or not sources <= t['observed_sources'].keys():
                self._finish('missing-window-coverage', 'insufficient ordinary samples between acceptance and terminal')
                return
            t['sample_span'] = str(min(Decimal(t['last_delivery_sample']['source_time']), Decimal(window['deadline']))
                                   - Decimal(window['start_time']))
            verdict = t.get('provisional') or ('missing-window-coverage' if window['missing']
                                               else 'occurred' if window['observed'] else 'absent')
            self._finish(verdict)
            return
        t['phase'] = 'awaiting-observation'
