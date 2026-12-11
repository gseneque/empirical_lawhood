# SPDX-License-Identifier: MPL-2.0
"""The RA5 comparison and original pre-evaluation nomination, from icf-yolo 0ce19a19."""

from decimal import Decimal

from empirical_lawhood.design.response_algebra import (
    ActionAlphabetSpec,
    ActionWordDesignSpec,
    EquivalenceSpec,
    MultiplicityKind,
    MultiplicitySpec,
    NonadaptiveStoppingSpec,
    PlannedActionLetter,
    PlannedActionWord,
    ResponseAlgebraProtocolSpec,
    StructuralClassHypothesis,
    WordExecutionMode,
)
from empirical_lawhood.methods.response_algebra import ResponseAlgebraMethodConfig
from empirical_lawhood.methods.response_algebra_protocol import (
    RESPONSE_ALGEBRA_EVALUATOR_KEY,
)
from empirical_lawhood.science.evidence.evidence import (
    EvidenceCeiling,
    OutcomeAccess,
    VisibilityCeiling,
)
from empirical_lawhood.science.identity.authority import ResourceBudget
from empirical_lawhood.science.response.response_algebra import (
    SignatureAxis,
    SignatureCriterion,
    StructuralClassDefinition,
    StructuralClassPrototype,
    prototype_class_definitions,
)
from .experiment import (
    GymToraxResponseAlgebraSpec,
    GYM_TORAX_RESPONSE_ALGEBRA_HORIZON_ID,
    _WORD_EVENTS,
    _WORD_IDS,
)
from .records import GymToraxPhase


def primary_hypothesis():
    criteria = tuple(
        SignatureCriterion(SignatureAxis(axis), values)
        for axis, values in (
            ("PORT_MATERIALITY", ("MIXED", "NULL")),
            ("SEQUENTIAL_COMPOSITION", ("BELOW_RESOLUTION",)),
            ("SIMULTANEOUS_COMPOSITION", ("BELOW_RESOLUTION",)),
            ("TEMPORAL_COMPOSITION", ("STATIONARY_SEMIGROUP",)),
        )
    )
    definition = StructuralClassDefinition(
        "gym-torax-stationary-semigroup-composition-null-at-resolution",
        StructuralClassPrototype("TEMPORAL_COCYCLE__COMPOSITION_NULL_AT_RESOLUTION"),
        criteria,
    )
    return StructuralClassHypothesis(
        hypothesis_id="hypothesis.gym-torax-stationary-semigroup-composition-null",
        class_definition=definition,
        primary=True,
        decisive_falsifier_ids=(
            "falsifier.constituent-port-not-material",
            "falsifier.equal-lag-stationarity-opposed",
            "falsifier.heldout-composition-above-equivalence",
            "falsifier.local-state-not-closed",
            "falsifier.wrong-horizon-specificity-opposed",
        ),
    )


