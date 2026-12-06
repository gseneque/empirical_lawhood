# SPDX-License-Identifier: CC-BY-4.0
"""Prepare or authenticate one bounded, exposed recursive archive investigation."""
import argparse
import hashlib
from collections import Counter
from importlib import import_module, metadata
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time

from archive_crank.common import Context, METHODS, csv_output, digest, encoded, fingerprint
from archive_crank.native import panels, native_wave, writer_for
from archive_crank.readouts import summary as summarize

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[3]
CONFIG=HERE.parent/"configs"
DOMAINS=("rubisco","superconductivity")
SHARD=800
MODULES={"R3a":"cotton","R3b":"cotton","R5a":"historical","R5b":"historical","S2b":"crystals",
         "S4a":"gaps","S4b":"gaps","S5a":"escalation","S5b":"escalation","S5c":"escalation","SH0":"escalation"}


def implementation(domain):
    deps=[Path(__file__),HERE/"probe_archive_reach.py",*sorted((HERE/"archive_crank").glob("*.py")),
          *sorted((HERE/"archive_crank").glob("*.R"))]
    package=HERE/("rubisco_archive" if domain=="rubisco" else "superconductivity_archive")
    deps+=sorted(p for p in package.iterdir() if p.suffix in {".py",".R",".json"})
    impl=PROJECT/"src/empirical_lawhood"
    for pkg in ("methods/doob_response","methods/marked_process",
                "domains/"+("rubisco" if domain=="rubisco" else "materials/superconductivity")+"/archive_investigations"):
        deps+=sorted((impl/pkg).rglob("*.py"))
    if domain=="rubisco":
        deps+=sorted((impl/"domains/rubisco/rubisco_prediction").rglob("*.py"))
        deps+=sorted((impl/"adapters/physical/rubisco_kinetics").rglob("*.py"))
    deps+=[PROJECT/"uv.lock"]
    return {str(p.relative_to(PROJECT)):digest(p) for p in deps}


def load_config(domain,directory=CONFIG):
    cfg=json.loads((directory/(domain+"-crank-v1.json")).read_bytes())
    lock=json.loads((directory/(domain+"-crank-inputs.json")).read_bytes())
    ids={x["id"]:x for x in cfg["turns"]}
    if len(ids)!=len(cfg["turns"]) or cfg["domain"]!=domain or cfg["provider_fee_AUD"]!=0 or cfg["schema"]!="el.archive-crank.v1":
        raise ValueError("Invalid frozen study register")
    for t in ids.values():
        if not set(t["inputs"])<=lock["sources"].keys() or not set(t["methods"])<=METHODS.keys() or t["parent"] not in lock["parents"]:
            raise ValueError("Unbound data, method or authenticated parent")
        if (not t["predicate"] or len(set(t["methods"]))!=len(t["methods"]) or
                not set(t["requires"]+t["linked_returns"])<=ids.keys()):
            raise ValueError("Incomplete scientific assignment")
        encoded(t["parameters"])
        for key,value in t["parameters"].items():
            if isinstance(value,(int,float)) and not isinstance(value,bool) and value<0:
                raise ValueError("Negative decision parameter "+key)
            if isinstance(value,list) and not value:raise ValueError("Empty decision grid "+key)
        if t["id"]=="R3b" and (t["parameters"]["capacity_factors"][0]!=1 or
                sorted(set(t["parameters"]["capacity_factors"]))!=t["parameters"]["capacity_factors"]):
            raise ValueError("Capacity continuation must start at one and increase")
    return cfg,lock,ids


def schedule(asked,turns,linked):
    done=[];visiting=set()
    def visit(key):
        if key in done:return
        if key in visiting:raise ValueError("Cycle in scientific prerequisites")
        visiting.add(key)
        for d in dependencies(turns[key],linked):visit(d)
        visiting.remove(key);done.append(key)
    for key in asked:visit(key)
    return done


def dependencies(t,linked):
    return list(dict.fromkeys(t["requires"]+(t["linked_returns"] if linked else [])))


