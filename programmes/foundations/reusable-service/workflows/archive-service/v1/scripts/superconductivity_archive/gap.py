# SPDX-License-Identifier: CC-BY-4.0
"""Return the independent point-contact observation to the original MgB₂ calculation."""
from collections import defaultdict
from pathlib import Path
import re
import subprocess
import tempfile
from xml.etree import ElementTree

import numpy as np

from .aiida import database, group, inputs, outputs, source_id
from .common import case, pdf_text, write_json, write_table


def figure_points(source):
    # Figure 5c is vector artwork. Calibrations are the panel's labelled 0/40 K and 0/8 meV ticks.
    with tempfile.TemporaryDirectory() as tmp:
        svg=Path(tmp)/"p4.svg"
        subprocess.run(["/usr/bin/pdftocairo","-f","4","-l","4","-svg",str(source),str(svg)],check=True)
        paths=ElementTree.parse(svg).findall(".//{http://www.w3.org/2000/svg}path")
    xt=lambda p:(p-112.9921875)*40/(271.40625-112.9921875)
    energy=lambda p:(323.8515625-p)*8/(323.8515625-240.1171875)
    markers=defaultdict(dict)
    caps=[]
    for path in paths:
        style=path.get("style","")
        d=path.get("d","").strip()
        match=re.fullmatch(r"M ([\d.]+) ([\d.]+) L ([\d.]+) ([\d.]+)",d)
        if match and "stroke-width:4.20751;" in style:
            x0,y0,x1,y1=map(float,match.groups())
            if y0==y1 and abs((x1-x0)/10-3.156)<.04:
                caps.append(((x0+x1)/20,792-y0/10))
        color=re.fullmatch(r"\s*stroke:none;fill-rule:evenodd;fill:rgb\((0%,0%,0%|100%,100%,100%)\);fill-opacity:1;",style)
        if not color or " C " not in d:
            continue
        nums=list(map(float,re.findall(r"-?[\d]+(?:\.[\d]*)?",d)))
        xs,ys=nums[0::2],nums[1::2]
        x,y=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
        if 125<x<265 and 235<y<327 and 3.2<max(xs)-min(xs)<3.4:
            markers[round(x,3)]["pi" if color[1].startswith("0") else "sigma"]=y
    if len(markers)!=12 or any(set(v)!={"pi","sigma"} for v in markers.values()):
        raise ValueError("Point-contact vector markers differ from the reviewed figure")
    data=[]
    for x,branches in sorted(markers.items()):
        same_x=[(cx,y) for cx,y in caps if abs(cx-x)<.2 and 228<y<335]
        row={"T_K":round(xt(x+.105),1),"vector_x_pt":x,"source":"Gonnelli 2002 Fig. 5c, field-isolated c-axis junction"}
        for band,y in branches.items():
            # Symbol fill is offset ~0.105 pt from the symbol outline and the error-bar centre.
            centre=y+.105
            limits=sorted(v for _,v in same_x)
            if abs(branches["pi"]-branches["sigma"])>1:
                mid=sum(branches.values())/2+.105
                limits=[v for v in limits if (v<mid)==(band=="sigma")]
            row[band+"_meV"]=energy(centre)
            row[band+"_lower_meV"]=min(energy(max(limits)),energy(centre)) if limits else None
            row[band+"_upper_meV"]=max(energy(min(limits)),energy(centre)) if limits else None
        data.append(row)
    if abs(data[0]["sigma_meV"]-7.1)>.04 or abs(data[0]["pi_meV"]-2.80)>.04:
        raise ValueError("Vector axis calibration disagrees with the authors' low-temperature values")
    return data


def source_calculation(source):
    with database(source,"EPW") as db:
        job,=[j for j in group(db,"paper/calcjobs/epw-aniso") if source_id(j)==("MPDS","S1637289")]
        data=outputs(db,job["pk"])
        params=inputs(db,job["pk"])["parameters"]["attrs"]["INPUTEPW"]
    files=data["retrieved"]["files"]
    folder=source/"aiida-EPW"/"objects"
    raw=(folder/files["aiida.out"]["k"]).read_text()
    pattern=r"(?m)^\s*temp\(\s*\d+\)\s*=\s*([\d.]+) K"
    pieces=re.split(pattern,raw)[1:]
    attempts={}
    for t,section in zip(pieces[::2],pieces[1::2],strict=True):
        status=re.search(r"Convergence was (not )?reached in nsiter\s*=\s*(\d+)",section)
        attempts[round(float(t),2)]=("converged" if status and not status[1] else "unconverged",
                                     int(status[2]) if status else None)
    scheduled=np.linspace(*map(float,params["temps"].split()),params["nstemp"])
    rows=[]
    arrays={}
    for t in scheduled:
        temp=round(float(t),2)
        key=f"aiida.imag_aniso_gap_FS_{temp:06.2f}"
        hist=key.replace("_FS_","0_")
        status,steps=attempts.get(temp,("not reached",None))
        if key in files:
            a=np.loadtxt(folder/files[key]["k"],ndmin=2)
            if a.shape[1]!=6 or status!="converged":
                raise ValueError("Unexpected band file or iteration state")
            arrays[temp]=a
        rows.append(dict(MPDS="S1637289",job_uuid=job["uuid"],temperature_K=temp,status=status,iterations=steps,
                         k_band_rows=len(arrays[temp]) if temp in arrays else 0,
                         raw_FS_sha256=files.get(key,{}).get("k"),histogram_sha256=files.get(hist,{}).get("k")))
    return rows,arrays,params,data["output_parameters"]["attrs"]


