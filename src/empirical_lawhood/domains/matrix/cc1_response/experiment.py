# SPDX-License-Identifier: MPL-2.0
"""Paired preparation. Forecast issuance and physical delivery use separate parents."""

from dataclasses import replace
import numpy as np
from empirical_lawhood.methods.statistics.conditional_response import (
    ridge_fit,
    ridge_predict,
)
from . import features as ft
from .design import assignment, fingerprint
from .dynamics import prepare, restore, tapes, grids, run, response
from .policy import GAIN, LIMIT, menu, matrices, delta, choose, outcomes

SEPARATE_SHOOT = True
EXCLUDE_REDUCTION = (
    "intermediate",
    "lattice",
    "endpoint",
    "increments",
    "hold",
    "c_endpoint",
    "c_increments",
)
TARGET = (2, 3, 2)  # signed / absolute, horizon, receiver


def prefix(root, options):
    temp, sign = assignment(root, options)
    private = prepare(root, temp)
    private.update(assigned=root, temp=temp, sigma=sign)
    return dict(private, pin=fingerprint(**private)), 768


def observe(private, options):
    return ft.observe(private["lattice"]) | {
        k: private[k] for k in ("assigned", "temp", "sigma", "pin")
    }


def reference(root, private, options, development, *, purpose="b"):
    rows = []
    for i in range(4):
        streams = tapes(root, purpose, i, 128)
        for j, noise in enumerate(grids(*streams)):
            a = private["lattice"][:, j]
            raw, _, hold = run(restore(a[-1]), noise, j + 1, hold=True)
            d, inc = response(raw)
            if purpose == "b":
                moved, valid, census = ft.moving(a[:, 0, 1], hold, raw)
            else:
                moved, valid, census = np.zeros((3, 2)), np.zeros(3, bool), np.zeros(1)
            rows.append(
                dict(
                    endpoint=raw,
                    increments=inc,
                    hold=hold,
                    bstream=fingerprint(noise=noise),
                    b=d[1:],
                    moving=moved,
                    moving_ok=valid,
                    census=census,
                )
            )
    return {
        k: np.stack([r[k] for r in rows]).reshape(4, 2, *v.shape).swapaxes(0, 1)
        for k, v in rows[0].items()
    }, 9216


def training(private, observed, truth, options):
    return private | observed | truth


def targets(x):
    return np.stack((x, abs(x)), axis=-3)


def eligible(name, identified):
    return (
        identified
        if name in ("Factor", "Cross", "Within", "Both", "Sgap", "Vgap")
        else np.ones_like(identified, dtype=bool)
    )


def fit(a, options):
    splits = options["splits"]
    roles = np.repeat(
        np.arange(4),
        [splits[n] for n in ("development", "train", "select", "calibrate")],
    )
    roots = a["evaluable_root"]
    if (
        not np.array_equal(a["split"], roles)
        or np.any(np.diff(roots) != 1)
        or not np.array_equal(roots, a["assigned"])
    ):
        raise ValueError("missing or foreign CC1 training roster")
    train = roles == 1
    y = targets(a["b"][train, 0]).mean(1)
    m = float(max(GAIN, np.median(abs(y[:, 0, 1, 1]))))
    fits = {}
    for name in ft.NAMES:
        ok = eligible(name, a["identified"][train])
        if ok.sum() >= 2:
            fits[name] = ridge_fit(a[name][train][ok], y[ok], 1)
    # Optional transported labels use horizon-specific complete panels.
    moving = {}
    for t in range(3):
        ok = a["moving_ok"][train, 0, :, t].all(1)
        if ok.sum() >= 2:
            v = a["moving"][train, 0, :, :, :][:, :, t]
            target = np.stack((v, abs(v)), axis=-2).mean(1)
            moving[str(t)] = {
                name: ridge_fit(a[name][train][ok], target[ok], 1)
                for name in ("S", "V")
            }
    model = dict(fits=fits, moving=moving, m=m, train=roots[train].tolist())
    if not {"S", "V", "Generic"}.issubset(fits):
        raise ValueError("core CC1 fit unavailable")
    diagnostics = {}
    for role in (0, 3):
        subset = roles == role
        truth = a["b"][subset, 0, :].mean(1)
        diagnostics[str(role)] = {
            k: float(
                np.mean(
                    (
                        ridge_predict(a[k][subset], fits[k]).reshape((-1, *TARGET))[
                            :, 0, 1, 1
                        ]
                        - truth[:, 1, 1]
                    )
                    ** 2
                )
            )
            for k in fits
        }
    return dict(
        model=model,
        diagnostic=diagnostics,
        methods=list(ft.NAMES),
        features={k: a[k].shape[1] for k in ft.NAMES},
    )


