# SPDX-License-Identifier: MPL-2.0
from dataclasses import replace
from decimal import Decimal

import pytest

from empirical_lawhood.domains.materials.superconductivity.archive_investigations.records import (
    Baseline, Case, Config, NS, Panel, Return, assess,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity


def case():
    return Case("job.a", "Sn", "run.a", "Tc", "K", Decimal(5), None, None)


def panels(observation):
    baseline = Panel("panel.before", "mesh-stopping", "forward", (("source", "a" * 64),), (case(),))
    returned = replace(baseline, panel_id="panel.after", direction="observe", cases=(observation,))
    config = Config("assess", baseline.problem, ObjectIdentity.from_record(baseline.panel_id, baseline),
                    ObjectIdentity.from_record(returned.panel_id, returned))
    return config, {"forward": Baseline(baseline), "observe": Return(returned)}


def test_strict_threshold_and_incomplete_observations():
    assigned = case()
    assert assigned.verdict() == "UNEVALUABLE"
    assert replace(assigned, lower=Decimal(5)).verdict() == "UNEVALUABLE"
    assert replace(assigned, upper=Decimal(5)).verdict() == "FALSIFIED"
    assert replace(assigned, lower=Decimal("5.001")).verdict() == "SATISFIED"
    assert replace(assigned, lower=Decimal(4), upper=Decimal(6)).verdict() == "UNEVALUABLE"
    with pytest.raises(ValueError, match="Reversed"):
        replace(assigned, lower=Decimal(6), upper=Decimal(4))
    with pytest.raises(ValueError, match="finite"):
        replace(assigned, upper=Decimal("Infinity"))


def test_assessment_binds_units_and_specimen_even_when_both_sources_are_authentic():
    returned = replace(case(), lower=Decimal("6.14"))
    config, inputs = panels(returned)
    result = assess(config, inputs)["product"]
    decision, = result.decisions
    assert (decision.independent_unit, decision.baseline, decision.returned) == ("Sn", "UNEVALUABLE", "SATISFIED")
    for port, value in inputs.items():
        assert getattr(result, port) == ObjectIdentity.from_record(NS + "." + port, value)
    for changed in (replace(returned, independent_unit="Pb"), replace(returned, unit="meV"),
                    replace(returned, locator="different-mesh"), replace(returned, strict_threshold=Decimal(4))):
        config, inputs = panels(changed)
        with pytest.raises(ValueError, match="coordinate"):
            assess(config, inputs)


def test_duplicate_assignments_are_rejected():
    _, inputs = panels(case())
    with pytest.raises(ValueError, match="unique"):
        replace(inputs["forward"].panel, cases=(case(), case()))
