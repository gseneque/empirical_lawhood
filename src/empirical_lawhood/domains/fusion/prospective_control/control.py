# SPDX-License-Identifier: MPL-2.0
"""Compose qualified fusion responses with the shared finite admission and controller compiler."""

from dataclasses import dataclass, replace
from decimal import Decimal as D
from typing import ClassVar

from empirical_lawhood.design.controller_study import (
    ControllerActionBinding,
    FrozenFeedbackConsumer,
    ImplementationRole,
)
from empirical_lawhood.design.evidence_geometry import (
    ReceiptAdmissionActionFibre,
    ReceiptAdmissionPlannedCoordinate,
    ReceiptAdmissionReceiptProductionPlan,
    ReceiptAdmissionSupportCell,
)
from empirical_lawhood.design.finite_action_support import support_map_for_plan
from empirical_lawhood.design.finite_response_geometry import (
    FiniteReadoutKind,
    FiniteResponseCoordinate,
    FiniteTargetInterval,
)
from empirical_lawhood.execution.controller_runtime import RuntimeObservation
from empirical_lawhood.methods.control.finite_bindings import (
    finite_implementation_payloads,
    finite_owner_contracts,
)
from empirical_lawhood.methods.control.finite_campaign import (
    finite_control_services,
    finite_control_study,
)
from empirical_lawhood.methods.control.finite_gates import bounded_response_gate
from empirical_lawhood.methods.control.finite_ranking import (
    AssessedFiniteAction,
    rank_finite_actions,
)
from empirical_lawhood.methods.control.finite_response_corpus import (
    finite_interval_corpus,
)
from empirical_lawhood.methods.control.local_law_basis import qualified_local_basis
from empirical_lawhood.methods.geometry.services import AdmissionReceiptPlanValidator
from empirical_lawhood.methods.receiver_conditioned_io.finite_action_mpc import (
    FiniteMPCConfig,
    FiniteMPCAggregationRule,
    FiniteMPCTieBreakRule,
)
from empirical_lawhood.science.evidence.admission import AdmissionGateKind
from empirical_lawhood.science.evidence.evidence import (
    EvidenceCeiling,
    OutcomeAccess,
    VisibilityCeiling,
)
from empirical_lawhood.science.evidence.obligations import ObligationStatus
from empirical_lawhood.science.identity.provenance import (
    EvidenceLink,
    EvidenceRelation,
    ObjectIdentity,
)
from empirical_lawhood.science.identity.references import NamedDecimal
from empirical_lawhood.science.models.time import (
    CausalPhase,
    ClockCoordinate,
    ClockTransportKind,
    CoordinateOrigin,
    InformationCutoff,
)
from empirical_lawhood.science.records.serialization import CanonicalRecord
from empirical_lawhood.science.response.action_contracts import ActionDeliveryStage
from empirical_lawhood.science.response.causal_contracts import (
    ActionStageReceiverTransport,
    CausalCompositionDisposition,
    CausalConeExistence,
    CausalPrefixAssessment,
    DeliveredActionValidity,
    EvidenceEvaluability,
    NumericalViewAgreement,
    PredicateDirection,
    PrefixSupportStatus,
    ReceiverInterval,
    ResponseDirectionStatus,
    StreamingCausalSupportAssessment,
    TemporalPredicateAssessment,
    TemporalPredicateSemantics,
)
from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    IP_DELIVERY_EQUIVALENCE,
    POWERS,
    identity,
    word,
)
from empirical_lawhood.domains.fusion.prospective_control.discovery import (
    admitted_bounds,
)
from empirical_lawhood.domains.fusion.prospective_control.prediction import (
    DecisionInput,
    predict,
    receiver_clock,
)


@dataclass(frozen=True, slots=True)
class NativePolicyBinding(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/policy-binding"
    )
    role: ImplementationRole
    owner: str
    source_sha256: str


