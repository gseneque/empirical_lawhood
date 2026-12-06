# SPDX-License-Identifier: MPL-2.0
"""Rehearse staged access on the exposed workchains and reconstruct an outcome-blind phase resolver."""

from collections import defaultdict
from decimal import Decimal
from types import SimpleNamespace

import numpy as np

from census import formula_key
from sources import (
    AUDIT,
    OBJECTS,
    RUN,
    SCREEN,
    SOURCE,
    guard,
    read_table,
    record,
    table,
)
from empirical_lawhood.domains.materials.superconductivity import (
    transition_service as epw,
)
from archive_crank.escalation import sheets, final_temperature
from superconductivity_archive.screening import stratum


def reference(r, gate):
    if r["curve_status"] == "observed crossing":
        return Decimal(r["crossing_Tc_K"]) > gate
    if (
        r["curve_status"] == "all sampled eigenvalues below 1"
        and Decimal(r["minimum_T_K"]) <= gate
    ):
        return False
    return None


def adjudicate(rows):
    pages = sheets(
        SimpleNamespace(file=lambda key: SOURCE / "bercx-preprint-with-supplement.pdf")
    )
    out = []
    traces = []
    for r in rows:
        curve = (
            epw._curve(OBJECTS, r["eigenvalue_source"])
            if r["eigenvalue_source"]
            else None
        )
        for gate in (5, 10):
            truth = reference(r, gate)
            uid = r["workchain_uuid"]
            mask = None
            if curve is None:
                cell = None
                full = None
                kind = "missing"
                n = 0
            else:
                pos = np.nonzero(curve[:, 0] == gate)[0]
                cell = bool(curve[pos[0], 1] > 1) if len(pos) == 1 else None
                item = epw.crossing(curve)
                full = epw.verdict(item, gate)
                kind = item["kind"]
                n = len(curve)
            if full != truth:
                raise ValueError(f"Independent crossing/bound differs on {uid}")
            decisions = {}
            for arm in ("gate-only", "field-full", "recursive", "ordinary", "masked"):
                read = 0
                calls = 0
                if arm == "field-full":
                    returned = full
                    read = n
                    calls = 1
                else:
                    calls = 1
                    read = int(cell is not None)
                    returned = cell
                    if cell is None and curve is not None and arm != "gate-only":
                        calls += 1
                        read += n
                        if arm == "ordinary":
                            returned = epw.verdict(epw.crossing(curve), gate)
                        elif arm == "recursive":
                            returned = full
                        elif arm == "masked":
                            returned = mask
                decisions[arm] = returned
                traces.append(
                    dict(
                        workchain=uid,
                        phase=r["material"],
                        gate=gate,
                        policy=arm,
                        before="unresolved",
                        gate_sample=cell,
                        curve_kind=kind,
                        after=returned,
                        reference=truth,
                        requests=calls,
                        arrays=int(curve is not None),
                        consulted_eigenvalues=read,
                        parent_changed_by_fallback=cell is None
                        and returned is not None,
                    )
                )
            if decisions["recursive"] != decisions["ordinary"]:
                raise ValueError("Rehearsal parity failed")
            if gate == 5:
                # Nominations are fixed by the phase-matched isotropic decision before reading the subsequent result.
                nominate = full is True
                later = final_temperature(r, pages)
                out.append(
                    dict(
                        phase=r["material"],
                        workchain=uid,
                        formula=r["formula"],
                        family=stratum(r["formula"]),
                        initial="unresolved",
                        chosen_AD_K=r["chosen_AD_K"],
                        early_AD_K=r["early_AD_K"],
                        curve_object=r["eigenvalue_source"],
                        kind=kind,
                        returned_kelvin=item["kelvin"] if curve is not None else None,
                        decision=full,
                        reference=truth,
                        child_masked=None,
                        nominated=nominate,
                        aniso_assigned=r["anisotropic_job"],
                        aniso_completed=r["completed_anisotropic_job"],
                        verified_aniso_K=later,
                        downstream_hit=None if later is None else later > 5,
                    )
                )
    table(RUN / "bercx/decisions.csv", out)
    table(RUN / "bercx/queries.csv", traces)
    return out


