# SPDX-License-Identifier: CC-BY-4.0
"""Return newly localized source and numerical evidence to the named archive decisions."""
import csv
from fractions import Fraction
import re

from .aiida import database, group, inputs, linked, outputs, source_id
from .common import case, digest, write_json, write_table
from .mesh import workflows


def tin(source,out):
    rows=[]
    for f in ("cod-9012005-r212581.cif","cod-9012005.cif"):
        text=(source/f).read_text()
        rev=re.search(r"\$Revision:\s*(\d+)",text)[1]
        lines=text.splitlines()
        start=lines.index("_symmetry_equiv_pos_as_xyz")+1
        operations=[]
        for step in lines[start:]:
            if step.startswith(("_","loop_")):
                break
            if step.count(",")==2:
                operations.append(step)
        if not re.search(r"(?m)^Sn\s+0(?:\.0+)?\s+0(?:\.0+)?\s+0(?:\.0+)?\s*$",text):
            raise ValueError("Tin asymmetric unit moved")
        # At the source atom (0,0,0), each affine symmetry map evaluates to its rational translation.
        sites=set()
        for operation in operations:
            coords=[]
            for eq in operation.split(","):
                terms=re.findall(r"[+-]?\d+(?:/\d+)?",eq)
                coords.append(sum(map(Fraction,terms),Fraction())%1)
            sites.add(tuple(coords))
        rows.append(dict(COD_id="9012005",revision=rev,declared_IT=int(re.search(r"_space_group_IT_number\s+(\d+)",text)[1]),
            declared_HM=re.search(r"_symmetry_space_group_name_H-M\s+'([^']+)'",text)[1],symmetry_operators=len(operations),
            generated_conventional_sites="|".join(",".join(map(str,xyz)) for xyz in sorted(sites)),
            off_center_quarter_z=any(x[2].denominator==4 for x in sites),sha256=digest(source/f)))
    with database(source,"EPW") as db:
        st,=[r for r in group(db,"paper/structures/epw") if source_id(r)==("COD","9012005")]
        w,=[r for r in workflows(db) if source_id(r)==("COD","9012005")]
        tc=outputs(db,w["pk"]).get("Tc",{}).get("attrs",{}).get("value")
    if st["extras"]["source"]["version"]!=rows[0]["revision"] or [r["symmetry_operators"] for r in rows]!=[192,32]:
        raise ValueError("Archive revision or symmetry orbit changed")
    summary=dict(computed_source_revision=st["extras"]["source"]["version"],MC3D_sg=st["extras"]["spacegroup_number"],
        MC3D_primitive_sites=len(st["attrs"]["sites"]),MC3D_uuid=st["uuid"],isotropic_job_uuid=w["uuid"],
        computed_isotropic_Tc_K=tc,ambient_bulk_reported_K=3.72,
        source_2018="The tetragonal axial lengths and I41/amd H-M and Hall symbols coexist with IT 225 and F-centering translations.",
        result="The original explicit operators remove quarter-height sites and supply a one-site primitive tetragonal Bravais lattice. The 2022 COD correction restores the beta-Sn basis. A same-method recalculation on the corrected structure is required to attribute any Tc difference to this change.")
    write_table(out/"COD-9012005-history.csv",rows)
    write_json(out/"MC3D-45284.json",summary)
    write_table(out/"decisions.csv",[case("COD-9012005","Sn:COD-9012005",
        "COD 9012005 revisions 212581 and 279509 at the published asymmetric-site origin",
        "symmetry operators generate beta-tin quarter-height sites","indicator",0,
        int(rows[0]["off_center_quarter_z"]),int(rows[1]["off_center_quarter_z"]))])