def run(source,out):
    empirical=figure_points(source/"gonnelli-mgb2.pdf")
    roster,arrays,params,stat=source_calculation(source)
    temperatures=sorted(arrays)
    base=arrays[temperatures[0]]
    if temperatures[0]!=5 or len(base)!=22927:
        raise ValueError("Different Fermi-surface reference")
    native=[]
    for window in (0.010,0.025,0.050):
        mask=abs(base[:,4])<=window
        first=base[mask,5]
        unique=np.unique(first)
        pos=int(np.argmax(np.diff(unique)))
        small=first<=unique[pos]
        for t in temperatures:
            a=arrays[t]
            if not np.array_equal(base[:,:5],a[:,:5]):
                raise ValueError("A k point, energy or band moved between temperatures")
            gap=a[mask,5]
            low,high=gap[small],gap[~small]
            native.append(dict(T_K=t,EF_halfwidth_eV=window,k_band_rows=len(gap),low_rows=len(low),
                high_rows=len(high),low_mean_meV=np.mean(low),high_mean_meV=np.mean(high),
                low_min_meV=np.min(low),low_max_meV=np.max(low),high_min_meV=np.min(high),high_max_meV=np.max(high),
                low_high_split_at_5K_meV=(unique[pos]+unique[pos+1])/2,
                pooled_coordinate_mean_meV=np.mean(gap),separation_meV=np.mean(high)-np.mean(low)))
    central=[r for r in native if r["EF_halfwidth_eV"]==.025]
    lowvalues=[r["low_mean_meV"] for r in central]
    highvalues=[r["high_mean_meV"] for r in central]
    common=[r["pooled_coordinate_mean_meV"] for r in central]
    scale=(empirical[0]["pi_meV"]/lowvalues[0],empirical[0]["sigma_meV"]/highvalues[0])
    comparisons=[]
    decisions=[]
    for index,r in enumerate(empirical):
        t=r["T_K"]
        pi,sigma=r["pi_meV"],r["sigma_meV"]
        model_pi,model_sigma,pooled=[float(np.interp(t,temperatures,v)) for v in (lowvalues,highvalues,common)]
        e1=(abs(pooled-pi)+abs(pooled-sigma))/2
        e2=(abs(model_pi-pi)+abs(model_sigma-sigma))/2
        ec=(abs(scale[0]*model_pi-pi)+abs(scale[1]*model_sigma-sigma))/2
        if r["sigma_lower_meV"] is not None and r["pi_upper_meV"] is not None:
            separated=r["sigma_lower_meV"]-r["pi_upper_meV"]-.06 # ±0.03 meV allowance for figure extraction per edge.
        else:
            separated=None
        comparisons.append(dict(T_K=t,experimental_pi_meV=pi,experimental_sigma_meV=sigma,
            low_branch_meV=model_pi,high_branch_meV=model_sigma,pooled_mean_meV=pooled,
            common_gap_best_possible_MAE_meV=abs(sigma-pi)/2,pooled_error_meV=e1,two_branch_error_meV=e2,
            low_temperature_calibrated_error_meV=ec,calibration_exposure="low-T calibration" if not index else "held temperature",
            comparison="5 K calculation at experimental 4.6 K" if not index else "linear interpolation between computed temperatures",
            lower_resolved_separation_meV=separated))
        # A common gap has zero edge separation. The return reveals the separation after the printed error bars.
        decisions.append(case(f"mgb2.{t}","Gonnelli-c-axis-junction",f"Gonnelli Fig. 5c at {t} K; MPDS S1637289",
            "resolved-gap-separation","meV",0,0,separated))
    text=" ".join(pdf_text(source/"gonnelli-mgb2.pdf").split())
    if not all(x in text for x in ("0.980","0.75","2.80","7.1")):
        raise ValueError("Instrument weights or reported gap values changed")
    direction=[]
    for d,w,dw in (("c-axis",.980,.005),("ab-plane",.75,.03)):
        # The published BTK conductance is a weighted sum of *conductances*. The first moment below
        # is a diagnostic for visibility only, not a conductance spectrum or a fitted spectral peak.
        direction.append(dict(direction=d,reported_pi_conductance_weight=w,reported_weight_error=dw,
            sigma_weight=1-w,descriptive_experimental_gap_moment_meV=w*2.8+(1-w)*7.1,
            source="Gonnelli Figs. 2–5, single crystal point contacts; 1 T parallel to ab selects sigma contribution"))
    write_table(out/"mgb2-native-iterations.csv",roster)
    write_table(out/"mgb2-gap-branches.csv",native)
    write_table(out/"gonnelli-figure5c.csv",empirical)
    write_table(out/"directional-weights.csv",direction)
    write_table(out/"held-temperature-comparison.csv",comparisons)
    write_table(out/"decisions.csv",decisions)
    test=comparisons[1:]
    write_json(out/"gap-summary.json",dict(held_temperature_count=len(test),sample="one reported c-axis junction",
        held_temperature_mean_absolute_error_meV={field:sum(r[field] for r in test)/len(test) for field in
        ("common_gap_best_possible_MAE_meV","pooled_error_meV","two_branch_error_meV","low_temperature_calibrated_error_meV")},
        low_T_multiplicative_factors=scale,resolved_with_printed_bars=sum(r["lower_resolved_separation_meV"] is not None and r["lower_resolved_separation_meV"]>0 for r in comparisons),
        scheduled=len(roster),retained_FS=len(arrays),fsthick_eV=params["fsthick"],mu_star=params["muc"],
        publisher_job_wall_seconds=stat["wall_time_seconds"],isotropic_Allen_Dynes_K=stat["allen_dynes"],
        interpretation="Energy-ordered band numbers are not orbital labels. Frozen gap-size groups are compared to field-resolved low and high gaps under an explicit correspondence assumption."))
