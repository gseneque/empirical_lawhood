# SPDX-License-Identifier: MPL-2.0
"""One deposited-data investigation with three executable, independently recoverable stages."""

from dataclasses import dataclass
import re
from typing import ClassVar

from empirical_lawhood.design.campaigns import (
    CampaignLane,
    CampaignNode,
    CampaignNodeKind,
    CampaignSpec,
    DecisionRight,
)
from empirical_lawhood.design.recursive_authoring import (
    RecursiveOperationSpec,
    RecursiveStudyDraft,
)
from empirical_lawhood.execution.capabilities import (
    CapabilityKind,
    CapabilityPermission,
)
from empirical_lawhood.execution.execution import RunnerResult, TaskOutputPayload
from empirical_lawhood.execution.experiment_preparation import (
    ExperimentProtocolDeclaration,
    ExperimentPreparation,
    ExperimentCensus,
    PreparedExperimentInputs,
)
from empirical_lawhood.execution.extensions import ExtensionDeclaration
from empirical_lawhood.execution.plans import OutputTemplate, ScientificStage
from empirical_lawhood.execution.recursive_provider import (
    RecursiveOperationDeclaration,
    RecursiveScientificHooks,
    RecursiveExecutionProperties,
)
from empirical_lawhood.science.experiments.experimental_design import (
    UnitAllocation,
    IndependentUnit,
    UnitRoleAssignment,
)
from empirical_lawhood.science.evidence.evidence import (
    ClaimSpec,
    EvidenceCeiling,
    OutcomeAccess,
    VisibilityCeiling,
)
from empirical_lawhood.science.identity.authority import (
    AuthorityAction,
    AuthorityPolicy,
    ResourceBudget,
    SourceAccessClass,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.recursive_requirements import (
    DevelopmentStudySpec,
)
from empirical_lawhood.science.models.worlds import WorldKind
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.records.serialization import CanonicalRecord
from empirical_lawhood.science.records.status import LifecycleStatus
from empirical_lawhood.storage.contracts.artifacts import ArtifactProfile, ReceiptCheck

NS = "rubisco-mutant-comparisons"
PROTOCOL = NS + ".published"
ACCESS = OutcomeAccess.DEVELOPMENT_VISIBLE
VISIBLE = VisibilityCeiling.DEVELOPMENT_ONLY
BUDGET = ResourceBudget(1, 2 * 1024**3, 0, None, None, 4 * 1024**2)
QUESTION = "Can the same selector or kinetic relation use a supplied description at comparable loss, coverage and cost?"
STAGES = ("controls", "search", "kinetics", "recovery")


@dataclass(frozen=True, slots=True)
class Selection(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-mutant-comparisons/selection"
    phase: str
    source_manifest: str
    repair_report: str
    protocol_digest: str
    issuer_sha256: str

    def __post_init__(self):
        if self.phase not in STAGES or not all(
            re.fullmatch(r"[0-9a-f]{64}", v)
            for v in (
                self.source_manifest,
                self.repair_report,
                self.protocol_digest,
                self.issuer_sha256,
            )
        ):
            raise ValueError("invalid comparison stage or source pin")

    @property
    def specification_id(self):
        return NS + "." + self.phase

    @property
    def identity(self):
        return ObjectIdentity.from_record(self.specification_id, self)

    @property
    def node_id(self):
        return NS + "." + self.phase + ".measure"


@dataclass(frozen=True, slots=True)
class ArchiveIdentity(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/rubisco-mutant-comparisons/source-selection"
    )
    source_manifest: str
    repair_report: str
    protocol_digest: str
    issuer_sha256: str

    @property
    def identity(self):
        return ObjectIdentity.from_record("sources." + NS, self)


@dataclass(frozen=True, slots=True)
class StageReturn(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-mutant-comparisons/stage-return"
    selection: Selection
    report_sha256: str
    evidence_sha256: str

    def __post_init__(self):
        if not all(
            re.fullmatch(r"[0-9a-f]{64}", v)
            for v in (self.report_sha256, self.evidence_sha256)
        ):
            raise ValueError("invalid scientific return")


def units(s):
    if s.phase == "recovery":
        return ("unit.dms.seed-0",)
    if s.phase == "kinetics":
        return tuple(
            sorted(
                [
                    "unit.gallionella.shared-base",
                    *[f"unit.tobacco.site-{v}" for v in (251, 391, 438, 465, 468, 470)],
                ]
            )
        )
    return tuple(f"unit.{p}.seed-{i}" for p in ("dms", "hoff") for i in range(10))


def root(s):
    world = "world.published-rubisco"
    claim = ClaimSpec(
        "claim." + s.specification_id,
        world,
        "population.published-rubisco",
        QUESTION,
        "Matched search starts and held-site or shared-parent kinetic cases.",
        "unit.assigned-comparison",
        None,
        EvidenceCeiling.NON_PROMOTABLE,
        ACCESS,
        VISIBLE,
        "Retrospective software withholding on public evidence.",
        ("assumption.matched-assay-context",),
    )
    return DevelopmentStudySpec(
        "study." + s.specification_id,
        QUESTION,
        s.identity,
        world,
        WorldKind.ANALYTIC_REFERENCE,
        units(s),
        (),
        (claim,),
        (s.identity,),
    )


def validate_root(s, context):
    if (
        context.node_id != s.node_id
        or context.root != root(s)
        or context.unit_ids != units(s)
        or context.links
        or context.external_inputs
        or context.outcome_access != ACCESS
    ):
        raise ValueError("comparison stage or original cohort differs")


class Runner:
    def __init__(self):
        self.manifest = OP.manifest()

    def execute(self, context):
        try:
            if (
                len(context.input_ports) != 1
                or context.input_ports[0].payload_schema != Selection.SCHEMA
                or len(context.output_ports) != 1
                or context.output_ports[0].payload_schema != StageReturn.SCHEMA
                or context.permissions != self.manifest.permissions
                or context.outcome_access != ACCESS
            ):
                raise ValueError(
                    "comparison worker requires its sealed stage selection"
                )
            s = decode_canonical_bytes(
                context.input_ports[0].read(), Selection, maximum_bytes=4096
            )
            if s.node_id != context.task_id:
                raise ValueError("comparison worker stage changed")
            from .execution import execute_stage

            try:
                product = StageReturn(s, *execute_stage(s))
            except InterruptedError:
                from .execution import interrupt_own_run

                interrupt_own_run()
                raise
            return RunnerResult(
                (TaskOutputPayload(s.node_id + ".product", product.canonical_bytes()),),
                (ReceiptCheck("rubisco-comparison-verified-originals", True, ()),),
            )
        finally:
            for p in context.input_ports:
                p.close()


def factory(**kwargs):
    return Runner()


OP = RecursiveOperationDeclaration(
    capability_key=NS + ".measure",
    capability_version="1.0.0",
    implementation_id=NS + ".measure.v1",
    kind=CapabilityKind.TRANSFORM,
    config_record_type=Selection,
    stage=ScientificStage.TRANSFORM,
    input_ports=(),
    outputs=(
        OutputTemplate(
            "product",
            StageReturn.SCHEMA,
            ArtifactProfile.CANONICAL_JSON,
            "application/json",
            ".json",
        ),
    ),
    permissions=tuple(
        sorted(
            (
                CapabilityPermission.READ_DEVELOPMENT,
                CapabilityPermission.READ_EXTERNAL_ARTIFACTS,
                CapabilityPermission.WRITE_EXTERNAL_ARTIFACTS,
            )
        )
    ),
    evidence_ceiling=EvidenceCeiling.NON_PROMOTABLE,
    outcome_access=ACCESS,
    visibility_ceiling=VISIBLE,
    resources=BUDGET,
    execution_properties=RecursiveExecutionProperties(
        requires_clean_commit=False, deterministic=False
    ),
    conformance_check_ids=("rubisco-comparison-verified-originals",),
    runner_factory=factory,
    record_codecs={c.SCHEMA: c for c in (Selection, StageReturn, ArchiveIdentity)},
    scientific_hooks=RecursiveScientificHooks(
        scientific_operand_sha256s=lambda s: (s.fingerprint(),),
        scientific_unit_ids=units,
        scientific_root_validator=validate_root,
    ),
)


def draft(s):
    study = root(s)
    owner = study.study_id
    action = AuthorityAction.READ_ONLY_EXPLORATION
    policy = AuthorityPolicy(
        owner + ".policy",
        "human.selected-operator",
        "researcher.exposed-development",
        (PROTOCOL,),
        frozenset({WorldKind.ANALYTIC_REFERENCE}),
        frozenset({action}),
        frozenset({SourceAccessClass.NONE}),
        ("published-archive-replay",),
        frozenset(),
        BUDGET,
        ACCESS,
    )
    node = CampaignNode(
        owner + ".proposal",
        CampaignNodeKind.ANALYSIS_PROPOSAL,
        CampaignLane.EXPLORATORY,
        ObjectIdentity.from_record(owner, study),
        (),
        LifecycleStatus.ACTIVE,
    )
    campaign = CampaignSpec(
        owner + ".campaign",
        QUESTION,
        (study.system.object_id,),
        (study.world_id,),
        (study.claims[0].claim_id,),
        BUDGET,
        ObjectIdentity.from_record(policy.policy_id, policy),
        (
            DecisionRight(
                owner + ".right", action, policy.delegate_id, policy.policy_id, True
            ),
        ),
        (node,),
        (node.node_id,),
        (node.node_id,),
        (),
        LifecycleStatus.ACTIVE,
    )
    operation = RecursiveOperationSpec.from_config(
        node_id=s.node_id,
        selection=OP.registration().selection,
        config_id="config." + s.node_id,
        config=s,
        obligation_ids=("obligation." + s.node_id,),
        resource_budget=BUDGET,
    )
    return RecursiveStudyDraft(
        "draft." + s.specification_id,
        QUESTION,
        campaign,
        (),
        (),
        (),
        (operation,),
        (),
        (),
        (s.node_id,),
        development_study=study,
    )


def allocation(s):
    return UnitAllocation(
        "allocation." + s.specification_id,
        (s.identity,),
        tuple(
            IndependentUnit(u, s.specification_id, "family." + NS, (), True)
            for u in units(s)
        ),
        tuple(UnitRoleAssignment(u, "development") for u in units(s)),
    )


def bind_inputs(specification, records, *, files=None):
    source = ArchiveIdentity(
        specification.source_manifest,
        specification.repair_report,
        specification.protocol_digest,
        specification.issuer_sha256,
    )
    if records != {"source": source} or files:
        raise ValueError("stage requires its original source selection")
    return PreparedExperimentInputs({"allocation": allocation(specification)}, records)


def prepare(
    specification,
    *,
    scientific_inputs,
    execution,
    method_inputs=None,
    protocol_bytes=None,
):
    from empirical_lawhood.execution.experiment_preparation import (
        DependencyKind,
        ExperimentDependency,
    )

    s = specification
    if (
        scientific_inputs != bind_inputs(s, method_inputs or {}).scientific_inputs
        or protocol_bytes
    ):
        raise ValueError("original enrolled stage differs")
    dependencies = tuple(
        ExperimentDependency(
            NS + "." + k, DependencyKind.ENVIRONMENT, "Select " + k + "."
        )
        for k in ("environment_id", "output_root", "source_snapshot", "workers")
        if getattr(execution, k) is None
    )
    count = len(units(s))
    return ExperimentPreparation(
        s.identity,
        ExperimentCensus(
            (("assigned-units", count),),
            (("assigned-units", 0 if dependencies else count),),
            (("operations", 1),),
            (("canonical-products", 1),),
            0,
        ),
        dependencies,
        allocation=None if dependencies else allocation(s),
        draft=None if dependencies else draft(s),
        execution=execution,
        specification_record=s,
        design_records=(("sources." + NS, method_inputs["source"]),),
    )


def validate_instance(*, specification, allocation, draft, source_records):
    if (
        len(source_records) != 1
        or source_records[0][0] != "sources." + NS
        or allocation
        != bind_inputs(
            specification, {"source": source_records[0][1]}
        ).scientific_inputs["allocation"]
        or draft != derive_draft(specification)
    ):
        raise ValueError("retained comparison selection changed")


derive_draft = draft
EXTENSION = ExtensionDeclaration(
    extension_id=NS,
    version="1.0.0",
    operations=(OP,),
    protocols=(
        ExperimentProtocolDeclaration(
            PROTOCOL,
            Selection,
            prepare,
            NS + "-experiment",
            maximum_config_bytes=4096,
            input_record_types=(ArchiveIdentity,),
            bind_inputs=bind_inputs,
            validate_instance=validate_instance,
        ),
    ),
)
