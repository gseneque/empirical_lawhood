# SPDX-License-Identifier: MPL-2.0
"""Run both simulator studies with separate native, law, commitment and outcome custody."""

from dataclasses import dataclass
from typing import ClassVar

from empirical_lawhood.adapters.simulators.fusion_prospective_control.custody import (
    BLIND,
    SEALED,
    VISIBLE,
    ContactCost,
)
from empirical_lawhood.design.controller_study import ImplementationRole
from empirical_lawhood.domains.fusion.prospective_control.control import (
    IssuedAction,
    issue,
)
from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    COUNTS,
    HEAT_TARGETS,
    IP_THRESHOLD,
    VIEWS,
    Panel,
    Preparation,
    Trial,
    actions,
    identity,
    roots,
    word,
)
from empirical_lawhood.domains.fusion.prospective_control.discovery import (
    Qualification,
    nominate,
    qualify,
)
from empirical_lawhood.domains.fusion.prospective_control.evaluation import (
    Comparison,
    Outcome,
    Roster,
    comparisons,
    freeze_assignments,
    requests,
)
from empirical_lawhood.domains.fusion.prospective_control.laws import Payload, issue_law
from empirical_lawhood.execution.controller_compiler import (
    CompiledDeliveryControllerStudy,
)
from empirical_lawhood.execution.controller_runtime import (
    DeliveryControllerDecisionCommitment,
    DeliveryPortResult,
    TickDisposition,
)
from empirical_lawhood.methods.control.finite_campaign import finite_control_services
from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord, validate_stable_id
from empirical_lawhood.storage.candidate_payloads import ExternalCandidatePayloadPlane
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class StudyDesign(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/design"
    study: str
    commit: str
    preparations: tuple[Preparation, ...]
    words: tuple[ObjectIdentity, ...]
    views: tuple[str, ...]
    targets: tuple[Decimal, ...]


def design(study, commit):
    return StudyDesign(
        study,
        commit,
        tuple(r for stage, _ in COUNTS for r in roots(study, stage)),
        tuple(identity(word(study, a).word_id, word(study, a)) for a in actions(study)),
        VIEWS,
        (IP_THRESHOLD,) if study == CURRENT else HEAT_TARGETS,
    )


@dataclass(frozen=True, slots=True)
class SourceReady(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/source-readiness"
    )
    source: ObjectIdentity | None
    ready: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StudyReport(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/report"
    run_id: str
    design: StudyDesign
    source: SourceReady
    nomination: ObjectIdentity
    qualification: ObjectIdentity
    held_out: Qualification
    response_law: ObjectIdentity | None
    roster: ObjectIdentity
    rows: tuple[Outcome, ...]
    comparisons: tuple[Comparison, ...]
    costs: tuple[ContactCost, ...]

    def __post_init__(self):
        validate_stable_id(self.run_id, field_name="run_id")


class FusionNativeDelivery:
    def __init__(self, binding, equivalence, *, action=None, trial=None):
        self.implementation_binding = binding
        self.equivalence = equivalence
        self.action, self.trial = action, trial

    def deliver(self, *, action_word, commitment_kind):
        if self.trial is None or self.action != action_word:
            raise ValueError("delivery requires the exact previously committed action")
        measured = self.trial()
        return DeliveryPortResult.from_observations(
            "delivery."
            + measured.root.root_id
            + "."
            + measured.action
            + "."
            + measured.view,
            action_word,
            measured.deliveries,
            equivalence=self.equivalence,
        )


def _authenticate(store, reference, kind):
    value = store.read(reference.object_id, kind)
    if value is None or value.fingerprint() != reference.object_fingerprint:
        raise ValueError(
            "selected prospective artifact differs from its frozen reference"
        )
    return value


def deliver_assignment(assignment, view, store, trial):
    """Deliver the exact frozen controller command. Fixed policies follow their registered native word."""
    issued = assignment.issue
    if issued is None or issued.selected is None:
        return trial(), None, ()
    compiled = _authenticate(store, issued.compiled, CompiledDeliveryControllerStudy)
    command = _authenticate(
        store, issued.commitment, DeliveryControllerDecisionCommitment
    )
    w = word(assignment.root.study, assignment.action)
    if (
        command.action_binding is None
        or command.action_binding.action_word != w
        or command.observation.independent_unit_id != assignment.root.root_id
    ):
        raise ValueError(
            "prospective delivery changed its prepared action or independent root"
        )
    bound = next(
        b
        for b in compiled.study.implementations
        if b.role is ImplementationRole.DELIVERY
    )
    observations = []

    def acquire_once():
        if observations:
            raise ValueError("duplicate native request from the controller")
        observations.append(trial())
        return observations[0]

    port = FusionNativeDelivery(
        bound, compiled.study.delivery_equivalence, action=w, trial=acquire_once
    )
    tick = finite_control_services(
        compiled.study, None, port
    ).deliver_prepared_commitment(compiled, command)
    key = assignment.key + "." + view + ".tick"
    store.write(key, tick, SEALED)
    if len(observations) != 1:
        raise ValueError("controller did not contact its assigned native branch")
    failure = (
        ()
        if tick.disposition == TickDisposition.ACTION_DELIVERED
        else tick.reason_codes or ("native-delivery-incomplete",)
    )
    return observations[0], identity(key, tick), failure


def run_campaign(study, store, implementation, source):
    protocol = design(study, store.sha)
    store.write("design", protocol)
    protocol_id = identity("design", protocol)
    costs = []

    def effect(task, parents, kind, access, acquire):
        value = store.effect(task, parents, kind, access, acquire)
        costs.append(store.read(task + ".cost", ContactCost, access))
        return value

    def preflight(publish):
        from empirical_lawhood.adapters.simulators.fusion_prospective_control.native import (
            SourceUnavailable,
        )

        try:
            record = source.preflight(publish)
        except (ImportError, SourceUnavailable) as error:
            return SourceReady(
                None, False, ("native-source-unavailable", str(error)[:1024])
            )
        name = getattr(record, "receipt_id", None) or record.config_id
        publish("readiness", record)
        reasons = getattr(record, "reason_codes", ())
        return SourceReady(
            identity(name, record),
            not reasons
            and getattr(getattr(record, "disposition", None), "value", "QUALIFIED")
            == "QUALIFIED",
            reasons,
        )

    readiness = effect("source", (protocol_id,), SourceReady, BLIND, preflight)
    source_id = identity("source", readiness)

    def native(root, action, view, publish):
        if not readiness.ready:
            return Trial(
                root,
                action,
                view,
                (),
                None,
                None,
                None,
                None,
                None,
                readiness.reasons or ("native-source-not-qualified",),
            )
        return source.trial(root, action, view, readiness.source, publish)

    def acquire_panels(stage, prerequisite):
        panels = []
        for root in roots(study, stage):
            trials = []
            inputs = []
            for action in actions(study):
                for view in VIEWS:
                    key = f"{root.root_id}.{action}.{view}"
                    t = effect(
                        key,
                        (source_id, prerequisite),
                        Trial,
                        SEALED,
                        lambda pub: native(root, action, view, pub),
                    )
                    if (t.root, t.action, t.view) != (root, action, view):
                        raise ValueError("source returned a different assignment")
                    trials.append(t)
                    inputs.append(
                        store.manifest(key).materialization.materialization_id
                    )
            panel = Panel(root, tuple(trials))
            store.complete(root.root_id, panel, inputs, SEALED)
            panels.append(panel)
        return tuple(panels)

    model = nominate(study, acquire_panels("development", protocol_id))
    model_key = "nomination." + study
    store.write(model_key, model, BLIND)
    model_id = identity(model_key, model)
    held = acquire_panels("qualification", model_id)
    assessment = qualify(model, held)
    payload = Payload(model, assessment)
    reader = ExternalCandidatePayloadPlane(
        store.plane,
        store.base + "/models",
        store.run + ".models",
        VISIBLE,
        OutcomeAccess.EVALUATOR_REVEAL,
        (),
        minimum_free_bytes=0,
    )
    law_run = issue_law(
        payload,
        store,
        tuple(store.manifest(p.root.root_id) for p in held),
        tuple(store.receipt(p.root.root_id) for p in held),
        reader,
        implementation,
    )
    result = law_run[-1]
    result_id = identity(result.result_id, result)
    assignments = []
    for stage in ("efficacy", "outside"):
        for root in roots(study, stage):
            for request in requests(root):

                def compile_one(publish):
                    return issue(
                        request,
                        law_run,
                        payload,
                        reader,
                        store,
                        implementation,
                        FusionNativeDelivery,
                    )

                issued = effect(
                    request.request_id + ".issue",
                    (result_id, model_id, identity(request.request_id, request)),
                    IssuedAction,
                    BLIND,
                    compile_one,
                )
                assignments.extend(freeze_assignments(root, request, issued, model))
    roster = Roster(result_id, tuple(assignments))
    store.write("roster", roster, BLIND)
    roster_id = identity("roster", roster)
    rows = []
    # Every policy in every root is now fixed. Reuse a comparator native episode only at identical root/action/view.
    # Compiled policies always dispatch their own commitment through the shared runtime.
    measured = {}
    for assignment in roster.assignments:
        root, action = assignment.root, assignment.action
        for view in VIEWS:
            if action is None:
                rows.append(
                    Outcome(
                        assignment,
                        view,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        assignment.reasons or ("policy-refused",),
                    )
                )
                continue
            specific = (
                assignment.issue is not None and assignment.issue.selected is not None
            )
            key = (
                (assignment.key if specific else root.root_id + ".fixed." + action)
                + "."
                + view
            )
            if key not in measured:

                def acquire(publish):
                    return native(root, action, view, publish)

                def obtain():
                    return effect(key, (roster_id,), Trial, SEALED, acquire)

                measured[key] = deliver_assignment(assignment, view, store, obtain)
            trial, tick, delivery_reasons = measured[key]
            if (trial.root, trial.action, trial.view) != (root, action, view):
                raise ValueError(
                    "prospective return differs from its committed operand"
                )
            rows.append(
                Outcome(
                    assignment,
                    view,
                    identity(key, trial),
                    tick,
                    trial.response,
                    trial.effort,
                    trial.safety_margin,
                    trial.prefix_sha256,
                    trial.window_sha256,
                    tuple(sorted(set(trial.reasons + delivery_reasons))),
                )
            )
    report = StudyReport(
        store.run,
        protocol,
        readiness,
        model_id,
        result_id,
        assessment,
        identity(result.response_law.law_id, result.response_law)
        if result.response_law
        else None,
        roster_id,
        tuple(rows),
        comparisons(study, rows),
        tuple(costs),
    )
    store.complete(
        "report",
        report,
        (store.manifest("roster").materialization.materialization_id,),
        SEALED,
    )
    return report