@dataclass(frozen=True, slots=True)
class IssuedAction(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/issued-action"
    operand: DecisionInput
    qualification: ObjectIdentity
    proposal: ObjectIdentity | None
    compiled: ObjectIdentity | None
    commitment: ObjectIdentity | None
    selected: str | None
    reasons: tuple[str, ...]


def _geometry(operand, native, law_run, producer, resource):
    system, ledger, _, result = law_run
    law, axis = result.response_law, ledger.axis_map.bindings[0]
    stem = f"{operand.request_id}.{native.occurrences[0].occurrence_id.split('.')[-2]}.{native.word_id.split('.')[-1]}"
    batch, atlas, models = qualified_local_basis(
        system=system,
        qualification=result,
        axis=axis,
        stem=stem,
        scope_description="Assigned local native action, retained preparation and view-specific response.",
        nontransport_description="Other preparations, actions and machine responses need independent qualification.",
    )
    fibre = ReceiptAdmissionActionFibre(
        stem + ".action",
        native,
        tuple(o.occurrence_id for o in native.occurrences),
        tuple(ActionDeliveryStage),
    )
    cell = ReceiptAdmissionSupportCell(
        native.denominator_id, law.chart_id, native.denominator_id, (native.word_id,)
    )
    member = models.members[0]
    loc = ReceiptAdmissionPlannedCoordinate(
        stem + ".coordinate",
        identity(member.binding_id, member),
        member.response_law,
        member.qualification_result,
        member.denominator_member_id,
        member.candidate_version_ids[0],
        member.qualification_view_ids,
        identity(fibre.action_binding_id, fibre),
        identity(cell.cell_id, cell),
    )
    clock, time_unit, frame = receiver_clock(operand.study)

    def coord(t):
        return ClockCoordinate(
            clock, t, time_unit, frame, CoordinateOrigin.EPISODE_RELATIVE
        )

    start, first, end, guard_end = (
        (D(104), D(105), D(110), D(120))
        if operand.study == CURRENT
        else (D(0), D(".001"), D(".04"), D(".04"))
    )
    unit = "1" if operand.study == CURRENT else "eV"
    domain = ReceiverInterval(coord(start), coord(guard_end))
    receiver = law.relation.receiver_quantity_ids[0]
    gates = tuple(
        sorted(
            (
                bounded_response_gate(
                    stem=stem,
                    kind=kind,
                    response_receiver=receiver,
                    response_minimum=NamedDecimal("minimum", operand.target, unit),
                    safety_receiver="guard",
                    safety_maximum=NamedDecimal("maximum", D(0), unit),
                    protected_interval=domain,
                    evaluator=law.evaluator,
                )
                for kind in AdmissionGateKind
            ),
            key=lambda g: g.predicate_id,
        )
    )
    plan = ReceiptAdmissionReceiptProductionPlan(
        stem + ".admission",
        atlas.atlas,
        identity(batch.batch_id, batch),
        models,
        member.denominator_member_id,
        (fibre,),
        (cell,),
        (loc,),
        gates,
        stem + ".initial",
        law.relation.horizon,
        (stem + ".constraint.reachability",),
        producer,
        producer,
        producer,
        resource,
        resource,
        resource,
        identity(system.world.world_id, system.world),
        InformationCutoff(stem + ".preaction", clock, CausalPhase.PRE_ACTION, start),
        OutcomeAccess.OUTCOME_BLIND,
        identity(system.authority_policy.policy_id, system.authority_policy),
        EvidenceCeiling.ADMISSION,
        VisibilityCeiling.PROSPECTIVE,
    )
    plan = replace(
        plan,
        model_set=replace(models, extensions=(support_map_for_plan(plan).extension,)),
    )
    AdmissionReceiptPlanValidator.validate(batch=batch, plan=plan)
    readout = identity(operand.request_id, operand)
    coords = tuple(
        sorted(
            (
                FiniteResponseCoordinate(
                    receiver,
                    receiver,
                    receiver,
                    readout,
                    FiniteReadoutKind.ENDPOINT,
                    unit,
                    frame,
                    clock,
                    end,
                    end,
                ),
                FiniteResponseCoordinate(
                    "guard",
                    "guard",
                    "guard",
                    readout,
                    FiniteReadoutKind.WINDOW_MAXIMUM,
                    unit,
                    frame,
                    clock,
                    start,
                    guard_end,
                ),
            ),
            key=lambda c: c.coordinate_id,
        )
    )
    return plan, coords, domain, coord(first), coord(end)


def _binding(native, law, plan, domain, first, end, links, count, unit, views):
    stem = plan.action_fibres[0].action_binding_id
    transports = []
    for occurrence in native.occurrences:
        for stage in ActionDeliveryStage:
            # Request k is applied on the boundary at state k. Its first possible observation is state k+1.
            transport = replace(
                occurrence.requested_to_accepted,
                transport_id=f"{occurrence.occurrence_id}.{stage.value.lower()}.to-receiver",
                target_clock_id=domain.start.clock_id,
                target_time_unit=domain.start.time_unit,
                target_coordinate_frame=domain.start.coordinate_frame,
                kind=ClockTransportKind.AFFINE_EXACT,
            )
            transports.append(
                ActionStageReceiverTransport(occurrence.occurrence_id, stage, transport)
            )
    predicate = TemporalPredicateAssessment(
        stem + ".finite-response",
        TemporalPredicateSemantics.TERMINAL,
        native.receiver_id,
        PredicateDirection.AT_LEAST,
        NamedDecimal("qualified-lower-response", D(0), unit),
        ReceiverInterval(domain.start, end),
        ReceiverInterval(domain.start, end),
        ObligationStatus.SATISFIED,
        None,
        None,
        views,
        law.evaluator,
        law.obligations.support.independent_unit_id,
        count,
        links,
        (),
    )
    support = StreamingCausalSupportAssessment(
        stem + ".causal",
        law.relation,
        law.world_id,
        native,
        native.receiver_id,
        first.clock_id,
        first.time_unit,
        first.coordinate_frame,
        first.origin,
        tuple(transports),
        first,
        end,
        EvidenceEvaluability.EVALUABLE,
        DeliveredActionValidity.VALID,
        CausalConeExistence.PRESENT,
        ResponseDirectionStatus.SUPPORTED,
        law.obligations.support.independent_unit_id,
        count,
        views,
        links,
        EvidenceCeiling.LOCAL_LAW,
        OutcomeAccess.OUTCOME_BLIND,
        (VisibilityCeiling.PROSPECTIVE,),
        VisibilityCeiling.PROSPECTIVE,
        (),
        identity(native.word_id, native),
    )
    prefix = CausalPrefixAssessment(
        stem + ".prefix",
        support,
        stem + ".observed-prefix",
        domain.start,
        PrefixSupportStatus.SUPPORTED,
        (predicate,),
        views,
        NumericalViewAgreement.AGREED,
        (),
        CausalCompositionDisposition.DEFINED,
        (),
    )
    return ControllerActionBinding(stem, native, prefix)


def assess(operand, action, law_run, payload, reader, store, implementation, deliver):
    system, ledger, candidate, result = law_run
    law = result.response_law
    stem = "fusion." + operand.study
    native = word(operand.study, action)
    roles = tuple(
        (
            stem + "." + r.value.lower().replace("_", "-") + ".config",
            r,
            NativePolicyBinding(r, owner, implementation),
        )
        for r, owner, _, _ in finite_owner_contracts("FusionNativeDelivery")
        if r is not ImplementationRole.OUTCOME_EVALUATOR
    )
    for name, _, record in roles:
        store.publish_record(name, record)
    implementations = tuple(
        r
        for r, _ in finite_implementation_payloads(
            roles,
            delivery_owner="FusionNativeDelivery",
            implementation_namespace=implementation,
        )
    )
    producer = identity(result.result_id, result)
    resource = identity(system.authority_policy.policy_id, system.authority_policy)
    plan, coords, domain, first, end = _geometry(
        operand, native, law_run, producer, resource
    )
    op_art = store.publish_record(operand.request_id, operand)
    calibration = store.publish_record(stem + ".observations", payload.qualification)
    table = predict(operand, action, law_run, plan, op_art, reader)
    table_art = store.publish_record(table.table_id, table)
    art = tuple(
        sorted(
            (op_art, calibration, table_art, candidate.payload_publication.artifact),
            key=lambda a: a.artifact_id,
        )
    )
    links = (
        EvidenceLink(
            plan.plan_id + ".causal-evidence",
            EvidenceRelation.DERIVED_FROM,
            identity(table.table_id, table),
            identity(operand.request_id, operand),
            tuple(a.artifact_id for a in art),
            law.world_id,
            plan.information_cutoff.cutoff_id,
            OutcomeAccess.OUTCOME_BLIND,
            VisibilityCeiling.PROSPECTIVE,
            (VisibilityCeiling.PROSPECTIVE,),
            "Frozen response evaluated from the disclosed preparation and request before prospective outcomes.",
        ),
    )
    cal = identity(stem + ".observations", payload.qualification)
    consumer = FrozenFeedbackConsumer(
        plan.plan_id + ".consumer",
        identity(operand.request_id, operand),
        (candidate.payload_publication.artifact,),
        cal,
        producer,
        identity(native.word_id, native),
    )
    unit = coords[0].unit
    allbounds = [
        admitted_bounds(
            payload.model, operand, action, v, resolved=operand.absorption is not None
        )
        for v in ("primary", "refined")
    ]
    intervals = []
    for c in coords:
        if c.quantity_id == "guard":
            lo, hi = min(b[2] for b in allbounds), D(0)
        else:
            lo, hi = operand.target, max(b[1] for b in allbounds)
        intervals.append(
            FiniteTargetInterval(
                c,
                min(lo, hi) if c.quantity_id == "guard" else lo,
                max(lo, hi) if c.quantity_id != "guard" else hi,
            )
        )
    cost = D(1) if operand.study == CURRENT else POWERS[action] / max(POWERS.values())
    receiver = law.relation.receiver_quantity_ids[0]
    corpus = finite_interval_corpus(
        plan=plan,
        law=law,
        table_record=table,
        table_id=table.table_id,
        requests=table.requests,
        results=table.results,
        word=native,
        qualification=cal,
        qualified=payload.qualification.qualifies,
        root=operand.root_id,
        causal_valid=operand.supported,
        effort_admissible=True,
        projected_cost=NamedDecimal("normalized-injected-effort", cost, "1"),
        response_receiver=receiver,
        safety_receiver="guard",
        coordinates=coords,
        clock=identity(operand.request_id, operand),
        target_intervals=tuple(intervals),
        consumer=consumer,
        calibration_artifact=calibration,
        source_artifacts=art,
        evidence=links,
        prediction_unavailable_reason="FUSION_PREDICTION_UNAVAILABLE",
        calibration_level=law.obligations.uncertainty.confidence_level,
    )
    store.publish_record(corpus.corpus_id, corpus)
    observation = RuntimeObservation(
        operand.request_id + ".observation",
        operand.root_id,
        (NamedDecimal("temperature-scale", operand.scale, "1"),),
        domain.start,
        (op_art,),
        OutcomeAccess.OUTCOME_BLIND,
    )
    binding = _binding(
        native,
        law,
        plan,
        domain,
        first,
        end,
        links,
        len(payload.qualification.panel_ids),
        unit,
        ledger.axis_map.bindings[0].qualification_view_ids,
    )
    study = finite_control_study(
        system=system,
        corpus=corpus,
        action_bindings=(binding,),
        implementations=implementations,
        observation=observation,
        frozen_recipe=identity(consumer.consumer_id, consumer),
        compiler_release_id="fusion.finite-control",
        decision_budget_seconds=D(1),
        delivery_equivalence=IP_DELIVERY_EQUIVALENCE if operand.study == CURRENT else None,
    )
    store.publish_record(study.study_id, study)
    delivery = deliver(
        next(r for r in implementations if r.role is ImplementationRole.DELIVERY),
        study.delivery_equivalence,
    )
    services = finite_control_services(study, None, delivery)
    audits = services.assess_finite_candidates(study)
    for audit in audits:
        store.publish_record(audit.audit_id, audit)
    return AssessedFiniteAction(
        action, native, cost, study, audits, services, observation
    )


def issue(operand, law_run, payload, reader, store, implementation, deliver):
    q = law_run[-1]
    qid = identity(q.result_id, q)
    if q.response_law is None or not operand.supported:
        return IssuedAction(
            operand,
            qid,
            None,
            None,
            None,
            None,
            (
                "outside-preparation-support"
                if not operand.supported
                else "no-qualified-response-law",
            ),
        )
    actions = (
        (payload.model.fixed_action,) if operand.study == CURRENT else tuple(POWERS)
    )
    assessed = tuple(
        assess(operand, a, law_run, payload, reader, store, implementation, deliver)
        for a in actions
    )
    config = FiniteMPCConfig(
        "fusion.minimum-effort",
        D(0),
        D(0),
        D(1),
        D(0),
        "1",
        "1",
        FiniteMPCAggregationRule.WORST_MEMBER_COST,
        FiniteMPCTieBreakRule.UTILITY_DESCENDING_CANDIDATE_ID_ASCENDING,
    )
    proposal, committed = rank_finite_actions(
        actions=assessed,
        stem=operand.request_id + ".ranking",
        chart=assessed[0].word.denominator_id,
        config=config,
        publisher=store,
        commit_nonattempt=True,
    )
    command = committed.commitment
    chosen = (
        committed.assessed.candidate_id if command.action_binding is not None else None
    )
    return IssuedAction(
        operand,
        qid,
        identity(proposal.proposal_id, proposal),
        identity(committed.compiled.compiled_study_id, committed.compiled),
        identity(command.commitment_id, command),
        chosen,
        command.reason_codes,
    )
