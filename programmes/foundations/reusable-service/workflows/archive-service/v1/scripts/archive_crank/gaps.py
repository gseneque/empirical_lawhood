# SPDX-License-Identifier: CC-BY-4.0
"""Frozen one- versus two-factor MgB2 calibration, then directional-contact transfer."""
from collections import defaultdict
import re
import subprocess
from xml.etree import ElementTree
import numpy as np
from .common import above, case, number


def branches(rows,w):
    selected=sorted((r for r in rows if float(r["EF_halfwidth_eV"])==w),key=lambda r:float(r["T_K"]))
    return np.array([[float(r[k]) for k in ("T_K","low_mean_meV","high_mean_meV")] for r in selected])


def pair_at(data,t):
    if t<data[0,0] or t>data[-1,0]:return None
    return np.array([np.interp(t,data[:,0],data[:,i]) for i in (1,2)])


def err_range(a,b,c,d):
    return max(0,a-d,c-b),max(abs(a-d),abs(b-c))


def fit(x,y):
    return float(x@y/(x@x)),y/x


def s4a(ctx):
    rows=ctx.rows("edges");parent=ctx.rows("gap");bands=("pi","sigma")
    train,=[r for r in rows if float(r["T_K"])==ctx.p["calibration_K"]]
    if len(rows)!=len(parent):raise ValueError("Junction temperature roster changed")
    bounds=ctx.p["digitisation_meV"];resolution=ctx.p["resolution_meV"]
    for w in ctx.p["windows_eV"]:
        data=branches(ctx.rows("branches"),w); x=data[0,1:]
        ys=np.array([float(train[b+"_meV"]) for b in bands]);common,two=fit(x,ys)
        cal_lo=np.array([float(train[b+"_lower_meV"])-bounds for b in bands])
        cal_hi=np.array([float(train[b+"_upper_meV"])+bounds for b in bands])
        c_lo,t_lo=fit(x,cal_lo); c_hi,t_hi=fit(x,cal_hi)
        for r,control in zip(rows,parent,strict=True):
            t=float(r["T_K"]);cal=t==ctx.p["calibration_K"]
            if t!=float(control["T_K"]):raise ValueError("Held temperature mismatch")
            v=x if cal else pair_at(data,t)
            observed=np.array([float(r[b+"_meV"]) for b in bands])
            if v is None:raise ValueError("Unregistered temperature extrapolation")
            err1=abs(common*v-observed);err2=abs(two*v-observed)
            interval=[]
            if w==.025 and abs(err2.mean()-float(control["low_temperature_calibrated_error_meV"]))>1e-8:
                raise ValueError("Failed held-temperature scale control")
            for i,b in enumerate(bands):
                lo,hi=[number(r[b+k]) for k in ("_lower_meV","_upper_meV")]
                if lo is None or hi is None:break
                u=err_range(c_lo*v[i],c_hi*v[i],lo-bounds,hi+bounds)
                z=err_range(t_lo[i]*v[i],t_hi[i]*v[i],lo-bounds,hi+bounds)
                interval.append([u[0]-z[1],u[1]-z[0]])
            gain=float(np.mean(err1-err2)); region=np.mean(interval,axis=0).tolist() if len(interval)==2 else None
            equivalence=ctx.call("equivalence",{"gain":region},{"gain":resolution})["gain"]
            yield case(f"{w}/{t}","Gonnelli field-isolated c-axis junction","Fig. 5c T="+str(t),gain>resolution,
                       above(*region,resolution) if region and not cal else None,window_eV=w,T=t,calibration=cal,
                       factors=[common,*two.tolist()],held=not cal,gain_meV=gain,gain_interval_meV=region,
                       one_MAE_meV=float(err1.mean()),two_MAE_meV=float(err2.mean()),equivalence=equivalence,
                       factor_lower=[c_lo,*t_lo.tolist()],factor_upper=[c_hi,*t_hi.tolist()],reference_Tc_K=ctx.p["reference_Tc_K"])


