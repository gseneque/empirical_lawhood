# SPDX-License-Identifier: MPL-2.0
"""Receiving an isotropic screening decision from an archived EPW eigenvalue curve."""
import hashlib
from io import BytesIO
from math import isfinite

def _curve(objects, key):
    import numpy as np
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("invalid AiiDA object key")
    raw = (objects / key).read_bytes()
    if hashlib.sha256(raw).hexdigest() != key:
        raise ValueError("curve bytes differ from their archived content identity")
    data = np.load(BytesIO(raw), allow_pickle=False)
    if (data.ndim != 2 or data.shape[1] != 2 or len(data) < 2 or not np.isfinite(data).all()
            or not np.all(np.diff(data[:, 0]) > 0)):
        raise ValueError("invalid sampled temperature/eigenvalue array")
    return data


def crossing(curve):
    import numpy as np
    t, y = curve.T
    roots = list(t[y == 1.0])
    for i in range(1, len(t)):
        if (y[i-1] < 1 < y[i]) or (y[i] < 1 < y[i-1]):
            roots.append(t[i-1] + (1-y[i-1]) * (t[i]-t[i-1]) / (y[i]-y[i-1]))
    if len(roots) == 1:
        return {"kind": "crossing", "kelvin": float(roots[0])}
    if np.all(y < 1):
        return {"kind": "below-floor", "kelvin": float(t[0])}
    if np.all(y > 1):
        return {"kind": "above-ceiling", "kelvin": float(t[-1])}
    return {"kind": "ambiguous", "kelvin": None}


def verdict(evidence, gate):
    kind, value = evidence["kind"], evidence["kelvin"]
    if kind == "crossing":
        return value > gate
    if kind == "below-floor" and gate >= value:
        return False
    if kind == "above-ceiling" and gate <= value:
        return True
    return None


def census(rows, spec):
    uuids = [r["workchain_uuid"] for r in rows]
    if len(set(uuids)) != len(rows) or len(rows) != spec["roster"]:
        raise ValueError("changed workchain assignment")
    return sorted(rows, key=lambda r: r["workchain_uuid"])


def prepare(rows, objects, spec):
    evidence = {}
    for row in census(rows, spec):
        key = row["eigenvalue_source"]
        item = crossing(_curve(objects, key)) if key else {"kind": "missing", "kelvin": None}
        evidence[row["workchain_uuid"]] = dict(item, material=row["material"], object_sha256=key)
    return evidence


def deliver(description, gate):
    return {uid: verdict(source, gate) for uid, source in sorted(description.items())}


def evaluate_policy(rows, objects, spec, policy):
    if policy not in spec["policies"]:
        raise ValueError("unknown screening policy")
    decisions = {str(g): {} for g in spec["uses"]}
    coordinates = count_scalar = count_arrays = escalated = 0
    for row in census(rows, spec):
        uid = row["workchain_uuid"]
        key = row["eigenvalue_source"]
        if policy in ("gate-sample", "full-curve", "gate-then-curve"):
            data = _curve(objects, key) if key else None
            count_arrays += int(data is not None)
            fallback = (policy == "gate-then-curve" and data is not None
                        and any(g not in data[:, 0] for g in spec["uses"]))
            escalated += int(fallback)
            if (policy == "full-curve" or fallback) and data is not None:
                evidence = crossing(data)
                coordinates += len(data)
        else:
            field = "early_AD_K" if policy == "early-allen-dynes" else "native_scalar_K"
            value = float(row[field]) if row[field] else None
            if value is not None and not isfinite(value):
                raise ValueError("invalid catalogue value")
            count_scalar += int(value is not None)
        for gate in spec["uses"]:
            answer = None
            if policy in ("gate-sample", "gate-then-curve") and not fallback and data is not None:
                i = data[:, 0].searchsorted(gate)
                if i < len(data) and data[i, 0] == gate:
                    coordinates += 1
                    answer = bool(data[i, 1] > 1)
            elif policy in ("full-curve", "gate-then-curve") and data is not None:
                answer = verdict(evidence, gate)
            elif policy in ("stored-scalar", "early-allen-dynes") and value is not None:
                answer = value > gate
            decisions[str(gate)][uid] = answer
    return {"decisions": decisions, "curve_objects_opened": count_arrays, "arrays_escalated": escalated,
            "eigenvalues_consulted": coordinates, "scalars_consulted": count_scalar}


def score(proposed, reference):
    if set(proposed) != set(reference):
        raise ValueError("changed denominator")
    counts = dict(assigned=len(reference), verified=0, correct=0, false_positive=0,
                  false_negative=0, abstained_verified=0, reference_unknown=0, proposed_on_unknown=0)
    for uid, truth in reference.items():
        prediction = proposed[uid]
        if truth is None:
            counts["reference_unknown"] += 1
            counts["proposed_on_unknown"] += int(prediction is not None)
            continue
        counts["verified"] += 1
        if prediction is None:
            counts["abstained_verified"] += 1
        elif prediction == truth:
            counts["correct"] += 1
        else:
            counts["false_positive" if prediction else "false_negative"] += 1
    return counts
