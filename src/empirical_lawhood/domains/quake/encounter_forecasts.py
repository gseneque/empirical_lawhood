# SPDX-License-Identifier: MPL-2.0
"""Compare prospective scalar response forecasts at one factual exposure."""

import math
from empirical_lawhood.methods.online_evidence import compare_forecasts


def evaluate(proposal, assessment, receipt, pose, gain):
    sci = proposal["scientific"]
    design = sci["comparison"]
    receiver = int(design["receiver"].removeprefix("s"))
    if not assessment or "observed" not in assessment:
        return {"status": "unassessed", "disposition": (assessment or {}).get("status")}
    support = assessment["support"]
    dt, dose = float(support["observed_horizon"]), support["actual_duration_ms"]
    if (
        not receipt
        or receipt[0] != support["receipt_sequence"]
        or receipt[1] != dose
        or dose <= 0
        or assessment.get("model_id") != sci["model_id"]
    ):
        raise ValueError(
            "forecast lacks its original model and positive terminal exposure"
        )
    r, observed = (
        float(assessment["predicted"][receiver]),
        float(assessment["observed"][receiver]),
    )
    score = compare_forecasts(design, r, observed, dt, support["context_admitted"])
    if score["horizon_admitted"] != support["horizon_admitted"] or not math.isclose(
        score["error"], float(assessment["error"]), abs_tol=1e-10
    ):
        raise ValueError("issued forecast differs from its measured assessment")
    change = observed * dt
    scale = float(design["scale"])
    row = {
        "status": "admitted"
        if support["context_admitted"] and support["horizon_admitted"]
        else "outside support",
        "disposition": assessment["status"],
        "receipt": receipt[0],
        "dose": dose,
        "elapsed": dt,
        "scale": scale,
        "tolerance": float(design["tolerance"]) * scale,
        "observed_change": change,
        "actor_error": score["error"] * scale,
        "persistence_error": score["persistence_error"] * scale,
        "measurement_sequence": assessment["source_input_sequence"],
        "context_admitted": support["context_admitted"],
        "horizon_admitted": support["horizon_admitted"],
    }
    if receiver in (6, 7, 8) and gain is not None:
        prediction = gain * float(proposal["controls"].get(f"a{receiver - 3}", 0))
        row.update(
            baseline="nominal angular gain",
            baseline_prediction=prediction,
            baseline_error=abs(change - prediction),
        )
    elif receiver in (0, 1, 2) and pose and pose[1 + receiver] is not None:
        prediction = pose[1 + receiver] * dt
        row.update(
            baseline="starting velocity",
            baseline_start=pose[0],
            baseline_prediction=prediction,
            baseline_error=abs(change - prediction),
        )
    return row
