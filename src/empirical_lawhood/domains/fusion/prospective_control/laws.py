# SPDX-License-Identifier: MPL-2.0
"""Bind observed held-out preparations to EL's existing finite response-law qualification."""

from dataclasses import dataclass, replace
from decimal import Decimal as D
from hashlib import sha256
from typing import ClassVar

from empirical_lawhood.domains.fusion.gym_torax_native.system import (
    build_gym_torax_gym_torax_system,
)
from empirical_lawhood.domains.fusion.torax_native.system import (
    build_native_torax_system,
)
from empirical_lawhood.domains.fusion.torax_native.contracts import NativeToraxView
from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    HEAT,
    HEAT_TOLERANCE,
    IP_THRESHOLD,
    identity,
    roots,
    word,
)
from empirical_lawhood.domains.fusion.prospective_control.discovery import (
    Nomination,
    Qualification,
)
from empirical_lawhood.methods.contracts import (
    CandidateClaimTemplate,
    CandidateFamilyLedger,
    CandidateFamilyMember,
    CandidateRosterDisposition,
    FalsifierObligationTemplate,
    LawCandidateAxisBinding,
    LawCandidateAxisMap,
    LawObligationTemplate,
)
from empirical_lawhood.methods.finite_law_assembly import (
    assemble_finite_law,
    require_native_custody,
)
from empirical_lawhood.methods.finite_qualification import (
    finite_assessment,
    finite_profile,
)
from empirical_lawhood.methods.qualification_profiles import QualificationProofOwner
from empirical_lawhood.science.evidence.evidence import (
    EvidenceCeiling,
    OutcomeAccess,
    VisibilityCeiling,
)
from empirical_lawhood.science.evidence.identification import LawMethodKind
from empirical_lawhood.science.evidence.obligations import FalsifierKind
from empirical_lawhood.science.identity.authority import (
    AuthorityAction,
    AuthorityPolicy,
    ResourceBudget,
    SourceAccessClass,
)
from empirical_lawhood.science.identity.references import NamedDecimal
from empirical_lawhood.science.models.worlds import WorldKind
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.records.serialization import CanonicalRecord
from empirical_lawhood.science.response.laws import (
    CausalStrength,
    LawRepresentationKind,
)
from empirical_lawhood.design.identification_evidence import (
    ClaimUnitBinding,
    QualificationScopeSpec,
)
from empirical_lawhood.execution.capabilities import (
    CapabilityKind,
    CapabilityManifest,
    CapabilityPermission,
)

METHOD = "fusion.prospective-finite-response"
CUTOFF = "fusion.native-preaction"
ASSUMPTIONS = (
    "common-native-start",
    "finite-action-menu",
    "nested-numerical-views",
    "simulator-only",
)
BUDGET = ResourceBudget(1, 8 * 1024**3, 0, 86400, 128 * 1024**2, 128 * 1024**2)


def heat_views():
    return tuple(
        NativeToraxView(
            "view.fusion-heat-" + label,
            cells,
            dt,
            D(".04"),
            "linear-theta-fully-implicit",
            "thomas",
            "float64",
            "constant-transport-circular-testing",
        )
        for label, cells, dt in (
            ("primary", 24, D(".001")),
            ("refined", 32, D(".0005")),
        )
    )


def system_for(study):
    policy = AuthorityPolicy(
        "authority." + study,
        "human.selected-operator",
        "fusion.simulation-operator",
        (study,),
        frozenset({WorldKind.NUMERICAL_SIMULATOR}),
        frozenset(
            {
                AuthorityAction.NONACTUATING_PROSPECTIVE_FREEZE,
                AuthorityAction.SIMULATION_EXECUTION,
                AuthorityAction.EVALUATOR_REVEAL,
            }
        ),
        frozenset({SourceAccessClass.NONE}),
        ("exact-source",),
        frozenset({AuthorityAction.LIVE_ACTUATION}),
        BUDGET,
        OutcomeAccess.EVALUATOR_REVEAL,
    )
    if study == CURRENT:
        return build_gym_torax_gym_torax_system(authority_policy=policy)
    base = build_native_torax_system(heat_views(), authority_policy=policy)
    # The qualified relation predicts a core-temperature change. The separate sampled sink is audited at admission.
    return replace(
        base,
        relation=replace(
            base.relation,
            relation_id="fusion.heat-target",
            receiver_quantity_ids=("receiver.delta-core-te",),
        ),
    )


