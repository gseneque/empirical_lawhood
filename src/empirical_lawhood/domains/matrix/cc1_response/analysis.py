# SPDX-License-Identifier: MPL-2.0
"""Root-resampled CC1 analysis. This reader never acquires a path."""

from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from scipy.stats import binomtest, beta
from .design import rng
from .policy import ARMS


def intervals(x, groups, *, paired=True):
    gen = rng(0, "bootstrap-bc" if paired else "bootstrap-a")
    draws = []
    h = sha256()
    if any(len(g) == 0 for g in groups):
        return {"supported": False, "counts": [len(g) for g in groups]}
    for _ in range(100):
        block = []
        for group in groups:
            idx = group[gen.integers(len(group), size=(1000, len(group)))]
            h.update(idx.tobytes())
            block.append(x[idx].mean(1))
        draws.append(np.mean(block, axis=0))
    q = 0.025 / 6
    lo, l, r, hi = np.quantile(
        np.concatenate(draws), [q, 0.025, 0.975, 1 - q], axis=0, method="linear"
    )
    return dict(
        supported=True,
        counts=[len(g) for g in groups],
        index_sha256=h.hexdigest(),
        mean=np.mean([x[g].mean(0) for g in groups], axis=0).tolist(),
        lower=l.tolist(),
        upper=r.tolist(),
        adjusted_lower=lo.tolist(),
        adjusted_upper=hi.tolist(),
    )


def paired_binary(x):
    win, loss = int((x > 0).sum()), int((x < 0).sum())
    k = win + loss

    # Simultaneous conservative bounds for win minus loss under iid sampling.
    def bounds(j):
        a = 0.05 / (4 * 6)
        return (
            0 if not j else beta.ppf(a, j, len(x) - j + 1),
            1 if j == len(x) else beta.ppf(1 - a, j + 1, len(x) - j),
        )

    w, l = bounds(win), bounds(loss)
    return dict(
        wins=win,
        losses=loss,
        ties=len(x) - k,
        p=binomtest(win, k).pvalue if k else 1.0,
        conservative_iid=[w[0] - l[1], w[1] - l[0]],
    )


def describe(x):
    return dict(
        mean=x.mean(0).tolist(),
        sd=x.std(0, ddof=1).tolist(),
        se=(x.std(0, ddof=1) / np.sqrt(len(x))).tolist(),
        magnitude=abs(x).mean(0).tolist(),
        positive=(x > 0).sum(0).tolist(),
        zero=(x == 0).sum(0).tolist(),
    )


def symmetry(a, report):
    x = a["reading"][:, :, :2]
    pairs = (x[:, :, 0] - x[:, :, 1]) / 2
    stats = intervals(pairs[:, :, 2, 1], [np.arange(len(x))], paired=False)
    original = report["evaluation"]["measurement"]
    if not np.allclose(
        [stats["lower"], stats["upper"]], original["interval"], rtol=1e-12, atol=1e-24
    ):
        raise ValueError("A independent reduction mismatch")
    return dict(
        h64=stats,
        ordinary=describe(x),
        paired=describe(pairs),
        shift=describe(pairs[:, 1] - pairs[:, 0]),
        invariant=a["residual"].max(0).tolist(),
        max_root=a["root"][a["residual"].argmax(0)].tolist(),
    )


def feasibility(status):
    """One status per arm after intersecting the four panel/grid decisions.
    -2 excluded, -1 unknown, 0 measured failure and 1 verified success.
    """
    x = np.asarray(status)
    if not np.isin(x, [-2, -1, 0, 1]).all():
        raise ValueError("unknown menu code")
    return np.where(
        (x == 1).any(-1), 1, np.where((x == -1).any(-1) | (x == -2).all(-1), -1, 0)
    )


