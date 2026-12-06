# SPDX-License-Identifier: CC-BY-4.0
"""Match pressure, isotope and crystal symmetry before revealing a lattice or measurement return."""
import math
import re
from xml.etree import ElementTree

from .common import case, pdf_text, write_json, write_table


def mcmillan(coupling, wlog_mev, mu_star=0.16):
    boltzmann_mev_k = 0.08617333262145
    return (wlog_mev / (1.2*boltzmann_mev_k) *
            math.exp(-1.04*(1+coupling)/(coupling-mu_star*(1+0.62*coupling))))


def run(source, out):
    sulfur = pdf_text(source/"errea-2015.pdf", 12)
    if "TABLE IV." not in sulfur or "0.16 is used." not in sulfur:
        raise ValueError("Missing coupling convention in the original table")
    numeric = r"-?\d+(?:\.\d+)?"
    pattern = rf"^([HD])3 S \((\d+) GPa\)\s+((?:{numeric}[ \t]*)+)$"
    lattice, comparisons, controls = [], [], []
    for isotope, pressure, values in re.findall(pattern, sulfur, re.M):
        v = [float(token) for token in values.split()]
        lh, wh, la, wa, mmh, mma, meh, mea = v[:8]
        cf = [mcmillan(l,w) for l,w in [(lh,wh),(la,wh),(lh,wa),(la,wa)]]
        # Symmetric two-factor decomposition on the same physical formula and fixed mu*.
        lambda_effect = ((cf[1]-cf[0])+(cf[3]-cf[2]))/2
        frequency_effect = ((cf[2]-cf[0])+(cf[3]-cf[1]))/2
        if abs(lambda_effect+frequency_effect-(cf[3]-cf[0])) > 1e-9:
            raise ValueError("Factor decomposition failed closure")
        name = isotope+"3S"
        where = f"Errea 2015, supplement Table IV, {name} {pressure} GPa"
        lattice.append(dict(material=name,phase="Im-3m",pressure_GPa=int(pressure),mu_star=0.16,
                    harmonic_lambda=lh,sscha_lambda=la,harmonic_wlog_meV=wh,sscha_wlog_meV=wa,
                    mcmillan_harmonic_K=mmh,mcmillan_sscha_K=mma,me_harmonic_K=meh,me_sscha_K=mea,
                    paper_experimental_context_K=v[8] if len(v)>8 else None,source=where))
        controls.append(dict(material=name,pressure_GPa=int(pressure),h_lambda_h_freq_K=cf[0],
                    a_lambda_h_freq_K=cf[1],h_lambda_a_freq_K=cf[2],a_lambda_a_freq_K=cf[3],
                    lambda_contribution_K=lambda_effect,wlog_contribution_K=frequency_effect,
                    me_shift_K=mea-meh,mm_shift_K=cf[3]-cf[0],
                    change_low_inclusive_K=mea,change_high_exclusive_K=meh,
                    rounded_mm_max_difference_K=max(abs(cf[0]-mmh),abs(cf[3]-mma))))
        comparisons.append(case(name+"."+pressure,name,where,"transition-temperature","K",200,meh,mea))
    if [(r["material"],r["pressure_GPa"]) for r in lattice] != [("H3S",200),("H3S",250),("D3S",200)]:
        raise ValueError("Hydrogen sulfide matched roster changed")
    h200,h250,d200 = lattice
    decomp = {}
    for label in ("harmonic","sscha"):
        key="me_"+label+"_K"
        decomp[label] = {"H3S_200_250_pressure_slope_K_per_GPa":(h250[key]-h200[key])/50,
                         "200_GPa_H_D_isotope_exponent":math.log(h200[key]/d200[key])/math.log(2)}
    # A separate structure calculation and same-setup experiment adjudicate the phase premise.
    sym = " ".join(pdf_text(source/"errea-2016.pdf").split())
    if "103 GPa in H3 S and 115 GPa" not in sym or "112 and 175 GPa" not in sym:
        raise ValueError("Quantum/static symmetry boundaries not traceable")
    xrd=ElementTree.parse(source/"einaga-diffraction.xml")
    text=" ".join(" ".join("".join(p.itertext()).split()) for p in xrd.findall(".//body//p"))
    if "positions of sulfur atoms are the same" not in text or "cannot be determined" not in text:
        raise ValueError("Missing experimental resolution statement")
    phase=[dict(material="H3S",lattice="classical",cubic_boundary_GPa=175,
                source="Errea 2016, Fig. 1 and text",observable="classical atomic displacement"),
           dict(material="H3S",lattice="quantum",cubic_boundary_GPa=103,
                source="Errea 2016, Fig. 3 and text",observable="quantum centroid displacement"),
           dict(material="D3S",lattice="quantum",cubic_boundary_GPa=115,
                source="Errea 2016, Fig. 3 and text",observable="quantum centroid displacement"),
           dict(material="H3S/D3S",lattice="powder XRD and resistance",cubic_boundary_GPa=None,
                source="Einaga 2016, Figs. 1–3, 92–173 GPa",observable="bcc sulfur sublattice; hydrogen position unresolved")]
    la_table=pdf_text(source/"errea-lah10.pdf",11)
    la_paper=" ".join(pdf_text(source/"errea-lah10.pdf").split())
    if "230 GPa" not in la_paper or "126 GPa" not in la_paper:
        raise ValueError("Missing source stability limits for hydride transfer")
    lanthanum=[]
    for iso,p,values in re.findall(rf"^\s*(La[HD]10)\s+(\d+)\s+((?:{numeric}[ \t]*)+)$",la_table,re.M):
        coupling,wlog,mc,ad,ani,scd=map(float,values.split())
        # The paper describes instability below ~230 GPa and a 220–250 GPa stabilization region.
        # A dynamically stable harmonic phonon calculation alone still supplies no harmonic Tc.
        status="harmonic instability region" if int(p)<220 else "above approximate harmonic stabilization range"
        loc=f"Errea LaH10 Extended Data Table I and Fig. 2, {iso}, {p} GPa"
        lanthanum.append(dict(material=iso,phase="Fm-3m",pressure_GPa=int(p),harmonic_stability_context=status,
            harmonic_Tc_K=None,sscha_lambda=coupling,sscha_wlog_meV=wlog,sscha_McMillan_K=mc,
            sscha_Allen_Dynes_K=ad,sscha_anisotropic_ME_K=ani,sscha_SCDFT_K=scd,source=loc))
        comparisons.append(case(iso+"."+p,iso,loc,"transition-temperature","K",200,None,ani))
    if len(lanthanum)!=7:
        raise ValueError("Lanthanum data census changed")
    exp=" ".join(pdf_text(source/"drozdov-lah10.pdf",1).split())
    if "170 GPa" not in exp or "250 K" not in exp:
        raise ValueError("Missing experimental LaH10 comparison")
    q=next(r for r in lanthanum if r["material"]=="LaH10" and r["pressure_GPa"]==163)
    decomp["LaH10_independent_sample"] = dict(estimated_experimental_pressure_GPa=170,reported_Tc_about_K=250,
        closest_tabulated_pressure_GPa=163,pressure_mismatch_about_GPa=7,anisotropic_Tc_K=q["sscha_anisotropic_ME_K"],
        source="Drozdov 2019 abstract and Fig. 1; comparison close in pressure, separate specimen")
    write_table(out/"sulfur-matched-pressures.csv",lattice)
    write_table(out/"coupling-frequency-substitutions.csv",controls)
    write_table(out/"phase-discriminators.csv",phase)
    write_table(out/"lanthanum-transfer.csv",lanthanum)
    write_json(out/"pressure-isotope-contrasts.json",decomp)
    write_table(out/"decisions.csv",comparisons)
