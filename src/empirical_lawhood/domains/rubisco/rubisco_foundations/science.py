# SPDX-License-Identifier: MPL-2.0
"""Molecular interval arithmetic at the receiver actually selected.

No point estimate is substituted for absent support. Joint realization keys
remain intact through the alternative and processing-view conjunctions.
"""
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
from fractions import Fraction

from .records import Bounds, MolecularAssessment, MolecularStageConfig, QuantityResult, ZERO, ONE


def _upper_sum(values):
    return None if any(value is None for value in values) else _decimal(sum(map(Fraction, values), Fraction(0)), upper=True)


def _lower_sum(values):
    return _decimal(sum(map(Fraction, values), Fraction(0)))


def _decimal(value, *, upper=False):
    with localcontext() as context:
        context.prec = 80
        context.rounding = ROUND_CEILING if upper else ROUND_FLOOR
        return Decimal(value.numerator) / Decimal(value.denominator)


def multiply(left, right):
    """Nonnegative outer product, including exact zero times an open bound."""
    low = _decimal(Fraction(left.lower) * Fraction(right.lower))
    if left.upper == 0 or right.upper == 0:
        return Bounds(low, ZERO)
    high = None if left.upper is None or right.upper is None else _decimal(Fraction(left.upper) * Fraction(right.upper), upper=True)
    return Bounds(low, high)


def quotient(numerator, denominator):
    """Nonnegative ratio enclosure; zero denominator support stays open."""
    if denominator.upper == 0:
        return Bounds(ZERO, None)
    low = ZERO if denominator.upper is None else _decimal(Fraction(numerator.lower) / Fraction(denominator.upper))
    high = None if numerator.upper is None or denominator.lower == 0 else _decimal(Fraction(numerator.upper) / Fraction(denominator.lower), upper=True)
    return Bounds(low, high)


def measured_specificity(*, carbon_flux, oxygen_flux, free_carbon_activity, free_oxygen_activity):
    """Productive initial-rate specificity from matched measured free activities."""
    from .records import bounded
    for value in (carbon_flux, oxygen_flux, free_carbon_activity, free_oxygen_activity):
        bounded(value)
    return multiply(quotient(carbon_flux, oxygen_flux), quotient(free_oxygen_activity, free_carbon_activity))


def _result(config, quantities, assessed, unresolved, disposition=None):
    unresolved = tuple(sorted(set(unresolved)))
    if disposition is None:
        disposition = "UNRESOLVED" if unresolved else "SUPPORTED"
    return MolecularAssessment(config.identity, config.stage, disposition,
        tuple(sorted(quantities, key=lambda row: row.quantity_id)), len(config.expected_assignment_ids),
        assessed, config.independent_parent_ids, config.source_records, unresolved)


def _quantity(name, unit, low, high, disposition, explanation):
    return QuantityResult(name, unit, Bounds(low, high), disposition, explanation)


