# SPDX-License-Identifier: CC-BY-4.0
"""Reconcile actual plant constructs and retain source-specific outcome masks and experimental units."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from statistics import mean

from empirical_lawhood.adapters.physical.rubisco_kinetics.host_lines import HostRecord
from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_selection import RetainedSelection
from empirical_lawhood.adapters.physical.rubisco_kinetics.transfer_assessment import observations_from_bytes
from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_assays import potato_service
from empirical_lawhood.domains.rubisco.archive_investigations.host import STAGES,stage_diagnosis
from .files import digest,source_fact,write_csv,write_json

MAO=(("Sb","Sb-2","Sorghum bicolor","9q0r",4.6,.1,13.7,.9,11.7,1.0),
     ("Nt","Nt-2","Nicotiana tabacum","9pvb",3.9,.3,17.6,.9,18.3,.9),
     ("Os","Os-2","Oryza sativa","9pw5",2.6,.4,22.6,1.1,22.1,.8),
     ("Lg","Lg-2","Limonium gibertii","9pwp",3.5,.2,39.3,1.2,29.8,1.1),
     ("Cr","Cr-1","Chlamydomonas reinhardtii","9pvc",3.0,.2,39.7,5.7,28.7,2.6))
FAIL=(("Gm","Griffithsia monilis"),("Pl","Pavlova lutheri"),("Pt","Phaeodactylum tricornutum"),
      ("Syn","Synechocystis sp. PCC 6803"))


def run(source,register,output,*,baseline):
    project=register.parents[2]
    sel=RetainedSelection(str(project))
    originals=[sel.read_scientific("assay."+name,use="source-assay",stage="evaluate") for name in ("potato","alga","hybrid")]
    _,obs=observations_from_bytes(*originals)
    audit=potato_service(obs)
    if (audit["assigned_external"],audit["eligible_pairs"],[r["rectangle_decision"] for r in audit["rows"]])!=(16,3,["UNRESOLVED","UNRESOLVED","FAIL"]):
        raise ValueError("Retained potato control failed")
    articles=source/"articles"
    paths=[articles/n for n in ("whitney2001.pdf","gunn-ncbi.html","mao-accepted.pdf")]
    expected=["dbed2b18e56fae9059b3547fe016a1c34a9aac1c9ad77c2e9f434c381a415068",
              "1f5df101fbef1b11ab710eb18a4cfaaa92202d758ba0a9c9640bca8bb1f939ec",
              "15f5666f04e2883601eb4be8edb894122b3a5d074e0cbe49ece9bacde37e7f03"]
    if [digest(p) for p in paths]!=expected:
        raise ValueError("Original host article revision differs")
    mao_text=subprocess.check_output(["pdftotext","-f","13","-l","13","-layout",str(paths[2]),"-"]).decode()
    # This proof lacks a correct ToUnicode map. The stored text-layer glyph indices have a fixed offset.
    roster=mao_text.translate({i:i+29 for i in range(33,98)})
    for word in ("Sorghum","Limonium","Pavlova lutheri","Phaeodactylum tricornutum","Synechocystis","Griffithsia monilis"):
        if word not in " ".join(roster.split()):
            raise ValueError("Mao assignment selection changed: "+word)
    rows=[]
    def add(study,material,donor,host,control,regime,counts,baseline_dir,outcome,endpoint,levels,locator,
            measurements,missing,shared=None):
        rec=HostRecord(study,control,material,regime,"line")
        states=dict(zip(STAGES,levels.split("|"),strict=True))
        failed,first_missing=stage_diagnosis(states)
        rows.append(dict(assignment_id=f"{study}.{material}.{regime}",study=study,line_or_construct=material,
              donor=donor,host=host,immediate_control=control,treatment=regime,replicate_unit=counts,
              shared_group=shared or study+"."+material,paired_level=rec.join_level(rec),
              independent_plant_ids="unreleased in selected series",leaf_id="see source, no cross-panel ID",
              enzyme_only_direction=baseline_dir,observed_endpoint_direction=outcome,endpoint=endpoint,
              **states,earliest_evidenced_limit=failed or "",earliest_unobserved=first_missing or "",
              measured_enzyme_limit=("Soluble assembled enzyme has turnover below 0.1/s" if material.startswith("tobRsL") and material.endswith(("GmS","GsS","PtS"))
                 else "Higher turnover accompanies lower CO2 affinity" if material=="pST" else ""),
              measurements=measurements,next_discriminator=missing,locator=locator))
    for material,k,observed,levels,desc in (
        ("pS2",3.0,0,"observed|unchanged|unknown|unchanged|unchanged","Similar A/Ci and growth to pS1."),
        ("pS3",3.5,-1,"observed|limiting|unknown|limiting|limiting","About 15% less assembled Rubisco than pS1; marginally lower A/Ci."),
        ("pST",4.4,-1,"observed|unchanged|unknown|limiting|limiting","Comparable content to pS1; Kc-air 50.6 vs 20.1 µM; lowest A/Ci and growth.")):
        add("Martin-Avila2020",material,"potato pL + "+material,"tobacco tobRrΔS","tobpLpS1","glasshouse-dose-response",
            "genotype means; 5–6 kinetic and 10–11 specificity assays; leaf 5, plants ~33 cm",
            int(k>3.0),observed,"higher leaf A/Ci response",levels,"Table 2; Fig. 7A–D",f"kcat {k} vs 3.0/s. "+desc,
            "Plant-linked assembled sites, activation and same-leaf uptake under the same gases.")
    for line,donor,fig4,fig6 in (("Pt2#1","P. tricornutum",True,False),("Pt2#2","P. tricornutum",False,True),
                                ("Gs#1","G. sulphuraria",True,True),("Gs#2","G. sulphuraria",False,False)):
        add("Whitney2001",line,donor,"tobacco with native rbcL retained","non-transformed tobacco","growth-cabinet",
            "Fig 6A pools two events per donor; Fig 6B three plants per plotted event","", -1 if fig6 else "",
            "leaf area-based A/Ci",("observed|absent|unknown|" if fig4 else "unknown|unknown|unknown|")
            +("limiting" if fig6 else "unknown")+"|unknown","Figs 3–6; Fig 4 and 6 line keys",
            ("Foreign LSU insoluble, most foreign SSU insoluble. " if fig4 else "")+
            ("Reduced area-based A; endogenous tobacco Rubisco retained." if fig6 else "Growth summaries pooled across the donor's two events."),
            "Link the source fractionation and leaf measurement to this transformation event and individual plant.",
            shared="Whitney2001."+donor)
    for regime,old,new,gas in (("ambient-overnight",23,45,True),("growth-chamber-1pct",55,75,False)):
        add("Gunn2020","tobRsLS::X","R. sphaeroides Rubisco plus cognate RsRca","tobacco tobRsLS#1","tobRsLS without RsRca",regime,
            "F1 lines 7/8; gas exchange and biochemistry at stated treatment; published line group",
            0,1 if gas else "","higher A/Ci vs same enzyme without cognate activase",
            "observed|unchanged|observed|"+("observed" if gas else "unknown")+"|observed",
            "Figs 2D–F, 3A–B; Results, comparison of upper canopy leaves",
            f"Matched activated sites ~{old}% to ~{new}% (ratio {new/old:.3f}). Equal Rubisco content (~40% WT)."+
            (" Authors report faster A/Ci; photosynthesis and growth improved >twofold." if gas else "Chamber activation only for this matched contrast."),
            "Independent event with same-leaf active sites, gases and uptake.",
            shared="Gunn2020.tobRsLS#1")
    for material,loss in (("tobRsLGmS",36),("tobRsLGsS",46),("tobRsLPtS",51)):
        add("Gunn2020",material,material.split("RsL")[1],"tobacco tobRr","tobRsLS","elevated-CO2-soil",
          "line-level survival and assembled-complex measurement",-1,-1,"soil growth to maturity",
          "observed|observed|unknown|unknown|absent","Fig 4B and SI Fig S5",
          f"Soluble L8S8 and CABP binding; turnover <0.1/s, specificity down {loss}%; tissue culture required.",
          "The demonstrated catalytic deficit is downstream of assembly; a line-linked leaf A/Ci was not supplied.")
    mao_native=[]
    for short,line,donor,pdb,rate,rate_se,vc,vc_se,slope,slope_se in MAO:
        if line not in (articles/"mao.html").read_text() or pdb.upper() not in (articles/"mao.html").read_text():
            raise ValueError("Published line/PDB crosswalk changed")
        common=dict(line=line,small_subunit_source=donor,pdb=pdb.upper(),turnover_s_inv=rate,turnover_se=rate_se,
                    vcmax_umol_m2_s=vc,vcmax_se=vc_se,initial_slope_as_printed=slope,initial_slope_se=slope_se)
        mao_native.append(common)
        add("Mao2026",line,donor,"Arabidopsis 1a2b3b","1a2b3b","complementation",
            "3 selected independent homozygous lines per complementing donor; representative chosen for high Rubisco content",
            "",1,"growth complementation vs deficient mutant","observed|observed|observed|observed|observed",
            "Results lines 350–378 and 493–508; Figs 1–3; Tables 1–2; "+pdb.upper(),
            "Growth and photosynthesis improved relative to deficient mutant; genotype-specific enzyme baseline against this mutant unavailable.",
            "Unselected event-level measurements to estimate complementation probabilities.")
        add("Mao2026",line,donor,"Arabidopsis 1a2b3b","WT Arabidopsis","WT-saturating-light",
            "3–4 biological replicates for purified kinetics; leaves of 8–9 rosettes for A/Ci",
            1 if rate>4.1 else -1,-1,"initial A/Ci slope above WT","observed|observed|observed|limiting|limiting",
            "Table 1; Table 2; Fig 3D–F; modelling lines 574–583",
            f"At 25 C kcat {rate} vs 4.1/s; initial slope {slope} vs 56.0; Vcmax {vc} vs 59.4. "+
            "Higher activation than WT at 32 days and before bolting; model normalising Rubisco content changed rankings.",
            "Within-plant active Rubisco content and independent leaf return to distinguish abundance from catalysis.")
    for short,donor in FAIL:
        add("Mao2026",short,donor,"Arabidopsis 1a2b3b","1a2b3b","complementation",
            "one donor assignment, no complemented T1 event identified","","0","growth complementation vs deficient mutant",
            "unknown|unknown|unknown|unknown|absent","Results, manuscript lines 350–378 / PDF p.13; Fig 1",
            "No growth-complemented transformant reported. The failure alone does not localise expression, assembly or activity.",
            "Event-specific transcript, protein, soluble complex, and active-site measurements.")
    write_csv(output/"host-line-decisions.csv",rows)
    write_csv(output/"mao-native-kinetics-leaf.csv",mao_native)
    write_json(output/"potato-control.json",audit)
    summary=dict(rows=len(rows),unique_mao_complementation=9,mao_positive=5,mao_negative=4,
       individual_mediations_identified=0,table2_wt_slope=56.0,
       joint_potato=audit,endpoint_directions=dict(Counter(str(r["observed_endpoint_direction"]) for r in rows)),
       all_exposures="retrospective masked outcome; some studies provide line aggregates, repeated conditions share a control",
       sources=[source_fact(p,s) for p,s in zip(paths,("Figs 3–6","Table 1 and Figs 1–4","accepted proof pp.13,20,22–23"),strict=True)],
       original_potato_member_sha256=sha256(originals[0]).hexdigest())
    write_json(output/"host-summary.json",summary)
    return summary
