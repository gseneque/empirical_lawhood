# SPDX-License-Identifier: MPL-2.0
"""Select published gas/product assays and operate the registered recursive comparison."""
from empirical_lawhood.api.study_requests import parse_study_selection

import argparse
import json
from decimal import Decimal as D
from pathlib import Path

from empirical_lawhood.adapters.physical.rubisco_kinetics.published_oxygen import (
    selected,
)
from empirical_lawhood.api.investigations import create_investigation_service
from empirical_lawhood.api.recursive_authoring import (
    author_recursive_wave,
    explain_recursive_draft,
)
from empirical_lawhood.api.recursive_execution import (
    read_recursive_wave,
    run_recursive_wave,
)
from empirical_lawhood.design.recursive_input_origins import (
    RecursiveInputOrigin,
    RecursiveInputOriginKind,
    RecursiveInputOrigins,
)
from empirical_lawhood.domains.rubisco.published_oxygen import design
from empirical_lawhood.domains.rubisco.published_oxygen.records import (
    SourcePanel,
)
from empirical_lawhood.storage.contracts.artifacts import (
    ArtifactProfile,
    ArtifactWriteRequest,
)


def retain(path, raw):
    if path.exists() and path.read_bytes() != raw:
        raise ValueError("Use a new identity for changed data: " + str(path))
    path.write_bytes(raw)