def assess_surface(config):
    grouped = defaultdict(list)
    for row in config.surfaces:
        grouped[(row.material_id, row.geometry_id)].append(row)
    quantities, unresolved, accepted, paired = [], [], 0, defaultdict(list)
    for key, rows in sorted(grouped.items()):
        name = ".".join(key)
        candidates = [row for row in rows if row.role == "candidate"]
        references = [row for row in rows if row.role == "reference"]
        if len(candidates) != 1 or not references:
            raise ValueError("each assigned geometry requires one candidate and at least one independent reference start")
        candidate = candidates[0]
        match_fields = ("coordinates_sha256", "environment_sha256", "proton_map_sha256", "composition_id", "charge", "spin",
            "kcx_direction", "his302_direction")
        if any(any(getattr(ref, field) != getattr(candidate, field) for field in match_fields) for ref in references):
            raise ValueError("surface comparison changes nuclei, environment, proton mapping, composition, charge or spin")
        if any(ref.initialization_id == candidate.initialization_id or ref.source == candidate.source for ref in references):
            raise ValueError("reference cannot reuse the candidate's exact electronic start or returned source")
        # Failed assigned starts remain in the report and prevent an unqualified closure.
        if not all(row.converged for row in rows):
            unresolved.append("surface.failed-or-unreturned." + name)
            continue
        by_settings = defaultdict(list)
        for row in references:
            by_settings[row.settings].append(row)
        stable = True
        for settings, starts in sorted(by_settings.items(), key=lambda item: item[0].object_fingerprint):
            if len({r.initialization_id for r in starts}) != len(starts) or len({r.source for r in starts}) != len(starts):
                raise ValueError("independent reference starts duplicate their original initialization or source")
            reference_energies = [row.energy_hartree for row in starts]
            spread = max(reference_energies) - min(reference_energies)
            stable = stable and spread <= config.energy_tolerance_hartree
            quantities.append(_quantity(name + ".reference-energy-spread." + settings.object_fingerprint[:16], "hartree", spread, spread,
                "SUPPORTED" if spread <= config.energy_tolerance_hartree else "CONTRADICTED",
                "Independent converged starts at identical nuclei and identical electronic settings."))
        gradients = [row.gradient_check_error_hartree_per_bohr for row in rows]
        if any(value is None for value in gradients) or max(gradients) > config.force_tolerance_hartree_per_bohr:
            unresolved.append("surface.gradient-audit." + name)
        for direction in ("kcx", "his302"):
            field = "force_" + direction + "_hartree_per_bohr"
            error = max(abs(getattr(candidate, field) - getattr(ref, field)) for ref in references)
            quantities.append(_quantity(name + ".force-error." + direction, candidate.gradient_unit, error, error,
                "SUPPORTED" if error <= config.force_tolerance_hartree_per_bohr else "CONTRADICTED",
                "Signed force projections retain the declared atom direction."))
        if not stable:
            unresolved.append("surface.competing-electronic-solutions." + name)
        # Compare geometry energy differences only inside one composition, charge and spin.
        paired[(candidate.material_id, candidate.composition_id, candidate.charge, candidate.spin,
            candidate.settings.object_fingerprint, candidate.environment_sha256)].append(
            (candidate, references))
        accepted += len(rows)
    for group, entries in sorted(paired.items()):
        if len(entries) < 2:
            unresolved.append("surface.missing-relative-energy." + group[0])
            continue
        base, base_refs = entries[0]
        for candidate, refs in entries[1:]:
            candidate_delta = candidate.energy_hartree - base.energy_hartree
            if {row.settings for row in refs} != {row.settings for row in base_refs}:
                unresolved.append("surface.unmatched-reference-settings." + candidate.geometry_id)
            reference_deltas = [row.energy_hartree - anchor.energy_hartree for row in refs for anchor in base_refs
                if row.settings == anchor.settings]
            if not reference_deltas:
                continue
            error = max(abs(candidate_delta - value) for value in reference_deltas)
            quantities.append(_quantity(candidate.material_id + "." + candidate.geometry_id + ".relative-energy-error",
                "hartree", error, error,
                "SUPPORTED" if error <= config.energy_tolerance_hartree else "CONTRADICTED",
                "Within-material energy difference from " + base.geometry_id + "; no raw WT/mutant subtraction."))
    failed = any(row.disposition == "CONTRADICTED" for row in quantities)
    return _result(config, quantities, accepted, unresolved,
        "CONTRADICTED" if failed else "UNRESOLVED" if unresolved else "SUPPORTED")


