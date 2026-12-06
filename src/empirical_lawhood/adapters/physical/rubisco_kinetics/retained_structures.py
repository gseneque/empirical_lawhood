# SPDX-License-Identifier: MPL-2.0
"""Static observations of selected source-native members in deposited coordinates (Å)."""

from collections import Counter, defaultdict
from gzip import GzipFile
from io import BytesIO, StringIO

import numpy as np
from scipy.spatial import cKDTree

from empirical_lawhood.domains.rubisco.rubisco_response.carbon_source_geometry import (
    _join_pdb,
    _xyz_atoms,
)
from empirical_lawhood.domains.rubisco.rubisco_response.oxygen_source_geometry import (
    prepare_oxygen_source_projection,
)


def _category(data, name):
    obj = data.getObj(name)
    if obj is None:
        return []
    return [
        dict(zip(obj.getAttributeList(), row, strict=True)) for row in obj.getRowList()
    ]


def _cif(raw):
    from openmm.app.internal.pdbx.reader.PdbxReader import PdbxReader

    if raw[:2] == b"\x1f\x8b":
        with GzipFile(fileobj=BytesIO(raw)) as f:
            raw = f.read(64 * 1024**2 + 1)
    if len(raw) > 64 * 1024**2:
        raise ValueError("inflated deposit exceeds the static parser ceiling")
    records = []
    PdbxReader(StringIO(raw.decode())).read(records)
    (data,) = records
    return data


def _phosphate_fragments(elements, xyz):
    """Fixed geometry proxy. Identify separated phosphate-bearing 2- and 3-carbon skeletons."""
    graph = [set() for _ in elements]
    cut = {("C", "C"): 1.85, ("C", "O"): 1.73, ("O", "P"): 1.92, ("O", "O"): 1.6}
    for i, j in cKDTree(xyz).query_pairs(1.92):
        limit = cut.get(tuple(sorted((elements[i], elements[j]))))
        if limit and np.linalg.norm(xyz[i] - xyz[j]) < limit:
            graph[i].add(j)
            graph[j].add(i)
    groups = []
    for idx in (i for i, e in enumerate(elements) if e == "P"):
        component, pending = set(), [idx]
        while pending:
            i = pending.pop()
            if i not in component:
                component.add(i)
                pending.extend(graph[i] - component)
        c = [i for i in component if elements[i] == "C"]
        acid = [
            i
            for i in c
            if sum(elements[j] == "O" for j in graph[i]) == 2
            and sum(elements[j] == "C" for j in graph[i]) == 1
        ]
        hydrogens = [i for i, e in enumerate(elements) if e == "H"]
        stereochemistry = []
        for center in c:
            chain = sorted(j for j in graph[center] if elements[j] == "C")
            oxygen = sorted(j for j in graph[center] if elements[j] == "O")
            if (
                len(chain) == 2
                and len(oxygen) == 1
                and sum(j in acid for j in chain) == 1
            ):
                before, after = sorted(chain, key=lambda j: j in acid)
                volume = np.linalg.det(xyz[[before, after, oxygen[0]]] - xyz[center])
                stereochemistry.append(
                    {
                        "center": center + 1,
                        "ordered_neighbors": [before + 1, after + 1, oxygen[0] + 1],
                        "signed_triple_product_A3": float(volume),
                    }
                )
        groups.append(
            {
                "phosphate": idx + 1,
                "carbon_count": len(c),
                "phosphate_count": sum(elements[i] == "P" for i in component),
                "carboxylate_candidates": [i + 1 for i in acid],
                "heavy_atom_ordinals": sorted(i + 1 for i in component),
                "carbon_hydrogen_neighbors": {
                    str(i + 1): [
                        j + 1
                        for j in hydrogens
                        if np.linalg.norm(xyz[i] - xyz[j]) < 1.22
                    ]
                    for i in c
                }
                if hydrogens
                else None,
                "deposited_stereochemistry": stereochemistry,
            }
        )
    return groups


