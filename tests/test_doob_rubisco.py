# SPDX-License-Identifier: MPL-2.0
"""Reference physics, excluded-construction ancestry, and finite cost controls."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import numpy as np
import pytest

from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join import transient
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_model import (
    DissolvedGasQuery,
    FourStateRates,
)
from empirical_lawhood.domains.rubisco.rubisco_response.retained_operand import (
    MolecularCorrespondence,
    RetainedAdmission,
    RetainedOperand,
    STAGES,
)
from empirical_lawhood.methods.doob_response.allocation import (
    finite_mutation_split,
    paired_effect_error,
    propose_sampling_allocation,
)
from empirical_lawhood.methods.doob_response.jump import tilted_mgf
from empirical_lawhood.science.records.decoding import decode_canonical_bytes


def rates():
    return FourStateRates(*map(Decimal, (2, 1, 3, 1, 3, 2, 4, 2)))


@pytest.mark.numerical(
    oracle="exact rational four-state point, transient tilted moments and linearized forward flux"
)
def test_four_state_join_reuses_the_exact_stationary_owner():
    r, gas = rates(), DissolvedGasQuery(Decimal(2), Decimal(3))
    p = np.array([41 / 75, 2 / 15, 4 / 25, 4 / 25])
    result = transient.conditional_point(r, gas, 1.0, p, log_rate_covariance=np.eye(8))
    np.testing.assert_allclose(result["mean"][:2], [4 * 4 / 25, 2 * 4 / 25], atol=1e-13)
    assert (
        result["maximum_discrepancy"] < 1e-12
        and result["independent_biological_units"] == 0
    )
    law = transient.four_state_reference(r, gas, 1.0, p)
    np.testing.assert_allclose(p @ law.generator(0), 0.0, atol=1e-15)
    direction = np.array([1.0, -0.5, 0.2, 0.1, 0.0, 0.0, 0.0])
    value = tilted_mgf(law, direction * 1e-4j)
    np.testing.assert_allclose(value.imag / 1e-4, direction @ result["mean"], atol=2e-8)
    np.testing.assert_allclose(
        -2 * np.log(abs(value)) / 1e-8,
        direction @ (np.array(result["C0"]) + result["Cd"]) @ direction,
        atol=2e-7,
    )
    for h in (0.001, 0.0005):
        means = []
        for sign in (-1, 1):
            perturbed = replace(r, c=r.c * Decimal(str(np.exp(sign * h))))
            model = transient.four_state_reference(perturbed, gas, 1.0, p)
            means.append(tilted_mgf(model, 1j * 1e-9 * direction).imag / 1e-9)
        np.testing.assert_allclose(
            (means[1] - means[0]) / (2 * h),
            direction @ np.array(result["R"])[:, 2],
            atol=1e-7,
        )
    zero = transient.conditional_point(
        replace(r, b=Decimal(0)),
        replace(gas, co2_um=Decimal(0)),
        0.5,
        [1.0, 0.0, 0.0, 0.0],
    )
    assert not zero["supported"][1] and not zero["supported"][2]
    assert zero["mean"][0] == 0.0 and zero["log_endpoint_covariance"] is None


def test_transitive_refusal_precedes_payload_access():
    payload = b"independently fabricated example"

    def node(key, status, parents=(), field="endpoint"):
        return RetainedOperand(
            key,
            "fixture-source-v1",
            "fixture-member",
            sha256(payload).hexdigest(),
            "derived" if parents else "original",
            tuple(n.identity for n in parents),
            "fabricated-material",
            "one-independent-source",
            field,
            status,
            ("assay", "historical-work"),
            "independent test inventory",
        )

    clean = node("source.assay", "source")
    bad = node("source.bad", "excluded")
    held = node("source.core", "held")
    stock = node("derived.stock", "derived", (bad,))
    cache = node("derived.cache", "derived", (stock,))
    fit = node("derived.fit", "derived", (clean, held))
    mixed = node("mixed.assay", "derived", (clean, fit))
    price = replace(
        node("cost.elapsed", "cost-only", (stock,), "elapsed_seconds"),
        payload_sha256=sha256(b"2.5").hexdigest(),
    )
    broken = node("unknown.parent", "derived", (node("missing.root", "source"),))
    nodes = (clean, bad, held, stock, cache, fit, mixed, price, broken)
    pins = [n.identity for n in nodes]
    restored = tuple(
        decode_canonical_bytes(
            n.canonical_bytes(), RetainedOperand, maximum_bytes=65536
        )
        for n in nodes
    )
    ledger = RetainedAdmission(restored, pins)
    for stage in STAGES:
        for row in nodes[1:]:
            with pytest.raises(PermissionError):
                ledger.read(
                    row.identity,
                    lambda _: pytest.fail("blocked material was opened"),
                    use="assay",
                    stage=stage,
                )
        assert (
            ledger.read(clean.identity, lambda _: payload, use="assay", stage=stage)
            == payload
        )
        assert (
            ledger.read(
                price.identity,
                lambda _: b"2.5",
                use="historical-work",
                stage=stage,
                economic=True,
            )
            == b"2.5"
        )
        with pytest.raises(PermissionError):
            ledger.read(
                stock.identity,
                lambda _: pytest.fail("science leaked into economics"),
                use="historical-work",
                stage=stage,
                economic=True,
            )
    with pytest.raises(ValueError, match="bytes"):
        ledger.read(
            clean.identity, lambda _: b"other member", use="assay", stage="read"
        )
    original = MolecularCorrespondence(
        "fixture",
        "mature",
        ("atom-a", "atom-b"),
        "site-one",
        "ligand",
        "PBC",
        "nm",
        "physical-time",
    )
    for changed in (
        replace(original, site="two"),
        replace(original, processing="precursor"),
        replace(original, atom_roles=("b", "a")),
    ):
        with pytest.raises(ValueError):
            changed.require(original, timed=True)
    for clock in (None, "optimizer-iteration"):
        changed = replace(original, clock=clock)
        with pytest.raises(ValueError):
            changed.require(changed, timed=True)


@pytest.mark.numerical(
    oracle="two-point common support with independently assigned masses and direct subtraction"
)
def test_ordered_finite_effects():
    assert paired_effect_error(0.25, 0.5, paired_errors=[[0.2, 0.4], [-0.1, -0.1]]) == {
        "triangle_bound": 0.75,
        "paired_signed_errors": [0.2, 0.0],
    }
    split = finite_mutation_split(
        [0.75, 0.25],
        [0.25, 0.75],
        [0.0, 2.0],
        [1.0, 4.0],
        correspondence="same synthetic sites",
    )
    assert split == {
        "total": 2.75,
        "preparation_first": [1.0, 1.75],
        "conditional_first": [1.25, 1.5],
        "interaction": 0.5,
    }
    equal = finite_mutation_split(
        [0.75, 0.25],
        [0.75, 0.25],
        [0.0, 2.0],
        [1.0, 4.0],
        correspondence="same synthetic sites",
    )
    assert equal["interaction"] == 0
    with pytest.raises(ValueError, match="support"):
        finite_mutation_split(
            [1.0, 0.0],
            [0.0, 1.0],
            [0.0, 2.0],
            [1.0, 4.0],
            correspondence="same synthetic sites",
        )


@pytest.mark.numerical(oracle="exhaustive feasible (N,m) pairs on each integer budget")
def test_allocation_on_every_budget():
    for vp, vd in ((1.0, 3.0), (0.0, 1.0), (1.0, 0.0)):
        for budget in range(15, 59):
            result = propose_sampling_allocation(
                vp, vd, 3, 2, budget, minimum_preparations=2, fixed_cost=1
            )
            best = min(
                (vp + vd / m) / n
                for n in range(2, budget)
                for m in range(1, budget)
                if 1 + n * (3 + 2 * m) <= budget
            )
            assert result.cost <= budget and result.variance == best