def assess_population(config):
    groups = defaultdict(list)
    for row in config.population_modes:
        groups[(row.material_id, row.independent_parent_id)].append(row)
    quantities, unresolved = [], []
    for material_key, rows in sorted(groups.items()):
        material = ".".join(material_key)
        if sum(Fraction(r.occupancy.lower) for r in rows) > 1 or sum(Fraction(r.occupancy.upper) for r in rows) < 1:
            raise ValueError("population intervals exclude a normalized complete occupancy distribution")
        if any(r.support == "UNIDENTIFIED" for r in rows):
            unresolved.append("population.unknown-prevalence." + material)
        for gas in ("carbon", "oxygen"):
            arrivals = [multiply(row.occupancy, getattr(row, gas + "_arrival_per_activity_per_second")) for row in rows]
            products = [multiply(a, getattr(row, gas + "_commitment")) for a, row in zip(arrivals, rows, strict=True)]
            low = _lower_sum([v.lower for v in products])
            high = _upper_sum([v.upper for v in products])
            quantities.append(_quantity(material + "." + gas + ".productive-efficiency", "1/(activity*s)", low, high,
                "UNRESOLVED" if high is None or any(r.support == "UNIDENTIFIED" for r in rows) else "SUPPORTED",
                "Outer enclosure of sum_h p(h) a_gas(h) q_gas(h); supplied dependence remains in its source."))
            for index, (row, incoming) in enumerate(zip(rows, arrivals, strict=True)):
                other = [value for j, value in enumerate(arrivals) if j != index]
                other_low = sum((Fraction(v.lower) for v in other), Fraction(0))
                other_high = _upper_sum([v.upper for v in other])
                lower_denominator = None if other_high is None else Fraction(incoming.lower) + Fraction(other_high)
                upper_denominator = None if incoming.upper is None else Fraction(incoming.upper) + other_low
                low = ZERO if lower_denominator is None or lower_denominator == 0 else _decimal(Fraction(incoming.lower) / lower_denominator)
                high = ONE if upper_denominator is None or upper_denominator == 0 else _decimal(Fraction(incoming.upper) / upper_denominator, upper=True)
                quantities.append(_quantity(row.mode_id + "." + gas + ".arrival-weight", "1", low, high,
                    "UNRESOLVED" if low != high else "SUPPORTED", "Arrival weight differs from occupancy when encounter coefficients differ."))
    return _result(config, quantities, len(config.population_modes), unresolved)


