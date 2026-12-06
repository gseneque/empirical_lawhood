# SPDX-License-Identifier: MPL-2.0
"""Enumerate encoded edits, test the oxygen prerequisite and assess original point panels."""

import csv
from decimal import Decimal
from fractions import Fraction
from io import StringIO
from itertools import groupby

from empirical_lawhood.domains.rubisco.rubisco_foundations.records import Bounds
from empirical_lawhood.domains.rubisco.rubisco_foundations.science import quotient
from empirical_lawhood.domains.rubisco.rubisco_nomination_preparation.construction import (
    interval, original_dna, translate,
)
from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.science import BIOLOGICAL_ADMISSION
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_model import (
    DissolvedGasQuery, FourStateRates, solve_four_state,
)
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_model_assessment import assess_four_state
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.recursive_requirements import AssessmentDisposition
from .records import (
    ALPHABET, NS, EditCensus, FrontierAssessment, KineticCase, OxygenChallenge,
    PanelMember, PanelRanking, PhysicalCandidates, TransferBoundary,
)

D = Decimal


def source_rows(config, source):
    if ObjectIdentity.from_record(source.product_id, source) != config.supply:
        raise ValueError("The portfolio differs from its authenticated contribution")
    if source.check.full_candidate_count != len(source.candidates):
        raise ValueError("The frontier requires the complete original candidate panel")
    return {row.candidate_id: row for row in source.candidates}


def catalogue_anchor(source):
    name = "flamholz-rubisco-data-DatasetS1_SourceRubiscoKinetics.csv"
    reader = csv.DictReader(StringIO(source.source.named(name).decode("utf-8-sig")))
    rows = [v for v in reader if v["species"].strip().casefold().startswith("galdieria partita")]
    anchors = [v for v in rows if v["identifier"] == "partita_tokara_uemura" and v["mutant"] == "0"]
    (wt,) = anchors
    return tuple(v["identifier"] for v in rows), (D(wt["vC"]), D(wt["KC"]), D(wt["S"]))


def substitutions(query, reference, subunit):
    if len(query) != len(reference):
        return (subunit + ".length-change",)
    return tuple(f"{subunit}.{old}{position}{new}"
                 for position, (old, new) in enumerate(zip(reference, query, strict=True), 1) if old != new)


def compare_sequence(row, parent):
    original = dict(parent.ssu_sequence_views)
    query = dict(row.ssu_sequence_views)
    if query.keys() != original.keys():
        return ("incompatible-processing-views",)
    large = substitutions(row.lsu_sequence, parent.lsu_sequence, "LSU")
    small = {substitutions(query[view], original[view], "SSU") for view in original}
    if len(small) != 1:
        return ("processing-dependent-edits",)
    return large + small.pop()


def census(config, inputs):
    source = inputs["source"]
    rows = source_rows(config, source)
    parent = rows[config.target_parent]
    ssu = dict(parent.ssu_sequence_views)
    dna = original_dna(source.source.named("galdieria-AB018008.1.txt").decode())
    large = translate(interval(dna, (20, 1501)))
    small = translate(interval(dna, (1550, 1966)))
    if (large != parent.lsu_sequence or small != ssu["m1"] or small[1:] != ssu["v1"][1:]
            or ssu["v1"][0] != "V" or (len(large), len(small)) != (493, 138)):
        raise ValueError("The original Tokara coding sequences disagree with the portfolio")
    edits = tuple(f"{chain}.{aa}{i}{replacement}" for chain, sequence in (("LSU", large), ("SSU", small))
                  for i, aa in enumerate(sequence, 1) for replacement in ALPHABET if replacement != aa)
    members = []
    for row in rows.values():
        # Wilson's second-generation common parent is P415A. Sequence comparison also retains reversions.
        anchor = rows["wilson2017-row12"] if row.background == "te" else rows[row.parent_id]
        edits_to_anchor = compare_sequence(row, anchor)
        # A physical comparison requires the same cognate background under both target processing views.
        target_changes = compare_sequence(row, parent)
        target_edit = target_changes[0] if len(target_changes) == 1 and target_changes[0] in edits else None
        members.append(PanelMember(row.candidate_id, anchor.candidate_id, row.background, edits_to_anchor,
            row.turnover_s_inv, row.specificity_dimensionless, target_edit, row.source_identity,
            row.turnover_native_token, row.specificity_native_token, row.biological_admission))
    ids, (k, kc, s) = catalogue_anchor(source)
    if (k, s) != (parent.turnover_s_inv, parent.specificity_dimensionless):
        raise ValueError("The compiled WT anchor differs from the source reader")
    return {"product": EditCensus(config.supply, large, small, ssu["v1"], edits, tuple(members), ids, k, kc, s)}


