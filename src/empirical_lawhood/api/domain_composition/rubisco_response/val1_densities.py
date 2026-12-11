# SPDX-License-Identifier: MPL-2.0
"""Independently evaluate the eight assigned dry Val1 densities from their sealed native return."""

import json
from math import fsum, isfinite
from pathlib import Path

from empirical_lawhood.domains.rubisco.electronic.field_contrast import HARTREE_KCAL_MOL, STATE_SIGNS
from empirical_lawhood.domains.rubisco.electronic.val1_pilot import HOSTS, pilot_specification
from empirical_lawhood.storage.checksum_manifest import selected_checksum_members

PREPARED = "prepared-02/states.json"


def check_val1_densities(root: Path, *, manifest_sha256: str):
    from empirical_lawhood.adapters.rubisco.rubisco_response.val1_density import density_runtime, evaluate_saved_density

    spec, protocol_pin = pilot_specification()
    members = spec["electronic_members"]
    with density_runtime() as runtime, selected_checksum_members(root, manifest_sha256) as (roster, original, consumed):
        def document(name):
            return json.loads(original(name))

        cards_list = document(PREPARED)["states"]
        cards = {c["name"]: c for c in cards_list}
        schedule = document("results-01/schedule.json")
        if (len(cards) != len(cards_list) or len(schedule["states"]) != len(cards)
                or set(schedule["states"]) != set(cards) or schedule["input_sha256"] != roster[PREPARED]
                or roster[PREPARED] != members[PREPARED]
                or schedule["worker_sha256"] != members["run_gp_gas_gpu.py"]):
            raise ValueError("the original GPU schedule and prepared state roster disagree")
        rows = {}
        for host in HOSTS:
            for state in STATE_SIGNS:
                name = f"{host}-dry-{state}"
                card = cards.get(name)
                if card is None or (card["case"], card["hydration"], card["state"]) != (host, "dry", state):
                    raise ValueError("the original preparation must assign every dry Val1 host and state")
                kind = "closed" if state.startswith("C-") else "triplet"
                run_id = f"{name}-pbe0-{kind}"
                base = f"results-01/{name}/"
                receipt = base + run_id + ".json"
                if receipt not in roster:
                    failure = base + "failure.json"
                    rows[name] = ({"status": "FAILED", "native_failure": document(failure)}
                                  if failure in roster else {"status": "NOT_RETURNED"})
                    continue
                ref = document(receipt)
                entered = document(base + "entered.json")
                if (entered["state"], entered["states_sha256"], entered["worker_sha256"]) != (
                        name, schedule["input_sha256"], schedule["worker_sha256"]):
                    raise ValueError("the GPU entry must bind its assigned state, preparation and worker")
                if ((ref["id"], ref["case"], ref["hydration"], ref["state"], ref["kind"],
                     ref["xc"], ref["basis"], ref["grid_level"], ref["density_file"])
                        != (run_id, host, "dry", state, kind, "pbe0", "def2-svp", 3, run_id + ".npz")
                        or type(ref["converged"]) is not bool or type(ref["verified"]) is not bool
                        or not all(isfinite(ref[k]) for k in ("E_Eh", "S2", "gas_Mulliken_spin_e"))):
                    raise ValueError("the GPU receipt must select the assigned PBE0 state and density")
                field_name = f"{host}-dry-environment.npz"
                if card["environment"] != field_name:
                    raise ValueError("the dry state selects another material's embedding field")
                field = original("prepared-02/" + field_name, claimed=card["environment_sha256"])
                density = original(base + run_id + ".npz", claimed=ref["density_sha256"])
                value = evaluate_saved_density(card, field, density)
                if (ref["nao"], ref["electron_count"]) != (value["n_ao"], value["expected_electrons"]):
                    raise ValueError("the CPU molecule differs from the GPU AO or electron census")
                status = "UNCONVERGED" if not ref["converged"] else "MEASURED" if ref["verified"] else "UNVERIFIED"
                rows[name] = {**value, "status": status,
                              "gpu_receipt_sha256": roster[receipt], "density_sha256": ref["density_sha256"],
                              "field_sha256": card["environment_sha256"], "energy_GPU_Eh": ref["E_Eh"],
                              "difference_Eh": value["energy_CPU_Eh"] - ref["E_Eh"],
                              "S2_GPU": ref["S2"], "gas_spin_GPU_e": ref["gas_Mulliken_spin_e"]}
        complete = all(row["status"] == "MEASURED" for row in rows.values())
        contrasts = {}
        if complete:
            for key in ("energy_CPU_Eh", "energy_GPU_Eh"):
                contrasts[key] = HARTREE_KCAL_MOL * fsum(
                    host_sign * sign * rows[f"{host}-dry-{state}"][key]
                    for host, host_sign in zip(HOSTS, (-1, 1), strict=True)
                    for state, sign in STATE_SIGNS.items())
        return {"status": "MEASURED" if complete else "UNEVALUABLE", "assigned": len(rows),
                "measured": sum(r["status"] == "MEASURED" for r in rows.values()), "states": rows,
                "mutant_minus_wt_four_state_contrast_kcal_mol": contrasts, "runtime": runtime,
                "protocol_sha256": protocol_pin, "manifest_sha256": manifest_sha256, "consumed_members": dict(consumed),
                "scope": "Fixed-density CPU numerical control on two hosts and four dry electronic states."}