def build_gym_torax_protocol(
    *,
    spec: GymToraxResponseAlgebraSpec,
    method_config: ResponseAlgebraMethodConfig,
) -> ResponseAlgebraProtocolSpec:
    letters = (
        PlannedActionLetter(
            "a", "ip", Decimal(1), "1", Decimal(2), "s", "gym-torax-word-clock", None
        ),
        PlannedActionLetter(
            "b", "ecrh", Decimal(1), "1", Decimal(2), "s", "gym-torax-word-clock", None
        ),
    )
    words = []
    for word_id in _WORD_IDS:
        events = _WORD_EVENTS[word_id]
        if word_id == "identity":
            mode = WordExecutionMode.IDENTITY
        elif word_id == "simultaneous-a-b":
            mode = WordExecutionMode.SIMULTANEOUS
        else:
            mode = WordExecutionMode.SEQUENTIAL
        words.append(
            PlannedActionWord(
                word_id=word_id,
                mode=mode,
                letter_ids=tuple(sorted(value[0] for value in events))
                if mode is WordExecutionMode.SIMULTANEOUS
                else tuple(value[0] for value in events),
                slot_offsets=tuple(Decimal(value[1] - 116) for value in events),
            )
        )
    definitions = prototype_class_definitions()
    primary = primary_hypothesis()
    hypotheses = [primary]
    for definition in definitions:
        if definition.class_id == primary.class_definition.class_id:
            continue
        hypotheses.append(
            StructuralClassHypothesis(
                hypothesis_id=f"hypothesis.gym-torax.{definition.class_id}",
                class_definition=definition,
                primary=False,
                decisive_falsifier_ids=(f"falsifier.{definition.class_id}",),
            )
        )
    equivalence_specs = tuple(
        EquivalenceSpec(
            equivalence_id=f"equivalence.{criterion.coordinate_id}",
            receiver_id=criterion.coordinate_id,
            native_unit=criterion.native_unit,
            numerical_or_observation_floor_upper=criterion.floor_upper,
            equivalence_width=criterion.equivalence_width,
            constituent_materiality_lower=criterion.materiality_lower,
            confidence_level=method_config.confidence_level,
        )
        for criterion in method_config.receiver_criteria
    )
    development_ids = tuple(
        value.cell_id
        for value in spec.cells
        if value.phase is GymToraxPhase.DEVELOPMENT
    )
    evaluation_ids = tuple(
        value.cell_id for value in spec.cells if value.phase is GymToraxPhase.EVALUATION
    )
    return ResponseAlgebraProtocolSpec(
        protocol_id="protocol.gym-torax-response-algebra-v1",
        relation_id="relation.gym-torax-d-h-a-r-tau-v1",
        method_key=method_config.method_key,
        method_version=method_config.method_version,
        evaluator_key=RESPONSE_ALGEBRA_EVALUATOR_KEY,
        word_design=ActionWordDesignSpec(
            design_id="word-design.gym-torax-response-algebra-v1",
            alphabet=ActionAlphabetSpec(
                alphabet_id="alphabet.gym-torax-ip-ecrh-v1",
                letters=letters,
            ),
            words=tuple(sorted(words, key=lambda value: value.word_id)),
            primary_pair=spec.primary_pair,
            receiver_ids=tuple(
                sorted(value.coordinate_id for value in method_config.receiver_criteria)
            ),
            horizon_ids=(GYM_TORAX_RESPONSE_ALGEBRA_HORIZON_ID,),
            development_unit_ids=development_ids,
            evaluation_unit_ids=evaluation_ids,
            randomization_seed=260612923,
        ),
        equivalence_specs=tuple(
            sorted(equivalence_specs, key=lambda value: value.equivalence_id)
        ),
        class_hypotheses=tuple(
            sorted(hypotheses, key=lambda value: value.hypothesis_id)
        ),
        multiplicity=MultiplicitySpec(
            multiplicity_id="multiplicity.gym-torax-primary-pair-v1",
            kind=MultiplicityKind.PRIMARY_PAIR,
            family_ids=("family.gym-torax-ip-ecrh",),
            error_rate=Decimal("0.05"),
        ),
        stopping=NonadaptiveStoppingSpec(
            stopping_id="stopping.gym-torax-response-algebra-v1",
            maximum_preparations=28,
            maximum_words_per_preparation=20,
            maximum_invalid_unit_fraction=Decimal(0),
            maximum_retries=0,
        ),
        resource_budget=ResourceBudget(
            cpu_cores=4,
            memory_bytes=16 * 1024**3,
            gpu_devices=0,
            wall_time_seconds=10800,
            source_scan_bytes=64 * 1024**2,
            output_bytes=8 * 1024**3,
        ),
        evidence_ceiling=EvidenceCeiling.LOCAL_LAW,
        outcome_access=OutcomeAccess.EVALUATOR_REVEAL,
        parent_visibility_ceilings=(VisibilityCeiling.PROSPECTIVE,),
        visibility_ceiling=VisibilityCeiling.PROSPECTIVE,
        prohibited_component_ids=spec.prohibited_component_ids,
    )
