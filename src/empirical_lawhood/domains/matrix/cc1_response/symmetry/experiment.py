# SPDX-License-Identifier: MPL-2.0
"""The negative transformed companion checks covariance. Only ordinary pairs enter inference."""

import numpy as np
from ..dynamics import manufactured, transform, tapes, grids, run, response, pack
from ..design import fingerprint, rng
from ..fixture import check
from empirical_lawhood.methods.path_likelihood.forecast import joined


def simulate(root):
    streams = tapes(root, "symmetry", 0, 128)
    transformed = grids(*map(transform, streams))
    states = [manufactured(i) for i in (1, -1, -1)]
    paths, readings, ends, deltas = [], [], [], []
    for j, noise in enumerate(grids(*streams)):
        raw = [
            run(s, x, j + 1, full=True)
            for s, x in zip(states, (noise, noise, transformed[j]), strict=True)
        ]
        ends.append([a[0] for a in raw])
        paths.append([a[1] for a in raw])
        reads, inc = zip(*(response(a[0]) for a in raw), strict=True)
        readings.append(reads)
        deltas.append(inc)
    d, paths = np.array(readings), np.array(paths)
    errors = np.column_stack(
        (
            np.abs(transform(paths[:, 0]) - paths[:, 2]).reshape(2, -1).max(1),
            abs(d[:, 0] - d[:, 2] * [1, -1]).max(1),
            abs(abs(d[:, 0, :, -1]) - abs(d[:, 2, :, -1])).max(1),
        )
    )
    if errors.max() > 1e-12:
        raise ArithmeticError("transformed path covariance failed")
    return dict(
        start=np.stack([pack(s) for s in states]),
        stream=fingerprint(noise=streams),
        saved=paths,
        endpoint=np.array(ends),
        increments=np.array(deltas),
        reading=d,
        residual=errors,
    )


def acquire(options, first, count, freeze):
    if count != 1 or (freeze is not None and freeze["invariant"] > 1e-12):
        raise ValueError("missing CC1 development invariant")
    root = np.array([first], dtype="<i8")
    try:
        values = {k: v[None] for k, v in simulate(first).items()}
        return dict(native_intervals=6912, root_failures=[]), dict(
            values, root=root, evaluable_root=root
        )
    except (OverflowError, FloatingPointError, np.linalg.LinAlgError) as error:
        return dict(
            native_intervals=None, root_failures=[dict(root=first, reason=str(error))]
        ), dict(root=root, evaluable_root=root[:0])


def evaluate(options, batches, freeze):
    a = joined(batches, ("saved", "start", "endpoint", "increments"))
    if not a and freeze is not None:
        return dict(assigned=len(batches), evaluable=0)
    x = a["reading"][:, :, :2]
    if freeze is None:
        if len(x) != 2:
            raise ValueError("incomplete exposed symmetry check")
        return dict(
            invariant=float(a["residual"].max()),
            reference=check(),
            development_roots=a["evaluable_root"].tolist(),
        )
    pair = (x[:, :, 0] - x[:, :, 1]) / 2
    signal = pair[:, :, 2, 1]
    gen = rng(0, "bootstrap-a")
    draws = np.concatenate(
        [signal[gen.integers(len(x), size=(1000, len(x)))].mean(1) for _ in range(100)]
    )
    ci = np.quantile(draws, [0.025, 0.975], axis=0)
    return dict(
        assigned=len(batches),
        evaluable=len(x),
        invariant=a["residual"].max(0).tolist(),
        mean=x.mean(0).tolist(),
        magnitude=abs(x).mean(0).tolist(),
        pair=pair.mean(0).tolist(),
        h64=signal.mean(0).tolist(),
        interval=ci.tolist(),
        positive=(signal > 0).sum(0).tolist(),
        ties=(signal == 0).sum(0).tolist(),
        grid_shift=float(np.diff(signal, axis=1).mean()),
        supported=bool(len(x) == len(batches) and ci[0].min() > 0),
    )
