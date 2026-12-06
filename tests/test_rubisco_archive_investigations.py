# SPDX-License-Identifier: MPL-2.0
from dataclasses import replace
from decimal import Decimal as D

import pytest

from empirical_lawhood.adapters.physical.rubisco_kinetics.cotton_archive import read_cotton_sheet
from empirical_lawhood.adapters.physical.rubisco_kinetics.host_lines import HostRecord
from empirical_lawhood.domains.rubisco.archive_investigations.cold_fixation import Kinetics, comparison
from empirical_lawhood.domains.rubisco.archive_investigations.cotton import capacities, transport_parameters
from empirical_lawhood.domains.rubisco.archive_investigations.host import stage_diagnosis
from empirical_lawhood.domains.rubisco.archive_investigations.lineage import Attempt, budgeted_batches
from empirical_lawhood.domains.rubisco.archive_investigations.records import Criterion, Measurement, verdict
from empirical_lawhood.domains.rubisco.archive_investigations.specificity import Interval, joint, mixed_product_specificity, ratio


def test_one_sided_observation_and_strict_turnover():
    one=Interval(D(1),D(1))
    assert joint(one,None)=="FAIL"
    assert joint(Interval(D(2),None),None)=="UNRESOLVED"
    assert mixed_product_specificity(Interval(D(12),D(12)),Interval(D(0),D(2)),D(10),D(200),D(1),D(1))==Interval(D(50),None)
    requirements=(Criterion("T","ratio",D(1),True),Criterion("S","ratio",D(1),False))
    assert verdict(requirements,(Measurement("T",D(2),None),Measurement("S",D(1),None)))=="SATISFIED"
    assert verdict(requirements,(Measurement("T",None,None),Measurement("S",D(0),D(".9"))))=="FALSIFIED"


def test_host_means_do_not_link_individuals_or_conditions():
    row=HostRecord("study","WT","line","ambient","line")
    assert row.join_level(row)=="line"
    assert row.join_level(replace(row,treatment="enriched")) is None
    assert stage_diagnosis(dict(expression="observed",assembly="absent",activation="unknown",leaf="limiting",
                                growth="limiting"))==("assembly","activation")


def test_calibrated_lower_bound_on_parent_preserves_upper_bound_on_ratio():
    upper = ratio(Interval(D(20),D(30)),Interval(D(45),None))
    assert upper == Interval(D(0),D(30)/D(45))
    assert joint(None,upper) == "FAIL"
    assert ratio(Interval(D(0),D(0)),Interval(D(0),D(2))) == Interval(D(0),D(0))
    assert ratio(Interval(D(2),D(2)),Interval(D(0),D(0))) is None


def test_complete_batch_and_missing_attempts_are_charged():
    attempt=Attempt("A","a","one",None)
    result=budgeted_batches([[attempt],[Attempt("A","second","two",D(31)),Attempt("B","third","two",None,True)]],D(30))
    assert result[-1]["first_observed_hit_cost"]==3
    assert result[-1]["possible_earlier_unobserved_hit"]
    with pytest.raises(ValueError):
        budgeted_batches([[attempt,attempt]],D(30))


def test_cotton_denominator_excludes_entire_held_plant():
    def fit(rep,v):
        return dict(ID=f"25_Sicot_{rep}",Tleaf="25",Vcmax=v,Jmax=v,Rd="1",TPU="")
    assert capacities([fit(1,"999"),fit(2,"12")],"1",25)==[12,12,1,1000]
    p=dict(K25=540,Ek=53,Gstar25=40,Egamma=28)
    a=transport_parameters("cotton-gm.cotton-kinetics",p,25,95,.21)
    b=transport_parameters("cotton-gm.cotton-kinetics",p,25,95,.02)
    assert b[0]<a[0] and b[1]<a[1] and a[2]==b[2]
    with pytest.raises(ValueError):
        read_cotton_sheet(b"changed input","stress")


def test_cold_model_boundary_and_both_loss():
    k=Kinetics(15,162,394,20)
    assert k.fixation(40,0,"gross")==k.fixation(40,0,"canonical-net")
    assert k.fixation(40,500,"gross")==replace(k,specificity=40).fixation(40,500,"gross")
    eq=k.specificity_at_equality(40,500,1)
    assert replace(k,specificity=eq).fixation(40,500,"canonical-net")==pytest.approx(1)
    assert comparison(-1,-2)=="both-lose-carbon"


def test_assessment_evidence_identifies_both_producing_records():
    from empirical_lawhood.domains.rubisco.archive_investigations.records import (
        Baseline, Case, Config, NS, Panel, Return, assess,
    )
    from empirical_lawhood.science.identity.provenance import ObjectIdentity
    c=Criterion("turnover","per site per s",D(30),True)
    case=Case("A","A","assay.1",(Measurement("turnover",None,None),))
    old=Panel("panel.a","lineage-search","forward",(("original.csv","a"*64),),(c,),(case,))
    changed=replace(case,evidence=(Measurement("turnover",D(33),D(33)),))
    new=replace(old,panel_id="panel.b",direction="observe",cases=(changed,))
    config=Config("assess",old.problem,ObjectIdentity.from_record(old.panel_id,old),ObjectIdentity.from_record(new.panel_id,new))
    inputs={"forward":Baseline(old),"observe":Return(new)}
    report=assess(config,inputs)["product"]
    for port,value in inputs.items():
        assert getattr(report,port)==ObjectIdentity.from_record(NS+"."+port,value)
    assert report.decisions[0].baseline=="UNEVALUABLE" and report.decisions[0].returned=="SATISFIED"
