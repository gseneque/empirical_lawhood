# SPDX-License-Identifier: CC-BY-4.0
"""Map signed predicates to exposed native panels and authenticate their replay."""
from decimal import Decimal
from importlib import import_module
import json
import sys
from pathlib import Path

from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext
from empirical_lawhood.api.recursive_authoring import explain_recursive_draft, author_recursive_wave
from empirical_lawhood.api.recursive_execution import run_recursive_wave, read_recursive_wave
from empirical_lawhood.design.recursive_input_origins import RecursiveInputOrigin, RecursiveInputOriginKind, RecursiveInputOrigins
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.storage.contracts.artifacts import ArtifactWriteRequest, ArtifactProfile
from .common import encoded


def panels(domain,spec,rows,sources,part):
    package="empirical_lawhood.domains."+("materials.superconductivity" if domain=="superconductivity" else domain)+".archive_investigations"
    r=import_module(package+".records");design=import_module(package+".design")
    key="crank-"+spec["id"].lower()
    if r.QUESTIONS.get(key)!=spec["question"]:raise ValueError("Receiving EL question disagrees with the decision config")
    threshold=Decimal(".5")
    result=[]
    for direction,field in (("forward","before"),("observe","after")):
        pid=f"panel.{key}.part{part}.{direction}"
        cases=[]
        for row in rows:
            x=Decimal(int(row[field])) if row[field] is not None else None
            coord=(row["assignment"],row["unit"],row["locator"])
            if domain=="rubisco":
                cases.append(r.Case(*coord,(r.Measurement("predicate",x,x),)))
            else:
                cases.append(r.Case(*coord,"predicate","truth indicator",threshold,x,x))
        args=(pid,key,direction,tuple(sources))
        if domain=="rubisco":args+=((r.Criterion("predicate","truth indicator",threshold,True),),)
        result.append(r.Panel(*args,tuple(cases)))
    old,new=result
    config=r.Config("assess",key,ObjectIdentity.from_record(old.panel_id,old),ObjectIdentity.from_record(new.panel_id,new))
    assessed=r.assess(config,{"forward":r.Baseline(old),"observe":r.Return(new)})["product"]
    expected={None:"UNEVALUABLE",True:"SATISFIED",False:"FALSIFIED"}
    if any((v.baseline,v.returned)!=(expected[row["before"]],expected[row["after"]]) for v,row in zip(assessed.decisions,rows,strict=True)):
        raise ValueError("Native and reduction verdicts disagree")
    draft=design.draft(old,new)
    explain_recursive_draft(draft)
    return result,draft,r,assessed


def writer_for(project,root):
    ctx=ApplicationContext(context_id="investigation.archive-crank",label="Archive crank",
        python_executable=Path(sys.executable).absolute(),project_root=project,
        operator_profile=root.parents[1]/"operator-profiles/el-four-core-default.json",
        artifact_root_contract=None,maximum_parallel_tasks=1)
    return application_storage(ctx)[2]


def native_wave(mode,out,project,writer,panels,draft,records,expected):
    guarded=Path(writer.root.contract.canonical_path)
    dest=out/"wave"
    if mode=="execute":
        if not dest.exists():
            bindings=[];origins=[]
            for spec,panel in zip(draft.external_inputs,panels,strict=True):
                rel=(out/"inputs"/(panel.direction+".json")).relative_to(guarded)
                writer.write(ArtifactWriteRequest(spec.logical_artifact_id,rel.as_posix(),panel.SCHEMA,
                    ArtifactProfile.CANONICAL_JSON,"application/json",draft.draft_id,rel.parent.as_posix(),
                    panel.canonical_bytes(),spec.visibility_ceiling,(),spec.outcome_access))
                bindings.append((spec.input_id,guarded/rel))
                origins.append(RecursiveInputOrigin(spec.input_id,RecursiveInputOriginKind.SOURCE,panel.fingerprint(),spec.scientific_role))
            author_recursive_wave(draft=draft,project_root=project,artifact_writer=writer,output_dir=dest,
                input_bindings=tuple(bindings),origins=RecursiveInputOrigins(tuple(origins)))
        result=run_recursive_wave(directory=dest,project_root=project,artifact_writer=writer,terminal_product_format="compact")
        if result["status"]!="SUCCEEDED":raise RuntimeError(str(result)[:5000])
    report,products,_,_=read_recursive_wave(directory=dest,artifact_writer=writer,include_products=True,terminal_product_format="references")
    found=[v for task in products["records"].values() for v in task.values() if isinstance(v,records.Assessment)]
    if report["operational_terminal"]!="AUTHENTICATED" or len(products["receipts"])!=3 or found!=[expected]:
        raise ValueError("Native cold read failed to reproduce the assigned scientific decisions")
    return dict(run_id=report["run_id"],terminal=report["operational_terminal"],result_sha256=expected.fingerprint(),
                receipts={k:v.fingerprint() for k,v in products["receipts"].items()})
