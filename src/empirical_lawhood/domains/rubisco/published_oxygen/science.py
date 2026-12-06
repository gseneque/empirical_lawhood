# SPDX-License-Identifier: MPL-2.0
"""Historical transfer, stationary gas response and assessment at the sampled scope."""
from collections import Counter
from decimal import Decimal as D

from empirical_lawhood.domains.rubisco.assay.core import GasQuery, Kinetics, execute_assay, reduce_products, reference_rates
from empirical_lawhood.science.identity.provenance import ObjectIdentity

from .records import Assessment, Contrast, Forecast, GasResult, NS, Observations, Score


def gas_results(source):
    rows = []
    for row in source.samples:
        k = (row.turnover, row.kc, row.oxygen_turnover, row.ko)
        if row.units != "s^-1" or any(v is None for v in k):
            rows.append(GasResult(row.sample_id, row.oxygen_origin, None, None, None, None, None))
            continue
        rates = Kinetics(*(float(v) for v in k))
        errors = []
        reduced = []
        for c in (0.0, 10.0):
            query = GasQuery(c, 200.0, 1.0)
            products = execute_assay(rates, query)
            flux = reduce_products(products)
            errors.extend(abs(a-b) for a,b in zip(flux, reference_rates(rates, query), strict=True))
            reduced.append(tuple(D(str(v)) for v in flux))
        carbon, oxygen = reduced[1]
        rows.append(GasResult(row.sample_id, row.oxygen_origin, reduced[0][1], carbon, oxygen,
                              carbon * 20 / oxygen, D(str(max(errors)))))
    return tuple(rows)


def source_panel(config, inputs, name):
    panel = inputs["source"]
    if ObjectIdentity.from_record(panel.panel_id, panel) != getattr(config, name):
        raise ValueError("The worker requires its exact attributed source selection")
    return panel


def forward(config, inputs):
    panel = source_panel(config, inputs, "historical")
    samples = {s.sample_id: s for s in panel.samples}
    fractions = tuple((p.changed, samples[p.changed].specificity / samples[p.parent].specificity)
                      for p in panel.pairs)
    wt = samples["mueller.wt"]
    kinetics = Kinetics(*(float(v) for v in (wt.turnover, wt.kc, wt.oxygen_turnover, wt.ko)))
    carbon, _ = reduce_products(execute_assay(kinetics, GasQuery(150.0, 0.0)))
    slope = wt.turnover / (wt.kc * (1 + D(200) / wt.ko))
    return {"product": Forecast(config.historical, gas_results(panel), fractions, D(str(carbon)), wt.specificity, slope)}


def observe(config, inputs):
    panel = source_panel(config, inputs, "observations")
    samples = {s.sample_id: s for s in panel.samples}
    contrasts = []
    for p in panel.pairs:
        a, b = samples[p.parent], samples[p.changed]
        if a.study != b.study or a.units != b.units:
            raise ValueError("Each signed comparison requires a common assay series and units")
        t = None if a.turnover is None or b.turnover is None else b.turnover / a.turnover
        s = None if a.specificity is None or b.specificity is None else b.specificity / a.specificity
        if s is None or t is None:
            outcome = "UNEVALUABLE"
        elif min(s,t) > 1:
            outcome = "BOTH_HIGHER"
        elif max(s,t) < 1:
            outcome = "BOTH_LOWER"
        else:
            outcome = "TRADEOFF_OR_TIE"
        contrasts.append(Contrast(p, a.units, t, s, outcome))
    specificities = tuple((r.sample_id, r.specificity) for r in panel.samples if r.specificity is not None)
    return {"product": Observations(config.observations, tuple(contrasts), gas_results(panel), specificities,
                                    panel.finite_assays, panel.rate_differences,
                                    panel.deposited_contacts, panel.oxygen_isotope, panel.crystal_states)}


def assess(config, inputs):
    f, o = inputs["forward"], inputs["observe"]
    if (f.source, o.source) != (config.historical, config.observations):
        raise ValueError("Both original source-bound calculations are necessary")
    predictions = dict(f.specificity_retentions)
    observations = dict(o.observed_specificities)
    scores = []
    # Both papers measured specificity for these same two substitutions and their parent.
    for edit in ("h44n", "d117v"):
        p = predictions["mueller." + edit]
        actual = observations["prywes." + edit] / observations["prywes.figwt"]
        scores.append(Score(edit, p, actual, abs((p / actual).ln()), abs(actual.ln())))
    es = [r.largest_absolute_equation_residual for r in f.gas_results + o.gas_results
          if r.largest_absolute_equation_residual is not None]
    if not es or max(es) > D("1e-10"):
        raise ArithmeticError("Stationary product and independent gas equations disagree")
    counts = Counter(r.joint_direction for r in o.contrasts)
    wt, = (r for r in f.gas_results if r.sample_id == "mueller.wt")
    later, = (r for r in o.finite_assays if r.enzyme == "R. rubrum" and r.condition == "H2O/h-RuBP")
    if (later.carbon_um, later.oxygen_um) != (150, 200):
        raise ValueError("The absolute rate comparison requires the two original gas exposures")
    # The separate single-gas assays and the mixed-gas product assay each have their own scale.
    tests = (("carbon-uptake", f.rr_wt_carbon_150_zero_oxygen, later.carbon_rate),
             ("oxygen-uptake", wt.oxygen_only_at_200, later.oxygen_rate),
             ("product-specificity", f.rr_wt_product_specificity, later.product_specificity))
    checks = tuple((kind, prediction, observed, (prediction / observed) - 1) for kind, prediction, observed in tests)
    return {"product": Assessment(config, ObjectIdentity.from_record(NS + ".forward", f),
        ObjectIdentity.from_record(NS + ".observe", o), tuple(scores),
        sum(r.abs_log_error for r in scores) / len(scores),
        sum(r.carry_parent_abs_log_error for r in scores) / len(scores),
        sum((r.predicted_fraction-1)*(r.observed_fraction-1)>0 for r in scores),
        tuple(sorted(counts.items())), max(es), checks,
        tuple(sorted(Counter(r.channel for r in o.rate_differences).items())),
        f.rr_wt_carbon_initial_slope_at_200 * later.oxygen_um / later.oxygen_rate)}