def oxygen_challenge(config, inputs):
    source = inputs["source"]
    source_rows(config, source)
    _, (k, kc, s) = catalogue_anchor(source)
    carbon_grid = (D(0), D(10), D(100))
    oxygen = D(200)
    cases = []
    # Set d_C = d_O = a. Varying r_O then preserves K_O and the full competitive carbon response.
    for name, gain, oxygen_return in (("parent", D(1), D(1)), ("slow-oxygen", D("1.10"), D("0.5")),
                                     ("fast-oxygen", D("1.10"), D(2))):
        a = 2 * k * gain
        o = D("0.005") * gain
        c = s * o
        rates = FourStateRates(a=a, b=kc*c-a, c=c, d_c=a, d_o=a, o=o, r_c=a, r_o=a*oxygen_return)
        carbon = []
        checks = 0
        for index, co2 in enumerate(carbon_grid):
            tag = f"{NS}.{name}.{index}"
            result = solve_four_state(rates, DissolvedGasQuery(co2, oxygen), result_id=tag)
            assessment = assess_four_state(result, assessment_id=tag + ".check")
            if assessment.disposition is not AssessmentDisposition.SATISFIED:
                raise ValueError("Four-state stationary balance, constants, sensitivities or event flux failed")
            checks += len(assessment.checks)
            carbon.append(str(result.carboxylation_events_per_site_s.fraction))
            if co2 == 0:
                oxygen_flux = result.oxygenation_events_per_site_s.fraction
        quantities = result.intrinsic
        # Infer the initial carbon slope from one positive finite carbon flux and the supplied asymptote.
        j, x = Fraction(carbon[1]), Fraction(carbon_grid[1])
        kcat = quantities.kcat_c.fraction
        slope = j * kcat / (x * (kcat - j))
        recovered = slope * Fraction(oxygen) / oxygen_flux
        if recovered != quantities.specificity.fraction:
            raise ValueError("Carbon slope plus independent oxygen-only flux fails to recover specificity")
        cases.append(KineticCase(name, str(kcat), str(quantities.kc.fraction), str(quantities.ko.fraction),
            str(quantities.specificity.fraction), tuple(carbon), str(oxygen_flux), str(recovered), checks))
    return {"product": OxygenChallenge(config.supply, tuple(cases), oxygen, carbon_grid)}


