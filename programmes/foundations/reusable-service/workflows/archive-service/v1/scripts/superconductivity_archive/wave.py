# SPDX-License-Identifier: CC-BY-4.0
"""Author, execute and independently authenticate the native EL material decisions on the original disk."""
from collections import Counter
import csv
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys

from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext
from empirical_lawhood.api.recursive_authoring import author_recursive_wave, explain_recursive_draft
from empirical_lawhood.api.recursive_execution import read_recursive_wave, run_recursive_wave
from empirical_lawhood.design.recursive_input_origins import RecursiveInputOrigin, RecursiveInputOriginKind, RecursiveInputOrigins
from empirical_lawhood.domains.materials.superconductivity.archive_investigations import design
from empirical_lawhood.domains.materials.superconductivity.archive_investigations.records import Assessment, Case, Panel
from empirical_lawhood.storage.contracts.artifacts import ArtifactProfile, ArtifactWriteRequest

from .common import digest, write_json


def panels(out,problem,followup=None):
    source_file=out/"decisions.csv"
    sources=[("scientific-product-manifest",digest(out/"products.json")),("decision-table",digest(source_file))]
    if followup:
        parent=json.loads((out.parent/"cold-read.json").read_bytes())
        if parent["terminal"]!="AUTHENTICATED":
            raise ValueError("Child requires an authenticated original material assessment")
        sources.append((parent["run_id"],parent["result_sha256"]))
    with source_file.open(encoding="utf8",newline="") as stream:
        rows=list(csv.DictReader(stream))
    result=[]
    for direction,key in (("forward","baseline"),("observe","return")):
        cases=[]
        for row in rows:
            lo,hi=(row[key+suffix] for suffix in ("_low","_high"))
            cases.append(Case(row["assignment"],row["independent_unit"],row["locator"],row["metric"],row["unit"],
                Decimal(row["strict_threshold"]),Decimal(lo) if lo else None,Decimal(hi) if hi else None))
        panel_id="panel.supercon."+problem+"."+(followup+"." if followup else "")+direction
        result.append(Panel(panel_id,problem,direction,tuple(sources),tuple(cases)))
    return tuple(result)


def operate(root,out,problem,phase,followup=None):
    project=Path(__file__).resolve().parents[5]
    context=ApplicationContext(context_id="investigation.supercon-archive",label="Superconductivity archive",
        python_executable=Path(sys.executable).absolute(),project_root=project,
        operator_profile=root.parents[1]/"operator-profiles/el-four-core-default.json",artifact_root_contract=None,maximum_parallel_tasks=1)
    _,_,writer=application_storage(context)
    guarded=Path(writer.root.contract.canonical_path)
    if phase=="cold-read":
        saved=sorted((out/"execution").glob("*.json"))
        if len(saved)!=1:
            raise ValueError("Cold read requires one recorded successful producer")
        commit=saved[0].stem
    else:
        commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=project,text=True).strip()
    dest=out/("wave-"+commit[:12])
    pair=panels(out,problem,followup)
    if phase=="wave":
        if not dest.exists():
            draft=design.draft(*pair)
            explain_recursive_draft(draft)
            bindings=[]
            origins=[]
            for spec,panel in zip(draft.external_inputs,pair,strict=True):
                relative=(out/"inputs"/(panel.direction+".json")).relative_to(guarded)
                writer.write(ArtifactWriteRequest(spec.logical_artifact_id,relative.as_posix(),panel.SCHEMA,
                    ArtifactProfile.CANONICAL_JSON,"application/json",draft.draft_id,relative.parent.as_posix(),
                    panel.canonical_bytes(),spec.visibility_ceiling,(),spec.outcome_access))
                bindings.append((spec.input_id,guarded/relative))
                origins.append(RecursiveInputOrigin(spec.input_id,RecursiveInputOriginKind.SOURCE,panel.fingerprint(),spec.scientific_role))
            author_recursive_wave(draft=draft,project_root=project,artifact_writer=writer,output_dir=dest,
                input_bindings=tuple(bindings),origins=RecursiveInputOrigins(tuple(origins)))
        report=run_recursive_wave(directory=dest,project_root=project,artifact_writer=writer,terminal_product_format="compact")
        if report["status"]!="SUCCEEDED":
            raise RuntimeError(str(report)[:12500])
        write_json(out/"execution"/(commit+".json"),{k:report[k] for k in ("run_id","status","task_census")})
    else:
        report,products,_,_=read_recursive_wave(directory=dest,artifact_writer=writer,include_products=True,terminal_product_format="references")
        records=[v for task in products["records"].values() for v in task.values() if isinstance(v,Assessment)]
        if report["operational_terminal"]!="AUTHENTICATED" or len(records)!=1 or len(products["receipts"])!=3:
            raise ValueError("Missing authenticated material decisions or receipts")
        record,=records
        if (record.config.historical.object_fingerprint,record.config.observations.object_fingerprint)!=tuple(p.fingerprint() for p in pair):
            raise ValueError("Source projection changed")
        result=record.decisions
        parent=pair[0].sources[-1][0] if followup else None
        write_json(out/"cold-read.json",dict(run_id=report["run_id"],terminal=report["operational_terminal"],
            scientific_code_revision=commit,receipts={k:v.fingerprint() for k,v in products["receipts"].items()},
            connections=report["connection_assessments"],parent_run=parent,assessed_assignments=len(result),
            independent_unit_ids=len({r.independent_unit for r in result}),
            baseline=dict(Counter(i.baseline for i in result)),returned=dict(Counter(i.returned for i in result)),
            changed=sum(i.baseline!=i.returned for i in result),result_sha256=record.fingerprint()))
    print(problem,followup or "primary",phase,report["run_id"],flush=True)
