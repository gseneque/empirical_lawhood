# SPDX-License-Identifier: MPL-2.0
"""Check the physical decision and the smaller oxygen receiver on the pinned portfolio."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry import science as portfolio
from empirical_lawhood.domains.rubisco.single_edit_frontier import science
from empirical_lawhood.domains.rubisco.single_edit_frontier.records import FrontierConfig
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.scientific_contributions import ContributionManifest
from empirical_lawhood.api.domain_composition.rubisco_response.frontier import original_portfolio


@pytest.fixture(scope="module")
def calculations():
    path = Path(__file__).parent / "fixtures/rubisco/nomination/source-operands.tar.gz"
    source = portfolio.supply(original_portfolio(path))
    source_id = ObjectIdentity.from_record(source.product_id, source)
    config = FrontierConfig("assess", source_id, ObjectIdentity("test.contribution", ContributionManifest.SCHEMA,
        ContributionManifest.VERSION, "1" * 64))
    census = science.census(replace(config, phase="census"), {"source": source})["product"]
    oxygen = science.oxygen_challenge(replace(config, phase="oxygen"), {"source": source})["product"]
    result = science.assess(config, {"census": census, "oxygen": oxygen})["product"]
    return config, census, oxygen, result


def test_numerical_supply_and_physical_ceiling(calculations):
    _, census, oxygen, result = calculations
    assert len(set(census.edits)) == result.unresolved_edits == 11989
    assert result.target_member_ids == ("gp.i95m",)
    assert result.target_mutants_with_both_reported_endpoints == ()
    assert result.processing_view_assignments == 23978
    assert result.qualified_target_pairs == 0 and result.upper_rival_specificity_advantage is None
    parent, slow, fast = oxygen.cases
    assert slow.carbon_flux == fast.carbon_flux and slow.oxygen_only_flux != fast.oxygen_only_flux
    assert tuple(Fraction(v.recovered_specificity) for v in oxygen.cases) == (238, 357, Fraction(357, 2))
    assert Fraction(result.oxygen_flux_ratio_threshold) == Fraction(11, 10)
    assert Fraction(result.donor_boundary.specificity_transport_threshold) == Fraction(526, 563)
    assert Fraction(slow.kcat_c) / Fraction(parent.kcat_c) == Fraction(11, 10)


def test_missing_assignment_fails_the_receiver(calculations):
    config, census, oxygen, _ = calculations
    with pytest.raises(ValueError, match="Incomplete edit assignment"):
        science.assess(config, {"census": replace(census, edits=census.edits[:-1]), "oxygen": oxygen})


def test_coordinate_maxima_and_exact_near_boundary(calculations):
    _, census, _, _ = calculations
    parent = next(v for v in census.members if v.candidate == "gp.wt")
    def member(name, k, s):
        return replace(parent, candidate=name, edits=("LSU.A1C",), turnover_per_second=Decimal(k),
                       specificity=Decimal(s))
    rows = (parent, member("a", "10.2", "99"), member("b", "10.0", "102"),
            member("c", "10", "100"), member("d", "9.999", "100"))
    result = science.point_ranking(rows, Decimal("1.02"))
    assert result.common_point_maximum == ()
    assert result.pareto_point == ("a", "b")
    assert result.within_factor_of_both == ("b", "c")


def test_joint_bounds_exclude_self_and_keep_an_unbounded_rival():
    def point(value):
        return science.Bounds(Decimal(value), Decimal(value))
    support = {"a": (point("2"), point("3")), "b": (point("1.99"), point("2.99"))}
    result = science.physical_frontier(support, "a", Decimal("1.02"))
    assert result.certified_joint_maxima == ("a",)
    assert result.certified_near_both == ("a", "b")
    assert result.excluded_joint_maxima == ("b",)
    support["c"] = (science.Bounds(Decimal(0), None), point("1"))
    result = science.physical_frontier(support, "a", Decimal("1.02"))
    assert result.certified_joint_maxima == ()
    assert result.target_rival_turnover.upper is None