def point_ranking(rows, near_ratio):
    by_id = {v.candidate: v for v in rows}
    parent = by_id[rows[0].parent]
    singles = [v for v in rows if len(v.edits) == 1 and v.edits[0].startswith(("LSU.", "SSU."))
               and not v.edits[0].endswith(".length-change")]
    scored = [v for v in singles if v.turnover_per_second is not None and v.specificity is not None]
    # Coordinate maxima and the Pareto set are different questions. Equality on both coordinates is a tie.
    def dominates(a, b):
        return ((a.turnover_per_second >= b.turnover_per_second and a.specificity >= b.specificity)
                and (a.turnover_per_second > b.turnover_per_second or a.specificity > b.specificity))
    fastest = max((r.turnover_per_second for r in scored), default=None)
    most_specific = max((r.specificity for r in scored), default=None)
    return PanelRanking(parent.background, parent.candidate, tuple(v.candidate for v in singles),
        tuple(v.candidate for v in singles if v not in scored),
        tuple(v.candidate for v in scored if parent.turnover_per_second is not None and parent.specificity is not None
              and v.turnover_per_second > parent.turnover_per_second and v.specificity > parent.specificity),
        tuple(v.candidate for v in scored if not any(dominates(w, v) for w in scored)),
        tuple(v.candidate for v in scored if (v.turnover_per_second, v.specificity) == (fastest, most_specific)),
        tuple(v.candidate for v in scored if v.turnover_per_second == fastest),
        tuple(v.candidate for v in scored if v.specificity == most_specific),
        tuple(v.candidate for v in scored if v.turnover_per_second * near_ratio >= fastest
              and v.specificity * near_ratio >= most_specific))


def donor_boundary(members):
    donor, = (v for v in members if v.background == "te" and v.edits == ("SSU.V98M",))
    parent, = (v for v in members if v.candidate == donor.parent)
    target, = (v for v in members if v.candidate == "gp.i95m" and v.target_sequence_edit == "SSU.I95M")
    t = Fraction(donor.turnover_per_second) / Fraction(parent.turnover_per_second)
    s = Fraction(donor.specificity) / Fraction(parent.specificity)
    return TransferBoundary(donor.edits[0], parent.candidate, donor.candidate, target.target_sequence_edit,
        str(t), str(s), str(1/t), str(1/s))


def physical_frontier(support, marker, near_ratio):
    """Conservative certificates on a joint enclosure expressed as mutant/WT ratios.

    Retain the leading two lower and upper endpoints so each candidate sees
    its strongest *other* rival, including ties, without quadratic enumeration.
    """
    if len(support) < 2 or marker not in support:
        raise ValueError("The physical receiver requires the nominated candidate and at least one rival")
    leaderboards = []
    for axis in (0, 1):
        lowers = sorted(support, key=lambda edit: support[edit][axis].lower, reverse=True)[:2]
        uppers = sorted(support, key=lambda edit: (support[edit][axis].upper is None,
            support[edit][axis].upper), reverse=True)[:2]
        leaderboards.append((lowers, uppers))
    winners, near, excluded = [], [], []
    marker_rivals = ()
    for edit, endpoints in support.items():
        challenges = []
        for axis, (lowers, uppers) in enumerate(leaderboards):
            low = support[lowers[0] if lowers[0] != edit else lowers[1]][axis].lower
            high = support[uppers[0] if uppers[0] != edit else uppers[1]][axis].upper
            challenges.append(quotient(Bounds(low, high), endpoints[axis]))
        if edit == marker:
            marker_rivals = tuple(challenges)
        if any(b.upper is not None and b.upper <= 1 for b in endpoints) or any(b.lower > 1 for b in challenges):
            excluded.append(edit)
        if all(b.lower > 1 for b in endpoints):
            if all(b.upper is not None and b.upper <= near_ratio for b in challenges):
                near.append(edit)
            if all(b.upper is not None and b.upper <= 1 for b in challenges):
                winners.append(edit)
    return PhysicalCandidates(tuple(winners), tuple(near), tuple(excluded), len(support) - len(excluded),
        *support[marker], *marker_rivals)