def stock_assays(root, project, plane, read_only):
    """Operate the pre-existing kinetic join on the two independently measured gas titrations."""
    from empirical_lawhood.domains.rubisco.assay.records import AssayQuery
    from empirical_lawhood.domains.rubisco.published_oxygen.records import Observations
    from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.recursive_translation import (
        kinetic_join_draft,
    )
    from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_supply import (
        ApparentKineticConstants,
        JointKineticSupply,
        KineticSupplyContext,
        KineticSupplyMember,
        KineticSupportInterval,
        KineticTargetComparison,
    )
    from empirical_lawhood.science.identity.provenance import ObjectIdentity as Identity
    from empirical_lawhood.science.records.decoding import decode_canonical_bytes
    # Reopen the recursive parent receipt and its input roster before supplying either species.
    guarded = Path(plane.root.contract.canonical_path)
    _, parent_products, _, _ = read_recursive_wave(directory=guarded/"public-wave", artifact_writer=plane,
        include_products=True, terminal_product_format="references")
    task, = (k for k in parent_products["records"] if k.endswith(".observe"))
    parent, = parent_products["records"][task].values()
    receipt = parent_products["receipts"][task]
    roster = decode_canonical_bytes((guarded/"published-inputs/panel.published-observations.json").read_bytes(),
                                    SourcePanel, maximum_bytes=design.LIMIT)
    if type(parent) is not Observations or roster.fingerprint() != parent.source.object_fingerprint:
        raise ValueError("The material roster differs from the original recursive source")
    witness = Identity.from_record(receipt.receipt_id, receipt)
    for s in (s for s in roster.samples if s.study == "cousins"):
        directory = guarded/("join-"+s.sample_id.rsplit(".",1)[1])
        if not read_only:
            if not directory.exists():
                material = Identity.from_record(s.sample_id, s)
                ctx = KineticSupplyContext(s.sample_id+".context", material,
                    Identity.from_record(s.sample_id+".assay",s.source),D("298.15"))
                k = ApparentKineticConstants(s.turnover,s.kc,s.oxygen_turnover,s.ko)
                unknown = KineticSupportInterval(None,None)
                member = KineticSupplyMember(s.sample_id+".point","AVAILABLE",KineticSupportInterval(s.turnover,s.turnover),
                    KineticSupportInterval(k.specificity,k.specificity),k,(),(material,witness))
                supply = JointKineticSupply(s.sample_id+".supply",ctx,(member.member_id,),(member,),
                    "HISTORICAL_SOURCE_CONDITIONED",None,("rounded-published-means","unknown-covariance"),
                    ("study-specific-apparent-kinetics",),5)
                comp = KineticTargetComparison(s.sample_id+".comparison",Identity.from_record(ctx.context_id,ctx),
                    unknown,unknown,(material,witness),"UNRESOLVED",D(0))
                query = AssayQuery(D(10),D(200),D(1))
                d = kinetic_join_draft(supply,query,comp,relative_tolerance=D("1e-10"),draft_id="draft."+s.sample_id)
                records = {"supply":supply,"comparison":comp,"query":query}
                binds, origins = [], []
                for ext in d.external_inputs:
                    key = ext.input_id.rsplit(".",1)[1]
                    val = records[key]
                    relative = "published-joins/"+s.sample_id+"/"+key+".json"
                    plane.write(ArtifactWriteRequest(ext.logical_artifact_id,relative,val.SCHEMA,
                        ArtifactProfile.CANONICAL_JSON,"application/json",d.draft_id,"published-joins",
                        val.canonical_bytes(),ext.visibility_ceiling,(),ext.outcome_access))
                    binds.append((ext.input_id,guarded/relative))
                    origins.append(RecursiveInputOrigin(ext.input_id,RecursiveInputOriginKind.SOURCE,
                        val.fingerprint(),ext.scientific_role))
                author_recursive_wave(draft=d,project_root=project,artifact_writer=plane,output_dir=directory,
                                      input_bindings=tuple(binds),origins=RecursiveInputOrigins(tuple(origins)))
            status=run_recursive_wave(directory=directory,project_root=project,artifact_writer=plane,terminal_product_format="compact")
            if status["status"]!="SUCCEEDED":
                raise RuntimeError(str(status["task_census"]))
        else:
            rep, products, _, _ = read_recursive_wave(directory=directory,artifact_writer=plane,
                include_products=True,terminal_product_format="references")
            if rep["operational_terminal"]!="AUTHENTICATED" or len(products["receipts"])!=2:
                raise ValueError("Expected both original kinetic-join receipts")
            for name, vals in products["records"].items():
                val, = vals.values()
                retain(root/"reports"/(s.sample_id+"-"+name.rsplit(".",1)[1]+".json"),val.canonical_bytes())
            retain(root/"reports"/(s.sample_id+"-cold-read.json"),(json.dumps(rep,indent=2,sort_keys=True)+"\n").encode())
            print(s.sample_id,rep["run_id"],rep["operational_terminal"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("run", "read", "join", "join-read"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    args = parse_study_selection(parser, argv)
    root, project = args.root.resolve(), args.project.resolve()
    plane = create_investigation_service(project_root=project, operator_profile=root/"operator-storage.json").artifact_writer
    if args.phase.startswith("join"):
        return stock_assays(root, project, plane, args.phase=="join-read")
    guarded = Path(plane.root.contract.canonical_path)
    directory = guarded/"public-wave"
    if args.phase == "run":
        if not directory.exists():
            old, later = selected(root/"originals", project, root/"scratch")
            draft = design.draft(old,later)
            explain_recursive_draft(draft)
            bindings, origins = [], []
            for external, panel in zip(draft.external_inputs, (old,later), strict=True):
                relative = "published-inputs/"+panel.panel_id+".json"
                plane.write(ArtifactWriteRequest(external.logical_artifact_id, relative, panel.SCHEMA,
                    ArtifactProfile.CANONICAL_JSON, "application/json", draft.draft_id, "published-inputs",
                    panel.canonical_bytes(), external.visibility_ceiling, (), external.outcome_access))
                bindings.append((external.input_id,guarded/relative))
                origins.append(RecursiveInputOrigin(external.input_id, RecursiveInputOriginKind.SOURCE,
                    panel.fingerprint(), external.scientific_role))
            author_recursive_wave(draft=draft, project_root=project, artifact_writer=plane, output_dir=directory,
                input_bindings=tuple(bindings), origins=RecursiveInputOrigins(tuple(origins)))
        report = run_recursive_wave(directory=directory, project_root=project, artifact_writer=plane, terminal_product_format="compact")
        print(json.dumps({k:report.get(k) for k in ("status","run_id","task_census","new_native_contact_count")}), flush=True)
        if report["status"] != "SUCCEEDED":
            raise RuntimeError("The recursive invocation did not succeed")
    else:
        report, products, _, _ = read_recursive_wave(directory=directory, artifact_writer=plane, include_products=True,
                                                      terminal_product_format="references")
        if report["status"]!="SUCCEEDED" or report["operational_terminal"]!="AUTHENTICATED" or len(products["receipts"])!=3 or len(report["connection_assessments"])!=2:
            raise ValueError("Cold reading requires all original products, receipts and both connection assessments")
        out = root/"reports"
        for task, values in products["records"].items():
            (record,) = values.values()
            phase = task.rsplit(".",1)[1]
            retain(out/(phase+".json"),record.canonical_bytes())
            retain(out/(phase+"-receipt.json"),products["receipts"][task].canonical_bytes())
        retain(out/"cold-read.json",(json.dumps(report,indent=2,sort_keys=True)+"\n").encode())
        print(json.dumps({k:report.get(k) for k in ("status","run_id","operational_terminal","connection_assessments")}), flush=True)
