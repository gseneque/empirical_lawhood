# SPDX-License-Identifier: MPL-2.0
"""Independently consumable transient kinetic calculation with original typed supply."""

from dataclasses import dataclass, replace
from decimal import Decimal
import json
from typing import ClassVar

from empirical_lawhood.execution.extensions import ExtensionDeclaration
from empirical_lawhood.methods.calculation import Calculation, RecordInput, RecordOutput
from empirical_lawhood.science.identity.authority import ResourceBudget
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord
from empirical_lawhood.domains.rubisco.rubisco_response.disclosed_examples import (
    disclosed_supply,
)
from empirical_lawhood.domains.rubisco.rubisco_response.rate_contracts import (
    PairedRateSupply,
)
from ...kinetic_model import DissolvedGasQuery, FourStateRates, solve_four_state

# Intrinsic WT kcat,C = 4/3 per site per second for the selected rational point.
REFERENCE_TURNOVER_SECONDS = Decimal("0.75")
HORIZONS = tuple(
    REFERENCE_TURNOVER_SECONDS * t for t in map(Decimal, ("0.1", "0.3", "1", "3", "10"))
)


def synthetic_supply(gas_case="mixed"):
    """Both arms and the incomplete scenario are fixed by the independent synthetic design."""
    if gas_case not in ("mixed", "zero-carbon", "zero-reverse"):
        raise ValueError("unknown synthetic kinetic control")
    supply = disclosed_supply(scenario_states=("AVAILABLE", "UNKNOWN"))
    rates = FourStateRates(*map(Decimal, (2, 1, 3, 1, 3, 2, 4, 2)))
    if gas_case == "zero-reverse":
        rates = replace(rates, b=Decimal(0), d_c=Decimal(0), d_o=Decimal(0))
    mutant = replace(rates, a=Decimal(4))
    scenarios = []
    for row in supply.scenarios:
        bindings = tuple(
            replace(
                b,
                wild_type_bounds=(getattr(rates, b.parameter),) * 2,
                mutant_bounds=(getattr(mutant, b.parameter),) * 2,
            )
            for b in row.ledger.bindings
        )
        if row.original_state == "UNKNOWN":
            bindings = tuple(
                replace(
                    b,
                    evidence_kind="UNIDENTIFIED",
                    supplier_route="UNSELECTED",
                    wild_type_bounds=None,
                    mutant_bounds=None,
                    unresolved_requirement_ids=("requirement.independent-rate-source",),
                )
                if b.parameter == "c"
                else b
                for b in bindings
            )
        point = tuple(replace(v, wild_type=rates, mutant=mutant) for v in row.points)
        scenarios.append(
            replace(row, ledger=replace(row.ledger, bindings=bindings), points=point)
        )
    return replace(
        supply,
        query=DissolvedGasQuery(
            Decimal(0 if gas_case == "zero-carbon" else 2), Decimal(3)
        ),
        scenarios=tuple(scenarios),
    )


@dataclass(frozen=True, slots=True)
class TransientSelection(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-response/transient-selection"
    gas_case: str
    horizons_s: tuple[Decimal, ...]
    preparations: tuple[str, ...]

    def __post_init__(self):
        if (
            not self.horizons_s
            or len(self.horizons_s) > 5
            or any(
                type(t) is not Decimal or not t.is_finite() or not 0 < t <= 10
                for t in self.horizons_s
            )
            or self.horizons_s != tuple(sorted(set(self.horizons_s)))
            or not self.preparations
            or len(set(self.preparations)) != len(self.preparations)
            or not set(self.preparations) <= {"point", "mixture", "stationary"}
            or self.gas_case not in ("mixed", "zero-carbon", "zero-reverse")
        ):
            raise ValueError(
                "invalid transient horizon, gas or fixed-preparation selection"
            )


@dataclass(frozen=True, slots=True)
class TransientReturn(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-response/transient-return"
    supply: ObjectIdentity
    selection: ObjectIdentity
    result_json: str

    def __post_init__(self):
        result = json.loads(self.result_json)
        if (
            self.supply.object_schema != PairedRateSupply.SCHEMA
            or self.selection.object_schema != TransientSelection.SCHEMA
            or result["independent_biological_units"] != 0
            or not result["scenarios"]
            or self.result_json
            != json.dumps(
                result, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
        ):
            raise ValueError(
                "invalid source identity, denominator or conditional numerical return"
            )


def calculate(config, inputs):
    from ..transient import conditional_point, stationary_limit

    supply = inputs["supply"]
    if supply.identity != synthetic_supply(config.gas_case).identity:
        raise PermissionError(
            "no independently admitted rate ledger for the requested point"
        )
    scenarios = []
    for row in supply.scenarios:
        arms = []
        for arm in ("wild_type", "mutant"):
            points, limits = [], []
            for point in row.points:
                rates = getattr(point, arm)
                stationary = solve_four_state(
                    rates, supply.query, result_id="kinetics.transient.preparation"
                )
                preparations = {
                    "point": [1.0, 0.0, 0.0, 0.0],
                    "mixture": [0.5, 0.5, 0.0, 0.0],
                    "stationary": [float(p.fraction) for p in stationary.populations],
                }
                for name in config.preparations:
                    limits.append(
                        {
                            "point_id": point.point_id,
                            "preparation_id": name,
                            "result": stationary_limit(
                                rates, supply.query, preparations[name]
                            ),
                        }
                    )
                    for horizon in config.horizons_s:
                        points.append(
                            {
                                "point_id": point.point_id,
                                "preparation_id": name,
                                "horizon_decimal": str(horizon),
                                "result": conditional_point(
                                    rates,
                                    supply.query,
                                    float(horizon),
                                    preparations[name],
                                ),
                            }
                        )
            arms.append(
                {
                    "arm": arm,
                    "points": points,
                    "stationary_limit": limits,
                    "status": row.original_state,
                }
            )
        scenarios.append(
            {
                "id": row.scenario_id,
                "closure": row.closure_alternative,
                "arms": arms,
                "missing": list(row.unresolved_requirement_ids),
                "ledger": row.ledger.identity.to_document(),
            }
        )
    result = {
        "independent_biological_units": 0,
        "scenarios": scenarios,
        "scope": "disclosed conditional points and their common fixed time grid in seconds",
        "reference_turnover_s": str(REFERENCE_TURNOVER_SECONDS),
        "model": "finite-time successor of the four-state kinetic join",
    }
    return {
        "result": TransientReturn(
            supply.identity,
            ObjectIdentity.from_record("selection.kinetic.transient", config),
            json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False),
        )
    }


TRANSIENT = Calculation(
    capability_key="rubisco-kinetic-transient.assess",
    version="1.0.0",
    implementation_id="rubisco-kinetic-transient.float64.v1",
    config_type=TransientSelection,
    inputs=(RecordInput("supply", PairedRateSupply, 4 * 1024**2),),
    outputs=(RecordOutput("result", TransientReturn, 16 * 1024**2),),
    calculate=calculate,
    resources=ResourceBudget(1, 2 * 1024**3, 0, 3600, 16 * 1024**2, 16 * 1024**2),
    applicability="Finite-horizon conditional counts, dwell and supported log-rate responses of admitted synthetic pairs.",
    assumptions=("Preparation and clock are fixed within each perturbation pair.",),
)

EXTENSION = ExtensionDeclaration(
    "rubisco-kinetic-transient", "1.0.0", (TRANSIENT.operation,)
)