def jarvis(automatic):
    # The old 1,399-pair file was selected on EPC/scalar presence. Rebuild from both initial catalogues.
    b = read_table(SCREEN / "bercx-source-roster.csv")
    j = read_table(SCREEN / "jarvis-source-roster.csv")
    structures = defaultdict(list)
    computed = {r["phase"]: r for r in automatic}
    for r in b:
        structures[formula_key(r["formula"])].append(r)
    returns = []
    cases = []
    for row in j:
        candidates = structures.get(formula_key(row["formula"]), [])
        refs = {v.strip() for v in row["ICSD"].split(",") if v.strip().isdigit()}
        matched = [
            r
            for r in candidates
            if r["source_db"] == "ICSD"
            and r["source_id"] in refs
            and r["spacegroup"] == row["spacegroup"]
        ]
        uids = sorted(r["source_db"] + ":" + r["source_id"] for r in matched)
        phase = uids[0] if len(uids) == 1 else None
        result = computed.get(phase, {})
        decision = result.get("decision")
        reason = (
            "no unique shared accession, ratio and symmetry"
            if phase is None
            else "no qualified automatic curve"
            if decision is None
            else "shared parent and qualified Bercx curve"
        )
        returns.append(
            dict(
                jid=row["jid"],
                formula=row["formula"],
                in_catalogue=row["in_2021_catalogue"],
                JARVIS_EPC=row["calculated_EPC"],
                initial="unresolved for Bercx",
                formula_candidates=len(candidates),
                explicit_phase_matches="|".join(uids),
                phase=phase,
                identity_cost=1,
                curve_request=int(phase is not None),
                after=decision,
                masked=None,
                reason=reason,
                workchain=result.get("workchain"),
            )
        )
        if phase and decision is not None:
            cases.append((row["jid"], phase, decision, row["calculated_EPC"]))
    table(RUN / "bercx/jarvis-decisions.csv", returns)
    others = [(j, p, x) for j, p, x, e in cases if e == "False"]
    return dict(
        assigned_JIDs=len(returns),
        catalogue_positions=55723,
        formula_pairs=sum(r["formula_candidates"] for r in returns),
        exact_pairs=sum(
            len(r["explicit_phase_matches"].split("|"))
            for r in returns
            if r["explicit_phase_matches"]
        ),
        uniquely_identified=sum(r["phase"] is not None for r in returns),
        answers=len(cases),
        no_EPC_yes=sum(v for _, _, v in others),
        no_EPC_no=sum(not v for _, _, v in others),
        no_EPC_positive_phases=len({p for _, p, v in others if v}),
    )


def panels(out):
    # Same ten terminal requests per published chemical stratum. AD is a scheduling heuristic only.
    by = defaultdict(list)
    for r in out:
        by[r["family"]].append(r)
    decisions = []
    for group, values in sorted(by.items()):
        rank = sorted(
            values,
            key=lambda r: (
                -float(r["chosen_AD_K"]) if r["chosen_AD_K"] else float("inf"),
                r["workchain"],
            ),
        )
        orders = {
            "field-order": sorted(values, key=lambda r: r["workchain"]),
            "field-AD-priority": rank,
            "one-level": rank,
            "recursive": rank,
            "ordinary": rank,
        }
        for arm, order in orders.items():
            allowed = {r["phase"] for r in order[:10]}
            for r in values:
                bought = r["phase"] in allowed
                result = r["decision"] if bought else None
                # Buy a full curve or just its gate sample, with a full-curve fallback charged as auxiliary.
                obs = "none"
                aux = 0
                term = int(bought)
                if bought:
                    obs = (
                        "full"
                        if arm in ("field-order", "field-AD-priority", "one-level")
                        else "gate sample"
                    )
                    if obs == "gate sample" and r["curve_object"]:
                        curve = epw._curve(OBJECTS, r["curve_object"])
                        if not np.any(curve[:, 0] == 5):
                            obs = "gate then full"
                            aux = 1
                decisions.append(
                    dict(
                        family=group,
                        phase=r["phase"],
                        workchain=r["workchain"],
                        policy=arm,
                        action=obs,
                        terminal=term,
                        auxiliary=aux,
                        after=result,
                        reference=r["reference"],
                        nominated=result is True,
                        downstream=r["downstream_hit"] if result is True else None,
                    )
                )
    table(RUN / "bercx/budget-decisions.csv", decisions)


def main():
    guard()
    rows = read_table(AUDIT / "temperature-endpoints.csv")
    out = adjudicate(rows)
    panels(out)
    summary = jarvis(out)
    record(RUN / "bercx/jarvis-summary.json", summary)
    print(summary)


if __name__ == "__main__":
    main()
