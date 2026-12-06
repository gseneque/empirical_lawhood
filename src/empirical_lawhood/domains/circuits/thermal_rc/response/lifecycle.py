# SPDX-License-Identifier: MPL-2.0
"""Causal stages on the shared path-ensemble execution and original custody."""

from time import process_time
import resource
import numpy as np

from . import experiment


def acquire(phase, options, first, count, parents, frozen):
    roots = np.arange(first, first + count, dtype="<i8")
    lookups = {name: {int(r): i for i, r in enumerate(a["evaluable_root"])}
               for name, a in parents.items()}
    rows, good, failures, cpu = {}, [], [], {}
    intervals = 0

    def timed(name, fn, *args):
        start = process_time()
        try:
            return fn(*args)
        finally:
            cpu[name] = cpu.get(name, 0.0) + process_time() - start

    if phase in ("prefix", "predict") and (
        frozen is None or frozen["model"]["parameters"] != experiment.settings(options)
    ):
        raise ValueError("response issue requires the original frozen design")
    for value in roots:
        root = int(value)
        if any(root not in lookup for lookup in lookups.values()):
            failures.append({"root": root, "reason": "UNEVALUABLE_ORIGINAL_PARENT"})
            continue
        original = {
            name: {k: v[lookups[name][root]] for k, v in a.items()
                   if k not in ("root", "evaluable_root")}
            for name, a in parents.items()
        }
        try:
            if phase in ("develop", "prefix"):
                private = timed("native_prefix", experiment.prefix, root, options)
                intervals += 4 * 16
                row = private
                if phase == "develop":
                    observed = timed("observe", experiment.observe, private, options)
                    issued = timed("issue_prediction", experiment.predict, observed, options, cpu)
                    truth = timed("native_reference", experiment.reference, root, private, options)
                    intervals += 8 * options["future_draws"]
                    row = experiment.measured(issued, truth)
            elif phase == "observe":
                row = timed("observe", experiment.observe, original["prefix"], options)
            elif phase == "predict":
                row = timed("issue_prediction", experiment.predict, original["observe"], options, cpu)
            elif phase == "evaluate":
                truth = timed("native_reference", experiment.reference, root, original["prefix"], options)
                intervals += 8 * options["future_draws"]
                row = experiment.measured(original["predict"], truth)
            else:
                raise ValueError("unknown response lifecycle stage")
            if not all(np.isfinite(v).all() for v in row.values()):
                raise FloatingPointError("nonfinite response measurement")
        except (FloatingPointError, np.linalg.LinAlgError, OverflowError) as exc:
            failures.append({"root": root, "reason": type(exc).__name__, "detail": str(exc)})
            continue
        good.append(root)
        for key, item in row.items():
            rows.setdefault(key, []).append(item)
    arrays = {k: np.stack(v) for k, v in rows.items()}
    arrays.update(root=roots, evaluable_root=np.asarray(good, dtype="<i8"))
    return {
        "clock": "model-time",
        "issue_time": 0.0,
        "grounded_observation_times": [-0.25, 0.0],
        "native_intervals": intervals,
        "root_failures": failures,
        "component_cpu_seconds": cpu,
        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "future_initial_law": "POSTERIOR_GIVEN_TWO_OBSERVATIONS",
        "future_noise_coupling": "SHARED_INITIAL_STATE_INDEPENDENT_ARM_INNOVATIONS",
    }, arrays
