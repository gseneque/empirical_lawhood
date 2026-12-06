# SPDX-License-Identifier: CC-BY-4.0
"""Exact gas-setting cover and release-native curator impact."""
from collections import defaultdict
from itertools import combinations, product
from pathlib import Path
import tarfile

from rubisco_archive.native_r import run_r
from .common import case, csv_output, number, table


def possible(ii, ia, error):
    a, b = ii-error, ii+error
    c, d = ia-error, ia+error
    outcomes = set()
    if a < 0 and c < 0:
        outcomes.add("both negative")
    if b >= 0 and b > c:
        outcomes.add("II")
    if d >= 0 and d > a:
        outcomes.add("IAc")
    if max(a,c,0) <= min(b,d):
        outcomes.add("tie")
    return outcomes


def cover(settings):
    # Exact 0/1 set cover on the at most fifteen donor pairs.
    paths = {0: ()}
    for mask in sorted(settings):
        for old, witness in list(paths.items()):
            union = old | mask
            if union not in paths or len(paths[union]) > len(witness)+1:
                paths[union] = witness+(mask,)
    total = max(paths, key=int.bit_count)
    return total, paths[total]


def r5a(ctx):
    models = defaultdict(lambda: defaultdict(dict))
    for r in ctx.rows("ordering"):
        if r["substitution"] == "Ko-and-specificity-from-same-record":
            key = tuple(int(r[k]) for k in ("temperature_c","co2_uM","oxygen_uM"))
            models[r["model"]][key][r["donor"]] = (float(r["form_II"]),float(r["form_IAc"]))
    for model, grid in sorted(models.items()):
        pairs = list(combinations(sorted(next(iter(grid.values()))),2))
        if len(grid)!=126 or len(pairs)!=15:
            raise ValueError("Historical donor or gas roster changed")
        for temps, oxygen, err in product(ctx.p["temperature_sets_c"],ctx.p["oxygen_maxima_uM"],ctx.p["absolute_rate_errors_per_site_s"]):
            settings = defaultdict(list)
            for point, rates in sorted(grid.items()):
                if point[0] in temps and point[2]<=oxygen:
                    outcomes = {d:possible(*values,err) for d,values in rates.items()}
                    mask = sum(1<<i for i,(a,b) in enumerate(pairs) if outcomes[a].isdisjoint(outcomes[b]))
                    settings[mask].append(point)
            total, witness = cover(settings)
            if model=="canonical-net" and temps==[0,25] and oxygen==4000 and err==0 and (total.bit_count(),len(witness))!=(15,4):
                raise ValueError("Failed exact four-setting positive control")
            yield case(f"{model}/{temps}/{oxygen}/{err}",model,"Harrison gas grid; paired donor substitutions",None,
                       total.bit_count()==len(pairs),rate_error=err,temperatures=temps,oxygen_max_uM=oxygen,
                       donor_pairs=len(pairs),separated=total.bit_count(),minimum_settings=len(witness),
                       witness=[settings[m][0] for m in witness],equivalent_settings=[settings[m] for m in witness],
                       unresolved=[p for i,p in enumerate(pairs) if not total>>i&1])


def runtime(ctx, name):
    return ctx.root.parents[1]/"scratch/rubisco-portfolio/20261201-archive-01"/name


def r5b(ctx):
    with tarfile.open(ctx.file("cran")) as archive:
        for name in ["enzyme.R","kinetics.R","DHScale.R","utils.R","sysdata.rda"]:
            (ctx.scratch/name).write_bytes(archive.extractfile("rbcmodel/R/"+name).read())
    names = [r["identifier"] for r in ctx.rows("curator_rows")]+["biuncialis_Prins_2016"]
    grid = [dict(identifier=i,route=route,PGS=pgs,CO2=c,O2=o,T=ctx.p["temperature_c"])
            for i,route,pgs,c,o in product(names,("default","comprehensive"),("gross","canon"),ctx.p["co2_uM"],ctx.p["oxygen_uM"])]
    (ctx.scratch/"calls.csv").write_bytes(csv_output(grid))
    out = ctx.scratch/"output.csv"
    run_r(runtime(ctx,"curator-r"),Path(__file__).with_name("curator.R"),
          (ctx.scratch,ctx.file("corrected_rda"),out),ctx.scratch)
    records=table(out)
    if len(records)!=len(grid):
        raise ValueError("Incomplete native R return")
    lookup=set()
    for i,r in enumerate(records):
        key=(r["identifier"],r["route"])
        if key not in lookup:
            lookup.add(key)
            fields={k:[number(r["old_"+k]),number(r["new_"+k])] for k in ("Kc","Ko","S")}
            yield case("/".join(key),r["identifier"],"CRAN 1.0.1 Enzyme() "+r["route"],False,
                       any(a!=b for a,b in fields.values()),call="Enzyme",fields=fields,selected=r["old_source"])
        a,b=number(r["old_value"]),number(r["new_value"])
        changed=(abs(a-b)>ctx.p["numeric_absolute_tolerance"] if a is not None and b is not None else
                 r["old_status"]!=r["new_status"] or (a is None)!=(b is None))
        yield case(str(i),r["identifier"],"CRAN 1.0.1 namespace; "+r["route"],False,changed,
                   **r,call="CO2_dependence",unchanged_with_missing=a is None and b is None and not changed)
    yield case("arctic-direct","Arctic comparison","separate Harrison supplement; deposited paired model grid",False,False,
               unaffected_input_rows=len(ctx.rows("ordering")),explanation="source-path control")