def _deposition(key, raw):
    data = _cif(raw)
    entities = {r["id"]: r.get("pdbx_description") for r in _category(data, "entity")}
    species = [
        {k: v for k, v in row.items() if "scientific" in k or k == "entity_id"}
        for cat in ("entity_src_gen", "entity_src_nat", "pdbx_entity_src_syn")
        for row in _category(data, cat)
    ]
    sites = _category(data, "atom_site")
    atoms = [
        r
        for r in sites
        if r["type_symbol"] not in ("H", "D")
        and r["label_alt_id"] in (".", "?", "A")
        and float(r["occupancy"]) > 0
        and r.get("pdbx_PDB_model_num", "1") == "1"
    ]

    def xyz(rows):
        return np.array([[float(r["Cartn_" + axis]) for axis in "xyz"] for r in rows])

    def role(r):
        return [
            r["label_entity_id"],
            r["label_asym_id"],
            r["auth_asym_id"],
            r["auth_seq_id"],
            r["label_comp_id"],
            r["label_atom_id"],
            r["id"],
        ]

    result = {
        "deposit": key,
        "entities": entities,
        "species": species,
        "heavy_atom_count": len(atoms),
        "physical_clock": None,
        "coordinate_unit": "angstrom",
        "independent_deposits": 1,
        "assembly_sites_are_nested": True,
    }
    if key == "1aa1":
        groups = defaultdict(list)
        for row in atoms:
            if row["label_comp_id"] == "3PG":
                groups[row["auth_asym_id"]].append(row)
        result["sites"] = {}
        for chain, rows in groups.items():
            ligands = defaultdict(list)
            for row in rows:
                ligands[row["auth_seq_id"]].append(row)
            result["sites"][chain] = {
                "ligands": {k: [role(r) for r in rs] for k, rs in ligands.items()},
                "native_formulae": {
                    k: dict(Counter(r["type_symbol"] for r in rs))
                    for k, rs in ligands.items()
                },
                "geometry": _phosphate_fragments(
                    [r["type_symbol"] for r in rows], xyz(rows)
                ),
                "hydrogen_dependent_assignment": None,
            }
        result["four_sites_with_two_native_3PG_each"] = len(groups) == 4 and all(
            len(v["ligands"]) == 2
            and all(
                counts == {"C": 3, "O": 7, "P": 1}
                for counts in v["native_formulae"].values()
            )
            for v in result["sites"].values()
        )
    if key in ("7jsx", "7yk5", "3zxw", "4rub", "1gk8"):
        protein = [
            r
            for r in atoms
            if r["label_entity_id"]
            in (("1", "2") if key in ("7jsx", "7yk5") else ("1",))
        ]
        ligand_entities = {"7jsx": {"3"}, "7yk5": {"3", "4"}}.get(key, {"2"})
        probes = [r for r in atoms if r["label_entity_id"] in ligand_entities]
        if not protein or not probes:
            raise ValueError("selected deposited entity map lacks a partner")
        distances, nearest = cKDTree(xyz(protein)).query(xyz(probes))
        minima = {}
        for r, d, j in zip(probes, distances, nearest, strict=True):
            site = "/".join(role(r)[:5])
            if site not in minima or d < minima[site]["minimum_A"]:
                minima[site] = {
                    "probe": role(r),
                    "partner": role(protein[j]),
                    "minimum_A": float(d),
                    "within_4_A": bool(d <= 4.0),
                }
        result["residue_minima"] = minima
    return result


def structures(selection):
    def read(key):
        return selection.read_scientific(key, use="source-structure", stage="evaluate")

    oxygen = prepare_oxygen_source_projection(
        original_pdf_bytes=read("fm23.pdf"), extracted_text_bytes=read("fm23.text")
    )
    assignments = []
    for g in oxygen.geometries:
        elements = [a.element for a in g.atoms]
        groups = _phosphate_fragments(
            elements, np.array([a.coordinate_tokens for a in g.atoms], dtype=float)
        )
        predicted = sorted(v["carbon_count"] for v in groups) == [2, 3] and all(
            v["phosphate_count"] == 1 and len(v["carboxylate_candidates"]) == 1
            for v in groups
        )
        assignments.append(
            {
                "ordinal": g.ordinal,
                "source_state": g.native_state_label,
                "source_path": g.native_pathway,
                "predicted_separated_skeletons": predicted,
                "source_product": g.ordinal in (7, 12, 19, 24),
                "fragments": groups,
            }
        )
    carbon = {}
    for key in ("reactant", "ts", "product"):
        text = read("carbon." + key + ".xyz").decode("ascii")
        atoms = _xyz_atoms(text)
        joins, shift = _join_pdb(atoms, read("carbon." + key + ".pdb").decode("ascii"))
        xyz = np.array([row[1:] for row in atoms], dtype=float)
        carbon[key] = {
            "original_comment": text.splitlines()[1],
            "PDB_atom_ordinals": joins,
            "translation_A": list(map(str, shift)),
            "unmatched_boundary_hydrogens": list(range(80, 87)),
            "native_metal_token": atoms[50][0],
            "joined_PDB_Mg": joins[50],
            "C2_CO2_C_distance_A": float(np.linalg.norm(xyz[52] - xyz[56])),
            "role_basis": "paired source PDB, exact coordinate join and author directory",
        }
    deposits = {
        k: _deposition(k, read("pdb." + k))
        for k in ("1aa1", "7jsx", "7yk5", "3zxw", "4rub", "1gk8")
    }
    rub = _cif(read("ccd.rub"))
    return {
        "fm23": assignments,
        "fm23_disagreements": [
            r["ordinal"]
            for r in assignments
            if r["predicted_separated_skeletons"] != r["source_product"]
        ],
        "fm23_scope": "separated phosphate-bearing heavy-atom skeletons; geometry alone",
        "carbon": carbon,
        "carbon_order": "native reactant to product follows decarboxylation",
        "deposits": deposits,
        "RUB": {
            "atoms": _category(rub, "chem_comp_atom"),
            "bonds": _category(rub, "chem_comp_bond"),
            "scope": "source dictionary without enzyme context",
        },
        "physical_time_roots": 0,
        "eligible_gp_pairs": 0,
    }
