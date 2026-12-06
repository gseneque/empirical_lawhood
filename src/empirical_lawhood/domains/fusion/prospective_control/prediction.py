# SPDX-License-Identifier: MPL-2.0
"""Evaluate the frozen law at a public pre-action request using the shared registry."""

from dataclasses import dataclass
from decimal import Decimal as D
from typing import ClassVar

from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    identity,
    word,
)
from empirical_lawhood.domains.fusion.prospective_control.discovery import (
    admitted_bounds,
)
from empirical_lawhood.domains.fusion.prospective_control.laws import (
    Decoder,
    Payload,
    METHOD,
)
from empirical_lawhood.methods.law_evaluation import (
    LawEvaluationDisposition,
    LawEvaluationKind,
    LawEvaluationMode,
    LawEvaluationRequest,
    LawEvaluationResult,
    LawEvaluationService,
    LawEvaluationValue,
    LawEvaluatorRegistration,
    LawEvaluatorRegistry,
    _refusal,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord
from empirical_lawhood.science.response.laws import LawRepresentationKind


@dataclass(frozen=True, slots=True)
class DecisionInput(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/decision-input"
    )
    study: str
    root_id: str
    scale: D
    absorption: D | None
    target: D
    request_id: str

    @classmethod
    def prepare(cls, root, target, resolved):
        return cls(
            root.study,
            root.root_id,
            root.scale,
            root.absorption if resolved and root.study != CURRENT else None,
            target,
            f"{root.root_id}.t{str(target).replace('.', 'p')}.{'known' if resolved else 'unknown'}",
        )

    @property
    def supported(self):
        return D(".998") <= self.scale <= D("1.002")


@dataclass(frozen=True, slots=True)
class Predictions(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/predictions"
    table_id: str
    plan: ObjectIdentity
    request_input: ObjectIdentity
    requests: tuple[LawEvaluationRequest, ...]
    results: tuple[LawEvaluationResult, ...]


def receiver_clock(study):
    return (
        (
            "clock.tokamak-control.state-index",
            "state",
            "frame.tokamak-control.state-index",
        )
        if study == CURRENT
        else ("torax-episode-clock", "s", "torax-episode-relative-time")
    )


class Evaluator(Decoder):
    def __init__(self, operand, action, implementation):
        self.operand, self.action = operand, action
        self.registration = LawEvaluatorRegistration(
            "fusion.finite-evaluator",
            METHOD,
            LawEvaluationKind.POINT_NAMED_VALUES,
            LawRepresentationKind.FINITE_ACTION_OPERATOR,
            self.payload_schema,
            self.extension_namespace,
            self.decoder_schema,
            self.decoder_version,
            LawEvaluationRequest.SCHEMA,
            LawEvaluationResult.SCHEMA,
            implementation,
            True,
            "fusion.offline",
            "fusion.online",
            4 * 1024**2,
        )

    def evaluate(self, system, law, request, payload):
        operand = self.operand
        w = word(operand.study, self.action)
        if (
            type(payload) is not Payload
            or payload.model.study != operand.study
            or not payload.qualification.qualifies
            or request.action_word != w
            or not any(
                a.sha256 == operand.fingerprint() and a.payload_schema == operand.SCHEMA
                for a in request.input_artifacts
            )
        ):
            raise ValueError(
                "finite law evaluator changed its qualified source, action or causal inputs"
            )
        view = next(
            (
                k
                for k in ("primary", "refined")
                if request.qualification_view_id.endswith(k)
            ),
            None,
        )
        bounds = admitted_bounds(
            payload.model,
            operand,
            self.action,
            view,
            resolved=operand.absorption is not None,
        )
        if bounds is None:
            return _refusal(
                request,
                self.registration.implementation,
                LawEvaluationDisposition.OUTSIDE_SUPPORT,
                "fusion-outside-qualified-support",
            )
        lower, upper, guard_lower, guard_upper = bounds
        unit = "1" if operand.study == CURRENT else "eV"
        clock, _, frame = receiver_clock(operand.study)
        response_id = law.relation.receiver_quantity_ids[0]
        values = ((response_id, lower, upper), ("guard", guard_lower, guard_upper))

        def val(metric, key, number):
            return LawEvaluationValue(
                metric + "." + key, key, number, unit, frame, clock
            )

        centres = tuple(
            sorted(
                (val("interval-centre", key, (lo + hi) / 2) for key, lo, hi in values),
                key=lambda r: r.value_id,
            )
        )
        uncertainty = tuple(
            sorted(
                (
                    val(k, key, v)
                    for key, lo, hi in values
                    for k, v in (
                        ("lower", lo),
                        ("upper", hi),
                        ("halfwidth", (hi - lo) / 2),
                    )
                ),
                key=lambda r: r.value_id,
            )
        )
        return LawEvaluationResult(
            "evaluation." + request.request_id,
            identity(request.request_id, request),
            self.registration.implementation,
            request.denominator_member_id,
            request.candidate_version_id,
            request.qualification_view_id,
            identity(w.word_id, w),
            LawEvaluationDisposition.SUPPORTED,
            centres,
            (),
            (),
            uncertainty,
            (),
            (),
        )


def predict(operand, action, law_run, plan, artifact, reader):
    system, ledger, candidate, result = law_run
    law = result.response_law
    publication = candidate.payload_publication
    evaluator = Evaluator(operand, action, publication.implementation)
    service = LawEvaluationService(reader, LawEvaluatorRegistry((evaluator,)))
    axis = ledger.axis_map.bindings[0]
    w = word(operand.study, action)
    requests, results = [], []
    for view in axis.qualification_view_ids:
        req = LawEvaluationRequest(
            f"{plan.plan_id}.{view}",
            identity(law.law_id, law),
            identity(result.result_id, result),
            identity(ledger.axis_map.axis_map_id, ledger.axis_map),
            publication.implementation,
            identity(publication.receipt_id, publication),
            LawEvaluationKind.POINT_NAMED_VALUES,
            LawEvaluationMode.ONLINE,
            evaluator.registration.online_resource_envelope_id,
            None,
            system.system_id,
            law.world_id,
            law.relation.relation_id,
            law.chart_id,
            w.denominator_id,
            axis.denominator_member_id,
            axis.candidate_version_member_id,
            view,
            law.relation.history_quantity_ids,
            law.relation.receiver_quantity_ids,
            identity(law.relation.horizon.horizon_id, law.relation.horizon),
            axis.denominator_member_id,
            w,
            (),
            (artifact,),
            ("response-values", "uncertainty-values"),
        )
        requests.append(req)
        results.append(
            service.evaluate(system, law, result, ledger.axis_map, req, publication)
        )
    return Predictions(
        plan.plan_id + ".predictions",
        identity(plan.plan_id, plan),
        identity(operand.request_id, operand),
        tuple(requests),
        tuple(results),
    )