def assess_fate(config):
    quantities, unresolved, selected = [], [], 0
    parent_scores = defaultdict(lambda: [Fraction(0), Fraction(0), 0])
    for row in config.fate_rows:
        if not row.selected_for_audit:
            continue
        selected += 1
        if row.outcome in ("CARBON", "OXYGEN", "RETURN", "CENSORED"):
            observed = ("CARBON", "OXYGEN", "RETURN", "CENSORED").index(row.outcome)
            score = sum((Fraction(p) - (1 if i == observed else 0)) ** 2 for i, p in enumerate(row.probabilities))
            exact_low, exact_high = score, score
        else:
            possible = [sum((Fraction(p) - (1 if i == event else 0)) ** 2 for i, p in enumerate(row.probabilities))
                for event in range(4)]
            exact_low, exact_high = min(possible), max(possible)
            unresolved.append("fate.unobserved-outcome." + row.assignment_id)
        score_bound = Bounds(_decimal(exact_low), _decimal(exact_high, upper=True))
        quantities.append(QuantityResult(row.assignment_id + ".brier", "1", score_bound,
            "UNRESOLVED" if score_bound.lower != score_bound.upper else "SUPPORTED",
            "Horizon-fate loss; selected audit probability remains in the population estimator."))
        group = parent_scores[row.independent_parent_id]
        group[0] += exact_low / Fraction(row.inclusion_probability)
        group[1] += exact_high / Fraction(row.inclusion_probability)
        group[2] += 1
        complete = row.outcome in ("CARBON", "OXYGEN", "RETURN")
        upper = row.observed_cycle_seconds if complete else (None if row.remaining_time_upper_seconds is None
            else row.observed_cycle_seconds + row.remaining_time_upper_seconds)
        quantities.append(_quantity(row.assignment_id + ".cycle-time", "s", row.observed_cycle_seconds, upper,
            "UNRESOLVED" if upper is None or not complete else "SUPPORTED",
            "Includes preparation, entry, processing and readiness where required by the issued receiver."))
        if upper is None:
            unresolved.append("fate.open-time-tail." + row.assignment_id)
        lower_error = (ZERO if upper is None and row.predicted_cycle_seconds >= row.observed_cycle_seconds
            or upper is not None and row.observed_cycle_seconds <= row.predicted_cycle_seconds <= upper
            else min(abs(row.predicted_cycle_seconds - row.observed_cycle_seconds),
                abs(row.predicted_cycle_seconds - upper) if upper is not None else Decimal("Infinity")))
        upper_error = None if upper is None else max(abs(row.predicted_cycle_seconds - row.observed_cycle_seconds),
            abs(row.predicted_cycle_seconds - upper))
        quantities.append(_quantity(row.assignment_id + ".time-absolute-error", "s", lower_error, upper_error,
            "UNRESOLVED" if upper_error is None or lower_error != upper_error else "SUPPORTED",
            "Prediction issued before reference access; no optimizer or host clock substitution."))
    # Each independent parent has equal mass. All its descendants stay nested.
    groups = defaultdict(list)
    for row in config.fate_rows:
        groups[row.independent_parent_id].append(row)
    count = Decimal(len(groups))
    low = _decimal(sum(parent_scores[parent][0] / len(rows) for parent, rows in groups.items()) / len(groups))
    high = _decimal(sum(parent_scores[parent][1] / len(rows) for parent, rows in groups.items()) / len(groups), upper=True)
    quantities.append(_quantity("population.horvitz-thompson-brier", "1", low, high, "ESTIMATE",
        "Equal original-parent weight; within-parent path losses are averaged before inclusion-probability correction."))
    epsilon = ZERO
    if config.audit_sampling == "INDEPENDENT_BERNOULLI_PARENTS":
        # Conditional on the complete assigned finite population and issued forecasts,
        # independent inclusion indicators give a Hoeffding interval. Brier loss <= 2.
        width_squares = sum((Decimal(2) / rows[0].inclusion_probability) ** 2 for rows in groups.values()
            if rows[0].inclusion_probability < 1)
        epsilon = ((Decimal(2) / config.audit_alpha).ln() * width_squares / Decimal(2)).sqrt() / count
        epsilon = epsilon * (ONE + Decimal("1e-60"))
    clamp = lambda value: max(ZERO, min(Decimal(2), value))
    audit_bounds = Bounds(clamp(low - epsilon), clamp(high + epsilon))
    quantities.append(QuantityResult("population.audit-brier-support", "1", audit_bounds,
        "CONTRADICTED" if audit_bounds.lower > config.maximum_brier_score else
        "SUPPORTED" if audit_bounds.upper <= config.maximum_brier_score else "UNRESOLVED",
        "Complete-census enclosure or conditional design-based Hoeffding interval at the selected alpha; no new-population coverage."))
    if not selected:
        unresolved.append("fate.no-audited-outcome")
    else:
        if config.maximum_time_absolute_error_seconds is None:
            unresolved.append("fate.time-tolerance-not-selected")
    complete_audit = selected == len(config.fate_rows) and all(row.inclusion_probability == 1 for row in config.fate_rows)
    failed = audit_bounds.lower > config.maximum_brier_score or complete_audit and any(
        row.quantity_id.endswith(".time-absolute-error") and config.maximum_time_absolute_error_seconds is not None
        and row.bounds.lower > config.maximum_time_absolute_error_seconds for row in quantities)
    if audit_bounds.upper > config.maximum_brier_score:
        unresolved.append("fate.brier-error-bound-open")
    for quantity in quantities:
        if quantity.quantity_id.endswith(".time-absolute-error") and config.maximum_time_absolute_error_seconds is not None:
            if quantity.bounds.upper is None or quantity.bounds.upper > config.maximum_time_absolute_error_seconds:
                unresolved.append("fate.time-error-bound-open." + quantity.quantity_id)
    if not complete_audit:
        unresolved.append("fate.assigned-audit-not-complete")
    return _result(config, quantities, selected, unresolved, "CONTRADICTED" if failed else
        "UNRESOLVED" if unresolved else "SUPPORTED")