def common(a, report):
    sigma = a["sigma"]
    groups = [
        np.flatnonzero((a["temp"] == t) & (sigma == s)) for t in (1, 2) for s in (-1, 1)
    ]
    # Direct end point means. The forecast is fixed at the primary state.
    y = a["b"][:, :, :, 1]
    l, r = y[:, :, :2].mean(2), y[:, :, 2:].mean(2)

    def loss(index):
        f = a["forecast"][:, index, 0, 1][:, None, :]
        return (f - l) * (f - r)

    gains = loss(2) - loss(3)
    b = np.stack(
        (gains[..., 1], gains[..., 1] - gains[..., 0], (loss(5) - loss(3))[..., 1]),
        axis=-1,
    )
    c = a["c"]
    panel = np.stack([c[:, :, :, :2].mean(3), c[:, :, :, 2:].mean(3)], axis=3)
    d = panel - panel[:, :, 5:6]
    m = report["development"]["measurement"]["model"]["m"]
    checks = []
    for scale in (0.5, 1, 2):
        local = (abs(d[..., 0]) <= scale * 4e-8) & (
            sigma[:, None, None, None] * d[..., 1] >= scale * 8e-8
        )
        checks.append(a["ok"] & local.all(axis=(1, 3)))
    tested = checks[1]
    cell = (abs(d[..., 0]) <= 4e-8) & (
        abs(sigma[:, None, None, None] * panel[..., 1] - m) <= 4e-8
    )
    passed = a["ok"] & cell.all(axis=(1, 3))
    possible = feasibility(np.where(a["ok"], passed.astype(int), -2))
    choices = a["choices"]
    service = np.array(
        [[int(j >= 0 and passed[i, j]) for j in pair] for i, pair in enumerate(choices)]
    )
    if np.any((service == 1) & (possible[:, None] != 1)):
        raise ValueError("service without feasibility")
    diff = np.column_stack(
        [
            tested[:, 0] * 1 - tested[:, 3],
            tested[:, 0] * 1 - tested[:, 2],
            service[:, 1] - service[:, 0],
        ]
    )
    full = np.column_stack((b.reshape(len(b), 6), diff))
    old = report["evaluation"]["measurement"]
    for v, key in [(b, "b"), (diff, "c")]:
        if not np.allclose(v.mean(0), old[key], rtol=1e-10, atol=1e-27):
            raise ValueError("B/C independent reduction mismatch")
    proxy = (
        (a["shift"][:, :, 1] * sigma[:, None] >= 8e-8)
        & (abs(a["shift"][:, :, 0]) <= 4e-8)
        & a["ok"]
    )

    def counts(idx):
        return dict(
            n=len(idx),
            temp=a["temp"][idx].tolist(),
            contrasts=full[idx].mean(0).tolist(),
            eligible=a["ok"][idx].sum(0).tolist(),
            pass_counts=tested[idx].sum(0).tolist(),
            proxy=proxy[idx].sum(0).tolist(),
            true_accept=(proxy[idx] & tested[idx]).sum(0).tolist(),
            sensitivity=[q[idx].sum(0).tolist() for q in checks],
            feasible=int(sum(possible[idx] == 1)),
            feasible_arms=passed[idx].sum(0).tolist(),
            declined=(choices[idx] < 0).sum(0).tolist(),
            feasible_declined=((choices[idx] < 0) & (possible[idx, None] == 1))
            .sum(0)
            .tolist(),
            zero=(choices[idx] == 5).sum(0).tolist(),
            changed=int(sum(choices[idx, 0] != choices[idx, 1])),
            served=service[idx].sum(0).tolist(),
            increased_work=(a["work"][idx, 0] > 0).sum(0).tolist(),
        )

    return dict(
        m=m,
        arms=list(ARMS),
        intervals=intervals(full, groups),
        binary=[paired_binary(v) for v in diff.T],
        total=counts(np.arange(len(a["root"]))),
        strata=[counts(g) for g in groups],
        temperature=[counts(np.flatnonzero(a["temp"] == t)) for t in (1, 2)],
        differential=describe(d.mean((1, 3))),
        truth=describe(y.mean(2)),
        work=describe(a["work"][:, 0]),
    )


def assess(path):
    path = Path(path)
    report = json.loads((path / "report.json").read_text())
    with np.load(path / "evaluate.npz") as loaded:
        data = dict(loaded)
    result = (symmetry if "reading" in data else common)(data, report)
    (path / "comparisons.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    return result
