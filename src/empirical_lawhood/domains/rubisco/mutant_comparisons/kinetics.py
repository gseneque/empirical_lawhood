# SPDX-License-Identifier: MPL-2.0
"""Equal-site-weight ridge fits, frozen downstream use, and two-endpoint loss."""

import numpy as np

PENALTIES = (0.1, 1.0, 10.0)


def train(x, sites, y, alpha):
    x, y, sites = np.asarray(x, float), np.asarray(y, float), np.asarray(sites)
    if (
        x.ndim != 2
        or len(x) != len(y)
        or not len(x)
        or not all(np.isfinite(a).all() for a in (x, y))
    ):
        raise ValueError("invalid site-regression inputs")
    _, ix, count = np.unique(sites, return_inverse=True, return_counts=True)
    weights = 1 / (len(count) * count[ix])
    mean = weights @ x
    constant = (x == x[0]).all(axis=0)
    scale = np.sqrt(weights @ ((x - mean) ** 2))
    scale[constant] = 1.0
    z = (x - mean) / scale
    z[:, constant] = 0
    z = np.column_stack((np.ones(len(z)), z))
    gram = z.T @ (weights[:, None] * z)
    gram[1:, 1:] += alpha * np.eye(x.shape[1])
    beta = np.linalg.solve(gram, z.T @ (weights * y))
    return {
        "mean": mean.tolist(),
        "scale": scale.tolist(),
        "beta": beta.tolist(),
        "constant": constant.tolist(),
        "alpha": alpha,
    }


def predict(model, x):
    z = (np.asarray(x, dtype=float) - model["mean"]) / model["scale"]
    z[:, np.asarray(model["constant"])] = 0.0
    return np.array(model["beta"])[0] + z @ np.array(model["beta"])[1:]


def tuned(x, sites, y):
    x, sites, y = np.asarray(x, float), np.asarray(sites), np.asarray(y, float)
    scores = {}
    for alpha in PENALTIES:
        errors = []
        for held in np.unique(sites):
            keep = sites != held
            fit = train(x[keep], sites[keep], y[keep], alpha)
            errors.append(np.abs(predict(fit, x[~keep]) - y[~keep]).mean())
        scores[alpha] = float(np.mean(errors))
    best = min(scores, key=lambda a: (scores[a], -a))
    return {
        **train(x, sites, y, best),
        "inner_site_mae": scores,
        "sites": sorted(set(sites.tolist())),
    }


def issue_fold(training, screen_training, queries, parent):
    """No held kinetic outcome enters a query; the upstream supplier sees only other sites."""
    tests = {q["site"] for q in queries}
    if tests & {q["site"] for q in [*training, *screen_training]}:
        raise ValueError("held site entered the fitted description")
    if len({q["edit"] for q in [*training, *queries]}) != len(training) + len(queries):
        raise ValueError("duplicate kinetic assignment")
    if any(set(q) - {"edit", "site", "features", "enrichment"} for q in queries):
        raise ValueError("future kinetic field in a forecast query")
    from time import monotonic, process_time

    wall, cpu = monotonic(), process_time()
    upstream = tuned(
        [q["features"] for q in screen_training],
        [q["site"] for q in screen_training],
        [q["enrichment"] for q in screen_training],
    )
    clock = {"upstream_fit": [process_time() - cpu, monotonic() - wall]}
    wall, cpu = monotonic(), process_time()
    predicted = predict(upstream, [q["features"] for q in queries])
    clock["upstream_use"] = [process_time() - cpu, monotonic() - wall]
    downstream, direct = [], []
    available = [r for r in training if r["enrichment"] is not None]
    for name, rows, fits in (
        ("downstream", available, downstream),
        ("direct", training, direct),
    ):
        wall, cpu = monotonic(), process_time()
        for e in range(2):
            fits.append(
                tuned(
                    [
                        ([r["enrichment"]] if name == "downstream" else r["features"])
                        for r in rows
                    ],
                    [r["site"] for r in rows],
                    [np.log(r["values"][e] / parent[e]) for r in rows],
                )
            )
        clock[name + "_fit"] = [process_time() - cpu, monotonic() - wall]
    issues = []
    for q, forecast in zip(queries, predicted, strict=True):
        row = {
            "edit": q["edit"],
            "site": q["site"],
            "predicted_enrichment": float(forecast),
            "measured_enrichment": q["enrichment"],
            "routes": {},
        }
        for name, fit, x in (
            ("forecast", downstream, [forecast]),
            ("measured", downstream, [q["enrichment"]]),
            ("direct", direct, q["features"]),
        ):
            wall, cpu = monotonic(), process_time()
            missing = any(v is None for v in x)
            log = [0.0, 0.0] if missing else [float(predict(f, [x])[0]) for f in fit]
            row["routes"][name] = {
                "log": log,
                "value": (np.asarray(parent) * np.exp(log)).tolist(),
                "fallback": "missing measured S5 enrichment" if missing else None,
                "use_cpu_s": process_time() - cpu,
                "use_elapsed_s": monotonic() - wall,
            }
        issues.append(row)
    return {
        "issues": issues,
        "upstream": upstream,
        "downstream": downstream,
        "direct": direct,
        "timing_cpu_elapsed": clock,
        "kinetic_training_ids": [q["edit"] for q in training],
        "screen_training_ids": [q["edit"] for q in screen_training],
    }


def losses(predicted, observed, parent):
    p, y, b = map(lambda a: np.asarray(a, dtype=float), (predicted, observed, parent))
    if any(
        a.shape != (2,) or not np.isfinite(a).all() or (a <= 0).any() for a in (p, y, b)
    ):
        raise ValueError("both positive, finite, matched endpoints are required")
    h, v = np.log(p / b), np.log(y / b)
    delta = h - v
    return {
        "forecast": p.tolist(),
        "observed": y.tolist(),
        "parent": b.tolist(),
        "forecast_log": h.tolist(),
        "observed_log": v.tolist(),
        "signed_log_error": delta.tolist(),
        "abs_log": abs(delta).tolist(),
        "abs_native": abs(p - y).tolist(),
        "signed_native_contrast": (y - b).tolist(),
        "forecast_native_contrast": (p - b).tolist(),
        "direction": [
            "unresolved"
            if x == 0
            else "correct"
            if np.sign(x) == np.sign(y)
            else "incorrect"
            for x, y in zip(h, v)
        ],
    }


def growth_transfer_requirements(construct_match, growth_pair, calibrated):
    """Return every missing operand for the same-material, two-output transfer."""
    return [
        reason
        for available, reason in (
            (
                construct_match,
                "exact kinetic construct and tag matched to the growth material",
            ),
            (
                growth_pair,
                "both oxygen and nitrogen growth values on that construct at issue",
            ),
            (
                calibrated,
                "independent Form II calibration from those growth inputs to both endpoints",
            ),
        )
        if not available
    ]