def assess(config, inputs):
    roster, challenge = inputs["census"], inputs["oxygen"]
    if (roster.supply, challenge.supply) != (config.supply, config.supply):
        raise ValueError("Both supplies must descend from the same physical-source selection")
    sequences = {"LSU": roster.lsu, "SSU": roster.ssu_met1}
    by_site = {}
    for edit in roster.edits:
        chain, change = edit.split(".")
        pos = int(change[1:-1])
        natural = sequences[chain][pos - 1]
        if change[0] != natural or change[-1] == natural or change[-1] not in ALPHABET:
            raise ValueError("Incorrect reference residue or substituted amino acid")
        by_site.setdefault((chain, pos), set()).add(change[-1])
    for chain, sequence in sequences.items():
        for pos, natural in enumerate(sequence, 1):
            if by_site.get((chain, pos)) != set(ALPHABET) - {natural}:
                raise ValueError("Incomplete edit assignment")
    if len(roster.edits) != sum(map(len, by_site.values())) or roster.ssu_val1[1:] != roster.ssu_met1[1:]:
        raise ValueError("Repeated edits or incompatible processing views")
    parent, low, high = challenge.cases
    if (low.carbon_flux != high.carbon_flux or (low.kcat_c, low.kc, low.ko) != (high.kcat_c, high.kc, high.ko)
            or (Fraction(parent.kcat_c), Fraction(parent.kc), Fraction(parent.specificity)) !=
               (roster.parent_kcat, roster.parent_kc_um, roster.parent_specificity)):
        raise ValueError("The two alternatives must preserve the carbon law and stated parent values")
    gain = Fraction(low.kcat_c) / Fraction(parent.kcat_c)
    ratios = tuple(Fraction(v.specificity) / Fraction(parent.specificity) for v in (low, high))
    if (not ratios[0] > 1 > ratios[1] or gain <= 1 or low.oxygen_only_flux == high.oxygen_only_flux
            or any(v.recovered_specificity != v.specificity for v in challenge.cases)):
        raise ValueError("The oxygen supply fails its direction or reconstruction test")
    joined = tuple(v for v in roster.members if v.target_sequence_edit is not None)
    point = tuple(v.candidate for v in joined if v.turnover_per_second is not None and v.specificity is not None)
    if any(v.biological_admission != BIOLOGICAL_ADMISSION for v in roster.members):
        raise ValueError("An admitted source requires its original simultaneous, preparation-matched bounds")
    # Every original row has the portfolio's explicit unevaluable biological admission.
    # A missing physical operand supplies only nonnegativity for each endpoint.
    domain = Bounds(D(0), None)
    support = {edit: (domain, domain) for edit in roster.edits}
    boundary = donor_boundary(roster.members)
    physical = physical_frontier(support, boundary.target_edit, config.near_ratio)
    ordered = sorted(roster.members, key=lambda v: (v.background, v.candidate))
    panels = tuple(point_ranking(list(group), config.near_ratio)
                   for _, group in groupby(ordered, key=lambda v: v.background))
    def carbon_slope(case):
        j, k = Fraction(case.carbon_flux[1]), Fraction(case.kcat_c)
        return j * k / (Fraction(challenge.carbon_um[1]) * (k - j))
    threshold = carbon_slope(low) / carbon_slope(parent)
    for case, ratio in zip((low, high), ratios, strict=True):
        oxygen_ratio = Fraction(case.oxygen_only_flux) / Fraction(parent.oxygen_only_flux)
        if threshold / oxygen_ratio != ratio:
            raise ValueError("Oxygen flux at the same gas activity fails the relative specificity test")
    return {"product": FrontierAssessment(config,
        ObjectIdentity.from_record(NS + ".census.product", roster),
        ObjectIdentity.from_record(NS + ".oxygen.product", challenge),
        19*len(roster.lsu), 19*len(roster.ssu_met1), 2*len(roster.edits),
        tuple(v.candidate for v in joined), point, physical.remaining_joint_candidates - len(physical.certified_joint_maxima),
        0, physical.target_rival_turnover.upper, physical.target_rival_specificity.upper,
        "SUPPORTED" if physical.certified_joint_maxima else "UNRESOLVED", panels, str(gain), tuple(map(str, ratios)),
        str(threshold), sum(v.independent_checks for v in challenge.cases), roster.catalogue_ids, boundary, physical)}
