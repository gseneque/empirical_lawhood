# SPDX-License-Identifier: MPL-2.0
"""Evaluator-side archive endpoints. Return only the projection purchased by an arm."""

import bz2
from collections import Counter
from decimal import Decimal
import re

import numpy as np

from census import composition, geometry
from sources import RUN, digest, read_table

from empirical_lawhood.domains.materials.superconductivity.search_conditions import GATE, fine_temperature, sampled_stability


def matched_geometry(folder, formula):
    from scipy.optimize import linear_sum_assignment

    needed = ("geo_opt.cif", "scf_fine.in", "scf_fine.out.bz2")
    if any(not (folder / f).is_file() for f in needed):
        return "missing-geometry"
    try:
        _, els, xyz, lattice = geometry(folder / "geo_opt.cif")
        counts = Counter(els)
        if composition(formula) != composition(
            "".join(e + str(n) for e, n in counts.items())
        ):
            return "formula-mismatch"
        raw = bz2.decompress((folder / "scf_fine.out.bz2").read_bytes()).decode()
        if "JOB DONE." not in raw or "convergence has been achieved" not in raw:
            return "unconverged-scf"
        source = (folder / "scf_fine.in").read_text()
        alat = (
            float(re.search(r"lattice parameter \(alat\)\s*=\s*([\d.]+)", raw)[1])
            * 0.529177210903
        )
        axes = re.findall(r"a\([123]\)\s*=\s*\(\s*([-\d. ]+?)\s*\)", raw)
        cell = np.array([a.split() for a in axes[:3]], float) * alat
        if not np.allclose(cell @ cell.T, lattice @ lattice.T, atol=0.003, rtol=0.0002):
            return "cell-mismatch"
        nat = int(re.search(r"\bnat\s*=\s*(\d+)", source)[1])
        rows = re.search(r"(?im)^\s*ATOMIC_POSITIONS\s+[({]?crystal[)}]?\s*\n", source)
        if rows is None or nat != len(els):
            return "unsupported-setting"
        coords = [line.split()[:4] for line in source[rows.end() :].splitlines()[:nat]]
        symbols = [line[0] for line in coords]
        if Counter(symbols) != counts:
            return "sites-mismatch"
        delta = np.asarray([r[1:] for r in coords], float)[:, None, :] - xyz[None, :, :]
        distance = np.linalg.norm((delta - np.rint(delta)) @ lattice, axis=2)
        distance[np.asarray(symbols)[:, None] != np.asarray(els)[None, :]] = 1e6
        a, b = linear_sum_assignment(distance)
        return "matched" if np.all(distance[a, b] < 0.005) else "sites-mismatch"
    except (
        AttributeError,
        IndexError,
        TypeError,
        ValueError,
        RuntimeError,
        UnicodeError,
    ):
        return "unresolved-geometry"


class Archive:
    def __init__(self, rows, split):
        self.rows = {r["id"]: r for r in rows if r["split"] == split}
        names = [("q", "members.csv"), ("q", "solver-members.csv")]
        if any(r.get("batch") == "a" for r in rows):
            names.append(("a", "members-a.csv"))
        self.locks = {
            (b, r["phase"], r["member"]): r["sha256"]
            for b, name in names
            for r in read_table(RUN / "census" / name)
        }

    def observe(self, uid, action):
        row = self.rows[uid]
        batch = row.get("batch", "q")
        folder = (
            RUN
            / "evaluator"
            / ("members" if batch == "q" else "members-a")
            / row["phase"]
        )
        names = {
            "phase": ("geo_opt.cif", "scf_fine.in", "scf_fine.out.bz2"),
            "phonon": ("qe.freq",),
            "fine": ("Eliashberg.dat",),
        }[action]
        for name in names:
            expected = self.locks.get((batch, row["phase"], name))
            actual = digest(folder / name) if (folder / name).is_file() else None
            if actual != expected:
                raise ValueError("A retained source member changed")
        if action == "phase":
            return matched_geometry(folder, row["formula"])
        if action == "phonon":
            return sampled_stability(folder / "qe.freq")
        return fine_temperature(folder / "Eliashberg.dat")

    def reference(self, uid):
        observations = {action: self.observe(uid, action) for action in ACTIONS}
        if all(passes(k, v) for k, v in observations.items()):
            return Decimal(observations["fine"]) > GATE
        return None
