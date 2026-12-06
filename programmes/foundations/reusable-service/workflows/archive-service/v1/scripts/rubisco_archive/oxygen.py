# SPDX-License-Identifier: CC-BY-4.0
"""Use the original paired panels and independently check the matched turnover/specificity requirement."""
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction
import json
from pathlib import Path

from empirical_lawhood.adapters.physical.rubisco_kinetics.paired_products import parse_paired_products
from empirical_lawhood.domains.rubisco.archive_investigations.specificity import Interval, joint, ratio
from empirical_lawhood.domains.rubisco.single_edit_frontier.records import FrontierConfig
from empirical_lawhood.domains.rubisco.single_edit_frontier.science import oxygen_challenge
from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.science import PortfolioSupply
from empirical_lawhood.science.records.decoding import decode_canonical_bytes

from .files import csv_bytes, source_fact, write_csv, write_json


def reported(value):
    if not value or " ± " not in value:
        return None
    x, err = (D(v) for v in value.split(" ± "))
    return Interval(max(D(0), x-err), x+err)


def point(x):
    return None if x is None else Interval(D(x),D(x))


def controls():
    base=dict(study="analytic control",material="changed",parent="reference",preparation="model",
              aliquot="same",window="initial",free_co2_uM="10",free_o2_uM="200",rubp_mM="2",
              temperature_c="25",activation="known",pga_low="12",pga_high="12",pgly_low="2",pgly_high="2",
              duration_s="1",active_sites_umol="1",product_unit="umol",oxygen_origin="measured-product",
              blank_id="calibrated-zero",calibration_id="exact")
    rows=[base,dict(base,material="upper-bound",pgly_low="0"),dict(base,material="unqualified-limit",
          pgly_low="0",calibration_id=""),dict(base,material="circular",oxygen_origin="derived-from-specificity"),
          dict(base,material="unknown-denominator",active_sites_umol="")]
    read=parse_paired_products(csv_bytes(rows))
    expected=[Interval(D(50),D(50)),Interval(D(50),None),None,None,None]
    if [r[-1] for r in read]!=expected:
        raise ValueError("Product calibration, denominator or circular-source control failed")
    return [dict(control=r[0][1],specificity_lower=r[-1].low if r[-1] else None,
                 specificity_upper=r[-1].high if r[-1] else None,accepted=r[-1] is not None) for r in read]


def run(source, register, output, *, baseline):
    casepath=baseline/"oxygen/per-case-results.json"
    original=source.parents[3]/"runs/public-rubisco-oxygen-01"
    tablepath=original/"originals/published-table-cells.json"
    cases=json.loads(casepath.read_bytes())
    tables=json.loads(tablepath.read_bytes())
    originals={k+"."+r[0]:r for k,v in tables.items() for r in v["rows"]}
    samples={s["sample_id"]:s for s in cases["samples"]}
    rows=[]
    for c in cases["contrasts"]:
        p,b=(samples[c["pair"][key]] for key in ("parent","changed"))
        t=ratio(point(b["turnover"]),point(p["turnover"]))
        s=ratio(point(b["specificity"]),point(p["specificity"]))
        if (t and t.low!=D(c["rate_ratio"])) or (s and s.low!=D(c["specificity_ratio"])):
            raise ValueError("Independent parent pairing differs from the original")
        def box(col):
            return ratio(reported(originals.get(b["sample_id"],[None]*7)[col]),
                         reported(originals.get(p["sample_id"],[None]*7)[col]))
        tb,sb=box(2),box(3)
        site=p["units"]=="s^-1"
        rows.append(dict(parent=p["sample_id"],candidate=b["sample_id"],condition=p["conditions"],
             change=c["pair"]["change"],turnover_unit=p["units"],origin=b["oxygen_origin"],
             shared_control=p["sample_id"],replication=b["replication"],
             t_ratio=t.low if t else None,s_ratio=s.low if s else None,
             t_lower=tb.low if tb else None,t_upper=tb.high if tb else None,
             s_lower=sb.low if sb else None,s_upper=sb.high if sb else None,
             carbon_only_means=joint(t,None),with_specificity_means=joint(t,s),
             source_unit_one_error_sensitivity=joint(tb,sb),site_normalized=site,
             site_normalized_one_error_sensitivity=joint(tb if site else None,sb),
             inference="reported marginal error rectangle; unknown covariance, no confidence level",
             missing_evidence="matched activated site denominator" if not site else (
                "preparation-level pairing and uncertainty" if tb is None or sb is None else "paired preparation records for joint inference"),
             parent_locator=p["source"]["locator"],source_locator=b["source"]["locator"]))
    challenge=register.parent/"foundations-to-rubisco-matrix-analyses/evidence/gp-single-edit-frontier-20261130/oxygen.json"
    wave=source.parents[3]/"runs/gp-single-edit-frontier-01/artifacts/frontier"
    supply_path,=(p for p in wave.glob("external-*.json") if ".manifest." not in p.name)
    cfg_path,=(p for p in wave.glob("config-*.json") if ".manifest." not in p.name
               and json.loads(p.read_bytes())["value"]["phase"]=="oxygen")
    cfg=decode_canonical_bytes(cfg_path.read_bytes(),FrontierConfig,maximum_bytes=8192)
    supply=decode_canonical_bytes(supply_path.read_bytes(),PortfolioSupply,maximum_bytes=32*2**20)
    result=oxygen_challenge(cfg,{"source":supply})["product"]
    if result.canonical_bytes()!=challenge.read_bytes():
        raise ValueError("Four-state calculation failed original byte-for-byte replay")
    frontier=json.loads(challenge.read_bytes())["value"]["cases"]
    config=[z["value"] for z in frontier]
    if config[1]["carbon_flux"]!=config[2]["carbon_flux"]:
        raise ValueError("Expected observationally identical carbon-only model alternatives")
    models=[]
    for z in config:
        sc=Fraction(z["recovered_specificity"])
        if sc!=Fraction(z["specificity"]):
            raise ValueError("Model oxygen recovery failed")
        models.append(dict(material=z["material"],turnover=str(Fraction(z["kcat_c"])),
                           recovered_specificity=str(sc),carbon_response=z["carbon_flux"]))
    assert [Fraction(r["recovered_specificity"]) for r in models]==[238,357,Fraction(357,2)]
    write_csv(output/"specificity-decisions.csv",rows)
    write_csv(output/"product-observation-controls.csv",controls())
    advances=[r for r in rows if r["with_specificity_means"]=="ADVANCE"]
    result=dict(assigned=len(rows),mean_advances=len(advances),site_normalised_mean_advances=sum(r["site_normalized"] for r in advances),
        mean_outcomes=dict(Counter(r["with_specificity_means"] for r in rows)),
        source_unit_one_error=dict(Counter(r["source_unit_one_error_sensitivity"] for r in rows)),
        site_unit_one_error=dict(Counter(r["site_normalized_one_error_sensitivity"] for r in rows)),
        model_cases=models,tokara_independent_pairs=0,
        sources=[source_fact(casepath,"30 declared contrasts and original preparation controls"),
                 source_fact(tablepath,"published original means and reported errors"),source_fact(challenge,"exact four-state challenge")])
    if len(rows)!=30 or len(advances)!=4:
        raise ValueError("Exposure census differs")
    write_json(output/"specificity-summary.json",result)
    return result