def predict(a, model, options):
    root = int(a["assigned"])
    sign = int(a["sigma"])
    if sign == 0 or (int(a["temp"]), sign) != assignment(root, options):
        raise ValueError("wrong held sign")
    vectors, ok, conditioning = menu(a["grad"], sign, root)
    shifts = delta(vectors, a["grad"])
    actions = dict(
        vectors=vectors,
        ok=ok,
        shift=shifts,
        conditioning=conditioning,
        pin=a["pin"],
        assigned=root,
        sigma=sign,
        temp=int(a["temp"]),
    )
    actions["menu_hash"] = fingerprint(**actions)
    f = np.zeros((len(ft.NAMES), *TARGET))
    available = np.zeros(len(f), bool)
    for j, k in enumerate(ft.NAMES):
        if k in model["fits"] and eligible(k, a["identified"]):
            f[j] = ridge_predict(a[k], model["fits"][k]).reshape(TARGET)
            available[j] = True
    moving = np.zeros((2, *TARGET))
    move_ok = np.zeros(3, bool)
    for t, models in model["moving"].items():
        for k, name in enumerate(("S", "V")):
            moving[k, :, int(t)] = ridge_predict(a[name], models[name]).reshape(2, 2)
        move_ok[int(t)] = True
    base = f[2:4, 0, 1, 1]
    m = model["m"]
    choices = np.array([choose(b, shifts, ok, sign, m) for b in base], dtype="<i8")
    static = -0.06 * ft.J[:, 0, None] * a["position"]
    velocity = static - 0.06 * ft.J[:, 1, None] * a["velocity"]
    issue = dict(
        actions,
        forecast=f,
        available=available,
        choices=choices,
        m=m,
        formula=np.array([static, velocity]),
        moving_forecast=moving,
        move_fit=move_ok,
    )
    return dict(issue, issue_hash=fingerprint(**issue))


def validate(root, parents, options):
    private, p = parents["prefix"], parents["predict"]
    temp, sign = assignment(root, options)
    original = fingerprint(**{k: v for k, v in private.items() if k != "pin"})
    if (
        (p["assigned"], p["temp"], p["sigma"]) != (root, temp, sign)
        or not np.array_equal(original, p["pin"])
        or not np.array_equal(original, private["pin"])
    ):
        raise ValueError("foreign prefix or assignment")
    if not np.array_equal(
        fingerprint(**{k: v for k, v in p.items() if k != "issue_hash"}),
        p["issue_hash"],
    ):
        raise ValueError("changed issue")
    g = np.array(
        [ft.hs_coords(z) for z in ft.gradient(private["lattice"][-1, 0, 0, 1])]
    )
    vectors, ok, conditioning = menu(g, sign, root)
    shifts = delta(vectors, g)
    choices = [choose(b, shifts, ok, sign, p["m"]) for b in p["forecast"][2:4, 0, 1, 1]]
    for k, value in dict(
        vectors=vectors, ok=ok, shift=shifts, conditioning=conditioning, choices=choices
    ).items():
        if not np.array_equal(p[k], value):
            raise ValueError("changed pre-contact action or refusal")
    return private, p, g


def shoot(root, parents, options):
    private, p, _ = validate(root, parents, options)
    truth, n = reference(root, private, options, False, purpose="shoot")
    out = dict(
        endpoint=truth["endpoint"],
        increments=truth["increments"],
        shooting=targets(truth["b"][0]).mean(0),
        sstream=truth["bstream"],
        issue_hash=p["issue_hash"],
    )
    return dict(out, shot_hash=fingerprint(**out)), n


def deliver(state, vector):
    pm = state.momenta.copy()
    pm[1] += vector
    after = replace(state, momenta=pm)
    observed = after.momenta[1] - state.momenta[1]
    work = (
        np.vdot(state.momenta[1], observed).real + np.vdot(observed, observed).real / 2
    )
    change = (
        np.linalg.norm(after.momenta) ** 2 - np.linalg.norm(state.momenta) ** 2
    ) / 2
    if abs(change - work) > 1e-11 or np.max(abs(observed - vector)) > 1e-13:
        raise ArithmeticError("failed impulse delivery")
    return after, ft.hs_coords(observed), work


