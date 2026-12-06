# SPDX-License-Identifier: CC-BY-4.0
"""Hold out complete plants, predict with the native FvCB solver, then reveal uptake and isotope measurements."""
import csv
from collections import Counter, defaultdict
from io import BytesIO
from math import exp, log
import os
from pathlib import Path
import re
from statistics import mean, median, stdev
import subprocess
from tempfile import TemporaryDirectory

from empirical_lawhood.adapters.physical.rubisco_kinetics.cotton_archive import read_cotton_sheet
from empirical_lawhood.domains.rubisco.archive_investigations.cotton import capacities, transport_parameters
from .files import digest, source_fact, write_bytes, write_csv, write_json
from .native_r import run_r

REFERENCE = "tobacco-gm.tobacco-kinetics"
BOTH = "cotton-gm.cotton-kinetics"
GM = "cotton-gm.tobacco-kinetics"
KINETICS = "tobacco-gm.cotton-kinetics"
ARMS = (REFERENCE,GM,KINETICS,BOTH)
MISSING = ("", "NA", "NaN")


def csv_rows(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def check_example(actual, expected):
    actual = {r["ID"]:r for r in actual}
    expected = {r["ID"]:r for r in expected}
    if actual.keys()!=expected.keys() or len(actual)!=30:
        raise ValueError("Native curve identities changed")
    max_delta = 0.
    missing = Counter()
    for key, native in expected.items():
        for col in native.keys()-{"ID"}:
            left, right = actual[key][col], native[col]
            if left in MISSING or right in MISSING:
                if not (left in MISSING and right in MISSING):
                    raise ValueError((key,col))
                missing[col]+=1
            else:
                max_delta=max(max_delta, abs(float(left)-float(right)))
    if max_delta>1e-8:
        raise ValueError("Native reference table could not be reproduced")
    return dict(curves=len(actual),max_absolute_column_difference=max_delta,missing=dict(missing))


def leaves(source, output):
    deposits=source/"supplements"
    cohorts={}
    census=[]
    provenance=[]
    for cohort, suffix in (("temperature","s003"),("stress","s001")):
        path=deposits/("NPH-252-1799-"+suffix+".xlsx")
        sheet,columns,records=read_cotton_sheet(path.read_bytes(),cohort)
        groups=defaultdict(list)
        for idx,row in records:
            v={c:r.value for c,r in row.items()}
            if cohort=="temperature":
                species,plant,regime,technical=v["A"],v["C"],v["B"],v["D"]
                selected=species=="Sicot"
                plant=species+"-"+plant
            else:
                species,plant,regime,technical=v["F"],v["A"],v["C"],v["H"]
                selected=species=="71"
            locator=f"{path.name}#{sheet}!{idx}"
            census.append(dict(cohort=cohort,plant=plant,species=species,regime=regime,
                               technical=technical,selected=selected,locator=locator))
            if not selected:
                continue
            for col,heading in columns.items():
                cell=row.get(col)
                provenance.append(dict(cohort=cohort,coordinate=f"{col}{idx}",heading=heading,
                                       cached_value=cell.value if cell else None,
                                       xml_value=cell.xml_value if cell else None,formula=cell.formula if cell else None,
                                       present_in_xml=cell is not None))
            groups[plant,regime].append((idx,v))
        cases=[]
        for (plant,regime),reads in sorted(groups.items()):
            def numbers(col):
                return [float(v[col]) for idx,v in reads if v.get(col) not in (*MISSING,None)]
            def avg(col):
                vals=numbers(col)
                return mean(vals) if vals else None
            if len(reads)!=5:
                raise ValueError((cohort,plant,regime))
            ids=",".join(str(idx) for idx,v in reads)
            cases.append(dict(cohort=cohort,plant=plant,regime=regime,locator=f"{path.name}#{sheet}!rows {ids}",
                              measured=avg("I"),gsw=avg("J"),leaf_temperature=avg("N" if cohort=="temperature" else "O"),
                              isotope_gm=avg("E" if cohort=="temperature" else "Q"),ci_ppm=None,
                              ca_ppm=avg("W") if cohort=="temperature" else 380.,
                              pressure=avg("AE") if cohort=="temperature" else None,
                              light=avg("AC") if cohort=="temperature" else 2000.,oxygen=.02,
                              native_count=len(reads),measured_count=len(numbers("I")),
                              technical_se=stdev(numbers("I"))/len(numbers("I"))**.5 if len(numbers("I"))>1 else None))
        cohorts[cohort]=cases
    if (len(census),len(cohorts["temperature"]),len(cohorts["stress"]))!=(740,20,24):
        raise ValueError("Changed deposited plant roster")
    write_csv(output/"cotton-worksheet-roster.csv",census)
    write_csv(output/"cotton-original-cells.csv",provenance)
    return cohorts


def enzyme(source, params, output):
    path=source/"articles/sargent-thesis.pdf"
    if digest(path)!="54b0a866f5f1777084aef48ab9029fb59c63ec08053df06eca3008f8c528efb4":
        raise ValueError("The native enzyme table changed")
    txt=subprocess.check_output(["pdftotext","-layout",str(path),"-"]).decode()
    start=txt.rindex("Table 8. Rubisco carboxylation rate")
    stop=txt.index("Table 10. Carboxylation efficiency",start)
    rates,km=txt[start:stop].split("Table 9. Michaelis-Menten",maxsplit=1)
    def parse(table):
        out={}
        for line in table.splitlines():
            nums=re.findall(r"\d+(?:\.\d+)?",line)
            if "±" in line and len(nums)==9:
                out[int(nums[0])]=(float(nums[-2]),float(nums[-1]))
        return out
    rates,km=parse(rates),parse(km)
    if set(rates)!=set(km) or len(rates)!=6:
        raise ValueError("Could not select the six measurements from both original tables")
    rows=[]
    for t,(kcat,sd) in sorted(rates.items()):
        # Weiss (1974), equation 12, Table I, mol/L/atm at salinity zero. 1 atm = 1.01325 bar.
        kelvin=t+273.15
        sol=exp(-58.0931+90.5069*100/kelvin+22.2940*log(kelvin/100))/1.01325
        obs,km_sd=km[t]
        for arm in (REFERENCE,BOTH):
            predicted=transport_parameters(arm,params[arm],t,100,.21)[0]*sol
            rows.append(dict(temperature_c=t,arm=arm,turnover_s_inv=kcat,turnover_SD_as_printed=sd,
                             KCair_measured_uM=obs,KCair_SD_uM=km_sd,KCair_model_uM=predicted,
                             model_minus_measured_uM=predicted-obs,co2_solubility_mol_L_bar=sol,
                             locator="Sargent thesis Tables 8 and 9, Sicot 71; n=3"))
    write_csv(output/"cotton-enzyme-constraints.csv",rows)
    return {arm:mean(abs(r["model_minus_measured_uM"]) for r in rows if r["arm"]==arm)
            for arm in (REFERENCE,BOTH)}


def prepare_cases(source, cohort):
    raw=csv_rows(source/"optifit/TestCotton_3group.csv")
    if len(raw)!=300 or len({r['Rep'] for r in raw})!=5:
        raise ValueError("OptiFitACi assignment changed")
    native=[dict(cohort="aci2024",plant=r["Rep"],regime=r["Temperature"],
                 locator=f"TestCotton_3group.csv#row {number}",measured=float(r["Photo"]),
                 gsw=None,leaf_temperature=float(r["Tleaf"]),isotope_gm=None,ci_ppm=float(r["Ci"]),
                 ca_ppm=None,pressure=float(r["Press"]),light=float(r["PARi"]),oxygen=.21,native_count=1,
                 measured_count=1,technical_se=None)
            for number,r in enumerate(raw,2)]
    return native+cohort["temperature"]+cohort["stress"]


def freeze(cases, cohort, fits, params):
    pressures=[c["pressure"] for c in cohort["temperature"] if c["pressure"] is not None]
    pressure_range=(min(pressures),median(pressures),max(pressures))
    data, context=[],[]
    by_arm={arm:[r for r in fits if r["arm"]==arm] for arm in ARMS}
    for c in cases:
        key=c["cohort"]
        for arm in ARMS:
            if key=="aci2024":
                cap=capacities(by_arm[arm],c["plant"],c["regime"])
                others=[i for i in ("1","2","3","4","5") if i!=c["plant"]]
                study_press=c["pressure"]
            else:
                cap=capacities(by_arm[arm],None,c["leaf_temperature"],interpolate=True) if c["leaf_temperature"] is not None else None
                others=["1","2","3","4","5"]
                study_press=c["pressure"] if key=="temperature" else pressure_range[1]
            scenarios=[("native",study_press,None)]
            if key!="aci2024":
                other=[v["isotope_gm"] for v in cohort[key] if v["plant"]!=c["plant"] and v["regime"]==c["regime"] and v["isotope_gm"] is not None]
                if not other:
                    raise ValueError((key,c["plant"]))
                scenarios.append(("other-plants-isotope",study_press,mean(other)))
            if key=="stress":
                scenarios.extend((("pressure-low",pressure_range[0],None),("pressure-high",pressure_range[2],None)))
            for scenario,press,isotope in scenarios:
                km,gamma,gm=(transport_parameters(arm,params[arm],c["leaf_temperature"],press,c["oxygen"])
                             if c["leaf_temperature"] is not None and press is not None else (None,None,None))
                vc,j,rd,tpu=cap if cap is not None else (None,)*4
                row_id=len(data)+1
                data.append(dict(row_id=row_id,cohort=key,plant=c["plant"],regime=c["regime"],arm=arm,
                                 scenario=scenario,training_2024_reps=" ".join(others),leaf_temperature=c["leaf_temperature"],
                                 pressure=press,ca_ppm=c["ca_ppm"],ci_ppm=c["ci_ppm"],gsw=c["gsw"],light=c["light"],
                                 oxygen_fraction=c["oxygen"],km=km,gamma=gamma,gm=gm if isotope is None else isotope,
                                 vcmax=vc,jmax=j,rd=rd,tpu=tpu,locator=c["locator"]))
                context.append(c)
    return data,context,pressure_range


def precision_margins(cases):
    groups=defaultdict(list)
    for c in cases:
        groups[c["cohort"],c["plant"],c["regime"]].append(c)
    margins={}
    for (cohort,plant,regime),this in groups.items():
        controls=[rows for (other,identifier,treat),rows in groups.items()
                  if other==cohort and treat==regime and identifier!=plant]
        if cohort=="aci2024":
            # Match the increasing-Ci position in the other four native curves. No held-out A enters.
            comparable=zip(*(sorted(rows,key=lambda r:r["ci_ppm"]) for rows in controls),strict=True)
            spread=mean(stdev(r["measured"] for r in position) for position in comparable)
            tech=None
        else:
            observed=[rows[0] for rows in controls if rows[0]["measured"] is not None]
            spread=stdev(r["measured"] for r in observed) if len(observed)>1 else None
            tech=median(r["technical_se"] for r in observed) if observed else None
        margins[cohort,plant,regime]=(spread,tech)
    return margins


def marginal_decisions(rows,margins,output):
    native={(r["cohort"],r["plant"],r["regime"],r["arm"]):r for r in rows if r["scenario"]=="native"}
    resolved=[]
    for r in rows:
        if r["scenario"] not in ("native","other-plants-isotope"):
            continue
        key=(r["cohort"],r["plant"],r["regime"])
        spread,tech=margins[key]
        unchanged=native[(*key,REFERENCE)]["mae"]
        gain=unchanged-r["mae"] if unchanged is not None and r["mae"] is not None else None
        native_arm=native[(*key,r["arm"])]["mae"]
        isotope_gain=native_arm-r["mae"] if native_arm is not None and r["mae"] is not None else None
        resolved.append(dict(cohort=r["cohort"],plant=r["plant"],regime=r["regime"],scenario=r["scenario"],arm=r["arm"],
            archived_reference_minus_mae=gain,other_plant_sd=spread,other_plant_typical_technical_se=tech,
            gain_above_other_plant_sd=gain>spread if gain is not None and spread is not None else None,
            gain_above_technical_se=gain>tech if gain is not None and tech is not None else None,
            same_arm_gain_from_return=isotope_gain if r["scenario"]!="native" else None,locator=r["locator"]))
    write_csv(output/"cotton-resolution-and-return.csv",resolved)


def score(forward, context, result, output):
    if len(result)!=len(forward):
        raise ValueError("Incomplete prediction roster")
    predictions=[]
    buckets=defaultdict(list)
    for frozen,c,pred in zip(forward,context,result,strict=True):
        if int(pred["row_id"])!=frozen["row_id"]:
            raise ValueError("Prediction order changed")
        value=float(pred["predicted"]) if pred["status"]=="scored" else None
        error=value-c["measured"] if value is not None else None
        r={**frozen,"assigned_source_readings":c["native_count"],"measured_source_readings":c["measured_count"],
           "predicted":value,"observed":c["measured"],
           "ci_solution_ubar":pred["ci_ubar"],"signed_error":error,"observed_isotope_gm":c["isotope_gm"],
           "gm_error":None if c["isotope_gm"] is None else frozen["gm"]-c["isotope_gm"],"status":pred["status"]}
        predictions.append(r)
        buckets[tuple(r[k] for k in ("cohort","plant","regime","scenario","arm"))].append(r)
    write_csv(output/"cotton-uptake-predictions.csv",predictions)
    decisions={}
    for key,grp in sorted(buckets.items()):
        cohort,plant,regime,scenario,arm=key
        errs=[r["signed_error"] for r in grp if r["signed_error"] is not None]
        gm=[r["gm_error"] for r in grp if r["gm_error"] is not None]
        decisions[key]=dict(cohort=cohort,plant=plant,regime=regime,scenario=scenario,arm=arm,
             assigned=len(grp),scored=len(errs),mean_signed_error=mean(errs) if errs else None,
             mae=mean(map(abs,errs)) if errs else None,
             gm_mae=mean(map(abs,gm)) if gm else None,reference_minus_arm_mae=None,
             locator=" | ".join(r["locator"] for r in grp))
    for key,row in decisions.items():
        ref=decisions[(*key[:-1],REFERENCE)]
        if ref["mae"] is not None and row["mae"] is not None and ref["scored"]==row["scored"]:
            row["reference_minus_arm_mae"]=ref["mae"]-row["mae"]
    primary=[r for r in decisions.values() if r['scenario']=='native']
    write_csv(output/"cotton-plant-decisions.csv",primary)
    write_csv(output/"cotton-return-decisions.csv",[r for r in decisions.values() if r['scenario']!='native'])
    summaries=[]
    for cohort in sorted({r["cohort"] for r in primary}):
        selected=[r for r in decisions.values() if r["cohort"]==cohort]
        for scope in ("all",*sorted({r["regime"] for r in selected})):
            for scenario in sorted({r["scenario"] for r in selected}):
                for arm in ARMS:
                    sample=[r for r in selected if (r["regime"]==scope or scope=="all") and r["arm"]==arm and r["scenario"]==scenario]
                    byplant=defaultdict(list)
                    for r in sample:
                        if r["reference_minus_arm_mae"] is not None:
                            byplant[r["plant"]].append(r)
                    def group_metric(metric):
                        vals=[mean([r[metric] for r in grp if r[metric] is not None]) for grp in byplant.values()
                              if any(r[metric] is not None for r in grp)]
                        return mean(vals) if vals else None
                    summary=dict(cohort=cohort,regime=scope,scenario=scenario,arm=arm,
                         assigned_plant_regimes=len(sample),scored_plant_regimes=sum(map(len,byplant.values())),
                         independent_plants_scored=len(byplant),plant_weighted_mae=group_metric("mae"),
                         signed_error=group_metric("mean_signed_error"),ref_minus_arm=group_metric("reference_minus_arm_mae"),
                         positive_plants=sum(mean(r["reference_minus_arm_mae"] for r in grp)>0 for grp in byplant.values()))
                    summaries.append(summary)
    write_csv(output/"cotton-regime-effects.csv",summaries)
    effects=[]
    for k in sorted({(r["cohort"],r["plant"],r["regime"]) for r in primary}):
        rr=[decisions[(*k,"native",arm)] for arm in ARMS]
        m=[a["mae"] for a in rr]
        effects.append(dict(cohort=k[0],plant=k[1],regime=k[2],
             reference_mae=m[0],gm_only_mae=m[1],kinetics_only_mae=m[2],both_mae=m[3],
             interaction_mae=m[3]-m[1]-m[2]+m[0] if None not in m else None))
    write_csv(output/"cotton-factorial-interactions.csv",effects)
    return predictions,summaries,list(decisions.values())


def figure(rows, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(10.6,4.6),layout="constrained",sharey=True)
    labels={REFERENCE:"Tobacco reference",GM:"Cotton conductance",KINETICS:"Cotton kinetics",BOTH:"Both cotton"}
    markers=["s","^","v","D"]
    for ax,(cohort,regimes) in zip(axes,(("temperature",("25","30","35","40")),("stress",("CT_WW","CT_WD","ET_WW","ET_WD"))),strict=True):
        for j,(arm,label) in enumerate(labels.items()):
            for i,regime in enumerate(regimes):
                group=[r for r in rows if r["cohort"]==cohort and r["arm"]==arm and r["scenario"]=="native" and r["regime"]==regime]
                observed=[r for r in group if r["observed"] is not None]
                if j==0 and observed:
                    ax.plot(i-.25,mean(r['observed'] for r in observed),'ko',label="Measured, available plants" if i==0 else None,ms=7)
                valid=[r for r in group if r["predicted"] is not None]
                if valid:
                    offset=-.13+.105*j
                    ax.plot(i+offset,mean(r['predicted'] for r in valid),marker=markers[j],color=f"C{j}",
                            label=label if i==0 else None,ls="none",ms=6)
                if j==0 and group:
                    ax.text(i,.035,f"{len(valid)}/{len(group)}",ha="center",fontsize=8,transform=ax.get_xaxis_transform())
        ax.set_xticks(range(len(regimes)),[t.replace('_',' / ') for t in regimes])
        ax.set_title("Temperature series" if cohort=="temperature" else "Heat and water experiment")
        ax.set_xlabel("Nominal leaf-chamber temperature (°C)" if cohort=="temperature" else "Growth temperature / water treatment")
        ax.grid(axis="y",alpha=.25)
    axes[0].set_ylabel("Net CO₂ uptake (µmol m⁻² s⁻¹)")
    handles,legend=axes[0].get_legend_handles_labels()
    fig.legend(handles,legend,loc="outside lower center",ncols=3,frameon=False)
    buf=BytesIO()
    fig.savefig(buf,format="png",dpi=160,metadata={"Software":"EL archive"})
    plt.close(fig)
    write_bytes(output/"cotton-uptake.png",buf.getvalue())


def run(source,register,output,*,scratch):
    scripts=Path(__file__).resolve().parent
    runtime=scratch/"r-env"
    with TemporaryDirectory(dir=scratch,prefix="cotton-") as name:
        tmp=Path(name)
        os.environ.setdefault("MPLCONFIGDIR",str(scratch/"matplotlib"))
        fitlog=run_r(runtime,scripts/"fit_cotton.R",(source,tmp),tmp)
        fits=csv_rows(tmp/"native-four-arm-fits.csv")
        params={r["arm"]:r for r in csv_rows(tmp/"native-parameters.csv")}
        check=check_example(csv_rows(tmp/"native-example.csv"),csv_rows(source/"optifit/OptiFitACi_test_kinetics_out_3group.csv"))
        for file in sorted(tmp.glob("*.csv")):
            write_bytes(output/file.name,file.read_bytes())
        write_bytes(output/"cotton-R-session.txt",(tmp/"cotton-R-session.txt").read_bytes())
        cohort=leaves(source,output)
        cases=prepare_cases(source,cohort)
        margins=precision_margins(cases)
        frozen,context,pressure=freeze(cases,cohort,fits,params)
        write_csv(output/"cotton-frozen-prediction-inputs.csv",frozen)
        run_r(runtime,scripts/"predict_cotton.R",(output/"cotton-frozen-prediction-inputs.csv",tmp/"predictions.csv"),tmp)
        preds,stats,decisions=score(frozen,context,csv_rows(tmp/"predictions.csv"),output)
        marginal_decisions(decisions,margins,output)
        Kmae=enzyme(source,params,output)
        figure(preds,output)
        summary=dict(native_fits=len(fits),native_example=check,pressure_s1_plant_mean_min_median_max_kpa=pressure,
             native_scoring=dict(Counter(r["status"] for r in preds if r["scenario"]=="native")),
             primary=[r for r in stats if r["scenario"]=="native" and r["regime"]=="all"],
             return_effect=[r for r in stats if r["scenario"]=="other-plants-isotope" and r["regime"]=="all"],
             isotope_gm_mae={},six_temperature_KCair_mean_absolute_error_uM=Kmae,
             capacity_interpolation="median fitted capacities by actual training temperature; no extrapolation",
             reference_gm25="mean(.1075,.095) from Bernacchi 2002 Table I and text; an analyst-selected tobacco baseline",
             low_O2="2% at sample pressure scaled from a 200 mbar reference. Cotton Ko inferred in thesis Table 2; treated as model input.",
             low_O2_gas_exchange="one leaf per plant and treatment, gsw/1.6, no boundary-layer correction; observed tested leaf Ci and isotope gm withheld",
             enzyme_assays="Thesis Tables 8 and 9, n=3 per temperature. Secondary crosswalk uses Weiss 1974 pure-water solubility; assay-buffer activity unspecified.",
             sources=[source_fact(p,loc) for p,loc in ((source/"optifit/TestCotton_3group.csv","30 curves; native example only"),
                    (source/"articles/PMC13738683.1.xml","Measurement of gm by carbon isotope discrimination; gases, light and design"),
                    (source/"articles/bernacchi-2002.html","tobacco conductance and Rubisco temperature response"),
                    (source/"articles/sargent-thesis.pdf","Tables 2, 8 and 9"))])
        for c in ("temperature","stress"):
            for arm in (REFERENCE,BOTH):
                g=[abs(r["gm_error"]) for r in preds if r["cohort"]==c and r["scenario"]=="native" and r["arm"]==arm and r["gm_error"] is not None]
                summary["isotope_gm_mae"][c+"."+arm]=mean(g)
        write_json(output/"cotton-summary.json",summary)
    return summary