@dataclass(frozen=True, slots=True)
class Payload(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/law-payload"
    model: Nomination
    qualification: Qualification


class Decoder:
    extension_namespace = "fusion-prospective-control"
    payload_schema = Payload.SCHEMA
    decoder_schema = "empirical-lawhood/fusion/prospective-control/law-decoder"
    decoder_version = "1.0.0"

    def decode(self, payload, *, maximum_bytes):
        return decode_canonical_bytes(payload, Payload, maximum_bytes=maximum_bytes)


def manifest(implementation):
    return CapabilityManifest(
        METHOD,
        "1.0.0",
        CapabilityKind.LAW_IDENTIFIER,
        Payload.SCHEMA,
        sha256(Payload.SCHEMA.encode()).hexdigest(),
        (Qualification.SCHEMA,),
        (Payload.SCHEMA,),
        (CapabilityPermission.READ_EXTERNAL_ARTIFACTS,),
        EvidenceCeiling.LOCAL_LAW,
        OutcomeAccess.EVALUATOR_REVEAL,
        BUDGET,
        True,
        False,
        "python",
        "python-3.11",
        True,
        True,
        False,
        ("fusion-held-out-roots",),
        implementation,
    )


def family(system, payload, capability, owner):
    study = payload.model.study
    stem = "fusion." + study
    chart = word(study, "hold" if study == CURRENT else "nominal").denominator_id
    unit = system.independent_unit.unit_id
    views = tuple(v.view_id for v in system.numerical_views)
    assigned = tuple(r.root_id for r in roots(study, "qualification"))
    receivers = system.relation.receiver_quantity_ids
    axes = LawCandidateAxisMap(
        stem + ".axes",
        (
            LawCandidateAxisBinding(
                stem + ".axis",
                stem + ".frozen",
                chart,
                views,
                ("native-finite-response",),
                ("other-actions", "other-preparations", "physical-transport"),
            ),
        ),
    )
    scope = QualificationScopeSpec(
        stem + ".scope",
        stem + ".claim",
        stem + ".population",
        unit,
        assigned,
        tuple(sorted((chart, *views))),
        "whole-preparation",
        unit,
        chart,
        EvidenceCeiling.LOCAL_LAW,
    )
    binding = ClaimUnitBinding(
        stem + ".units",
        scope.claim_id,
        identity(scope.scope_id, scope),
        assigned,
        scope.aggregation_level_id,
    )
    claim = CandidateClaimTemplate(
        stem + ".claim-template",
        stem + ".qualification",
        None,
        scope.claim_id,
        stem + ".law",
        "The development-frozen response bounds hold on the assigned new preparations in each native view.",
        "Complete delivered word, matched native preparation and declared response clock.",
        "Applies to the finite action and preparation chart in this simulator.",
        CausalStrength.SIMULATOR_INTERVENTION,
        EvidenceCeiling.LOCAL_LAW,
        tuple(
            sorted(
                (
                    *system.relation.denominator_quantity_ids,
                    *system.relation.history_quantity_ids,
                    *system.relation.action_quantity_ids,
                )
            )
        ),
        receivers,
        ASSUMPTIONS,
        False,
    )
    tolerance = IP_THRESHOLD if study == CURRENT else HEAT_TOLERANCE
    units = "1" if study == CURRENT else "eV"
    template = LawObligationTemplate(
        template_id=stem + ".template",
        obligations_id=stem + ".obligations",
        support_id=chart,
        validity_id=stem + ".validity",
        uncertainty_id=stem + ".uncertainty",
        closure_id=stem + ".closure",
        structural_convergence_id=stem + ".structural-agreement",
        computability_id=stem + ".computability",
        independent_unit_id=unit,
        physical_unit_count=len(assigned),
        nested_numerical_view_count=len(views),
        information_cutoff_id=CUTOFF,
        chart_ids=(chart,),
        denominator_cell_ids=(chart,),
        action_bounds=(),
        validity_domain_ids=(chart,),
        assumption_ids=ASSUMPTIONS,
        uncertainty_method_key="frozen-development-envelope",
        uncertainty_confidence_level=D(".95"),
        interval_quantity_ids=receivers,
        uncertainty_limitation_codes=(
            "FINITE_COHORT",
            "NO_PHYSICAL_TRANSPORT",
            "NO_POPULATION_COVERAGE_CERTIFICATE",
            "VIEW_SPECIFIC_MAGNITUDE",
        ),
        falsifiers=(
            FalsifierObligationTemplate(
                stem + ".falsifier",
                FalsifierKind.RECEIVER_GATE,
                METHOD,
                "Hold out whole preparations and test every native view, control and frozen bound.",
                "All assigned joint-root tests must pass. Current additionally needs a material one-sided paired lower bound.",
            ),
        ),
        recurrence_cell_ids=(chart,),
        exchange_factor_ids=("native-action", "numerical-view"),
        retained_history_ids=system.relation.history_quantity_ids,
        required_structure_ids=system.computability_envelopes[0].required_structure_ids,
        numerical_view_ids=views,
        structural_tolerances=tuple(
            NamedDecimal(k, tolerance, units) for k in receivers
        ),
        computability_envelope_id=system.computability_envelopes[0].envelope_id,
    )
    nomination = identity("nomination." + study, payload.model)
    ledger = CandidateFamilyLedger(
        stem + ".family",
        identity(system.system_id, system),
        identity(stem + ".observations", payload.qualification),
        METHOD,
        "1.0.0",
        LawMethodKind.NONLINEAR_LOCAL,
        LawRepresentationKind.FINITE_ACTION_OPERATOR,
        chart,
        axes,
        identity(binding.binding_id, binding),
        claim,
        template,
        (
            CandidateFamilyMember(
                stem + ".frozen",
                nomination,
                0,
                CandidateRosterDisposition.ASSESS_REQUIRED,
                (),
            ),
        ),
        ("finite-native-menu",),
        ("all-held-out-preparations",),
        (study,),
        identity(capability.capability_key, capability),
        nomination,
        identity(owner.owner_id, owner),
        stem + ".joint-family",
        "one-joint-all-actions-all-views",
        ("preassigned-preparations",),
        "Nominate on development. Test the entire nominated family jointly on new preparations without refitting.",
        OutcomeAccess.EVALUATOR_REVEAL,
        (VisibilityCeiling.PROSPECTIVE,),
        VisibilityCeiling.PROSPECTIVE,
    )
    return binding, ledger


def issue_law(payload, store, manifests, receipts, plane, implementation):
    model, assessment = payload.model, payload.qualification
    study = model.study
    stem = "fusion." + study
    system = system_for(study)
    capability = manifest(implementation)
    owner = QualificationProofOwner(
        stem + ".proof-owner", METHOD, "1.0.0", implementation
    )
    binding, ledger = family(system, payload, capability, owner)
    if any(
        r.run_id != store.run or r.implementation_commit != store.sha for r in receipts
    ):
        raise ValueError("held-out receipts belong to another run or implementation")
    require_native_custody(
        manifests,
        receipts,
        tuple(row.object_id for row in assessment.panel_ids),
        tuple(row.object_fingerprint for row in assessment.panel_ids),
    )
    selection = store.publish_record(stem + ".observations", assessment)
    unit = "eV" if study == HEAT else "1"
    assigned = tuple(root.root_id for root in roots(study, "qualification"))
    if (
        assessment.nomination != identity("nomination." + study, model)
        or tuple(row.object_id for row in assessment.panel_ids) != assigned
    ):
        raise ValueError(
            "qualification changed its frozen candidate or held-out preparation list"
        )

    class Profile:
        profile = finite_profile(
            owner=owner,
            stem=stem,
            method=METHOD,
            payload_schema=Payload.SCHEMA,
            semantics="Every assigned preparation must satisfy the frozen response map in both numerical views and pass its native controls.",
        )

        def evaluate_candidate(self, system, candidate, decoded):
            widths = tuple(
                NamedDecimal(
                    k,
                    max(((b.upper - b.lower) / 2 for b in model.bounds), default=D(0)),
                    unit,
                )
                for k in system.relation.receiver_quantity_ids
            )
            return finite_assessment(
                owner=owner,
                profile=self.profile,
                candidate=candidate,
                stem=stem,
                custody=decoded == payload
                and candidate.physical_independent_unit_ids == assigned,
                evaluable=assessment.evaluable,
                qualifies=assessment.qualifies,
                assigned_roots=assigned,
                qualification=identity(stem + ".observations", assessment),
                design_artifact=selection,
                metrics=(
                    NamedDecimal("assigned", D(len(assigned)), "1"),
                    NamedDecimal("satisfied", D(sum(assessment.within_bounds)), "1"),
                ),
                widths=widths,
                numerical_floors=tuple(
                    NamedDecimal(v.value_id, D(0), unit) for v in widths
                ),
                failure_reason="HELD_OUT_FUSION_RESPONSE_FAILED",
                unknown_reason="FUSION_NATIVE_OR_CONTROL_UNEVALUABLE",
                probability=D(".95"),
            )

    candidate, result = assemble_finite_law(
        system=system,
        stem=stem,
        method=METHOD,
        cutoff=CUTOFF,
        payload=payload,
        decoder=Decoder(),
        family=ledger,
        binding=binding,
        capability=capability,
        manifests=manifests,
        receipts=receipts,
        metrics=tuple(
            (NamedDecimal("joint-root-satisfied", D(int(v)), "1"),)
            for v in assessment.within_bounds
        ),
        evidence_description="Native assigned root, both numerical views, original deliveries and frozen controls.",
        profile=lambda candidate: Profile(),
        publisher=plane,
        reader=plane,
    )
    for name, obj in (
        (stem + ".scope-family", ledger),
        (stem + ".candidate", candidate),
        (result.result_id, result),
    ):
        store.publish_record(name, obj)
    return system, ledger, candidate, result