def execute(root, private, p):
    vectors = matrices(p["vectors"])
    ends = np.zeros((2, 6, 4, 2, 3, 3, 4, 4), complex)
    inc = np.zeros((2, 6, 4, 2, 2, 3, 4, 4), complex)
    c = np.zeros((2, 6, 4, 2))
    delivered = np.zeros((2, 6, 48))
    work = np.zeros((2, 6))
    observed = np.zeros((2, 6, 2))
    fine = np.zeros((6, 48))
    hashes = np.zeros((2, 4, 4), dtype="<i8")
    noise = [grids(*tapes(root, "c", i, 64)) for i in range(4)]
    for j in range(2):
        s = restore(private["lattice"][-1, j])
        g = np.array([ft.hs_coords(z) for z in ft.gradient(s.positions[1])])
        if j:
            fine = menu(g, int(p["sigma"]), root)[0]
        for arm in np.flatnonzero(p["ok"]):
            start, delivered[j, arm], work[j, arm] = deliver(s, vectors[arm])
            observed[j, arm] = delta(delivered[j, arm], g)
            for i, streams in enumerate(noise):
                hashes[j, i] = fingerprint(noise=streams[j])
                raw = run(start, streams[j], j + 1)[0]
                ends[j, arm, i] = raw
                d, inc[j, arm, i] = response(raw)
                c[j, arm, i] = d[-1]
    return dict(
        c_endpoint=ends,
        c_increments=inc,
        c=c,
        delivered=delivered,
        work=work,
        actual_shift=observed,
        fine=fine,
        cstream=hashes,
    ), 4608 * int(p["ok"].sum())


def evaluate(root, parents, options):
    private, p, g = validate(root, parents, options)
    shot = parents["shoot"]
    if not np.array_equal(shot["issue_hash"], p["issue_hash"]) or not np.array_equal(
        shot["shot_hash"],
        fingerprint(**{k: v for k, v in shot.items() if k != "shot_hash"}),
    ):
        raise ValueError("unbound privileged forecast")
    b, n = reference(root, private, options, False)
    c, k = execute(root, private, p)
    streams = np.stack([shot["sstream"], b["bstream"], c["cstream"]]).reshape(-1, 4)
    if len(np.unique(streams, axis=0)) != len(streams):
        raise ArithmeticError("panel overlap")
    return dict(
        p, **b, **c, shooting=shot["shooting"], shot_hash=shot["shot_hash"]
    ), n + k


def contrasts(a, m):
    # Broadcast each fixed affordable issue over both reference grids.
    y = a["b"].reshape(-1, 2, 2, 2, 3, 2).mean(3)
    estimates = a["forecast"][:, None, :, 0, 1, :]
    loss = (estimates - y[:, :, None, 0, 1, :]) * (estimates - y[:, :, None, 1, 1, :])
    gain = loss[:, :, 2] - loss[:, :, 3]
    b = np.stack(
        [
            gain[:, :, 1],
            gain[:, :, 1] - gain[:, :, 0],
            loss[:, :, 5, 1] - loss[:, :, 3, 1],
        ],
        axis=2,
    )
    panel = a["c"].reshape(-1, 2, 6, 2, 2, 2).mean(4)
    tested, served = outcomes(panel, a["sigma"], m, a["ok"])
    choices = a["choices"]
    service = (choices >= 0) & np.take_along_axis(served, choices, axis=1)
    c = np.column_stack(
        [tested[:, 0].astype(int) - tested[:, k] for k in (3, 2)]
        + [service[:, 1].astype(int) - service[:, 0]]
    )
    return b, c, tested, served, service


def assess(a, model, options):
    b, c, tested, served, service = contrasts(a, model["m"])
    return dict(
        b=b.mean(0).tolist(),
        c=c.mean(0).tolist(),
        pass_counts=tested.sum(0).tolist(),
        feasible=int(served.any(1).sum()),
        served=service.sum(0).tolist(),
        declined=(a["choices"] < 0).sum(0).tolist(),
        m=model["m"],
    )
