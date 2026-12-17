# SPDX-License-Identifier: MPL-2.0
"""Held-founder information audits. Never read acquisition outputs during enrolment."""

from collections import Counter

import numpy as np

from .design import LABEL, require

SCREENS = [
    ("S", key, target)
    for target, instrument in (
        ("first", "early"),
        ("second", "early"),
        ("second", "late"),
    )
    for key in (instrument,)
]
SCREENS.extend([("S", "order", x) for x in ("first", "second")])
SCREENS.extend(
    (arm, key, target)
    for arm in ("S′", "M′")
    for target in ("later", "switch")
    for key in ("permitted", "before", "order")
)


def confusion(y, pred):
    a = np.zeros((2, 2), int)
    np.add.at(a, (y, pred), 1)
    support = a.sum(1)
    ba = float(np.mean(a.diagonal() / support)) if support.min() > 0 else None
    return dict(
        n=len(y), cells=a.tolist(), balanced=ba, constant=bool(a.sum(0).min() == 0)
    )


def evaluate(train, test, injected=False):
    out = dict(train=len(train), test=len(test), injected=injected)
    for k, seq in [("train", train), ("test", test)]:
        out[k + "_support"] = dict(Counter(str(r["target"]) for r in seq))
    if min(len(out[k + "_support"]) for k in ("train", "test")) != 2:
        return dict(out, unavailable="absent label")

    def matrix(rows):
        x = np.asarray([r["x"] for r in rows], float)
        y = np.array([r["target"] for r in rows], int)
        require(np.isin(y, [0, 1]).all() and not np.isinf(x).any(), "invalid screen")
        # No imputation of a missing observation. Explicit absence within recorded views.
        h = np.column_stack([np.nan_to_num(x), np.isnan(x)])
        if injected:
            h = np.column_stack([h, y])
        return h, y

    x, y = matrix(train)
    v, t = matrix(test)
    mu = x.mean(0)
    scale = x.std(0)
    keep = np.ptp(x, axis=0) > 0
    x = (x[:, keep] - mu[keep]) / scale[keep]
    v = (v[:, keep] - mu[keep]) / scale[keep]
    w = np.linalg.solve(x.T @ x + np.eye(x.shape[1]), x.T @ (2 * y - 1))
    score = v @ w
    pred = (score >= 0).astype(int)
    groups = {}
    for f in sorted({r["founder"] for r in test}):
        i = [k for k, r in enumerate(test) if r["founder"] == f]
        groups[f] = confusion(t[i], pred[i])
    return dict(
        out,
        **confusion(t, pred),
        mean=mu.tolist(),
        sd=scale.tolist(),
        active=keep.tolist(),
        weights=w.tolist(),
        by_founder=groups,
        margin=score.tolist(),
        predictions=pred.tolist(),
    )


def screen(data):
    train = [r for r in data if r["batch"] == 1 and r["x"] is not None]
    test = [r for r in data if r["batch"] == 2 and r["x"] is not None]
    require(
        not {r["founder"] for r in train}.intersection(r["founder"] for r in test),
        "split contamination",
    )
    natural = evaluate(train, test)
    control = evaluate(train, test, True)
    ok = control.get("balanced") == 1 and not control.get("constant", True)
    b = natural.get("balanced")
    return dict(
        natural=natural,
        control=control,
        sensitive=ok,
        flag=b is not None and max(b, 1 - b) >= 0.75,
        inconclusive=not ok or natural.get("constant", True),
        cases=data,
    )


def run(records):
    result = {}
    for arm, view, target in SCREENS:
        cases = []
        for r in records:
            if r.get("arm") != arm:
                continue
            label = r["first"] ^ r["later"] if target == "switch" else r[target]
            v = r.get("views", {}).get(view)
            if view == "late" and r.get("class1") is None:
                v = None
            cases.append(
                dict(
                    batch=r["batch"],
                    founder=r["founder"],
                    key=r["key"],
                    target=label,
                    x=v,
                )
            )
        require(
            all(
                sum(x["batch"] == b for x in cases) == (64 if arm == "S" else 128)
                for b in (1, 2)
            ),
            "absent screen assignment",
        )
        result["/".join((arm, view, target))] = screen(cases)
    return dict(label=LABEL, screens=result)