def receiver(source,original,out):
    prior={r["workchain_uuid"]:r for r in csv.DictReader((original/"early-to-isotropic.csv").open())}
    original_cases=list(csv.DictReader((original/"decisions.csv").open()))
    jobs={r["job_uuid"]:r for r in csv.DictReader((original/"interpolation-attempts.csv").open())}
    transitions=[]
    by_id={}
    with database(source,"EPW") as db:
        for w in workflows(db):
            uid=w["uuid"]
            r=prior[uid]
            all_jobs=[(label,j) for label,j in linked(db,w["pk"],"out",("call_calc",)) if label=="epw_final"]
            pairs=[]
            for _,job in all_jobs:
                linkin=inputs(db,job["pk"])
                result=outputs(db,job["pk"]).get("output_parameters",{}).get("attrs",{})
                if job["attrs"].get("exit_status")!=0 or "allen_dynes" not in result:
                    continue
                k="x".join(map(str,linkin["kfpoints"]["attrs"]["mesh"]))
                q="x".join(map(str,linkin["qfpoints"]["attrs"]["mesh"]))
                interpolation_inputs=[j for label,j in linked(db,w["pk"],"out",("call_calc",))
                    if label=="epw_interp" and j["uuid"] in jobs and jobs[j["uuid"]]["kmesh"]==k
                    and jobs[j["uuid"]]["qmesh"]==q and jobs[j["uuid"]]["exit_status"]=="0"]
                pairs.append((job["uuid"],k+"/"+q,result["allen_dynes"],len(interpolation_inputs)))
            values={v[2] for v in pairs}
            exact=next(iter(values)) if len(values)==1 else None
            iso=float(r["final_isotropic_K"]) if r["final_isotropic_K"] else None
            early=float(r["early_AD_K"]) if r["early_AD_K"] else None
            transitions.append(dict(material=r["material"],formula=r["formula"],workchain_uuid=uid,early_AD_K=early,
                chosen_mesh_AD_K=exact,chosen_mesh_linearized_isotropic_K=iso,matched_final_jobs=len(pairs),
                matched_earlier_interpolations=sum(p[3] for p in pairs),final_job_uuids="|".join(p[0] for p in pairs),
                chosen_grids="|".join(sorted({p[1] for p in pairs})),
                early_to_chosen_AD_flip=(early>5)!=(exact>5) if early is not None and exact is not None else None,
                chosen_AD_to_isotropic_flip=(exact>5)!=(iso>5) if exact is not None and iso is not None else None))
            by_id[uid]=iso
    decisions=[]
    for c in original_cases:
        # Reuse every declared coordinate; a previous finer-mesh read becomes the child's starting evidence.
        decisions.append(case(c["assignment"],c["independent_unit"],c["locator"],c["metric"],c["unit"],c["strict_threshold"],
            (c["return_low"] or None,c["return_high"] or None),by_id[c["assignment"]]))
    write_table(out/"same-grid-temperature-model.csv",transitions)
    write_table(out/"decisions.csv",decisions)
    full=[r for r in transitions if r["early_to_chosen_AD_flip"] is not None and r["chosen_AD_to_isotropic_flip"] is not None]
    groups={}
    for r in full:
        group_name=f"mesh_change={r['early_to_chosen_AD_flip']},temperature_model_change={r['chosen_AD_to_isotropic_flip']}"
        groups[group_name]=groups.get(group_name,0)+1
    write_json(out/"same-grid-summary.json",dict(assigned=len(transitions),all_three_endpoints=len(full),
        same_grid_eligible=sum(r["chosen_AD_to_isotropic_flip"] is not None for r in transitions),
        same_grid_changed=sum(r["chosen_AD_to_isotropic_flip"] is True for r in transitions),partition=groups))


def verify_temperature_sources(source, result):
    """Trace each reported isotropic scalar back through its eigenvalues to the exact Allen–Dynes job."""
    with (result / "same-grid-temperature-model.csv").open(newline="") as stream:
        pairs = {r["workchain_uuid"]: r for r in csv.DictReader(stream)
                 if r["chosen_mesh_AD_K"] and r["chosen_mesh_linearized_isotropic_K"]}
    verified = set()
    with database(source, "EPW") as db:
        for workchain in workflows(db):
            key = workchain["uuid"]
            if key not in pairs:
                continue
            scalar = outputs(db, workchain["pk"])["Tc"]
            [(label, calculation)] = linked(db, scalar["pk"], "in", ("create",))
            if label != "result" or calculation["attrs"].get("process_label") != "calculate_tc":
                raise ValueError(f"Unexpected transition-temperature producer for {key}")
            array = inputs(db, calculation["pk"])["max_eigenvalue"]
            [(port, job)] = linked(db, array["pk"], "in", ("create",))
            parameters = outputs(db, job["pk"])["output_parameters"]["attrs"]
            if (port != "max_eigenvalue" or job["uuid"] not in pairs[key]["final_job_uuids"].split("|")
                    or float(pairs[key]["chosen_mesh_AD_K"]) != parameters["allen_dynes"]
                    or float(pairs[key]["chosen_mesh_linearized_isotropic_K"]) != scalar["attrs"]["value"]):
                raise ValueError(f"Temperature endpoints come from different evidence for {key}")
            verified.add(key)
    if verified != set(pairs) or not verified:
        raise ValueError("Incomplete chosen-grid temperature source lineage")
    print(len(verified), "same-job eigenvalue and Allen–Dynes source chains verified", flush=True)
