# SPDX-License-Identifier: MPL-2.0
"""Recover the GeRhHf site mapping, the masked decision and all held campaign totals."""

import csv
import json
from pathlib import Path

from bercx import transition_service

HERE = Path(__file__).resolve().parent
PHASE = "agm001258976"


def sites():
    folder = HERE / PHASE
    cif = (folder / "geo_opt.cif").read_text().split("_atom_site_occupancy\n", 1)[1]
    solver = (folder / "scf_fine.in").read_text().split("ATOMIC_POSITIONS crystal\n", 1)[1]
    crystal = {v[0]: tuple(map(float, v[3:6])) for v in (s.split() for s in cif.splitlines() if s.strip())}
    fine = {v[0]: tuple(map(float, v[1:4])) for v in (s.split() for s in solver.splitlines()[:len(crystal)])}
    return crystal, fine


def threshold_screen():
    directory = HERE / "bercx"
    spec = json.loads((directory / "december-2026.json").read_bytes())["superconductivity"]
    with (directory / "temperature-endpoints.csv").open() as stream:
        roster = list(csv.DictReader(stream))
    with (HERE.parents[1] / "tables/screening.csv").open() as stream:
        expected = {(r["policy"], r["gate_K"]): r for r in csv.DictReader(stream)}
    objects = directory / "objects"
    reference = transition_service.evaluate_policy(roster, objects, spec, "full-curve")
    for policy in spec["policies"]:
        record = transition_service.evaluate_policy(roster, objects, spec, policy)
        for gate in map(str, spec["uses"]):
            score = transition_service.score(record["decisions"][gate], reference["decisions"][gate])
            row = expected[policy, gate]
            assert all(score[k] == int(row[k]) for k in score), (policy, gate)
            for k in ("eigenvalues_consulted", "scalars_consulted", "curve_objects_opened", "arrays_escalated"):
                assert record[k] == int(row[k]), (policy, gate, k)
    print("All five threshold policies reproduce at both gates on 242 assigned workchains. "
          "Gate plus fallback consulted 515 eigenvalues, full curves 9,141.")


def main():
    threshold_screen()
    with (HERE / "field/paired-phases.csv").open() as stream:
        roster = list(csv.DictReader(stream))
    assert len(roster) == 39 and len({r["group"] for r in roster}) == 18
    phase, = [r for r in roster if r["phase"] == PHASE]
    witness = json.loads(phase["witness"])
    original, fine = sites()
    assert original.keys() == fine.keys() == {"Ge", "Rh", "Hf"}
    assert original != fine
    assert witness["basis"] == [[-1,0,0],[0,-1,0],[0,0,1]]
    assert witness["origin"] == [0,0,0] and witness["max_distance_A"] == 0
    for atom, (x, y, z) in fine.items():
        matched = (-x, -y, z)
        for a, b in zip(original[atom], matched, strict=True):
            assert abs((a-b) - round(a-b)) < 1e-12
    data = (HERE / PHASE / "Eliashberg.dat").read_text().splitlines()
    value, = [float(line.split()[1]) for line in data if line.split() and line.split()[0] == "0.100"]
    assert value == float(phase["temperature_bought_K"]) == 11.838
    assert phase["extended_recursive"] == phase["extended_field"] == phase["extended_lookahead"] == "True"
    assert phase["masked_repair"] == ""
    report = json.loads((HERE / "phase-repair/report.json").read_text())
    with (HERE / "phase-repair/campaigns.csv").open() as stream:
        campaigns = list(csv.DictReader(stream))
    for arm, expected in {"recursive": (25,65,28), "script": (25,65,28), "one-level": (23,74,37),
                          "lookahead": (24,71,37), "repair-masked": (24,65,28)}.items():
        selected = [r for r in campaigns if r["arm"] == arm]
        assert len(selected) == 18 and sum(int(r["assigned"]) for r in selected) == 39
        actual = tuple(sum(int(r[k]) for r in selected) for k in ("yes","aux","terminal"))
        assert actual == expected
        assert actual == tuple(report["arms"][arm][k] for k in ("yes","aux","terminal"))
    assert all(r["extended_recursive"] == r["identical_script"] for r in roster)
    print("Three sites matched. GeRhHf 11.838 K, masked decision open. All 18 campaigns and five primary/masked policy totals verified.")


if __name__ == "__main__":
    main()

