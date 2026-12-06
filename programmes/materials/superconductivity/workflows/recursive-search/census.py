# SPDX-License-Identifier: MPL-2.0
"""Separate inventory and custody from any policy or read of a held temperature."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

from sources import (
    AUDIT,
    OBJECTS,
    PORTFOLIO,
    PROJECT,
    RUN,
    SCREEN,
    digest,
    guard,
    read_table,
    record,
    save,
    table,
)

PRIOR = (
    PROJECT
    / "programmes/foundations/reusable-service/workflows/archive-service/v1/scripts"
)
sys.path.insert(0, str(PRIOR))
sys.path.insert(0, str(RUN / "runtime/crystal-site"))
from superconductivity_archive.common import composition, formula_key as formula_key


def opaque(key):
    return hashlib.sha256(("RC3-search-20261203/" + key).encode()).hexdigest()[:24]


def exposed():
    locks = {
        SCREEN
        / "cross-archive-candidates.csv": "9cf1abf30d4384e3c7c4115d54d21e6973ebc2015d69b82442222049d4802567",
        SCREEN
        / "independently-evaluated-omissions.csv": "b427d7f14eb7ad0b417ceea03df209089c690a404bffec11df523cadbc773eee",
        AUDIT
        / "temperature-endpoints.csv": "9bafc675035e837a0a8fe74417c0d8623beaf7a3b23e229473f2fc659aa80e46",
        SCREEN
        / "bercx-source-roster.csv": "95454d63d9b1665e036c2e71163e010d4cb7d756a3eca94eae49032398a47cbe",
        SCREEN
        / "jarvis-source-roster.csv": "f36494b81dc1170b34929c24f297b86c3f8dd678efe78a665662d73f2293e349",
        PORTFOLIO
        / "crank/rc3-full-c5fa607d8-01/SH0/readout.json": "75adafe078d197b426ccb75f95262c0bc8cf3064f1825e77e4ba4c0e58ce015d",
        PORTFOLIO
        / "crank/rc3-full-c5fa607d8-01/S5c/readout.json": "d5841dfc0a49c350ca3d9ae2dea59317b2551e070cc5506b8fc17e8a7401b6e8",
    }
    for p, expected in locks.items():
        if digest(p) != expected:
            raise ValueError(f"Archive lock differs: {p}")
    rows = read_table(AUDIT / "temperature-endpoints.csv")
    roster = {
        r["source_db"] + ":" + r["source_id"]: r
        for r in read_table(SCREEN / "bercx-source-roster.csv")
    }
    out = []
    for r in rows:
        key = r["eigenvalue_source"]
        if key and digest(OBJECTS / key) != key:
            raise ValueError("AiiDA eigenvalue object changed")
        u = r["material"]
        out.append(
            dict(
                workchain=r["workchain_uuid"],
                phase=u,
                formula=r["formula"],
                spacegroup=roster[u]["spacegroup"],
                initial="named automatic EPW phase; chosen-grid Allen-Dynes when available",
                chosen_AD_available=bool(r["chosen_AD_K"]),
                initial_gate="unresolved",
                observation="gate sample or phase-matched curve",
                gate_reference_object=key,
                aniso_assigned=r["anisotropic_job"],
                aniso_completed=r["completed_anisotropic_job"],
                clock="AD before isotropic return; shortlist committed before aniso",
                gate_cost="1 acquisition per request",
            )
        )
    table(RUN / "census/bercx.csv", out)
    cross = read_table(SCREEN / "cross-archive-candidates.csv")
    known = {r["phase"]: r["gate_reference_object"] for r in out}
    table(
        RUN / "census/jarvis-links.csv",
        (
            dict(
                jid=r["jid"],
                formula=r["formula"],
                phase=r["source_db"] + ":" + r["source_id"],
                same_ICSD=r["shared_ICSD"],
                jarvis_group=r["jarvis_spacegroup"],
                bercx_group=r["bercx_spacegroup"],
                previous_EPC=r["JARVIS_EPC"],
                initial_gate="unresolved",
                observation="shared ICSD, composition, space group then Bercx curve",
                cost="1 identity plus 1 terminal; prior paid phase reusable",
                clock="published archives at replay",
                automatic_curve=bool(known.get(r["source_db"] + ":" + r["source_id"])),
            )
            for r in cross
        ),
    )
    record(RUN / "census/exposed-lock.json", {str(p): d for p, d in locks.items()})


MEMBERS = {
    "geo_opt.cif",
    "scf_fine.in",
    "scf_coarse.in",
    "Eliashberg.dat",
    "qe.freq",
    "matdyn.in",
    "McMillan.dat",
    "Tc.dat",
}


def unpack(solver=False, batch="q"):
    suffix = "" if batch == "q" else "-" + batch
    source = RUN / ("sources/cerqueira" + suffix) / ("batch-" + batch + ".tar.bz2")
    expected = json.loads(
        (RUN / "sources" / ("cerqueira" + suffix + "-lock.json")).read_bytes()
    )[source.name]
    if digest(source) != expected["sha256"]:
        raise ValueError("Changed Cerqueira batch")
    assignments = {}
    objects = []
    with tarfile.open(source, "r|bz2") as archive:
        for member in archive:
            parts = Path(member.name).parts
            if len(parts) < 2:
                continue
            m = re.fullmatch(r"(.+)_(agm[0-9]+)", parts[1])
            if not m:
                raise ValueError(f"Unrecognised assigned directory {parts[1]}")
            phase = m[2]
            if phase in assignments and assignments[phase] != m[1]:
                raise ValueError("Conflicting phase identity")
            assignments[phase] = m[1]
            keep = (
                {"scf_fine.out.bz2"}
                if solver
                else MEMBERS | ({"scf_fine.out.bz2"} if batch != "q" else set())
            )
            if len(parts) != 3 or not member.isfile() or parts[-1] not in keep:
                continue
            name = parts[-1]
            data = archive.extractfile(member).read()
            save(RUN / "evaluator" / ("members" + suffix) / phase / name, data)
            objects.append(
                dict(
                    phase=phase,
                    member=name,
                    bytes=len(data),
                    mtime=member.mtime,
                    sha256=hashlib.sha256(data).hexdigest(),
                )
            )
    table(
        RUN
        / "census"
        / ("solver-members.csv" if solver else "members" + suffix + ".csv"),
        objects,
    )
    record(RUN / "census" / ("assignments" + suffix + ".json"), assignments)


def geometry(path):
    import gemmi
    import numpy as np
    import spglib

    block = gemmi.cif.read_string(path.read_text()).sole_block()
    s = gemmi.make_small_structure_from_block(block)
    sites = s.get_all_unit_cell_sites()
    elements = [v.element.name for v in sites]
    lattice = np.asarray(s.cell.orth.mat).T
    xyz = np.array([list(v.fract) for v in sites])
    numbers = [v.element.atomic_number for v in sites]
    ds = spglib.get_symmetry_dataset((lattice, xyz, numbers), symprec=0.01)
    if ds is None or any(abs(v.occ - 1) > 1e-6 for v in sites):
        raise ValueError("Unresolved symmetry or occupancy")
    orbits = defaultdict(list)
    for a, e, w in zip(ds.equivalent_atoms, elements, ds.wyckoffs, strict=True):
        orbits[e].append((int(a), w))
    # Wyckoff occupations per chemical species in the standardized conventional cell.
    signature = sorted(
        ".".join(sorted(set(f"{w}{sum(x[0] == a for x in group)}" for a, w in group)))
        for group in orbits.values()
    )
    prototype = f"{ds.number}/" + "-".join(signature)
    return prototype, elements, xyz, lattice


def group_rows(extended=False):
    import ijson

    assignments = json.loads((RUN / "census/assignments.json").read_bytes())
    batches = [("q", u, f) for u, f in assignments.items()]
    if extended:
        other = json.loads((RUN / "census/assignments-a.json").read_bytes())
        batches.extend(("a", u, f) for u, f in other.items())
    test = set(
        (RUN / "sources/bee/indices/idx_test_full_cpd_id.txt").read_text().split()
    )
    bee_path = RUN / "sources/bee-ids/database.json"
    # Only the primary ID is decoded for the overlap join.
    with bee_path.open("rb") as f:
        ids = {
            v
            for prefix, event, v in ijson.parse(f)
            if event == "string"
            and (prefix.startswith("ID.") or prefix.endswith(".ID"))
        }
    if len(ids) != 5241 or len(test) != 1049 or not test <= ids:
        raise ValueError(f"BEE-NET ID mapping differs: {len(ids)}, {len(test)}")
    rows = []
    for batch, phase, formula in sorted(batches):
        folder = (
            RUN / "evaluator" / ("members" if batch == "q" else "members-a") / phase
        )
        try:
            proto, els, _, _ = geometry(folder / "geo_opt.cif")
        except (ValueError, FileNotFoundError, RuntimeError):
            proto, els = "unknown", []
        system = "-".join(e for e, _ in composition(formula))
        rows.append(
            dict(
                id=opaque(phase if batch == "q" else batch + "/" + phase),
                phase=phase,
                formula=formula,
                chemistry=system,
                prototype=proto,
                sites=len(els),
                cif_available=(folder / "geo_opt.cif").is_file(),
                stability_record=(folder / "qe.freq").is_file(),
                fine_input=(folder / "scf_fine.in").is_file(),
                fine_table=(folder / "Eliashberg.dat").is_file(),
                downstream_anisotropic=False,
                bee_ancestry=(
                    "published test"
                    if phase in test
                    else "training pool"
                    if phase in ids
                    else "absent"
                ),
                initial="named relaxed phase; composition and prototype; no qualified numeric transition",
                missing="fine-source phase, sampled stability, numeric isotropic result at mu*=0.10",
                timing="completed source archive; no prospective calculation clock",
                pricing="phase/stability 1 aux; fine 1 terminal",
            )
        )
        if extended:
            rows[-1]["batch"] = batch
    # Connected components prevent a shared chemistry or a shared prototype crossing folds.
    parents = {r["id"]: r["id"] for r in rows}

    def root(x):
        while x != parents[x]:
            x = parents[x]
        return x

    seen = {}
    for r in rows:
        for k in (("chem", r["chemistry"]), ("prototype", r["prototype"])):
            if k[1] == "unknown":
                continue
            if k in seen:
                left, right = sorted((root(r["id"]), root(seen[k])))
                parents[right] = left
            else:
                seen[k] = r["id"]
    groups = sorted({root(x) for x in parents}, key=lambda g: opaque("split/" + g))
    splits = {
        g: (
            "development"
            if i % 5 in (0, 1)
            else "calibration"
            if i % 5 == 2
            else "evaluation"
        )
        for i, g in enumerate(groups)
    }
    if extended:
        prior = {
            r["id"]
            for r in read_table(RUN / "census/cerqueira.csv")
            if r["split"] == "development"
        }
        # Include the named exposure in the primary article and all its connected aliases.
        bercx_systems = {r["formula"] for r in read_table(RUN / "census/bercx.csv")}
        jarvis_phases = {
            formula_key(r["formula"])
            for r in read_table(SCREEN / "jarvis-source-roster.csv")
            if r["calculated_EPC"] == "True"
        }
        systems = {"-".join(e for e, _ in composition(f)) for f in bercx_systems}
        for r in rows:
            r["exposed_bercx_chemistry"] = r["chemistry"] in systems
            r["exposed_jarvis_EPC_composition"] = (
                formula_key(r["formula"]) in jarvis_phases
            )
        reserved = {
            root(r["id"])
            for r in rows
            if r["id"] in prior
            or r["phase"] == "agm003193057"
            or r["exposed_bercx_chemistry"]
            or r["exposed_jarvis_EPC_composition"]
        }
        groups = [g for g in groups if g not in reserved]
        splits = {
            g: (
                "development"
                if i % 5 in (0, 1)
                else "calibration"
                if i % 5 == 2
                else "evaluation"
            )
            for i, g in enumerate(groups)
        }
        splits.update({g: "development" for g in reserved})
    for r in rows:
        group = root(r["id"])
        r.update(group=group, split=splits[group])
    table(RUN / "census" / ("cerqueira-qa.csv" if extended else "cerqueira.csv"), rows)
    print(
        "Cerqueira assignments",
        len(rows),
        "groups",
        len({r["group"] for r in rows}),
        Counter(r["split"] for r in rows),
        "BEE ancestry",
        Counter(r["bee_ancestry"] for r in rows),
        flush=True,
    )


def availability():
    from field_source import Archive

    rows = read_table(RUN / "census/cerqueira-qa.csv")
    found = []
    for split in ("development", "calibration", "evaluation"):
        arc = Archive(rows, split)
        for u, r in arc.rows.items():
            phase = arc.observe(u, "phase")
            stability = arc.observe(u, "phonon")
            has_number = arc.observe(u, "fine") is not None
            found.append(
                dict(
                    id=u,
                    phase=r["phase"],
                    group=r["group"],
                    batch=r["batch"],
                    split=split,
                    matched_phase=phase,
                    stability=stability,
                    numeric_field_present=has_number,
                    verifiable=phase == "matched"
                    and stability == "passes-path"
                    and has_number,
                    anisotropic_return=False,
                )
            )
    table(RUN / "census/receiver-availability.csv", found)
    print(
        "Census",
        len(found),
        "with qualified reference",
        sum(r["verifiable"] for r in found),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "stage",
        choices=[
            "exposed",
            "unpack",
            "solver",
            "groups",
            "batch-a",
            "groups-qa",
            "availability",
        ],
    )
    guard()
    {
        "exposed": exposed,
        "unpack": unpack,
        "solver": lambda: unpack(True),
        "groups": group_rows,
        "batch-a": lambda: unpack(batch="a"),
        "groups-qa": lambda: group_rows(True),
        "availability": availability,
    }[p.parse_args().stage]()