def sealed(base,rec):
    p=(base/rec["path"]).resolve()
    if not p.is_relative_to(base) or digest(p)!=rec["sha256"]:raise ValueError("Source identity mismatch: "+str(p))
    return p


def check_volume(root,uuid):
    actual=subprocess.check_output(["findmnt","-no","UUID","--target",str(root)],text=True).strip()
    if actual!=uuid:raise ValueError("The selected path is not on the authorised EL volume")
    if not (root.parents[1]/"operator-profiles/el-four-core-default.json").is_file():raise ValueError("Missing EL operator profile")


def immutable(out,files):
    if out.exists():
        if any(not (out/n).is_file() or digest(out/n)!=hashlib.sha256(v).hexdigest() for n,v in files.items()):
            raise ValueError("Existing scientific bundle differs. Use a distinct run label.")
        return
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        bundle=Path(temp)/"sealed";bundle.mkdir()
        for name,value in files.items():(bundle/name).write_bytes(value)
        try:bundle.rename(out)
        except OSError:
            if not out.exists():raise
            immutable(out,files)


def run(args,domain):
    cfg,lock,turns=load_config(domain,args.config_dir)
    asked=[a for a in args.turns if a in turns] if args.turns else list(turns)
    if not asked:return []
    root=(args.artifacts/(domain+"-portfolio")).resolve()
    check_volume(root,cfg["volume_uuid"])
    linked=args.linked or "SH0" in asked
    queue=schedule(asked,turns,linked)
    paths={};parents={};results={};identities={};native_ids={};authenticated={};summary=[]
    code=implementation(domain)
    runtime={k:metadata.version(k) for k in ("numpy","scipy","python-flint")}
    runtime["python"]=__import__("sys").version.split()[0]
    if domain=="superconductivity":
        runtime.update({k:digest(Path("/usr/bin")/k) for k in ("pdftotext","pdftocairo")})
    writer=writer_for(PROJECT,root) if args.mode in ("execute","verify") else None
    for step in queue:
        start=time.monotonic();spec=turns[step]
        for k in spec["inputs"]:
            if k not in paths:paths[k]=sealed(root,lock["sources"][k])
        parent=spec["parent"]
        if parent not in parents:parents[parent]=json.loads(sealed(root,lock["parents"][parent]).read_bytes())
        prior=parents[parent]
        if prior["terminal"]!="AUTHENTICATED" or len(prior["receipts"])!=3:raise ValueError("Parent requires independent cold read")
        dep=dependencies(spec,linked)
        native_runtime=lock.get("runtimes",{}).get(spec.get("runtime"))
        if native_runtime:
            directory=root.parents[1]/"scratch"/native_runtime["directory"]
            for name,sha in native_runtime["files"].items():sealed(directory,dict(path=name,sha256=sha))
        out=root/"crank"/args.run/step
        binding=dict(schema=cfg["schema"],domain=domain,exposure=cfg["exposure"],provider_fee_AUD=cfg["provider_fee_AUD"],
                     volume_uuid=cfg["volume_uuid"],spec=spec,code_sha256=code,software=runtime,
                     inputs={k:lock["sources"][k] for k in spec["inputs"]},original_parent=lock["parents"][parent],
                     parent_run=prior["run_id"],parent_assessment=prior["result_sha256"],returns={k:identities[k] for k in dep},
                     upstream_assessments={k:native_ids[k] for k in dep},native_runtime=native_runtime,promotion=cfg["promotion"])
        if args.mode in ("execute","verify"):
            manifest=json.loads((out/"manifest.json").read_bytes())
            if manifest["binding"]!=binding:raise ValueError("Prepared code, data, regime or upstream return changed")
            for k,sha in manifest["products"].items():
                if digest(out/k)!=sha:raise ValueError("Prepared product changed: "+k)
            rows=json.loads((out/"decisions.json").read_bytes()); calls=manifest["invoked"]
        else:
            mod=MODULES.get(step,"rubisco" if domain=="rubisco" else "materials")
            reduce=getattr(import_module("archive_crank."+mod),step.lower())
            with TemporaryDirectory(prefix="el-crank-"+step+"-") as tmp:
                ctx=Context(spec,paths,root,Path(tmp),{k:results[k] for k in dep},set())
                rows=list(reduce(ctx)); calls=sorted(ctx.calls)
            if set(calls)!=set(spec["methods"]):raise ValueError(f"{step} declared {spec['methods']} but invoked {calls}")
        if not rows or len({r["assignment"] for r in rows})!=len(rows):raise ValueError(step+" has duplicate or empty assignments")
        identity=fingerprint(dict(binding=binding,decisions=fingerprint(rows),invoked=calls))
        sources=[("frozen-comparison",fingerprint(binding)),("reduction-evidence",fingerprint(rows)),(prior["run_id"],prior["result_sha256"])]
        sources += [(k,identities[k]) for k in dep]
        native=[];receipts=[];drafts=[]
        for part,i in enumerate(range(0,len(rows),SHARD),1):
            pair,draft,records,assessment=panels(domain,spec,rows[i:i+SHARD],sources,part)
            native.append(dict(part=part,historical=pair[0].fingerprint(),returned=pair[1].fingerprint(),assessment=assessment.fingerprint()))
            if args.mode=="prepare":drafts.append(json.loads(draft.canonical_bytes()))
            if args.mode in ("execute","verify"):
                revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=PROJECT,text=True).strip()
                receipts.append(native_wave(args.mode,out/("part-"+str(part))/revision,PROJECT,writer,pair,draft,records,assessment))
        readout=summarize(step,rows,spec["parameters"])
        native_ids[step]=fingerprint([r["assessment"] for r in native])
        if args.mode=="prepare":
            products={"decisions.json":encoded(rows),"decisions.csv":csv_output(rows),"panels.json":encoded(native),
                      "readout.json":encoded(readout),"drafts.json":encoded(drafts)}
            manifest=dict(binding=binding,invoked=calls,comparison_sha256=identity,
                          products={k:hashlib.sha256(v).hexdigest() for k,v in products.items()})
            immutable(out,dict(products,**{"manifest.json":encoded(manifest)}))
        if args.mode in ("execute","verify"):
            if manifest["comparison_sha256"]!=identity or json.loads((out/"panels.json").read_bytes())!=native:
                raise ValueError("Prepared panel identity changed")
            upstream={k:authenticated[k] for k in dep}
            if any(fingerprint([r["result_sha256"] for r in records])!=native_ids[k] for k,records in upstream.items()):
                raise ValueError("Authenticated upstream return differs from the prepared scientific operand")
            immutable(out/"authenticated",{"cold-read.json":encoded(receipts),"upstream-cold-reads.json":encoded(upstream)})
            authenticated[step]=receipts
        results[step]=rows;identities[step]=identity
        item=dict(turn=step,mode=args.mode,assigned=len(rows),native_panels=len(native),method_calls=calls,
                  outcomes=dict(Counter("unknown" if r["after"] is None else str(r["after"]).lower() for r in rows)),
                  comparison_sha256=identity,seconds=round(time.monotonic()-start,2))
        print(json.dumps(item),flush=True);summary.append(item)
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("ready","prepare","execute","verify"))
    p.add_argument("turns",nargs="*",help="Specific IDs; omit for the entire chosen domain")
    p.add_argument("--domain",choices=(*DOMAINS,"both"),default="both")
    p.add_argument("--artifacts",type=Path,default=Path("/media/chevre/EL/empirical-lawhood/artifacts"))
    p.add_argument("--run",default="v1-20261201-ready");p.add_argument("--linked",action=argparse.BooleanOptionalAction,default=True)
    p.add_argument("--config-dir",type=Path,default=CONFIG)
    args=p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}",args.run):p.error("Invalid run name")
    domains=DOMAINS if args.domain=="both" else [args.domain]
    known=set().union(*(load_config(d,args.config_dir)[2] for d in domains))
    if set(args.turns)-known:p.error("Unknown or out-of-domain turns: "+str(sorted(set(args.turns)-known)))
    for d in domains:run(args,d)


if __name__=="__main__":main()