def directional_points(pdf,tmp):
    dest=tmp/"f2.svg"
    subprocess.run(["/usr/bin/pdftocairo","-svg","-f","2","-l","2",str(pdf),str(dest)],check=True)
    series=defaultdict(list);caps=[]
    for p in ElementTree.parse(dest).findall(".//{http://www.w3.org/2000/svg}path"):
        d=p.get("d","");s=p.get("style","")
        vals=list(map(float,re.findall(r"-?\d+(?:\.\d+)?",d)))
        if len(vals)<4:continue
        xs,ys=vals[::2],vals[1::2]; trans=p.get("transform")
        if trans:
            if trans!="matrix(0.1,0,0,-0.1,0,792)":continue
            xs=[v/10 for v in xs];ys=[792-v/10 for v in ys]
        x,y=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
        if not (412<x<480 and 60<y<120):continue
        width,height=max(xs)-min(xs),max(ys)-min(ys)
        if len(vals)==4 and height==0 and 1.8<width<2 and "stroke-width:2.92174;" in s:
            caps.append((x,y))
        if "fill:rgb" not in s or not (2.2<width<3 and 2.2<height<2.5):continue
        glyph="circle" if " C " in d else "triangle" if " L " in d else None
        if glyph is None:continue
        orientation="c" if "100%,100%,100%" in s else "ab"
        series[orientation,glyph].append((x,y))
    # Vector drawing order resets x when a new gap trace starts. A ten-point open-circle
    # upper trace shares the open triangles' abscissae; its contact identity is ambiguous.
    groups={("c","triangle"):[("pi",10)],("c","circle"):[("sigma-ambiguous",10),("pi",32),("sigma",32)],
            ("ab","triangle"):[("pi",8),("sigma",8)],("ab","circle"):[("sigma",11),("pi",11)]}
    to_energy=lambda y:(117.7265625-y)*8/(117.7265625-60.0234375)
    for k,labels in groups.items():
        segments=[]
        for pt in series[k]:
            if not segments or pt[0]<=segments[-1][-1][0]:segments.append([])
            segments[-1].append(pt)
        if [len(v) for v in segments]!=[n for _,n in labels]:raise ValueError("Review Figure 2 path identities")
        for pts,(band,_) in zip(segments,labels,strict=True):
            for x,y in pts:
                # Match half-bars only to the filled-circle series. At overlap their
                # attribution to a band is ambiguous, so leave the experimental interval open.
                other=[v for seg,(name,_) in zip(segments,labels,strict=True) if name!=band for cx,v in seg if abs(cx-x)<.13]
                eligible=[v for cx,v in caps if abs(cx-x)<.15 and all(abs(v-y)<abs(v-o) for o in other)]
                bars=[min(map(to_energy,eligible)),max(map(to_energy,eligible))] if k==("ab","circle") and len(eligible)==2 else None
                yield dict(orientation=k[0],shape=k[1],band=band,reduced_T=(x-412.640625)/(478.089844-412.640625),
                           energy_meV=to_energy(y),bar_meV=bars,vector_x_pt=x,vector_y_pt=y)


def s4b(ctx):
    chosen,=[r for r in ctx.parents["S4a"] if r["calibration"] and r["window_eV"]==.025]
    data=branches(ctx.rows("branches"),chosen["window_eV"])
    ref=ctx.p["reference_Tc_K"];res=ctx.p["resolution_meV"];digit=ctx.p["digitisation_meV"]
    for i,r in enumerate(directional_points(ctx.file("gap_pdf"),ctx.scratch)):
        t=ref*r["reduced_T"];v=pair_at(data,t);b=0 if r["band"]=="pi" else 1
        supported=v is not None and 4.6<=t<=max(float(u["T_K"]) for u in ctx.rows("edges"))
        pred=None;unc=None;point=None
        if supported and r["band"]!="sigma-ambiguous":
            pred=[v[b]*chosen["factors"][j] for j in (0,b+1)]
            point=[float(a-r["energy_meV"]) for a in pred]
            if r["bar_meV"]:
                lo,hi=r["bar_meV"]
                unc=[v[b]*chosen["factor_lower"][b+1]-hi-digit,v[b]*chosen["factor_upper"][b+1]-lo+digit]
        status=ctx.call("equivalence",{"error":unc},{"error":res})["error"]
        yield case(str(i),r["orientation"]+"/"+r["shape"] if r["band"]!="sigma-ambiguous" else "unassigned c-axis trace",
                   "Gonnelli Fig. 2 inset",abs(point[1])<=res if point else None,
                   {"SATISFIED":True,"FALSIFIED":False}.get(status),mapped_temperature=t,
                   predictions_meV=pred,point_residual_meV=point,uncertainty_interval=unc,classification=status,
                   possible_junction_reuse=True,**r)
