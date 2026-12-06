# SPDX-License-Identifier: CC-BY-4.0
"""Read deposited fractional operators in their supplied basis, including primitive cells."""
from collections import defaultdict
import hashlib
from pathlib import Path
import re
import sys
import tarfile
import zipfile
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from .common import case


def metric_defects(G, rotations):
    # Generalised eigenvalues of (R^T G R - G, G) are invariant to changes of basis.
    inv=np.linalg.inv(np.linalg.cholesky(G))
    differences=rotations.transpose(0,2,1)@G@rotations-G
    return np.abs(np.linalg.eigvalsh(inv@differences@inv.T)).max(axis=1)


def assess_cif(gemmi,raw,p):
    b=gemmi.cif.read_string(raw.decode()).sole_block()
    def value(*names):
        return next((gemmi.cif.as_string(b.find_value(k)) for k in names if b.find_value(k)),None)
    def column(*names):
        return next(([gemmi.cif.as_string(v) for v in b.find_values(k)] for k in names if b.find_loop(k)),[])
    def num(v):return gemmi.cif.as_number(v) if v else float("nan")
    cell=[num(value("_cell_"+k)) for k in ("length_a","length_b","length_c","angle_alpha","angle_beta","angle_gamma")]
    strings=column("_space_group_symop_operation_xyz","_symmetry_equiv_pos_as_xyz")
    sg=value("_space_group_IT_number","_symmetry_Int_Tables_number")
    if not strings or not np.isfinite(cell).all():return dict(status="missing operators or metric")
    def arrays(opset):
        ops=[gemmi.Op(s) for s in opset]
        return np.array([o.rot for o in ops])/24,np.array([o.tran for o in ops])/24,gemmi.find_spacegroup_by_ops(gemmi.GroupOps(ops))
    R,t,space=arrays(tuple(strings))
    a,b1,c=cell[:3];al,be,ga=np.cos(np.radians(cell[3:]))
    G=np.array([[a*a,a*b1*ga,a*c*be],[a*b1*ga,b1*b1,b1*c*al],[a*c*be,b1*c*al,c*c]])
    defects=metric_defects(G,R)
    worst=int(np.argmax(defects));metric=float(defects[worst])
    xyz=[column("_atom_site_fract_"+k) for k in "xyz"]; elements=column("_atom_site_type_symbol")
    mult=column("_atom_site_symmetry_multiplicity","_atom_site_site_symmetry_multiplicity")
    occ=column("_atom_site_occupancy"); expected=value("_chemical_formula_sum"); z=num(value("_cell_formula_units_Z"))
    comp=defaultdict(float);mult_bad=[]; occupations=defaultdict(float)
    site_checks=0; sites_known=bool(elements) and all(len(col)==len(elements) for col in xyz)
    if sites_known:
        for i,el in enumerate(elements):
            coord=np.array([num(col[i]) for col in xyz])
            if not np.isfinite(coord).all():
                sites_known=False;continue
            transformed=(R@coord+t)%1
            transformed[transformed>=1]=0
            pairs=cKDTree(transformed,boxsize=1).query_pairs(p["fractional_site_tolerance"],p=np.inf,output_type="ndarray")
            graph=coo_matrix((np.ones(len(pairs)),pairs.T),shape=(len(R),len(R)))
            n=connected_components(graph,directed=False,return_labels=False)
            if mult and np.isfinite(num(mult[i])):
                site_checks+=1
                if n!=int(num(mult[i])):mult_bad.append(i+1)
            occupation=num(occ[i]) if occ else 1.0
            if not np.isfinite(occupation):
                sites_known=False;continue
            occupations[tuple(coord)]+=occupation
            element=re.match(r'[A-Z][a-z]?',el)
            if element:comp[element[0]]+=n*occupation
            else:sites_known=False
    composition_error=None
    if sites_known and expected and np.isfinite(z):
        parsed=re.findall(r'([A-Z][a-z]?)([0-9.]+)?',expected.replace(" ",""))
        if parsed and "".join(k+v for k,v in parsed)==expected.replace(" ",""):
            expect={k:z*float(v or 1) for k,v in parsed}
            composition_error=max(abs(comp.get(k,0)-expect.get(k,0)) for k in set(comp)|set(expect))
    occ_bad=any(v>1+p["occupancy_tolerance"] or v< -p["occupancy_tolerance"] for v in occupations.values())
    group_mismatch=(int(num(sg))!=space.number) if sg and space and np.isfinite(num(sg)) else None
    definite=metric>max(p["relative_metric_tolerances"]) or bool(mult_bad) or occ_bad or group_mismatch is True or (
        composition_error is not None and composition_error>p["occupancy_tolerance"])
    status=("contradiction" if definite else "tolerance dependent" if metric>min(p["relative_metric_tolerances"])
            else "consistent on checked declarations" if sites_known else "partial")
    return dict(status=status,metric_relative_error=metric,metric_flags=[metric>x for x in p["relative_metric_tolerances"]],
                site_rows=len(elements),multiplicities_checked=site_checks,multiplicity_disagreements=mult_bad,
                group_declared=sg,recognized_setting_group=space.number if space else None,group_number_disagrees=group_mismatch,
                excessive_site_occupancy=occ_bad,composition_absolute_error=composition_error,operator_count=len(strings),
                worst_metric_operator=strings[worst],raw_cell=cell,space_group_name=value("_symmetry_space_group_name_H-M","_space_group_name_H-M_alt"))


def s2b(ctx):
    local=ctx.scratch/"gemmi"
    with zipfile.ZipFile(ctx.file("gemmi")) as z:z.extractall(local)
    sys.path.insert(0,str(local))
    try:
        import gemmi
        if gemmi.__version__!="0.7.3":raise ValueError("Wrong Gemmi version")
        for key in ("old_tin","new_tin"):
            v=assess_cif(gemmi,ctx.file(key).read_bytes(),ctx.p)
            if (v["status"]=="contradiction")!=(key=="old_tin"):raise ValueError("Tin historical control failed")
            yield case(key,"COD:9012005",ctx.file(key).name,None,v["status"]=="contradiction",**v)
        wanted={r["matched_cif"]:r for r in ctx.rows("structure") if r["dataset"]=="MP"}
        seen=set()
        with tarfile.open(ctx.file("mp_tar"),"r|gz") as archive:
            for member in archive:
                name=Path(member.name).name
                if name not in wanted or not member.isfile():continue
                r=wanted[name]; raw=archive.extractfile(member).read()
                if name in seen or hashlib.sha256(raw).hexdigest()!=r["cif_sha256"]:raise ValueError("Original CIF identity changed")
                seen.add(name)
                try:v=assess_cif(gemmi,raw,ctx.p)
                except (ValueError,RuntimeError) as exc:v=dict(status="unsupported CIF",reason=str(exc))
                yield case(name,r["database_id"],member.name,None,True if v["status"]=="contradiction" else
                           False if v["status"]=="consistent on checked declarations" else None,
                           formula=r["formula_sc"],synthetically_doped=r["synthetically_doped"],**v)
        if seen!=wanted.keys():raise ValueError("Missing assigned structures")
    finally:sys.path.remove(str(local))
