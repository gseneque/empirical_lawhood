# SPDX-License-Identifier: MPL-2.0
"""Evaluate the historical Val1 PBE0 Hamiltonian on a supplied GPU density using CPU PySCF."""

from contextlib import contextmanager
from io import BytesIO

import numpy as np

from empirical_lawhood.methods.electronic_structure.populations import spin_density_populations


@contextmanager
def density_runtime():
    """Select the archived four-thread CPU protocol and restore the caller's settings on exit."""
    from pyscf import lib
    from threadpoolctl import threadpool_limits
    from empirical_lawhood.adapters.rubisco.rubisco_response.crossing_orbitals import require_orbital_runtime

    with threadpool_limits(limits=4), lib.with_omp_threads(4):
        yield require_orbital_runtime(4)


def evaluate_saved_density(card, field_bytes, density_bytes):
    from pyscf import dft, gto, qmmm

    xyz = np.asarray(card["xyz_A"])
    if xyz.shape != (len(card["elements"]), 3) or not np.isfinite(xyz).all():
        raise ValueError("the Val1 card requires ordered finite atomic coordinates")
    with np.load(BytesIO(field_bytes), allow_pickle=False) as data:
        positions, charges = data["xyz_A"], data["charge_e"]
    if (charges.ndim != 1 or not charges.size or positions.shape != (charges.size, 3)
            or not np.isfinite(positions).all() or not np.isfinite(charges).all()):
        raise ValueError("the Val1 Amber field requires finite positions and charges")
    with np.load(BytesIO(density_bytes), allow_pickle=False) as data:
        density = data["density"]
    closed = card["state"].startswith("C-")
    mol = gto.M(atom=list(zip(card["elements"], xyz, strict=True)), charge=card["charge"],
                spin=0 if closed else 2, basis="def2-svp", unit="Angstrom", verbose=0,
                max_memory=6500)
    expected_shape = (mol.nao, mol.nao) if closed else (2, mol.nao, mol.nao)
    if density.shape != expected_shape or density.dtype.kind != "f" or density.dtype.itemsize != 8:
        raise ValueError("the Val1 density must retain its float64 spin channels and AO dimensions")
    overlap = mol.intor_symmetric("int1e_ovlp")
    slices = mol.aoslice_by_atom()
    atom_ids = np.repeat(np.arange(mol.natm), slices[:, 3] - slices[:, 2])
    pop = spin_density_populations(density, overlap, atom_ids, mol.atom_charges(), card["gas_indices"])
    spin2 = 0.0
    if not closed:
        alpha, beta = mol.nelec
        sz = (alpha - beta) / 2
        spin2 = float(sz * (sz + 1) + beta - np.einsum(
            "ij,ji->", density[0] @ overlap, density[1] @ overlap))
    mf = qmmm.mm_charge((dft.RKS(mol) if closed else dft.UKS(mol)).density_fit(),
                        positions, charges, unit="Angstrom")
    mf.xc = "pbe0"
    mf.grids.level = 3
    energy = float(mf.energy_tot(dm=density))
    if not np.isfinite(energy):
        raise ValueError("CPU evaluation returned a nonfinite energy")
    return {"energy_CPU_Eh": energy, "S2_from_density": spin2,
            "gas_spin_from_density_e": pop["selected_spin_e"], "n_ao": mol.nao,
            "electrons_from_overlap": sum(pop["atom_populations_e"]),
            "expected_electrons": mol.nelectron}