def _criterion(value, *, strict):
    if value.lower > 1 if strict else value.lower >= 1:
        return "SUPPORTED"
    if value.upper is not None and (value.upper <= 1 if strict else value.upper < 1):
        return "CONTRADICTED"
    return "UNRESOLVED"


def _aggregate(outcomes, policy):
    if not outcomes:
        return "UNRESOLVED"
    if all(v == "SUPPORTED" for v in outcomes):
        return "SUPPORTED"
    if all(v == "CONTRADICTED" for v in outcomes) or (
            policy == "ROBUST_FOR_EVERY_SELECTED_ALTERNATIVE" and "CONTRADICTED" in outcomes):
        return "CONTRADICTED"
    return "UNRESOLVED"


def assess_forecast(config):
    groups = defaultdict(dict)
    for row in config.kinetics:
        key = (row.realization_id, row.dependence_group_id, row.alternative_id, row.processing_view)
        if row.genotype in groups[key]:
            raise ValueError("joint forecast duplicates an original material within a joint realization")
        groups[key][row.genotype] = row
    realisations = sorted({(r.realization_id, r.dependence_group_id) for r in config.kinetics})
    expected = {(r, d, alternative, view) for r, d in realisations
        for alternative in config.expected_alternative_ids for view in ("Met1", "Val1")}
    if set(groups) != expected or any(set(rows) != {"WT", "I95M"} for rows in groups.values()):
        raise ValueError("joint forecast omits a processing view, physical alternative, realization or paired material")
    quantities, unresolved, states = [], [], defaultdict(list)
    for key, rows in sorted(groups.items()):
        wt, mutant = rows["WT"], rows["I95M"]
        if wt.support_kind != mutant.support_kind:
            raise ValueError("paired materials change their original joint support interpretation")
        outcomes = []
        for label, field, strict in (("turnover", "saturated_carboxylation_per_active_site_per_second", True),
                ("specificity", "specificity", False)):
            value = quotient(getattr(mutant, field), getattr(wt, field))
            disposition = _criterion(value, strict=strict)
            if wt.support_kind == "JOINT_SAMPLE":
                unresolved.append("forecast.sample-without-simultaneous-support." + ".".join(key).lower())
                disposition = "UNRESOLVED"
            quantities.append(QuantityResult(".".join((*key, label)).lower(), "mutant/WT", value, disposition,
                "Joint realization preserved before physical-alternative aggregation; strict turnover and inclusive specificity."))
            outcomes.append(disposition)
        states[key[:3]].append("CONTRADICTED" if "CONTRADICTED" in outcomes else
            "SUPPORTED" if all(v == "SUPPORTED" for v in outcomes) else "UNRESOLVED")
    alternatives = defaultdict(list)
    for key, views in states.items():
        alternatives[key[:2]].append("CONTRADICTED" if "CONTRADICTED" in views else
            "SUPPORTED" if all(v == "SUPPORTED" for v in views) else "UNRESOLVED")
    realization_states = [_aggregate(v, config.alternative_policy) for v in alternatives.values()]
    # Distinct admitted realizations are support alternatives, never independent votes.
    disposition = _aggregate(realization_states, config.alternative_policy)
    if disposition == "UNRESOLVED":
        unresolved.append("forecast.joint-criterion-open")
    return _result(config, quantities, len(config.kinetics), unresolved, disposition)


def assess(config):
    if type(config) is not MolecularStageConfig:
        raise TypeError("molecular assessment requires its exact selected stage")
    config.__post_init__()
    with localcontext() as context:
        context.prec = 80
        return {"surface": assess_surface, "population": assess_population,
            "fate": assess_fate, "forecast": assess_forecast}[config.stage](config)
