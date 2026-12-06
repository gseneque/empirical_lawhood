# SPDX-License-Identifier: MPL-2.0
"""Frozen plant-level capacity estimates and a declared oxygen-regime adjustment."""
from math import exp
from statistics import median

GAS_R=.00831446


def transport_parameters(arm,params,temp,pressure,oxygen_fraction):
    tk=temp+273.15
    factor=(1/298.15-1/tk)/GAS_R
    km=float(params["K25"])*exp(float(params["Ek"])*factor)
    gamma=float(params["Gstar25"])*exp(float(params["Egamma"])*factor)
    if arm.startswith("cotton-gm."):
        gm=.571+(-.009+.000355*temp)*temp
    else:
        gm=float(params["gm25"])*exp(20.0098-49.6/(GAS_R*tk))/(1+exp((1.4*tk-437.4)/(GAS_R*tk)))
    if oxygen_fraction!=.21:
        # O in mbar. Bernacchi's direct Ko or Sargent's model-inferred cotton Ko (thesis Table 2).
        ko=(272.6587*exp(45.3877*factor) if arm.endswith(".cotton-kinetics")
            else 165.82*exp(23.72*factor))
        current=pressure*10*oxygen_fraction
        km*= (1+current/ko)/(1+200/ko)
        gamma*=current/200
    return km,gamma,gm


def capacities(fits,heldout,temperature,*,interpolate=False):
    by_temp={}
    for row in fits:
        nominal,_,rep=row["ID"].split("_")
        if rep==heldout:
            continue
        by_temp.setdefault(int(nominal),[]).append(row)
    def aggregate(group):
        vals=[]
        for k in ("Tleaf","Vcmax","Jmax","Rd","TPU"):
            numbers=[float(r[k]) for r in group if r[k] not in ("NA","","NaN")]
            if k=="TPU" and len(numbers)*2<len(group):
                vals.append(1000.)
            elif not numbers:
                return None
            else:
                vals.append(median(numbers))
        return vals
    if not interpolate:
        v=aggregate(by_temp[int(temperature)])
        return None if v is None else v[1:]
    grid=sorted(v for g in by_temp.values() if (v:=aggregate(g)) is not None)
    for left,right in zip(grid,grid[1:]):
        if left[0]<=temperature<=right[0]:
            f=(temperature-left[0])/(right[0]-left[0])
            return [a+(b-a)*f for a,b in zip(left[1:],right[1:],strict=True)]
    return None
