# SPDX-License-Identifier: MPL-2.0
"""Descriptive CC1 tables from verified exports. No simulator or policy calls."""

import argparse
import csv
from hashlib import sha256
import itertools as it
import json
from pathlib import Path

import numpy as np

GRIDS = ("primary", "fine")
HORIZONS = (16, 64, 128)
VIEWS = ("b", "r")
ARMS = ("Directed", "Reversed", "Fixed", "Generic", "Orthogonal", "None")


def plain(x):
    if isinstance(x, complex):
        return [x.real, x.imag]
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    raise TypeError(type(x))


def line(v):
    return json.dumps(v, default=plain, allow_nan=False, sort_keys=True)


def table(folder, name, rows):
    with (folder / name).open("x", newline="") as f:
        writer = None
        for row in rows:
            if writer is None:
                writer = csv.DictWriter(f, list(row))
                writer.writeheader()
            writer.writerow(row)


def save(folder, name, payload):
    (folder / name).write_text(
        json.dumps(payload, default=plain, allow_nan=False, indent=2) + "\n"
    )


def pack(a):
    return a.tobytes().hex()


def stats(x):
    return dict(
        n=len(x),
        mean=x.mean(),
        se=x.std(ddof=1) / np.sqrt(len(x)),
        sd=x.std(ddof=1),
        min=x.min(),
        max=x.max(),
        abs_mean=abs(x).mean(),
        positive=(x > 0).sum(),
        ties=(x == 0).sum(),
    )


def manufactured_state(a):
    from ..six_matrix_response.gradients import (
        reference_action_terms,
        SixMatrixParameters,
    )
    from ..matrix_history_analysis.algebra import operator
    from .design import CLOCK
    from .features import derivative, LIFT

    result = []
    for j, sign in enumerate((1, -1)):
        x = a["start"][0, j]
        np.testing.assert_array_equal(
            a["start"][:, j], np.broadcast_to(x, a["start"][:, j].shape)
        )
        np.testing.assert_array_equal(x[0], a["start"][0, 0, 0])
        pos, p = x
        velocity = LIFT @ derivative(pos[1], p[1]) @ LIFT[0]
        np.testing.assert_allclose(velocity, [0, -sign], atol=1e-14)
        kinetic = np.vdot(p, p).real / 2
        potentials = [
            reference_action_terms(
                pos,
                SixMatrixParameters(
                    2, 0.5, 0.5, c, float(CLOCK["alpha_x"]), float(CLOCK["alpha_y"])
                ),
            ).total
            for c in (0.5, 2)
        ]
        result.append(
            dict(
                sign=sign,
                digest=sha256(x.tobytes()).hexdigest(),
                kinetic=kinetic,
                potentials=potentials,
                passive=np.linalg.eigvalsh(operator(pos[1])),
                derivative=velocity,
                trace=np.trace(x, axis1=-2, axis2=-1).real,
                hermiticity=abs(x.conj().swapaxes(-2, -1) - x).max(),
            )
        )
    for field in ("kinetic", "potentials", "passive", "trace", "hermiticity"):
        np.testing.assert_array_equal(result[0][field], result[1][field])
    return result


def catalog(source, out, report, census, a):
    # Retain an explicit issue and observation registry keyed to immutable numeric companions.
    batch = {(r["phase"], r["first_root"]): r for r in report["batches"]}
    rows = []
    for v in census:
        r = batch[v["phase"], v["root"]]
        rows.append(
            dict(
                phase=r["phase"],
                root=r["first_root"],
                status=r["status"],
                operation=r["operation"],
                original_sha256=v["digest"],
                failed=line(v["failure"]),
                steps=r["native_intervals"],
                cpu=r["execution_seconds"]["cpu"],
                wall=r["execution_seconds"]["wall"],
                peak_kib=r.get("process_peak_rss_kib"),
            )
        )
    table(out, "operations.csv", rows)
    dev = report["development"]["measurement"]
    train = set(dev.get("model", {}).get("train", []))
    with np.load(source / "develop.npz") as f:
        roots = f["root"]
        pre = [
            dict(
                root=i,
                role=(
                    "train"
                    if i in train
                    else ("calibrate" if train and i > max(train) else "exposed")
                ),
                temperature=1,
                sigma=0,
                disposition="complete",
            )
            for i in roots
        ]
    for i, r in enumerate(a["root"]):
        pre.append(
            dict(
                root=r,
                role="held",
                temperature=a["temp"][i] if "temp" in a else 1,
                sigma=a["sigma"][i] if "sigma" in a else 0,
                disposition="complete",
            )
        )
    table(out, "assignments.csv", pre)
    with (
        (out / "issues.jsonl").open("x") as issues,
        (out / "observations.jsonl").open("x") as observed,
    ):
        for i, r in enumerate(a["root"]):
            prekeys = (
                "root",
                "pin",
                "issue_hash",
                "menu_hash",
                "vectors",
                "sigma",
                "temp",
                "ok",
                "choices",
                "m",
                "forecast",
                "available",
                "formula",
                "moving_forecast",
                "shooting",
                "shot_hash",
                "stream",
                "start",
            )
            print(line({key: a[key][i] for key in prekeys if key in a}), file=issues)
            print(
                line(
                    {
                        key: a[key][i]
                        for key in (
                            "root",
                            "reading",
                            "residual",
                            "b",
                            "c",
                            "bstream",
                            "cstream",
                            "moving",
                            "moving_ok",
                            "delivered",
                            "work",
                            "actual_shift",
                        )
                        if key in a
                    }
                ),
                file=observed,
            )


def a_tables(out, a, development, checks):
    roots = a["root"]
    x = a["reading"]
    ordinary = x[:, :, :2]
    pair = (ordinary[:, :, 0] - ordinary[:, :, 1]) / 2
    np.testing.assert_array_equal(pair[:, :, 2, 1].mean(0), checks["h64"]["mean"])
    ref = development["reference"]["rows"]
    save(out, "a-phase-points.json", manufactured_state(a))
    save(out, "deterministic.json", development["reference"])
    reference = {(r["h"], r["sign"]): r for r in ref}
    first, panels, units, estimates = [], [], [], []
    for i, root in enumerate(roots):
        units.append(
            dict(
                root=root,
                primary=pair[i, 0, 2, 1],
                fine=pair[i, 1, 2, 1],
                shift=pair[i, 1, 2, 1] - pair[i, 0, 2, 1],
                max_covariance_error=a["residual"][i].max(),
            )
        )
        for g, j, t in it.product(range(2), range(3), range(4)):
            panels.append(
                dict(
                    root=root,
                    grid=GRIDS[g],
                    horizon=("first", *HORIZONS)[t],
                    sign=(1, -1, -1)[j],
                    transformed=j == 2,
                    paired_stream=pack(a["stream"][i]),
                    start_sha256=sha256(a["start"][i, j].tobytes()).hexdigest(),
                    b=x[i, g, j, t, 0],
                    r=x[i, g, j, t, 1],
                )
            )
    for g, w, t in it.product(range(2), range(2), range(4)):
        h = 0.001 / (1 + g)
        for k, kind in enumerate(
            (
                "positive",
                "negative",
                "half_difference",
                "fine_minus_primary_half_difference",
            )
        ):
            if k == 3 and not g:
                continue
            z = (
                ordinary[:, g, k, t, w]
                if k < 2
                else (
                    pair[:, g, t, w] if k == 2 else pair[:, 1, t, w] - pair[:, 0, t, w]
                )
            )
            row = dict(
                grid=GRIDS[g],
                receiver=VIEWS[w],
                estimate=kind,
                horizon=("first", *HORIZONS)[t],
                **stats(z),
            )
            estimates.append(row)
            if t == 0 and k < 3:
                values = [reference[h, s] for s in (1, -1)]

                def moment(name):
                    v = [r[name][w] for r in values]
                    return v[k] if k < 2 else (v[0] - v[1]) / 2

                first.append(
                    dict(
                        row,
                        h=h,
                        predicted=moment("mean"),
                        cubature=moment("cubature"),
                        sample_minus_prediction=z.mean() - moment("mean"),
                        zero_noise=moment("zero"),
                        native_zero=moment("native"),
                        native_zero_minus_reference=moment("native") - moment("zero"),
                        native_allowance=max(r["allowance"] for r in values),
                        resolved_zero=all(r["resolved"][w] for r in values),
                    )
                )
    table(out, "a-first-step.csv", first)
    table(out, "a-estimates.csv", estimates)
    table(out, "matrix-panels.csv", panels)
    table(out, "unit_scores.csv", units)
    return {
        "ordinary_pairs": len(roots),
        "first": first,
        "h64": checks["h64"],
        "max_residual": a["residual"].max(),
        "max_root": checks["max_root"],
        "grid_shift": stats(pair[:, 1, 2, 1] - pair[:, 0, 2, 1]),
    }


def losses(f, y):
    """One loss per root with the tape axis last."""
    left = y[:, :2].mean(1)
    right = y[:, 2:].mean(1)
    return (f - left) * (f - right)


def score(f, y):
    v = y.mean(1)
    err = f - v
    product = losses(f, y)
    return dict(
        n=len(f),
        product=product.mean(),
        negative=(product < 0).sum(),
        tape_mse=np.mean((f[:, None] - y) ** 2),
        bias=err.mean(),
        mae=abs(err).mean(),
        response=abs(v).mean(),
        sign_hits=(f * v > 0).sum(),
        ties=(f * v == 0).sum(),
        at_most_4em8=(abs(err) <= 4e-8).sum(),
        at_most_8em8=(abs(err) <= 8e-8).sum(),
    )


def strata(a, observed):
    t = a["temp"]
    return {
        "all": t > 0,
        "T1": t == 1,
        "T2": t == 2,
        "causal": observed["flags"][:, -1, 2],
        "gap": observed["identified"],
        "gap_causal": observed["identified"] & observed["flags"][:, -1, 2],
    }


def b_tables(out, a, obs, dev, checks):
    names = dev["methods"]
    n = len(a["root"])
    groups = strata(a, obs)

    def feature(i):
        return dict(
            root=a["root"][i],
            temperature=a["temp"][i],
            sigma=a["sigma"][i],
            prefix=pack(a["pin"][i]),
            issue=pack(a["issue_hash"][i]),
            shot=pack(a["shot_hash"][i]),
            scalar=obs["closure"][i, -1],
            scalar_pass=obs["closure"][i, -1] <= 0.30,
            identifiable=obs["identified"][i],
            raw=obs["flags"][i, -1, 1],
            causal=obs["flags"][i, -1, 2],
            ambiguous=obs["flags"][i, -1, 3],
            velocity=line(obs["velocity"][i]),
            cross=line(obs["components"][i, 0]),
            within=line(obs["components"][i, 1]),
            available=line(a["available"][i]),
        )

    table(out, "b-features.csv", (feature(i) for i in range(n)))

    def rows():
        for i, g, j, c, k in it.product(
            range(n), range(2), range(4), range(2), range(8)
        ):
            v = a["census"][i, g, j, c, k]
            yield dict(
                root=a["root"][i],
                grid=GRIDS[g],
                tape=j,
                coupling=(0.5, 2)[c],
                tick=(k + 1) * 16,
                identified=v[0],
                raw=v[1],
                causal=v[2],
                ambiguous=v[3],
                overlap=v[4],
                usable=v[5],
            )

    table(out, "b-frame-census.csv", rows())
    result = []
    truth = a["b"]

    def detail():
        for g, t, w, m in it.product(range(2), range(3), range(2), range(2)):
            y = truth[:, g, :, t, w]
            move = a["moving"][:, g, :, t, w]
            valid = a["moving_ok"][:, g, :, t].all(1) & a["move_fit"][:, t]
            if m:
                y, move = abs(y), abs(move)
            methods = [
                (name, a["forecast"][:, j, m, t, w], a["available"][:, j], y)
                for j, name in enumerate(names)
            ]
            methods.append(("Shooting", a["shooting"][:, m, t, w], np.ones(n, bool), y))
            for j, name in enumerate(("Static", "LocalVelocity")):
                f = a["formula"][:, j, t, w]
                methods.append((name, abs(f) if m else f, np.ones(n, bool), y))
            for j, name in enumerate(("S", "V")):
                methods.extend(
                    [
                        (
                            "Moving" + name,
                            a["moving_forecast"][:, j, m, t, w],
                            valid,
                            move,
                        ),
                        (
                            "LabMatched" + name,
                            a["forecast"][:, j + 2, m, t, w],
                            valid,
                            y,
                        ),
                    ]
                )
            for name, f, mask, label in methods:
                fields = dict(
                    grid=GRIDS[g],
                    horizon=HORIZONS[t],
                    receiver=VIEWS[w],
                    target=("signed", "magnitude")[m],
                    method=name,
                )
                for key, sub in groups.items():
                    idx = mask & sub
                    result.append(
                        dict(
                            fields,
                            group=key,
                            **(score(f[idx], label[idx]) if idx.any() else dict(n=0)),
                        )
                    )
                for i, loss in enumerate(losses(f, label)):
                    good = mask[i]
                    yield dict(
                        fields,
                        root=a["root"][i],
                        eligible=good,
                        forecast=f[i] if good else None,
                        panel_1=label[i, :2].mean() if good else None,
                        panel_2=label[i, 2:].mean() if good else None,
                        product=loss if good else None,
                        tape_mse=np.mean((f[i] - label[i]) ** 2) if good else None,
                    )

    table(out, "b-losses.csv", detail())
    table(out, "b-summary.csv", result)
    primary = []
    for g in range(2):
        y = truth[:, g, :, 1].transpose(0, 2, 1)

        def product(f):
            return (f - y[:, :, :2].mean(2)) * (f - y[:, :, 2:].mean(2))

        s, v, gen = (product(a["forecast"][:, i, 0, 1]) for i in (2, 3, 5))
        z = s - v
        primary.append(np.column_stack((z[:, 1], z[:, 1] - z[:, 0], (gen - v)[:, 1])))
    effects = np.hstack(primary)
    np.testing.assert_allclose(
        effects.mean(0), checks["intervals"]["mean"][:6], atol=1e-27, rtol=1e-10
    )
    hit = []
    for g, t in it.product(range(2), range(3)):
        y = truth[:, g, :, t]
        f = a["formula"][:, :, t]
        pred = np.sign(np.diff(abs(f[:, 1] - f[:, 0]), axis=1)[:, 0])
        l = [
            (p - y[:, :2].mean(1)) * (p - y[:, 2:].mean(1)) for p in (f[:, 0], f[:, 1])
        ]
        actual = np.sign(np.diff(l[0] - l[1], axis=1)[:, 0])
        hit.append(
            dict(
                grid=GRIDS[g],
                horizon=HORIZONS[t],
                predicted_r=(pred > 0).sum(),
                actual_r=(actual > 0).sum(),
                correct=(pred * actual > 0).sum(),
                ties=(pred * actual == 0).sum(),
            )
        )
    flags = obs["flags"][:, -1]
    summary = dict(
        features=dev["features"],
        train=len(dev["model"]["train"]),
        held=n,
        terminal_flags=flags.sum(0),
        scalar=(obs["closure"][:, -1] <= 0.30).sum(),
        scalar_causal_disagreement=(
            (obs["closure"][:, -1] <= 0.30) != flags[:, 2]
        ).sum(),
        valid_moving_by_grid_horizon=a["moving_ok"].all(2).sum(0),
        formula_hits=hit,
        max_component_residual=abs(obs["components"].sum(1) - obs["velocity"]).max(),
        h64_grid_change=[stats(v) for v in (effects[:, 3:] - effects[:, :3]).T],
    )
    save(out, "b-report.json", summary)
    return effects


def classify(eligible, delivery, components):
    """0 and 1 are observed failure and success. -1 unknown, -2 excluded.
    Delivery is +1 observed, 0 known failure, -1 unknown.
    """
    if eligible is False:
        return -2, -2
    if eligible is None or delivery != 1:
        return -1, (0 if delivery == 0 else -1)
    status = 0 if 0 in components else (-1 if not components or -1 in components else 1)
    return status, status


def menu_status(status):
    if 1 in status:
        return "feasible"
    if -1 in status or all(v == -2 for v in status):
        return "unknown"
    return "infeasible"


def margins(y, zero, sigma, m):
    return min(sigma * y[1] - (m - 4e-8), (m + 4e-8) - sigma * y[1]), 4e-8 - abs(
        y[0] - zero[0]
    )


def scatter(out, gain, disturbance, ok):
    # One point per root and arm, using the worst of the four matched cells.
    low = min(-10, np.floor(gain[ok].min() * 1e8) - 1)
    high = max(12, np.ceil(gain[ok].max() * 1e8) + 1)
    top = max(6, np.ceil(disturbance[ok].max() * 1e8) + 1)
    x = lambda v: 76 + 700 * (v - low) / (high - low)
    y = lambda v: 394 - 316 * v / top
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 508" width="820" height="508">',
        '<rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" font-size="13" fill="#243847">',
        '<text x="28" y="30" font-size="19" font-weight="bold">C · Differential response to each impulse at H64</text>',
        '<text x="28" y="52">Each point uses the lowest signed gain and greatest absolute disturbance across four checks.</text>',
        f'<rect x="{x(8)}" y="{y(4)}" width="{x(high) - x(8)}" height="{394 - y(4)}" fill="#cfefdc"/>',
    ]
    for v in sorted({low, 0, 8, high}):
        parts.append(
            f'<path d="M{x(v)},78V394" stroke="#bbcacd"/><text x="{x(v)}" y="413" text-anchor="middle">{v:g}</text>'
        )
    for v in (0, 4, top):
        parts.append(
            f'<path d="M76,{y(v)}H776" stroke="#bbcacd"/><text x="62" y="{y(v) + 4}" text-anchor="end">{v:g}</text>'
        )
    parts.append(
        '<text x="330" y="440">Signed change in r (10⁻⁸)</text><text transform="translate(25 335) rotate(-90)">Absolute change in b (10⁻⁸)</text>'
    )
    for j, color in enumerate(
        ("#115b89", "#a1284f", "#d07d00", "#08805c", "#7955a8", "#222")
    ):
        for i in np.flatnonzero(ok[:, j]):
            parts.append(
                f'<circle cx="{x(gain[i, j] * 1e8):.3f}" cy="{y(disturbance[i, j] * 1e8):.3f}" r="2.5" fill="{color}" opacity=".5"/>'
            )
        parts.append(
            f'<circle cx="{60 + j * 124}" cy="473" r="4" fill="{color}"/><text x="{70 + j * 124}" y="478">{ARMS[j]}</text>'
        )
    parts.append("</g></svg>")
    (out / "c-scatter.svg").write_text("\n".join(parts))


def c_tables(out, a, checks):
    n = len(a["root"])
    m = checks["m"]
    np.testing.assert_array_equal(a["m"], np.full(n, m))
    if not a["ok"][:, -1].all():
        raise ValueError("lost zero reference")
    if np.max(abs(a["delivered"] - a["vectors"][:, None])) > 1e-12:
        raise ValueError("a delivery must be resolved upstream")
    panel = a["c"].reshape(n, 2, 6, 2, 2, 2).mean(4)
    diff = panel - panel[:, :, 5:6]
    gain = (a["sigma"][:, None, None, None] * diff[..., 1]).min((1, 3))
    disturbance = abs(diff[..., 0]).max((1, 3))
    test = (gain >= 8e-8) & (disturbance <= 4e-8) & a["ok"]
    scatter(out, gain, disturbance, a["ok"])
    menu, feas, choices = [], [], []
    service = np.zeros((n, 2), int)
    good = np.zeros((n, 6), bool)
    outcomes = []
    for i, r in enumerate(a["root"]):
        s = a["sigma"][i]
        key = dict(
            root=r, temperature=a["temp"][i], sigma=s, m=m, menu=pack(a["menu_hash"][i])
        )
        status = []
        for j, arm in enumerate(ARMS):
            components = []
            for g, q in it.product(range(2), repeat=2):
                y = panel[i, g, j, q]
                db, dr = diff[i, g, j, q]
                final, b_margin = margins(y, panel[i, g, 5, q], s, m)
                components.append((final, b_margin))
                proxy = a["shift"][i, j]
                measured = a["actual_shift"][i, g, j]
                menu.append(
                    dict(
                        key,
                        arm=arm,
                        grid=GRIDS[g],
                        panel=q + 1,
                        eligible=a["ok"][i, j],
                        vector_sha256=sha256(a["vectors"][i, j].tobytes()).hexdigest(),
                        norm=np.linalg.norm(a["vectors"][i, j]),
                        work=a["work"][i, g, j],
                        fine_reoptimisation_distance=np.linalg.norm(
                            a["vectors"][i, j] - a["fine"][i, j]
                        ),
                        delivery_error=abs(
                            a["vectors"][i, j] - a["delivered"][i, g, j]
                        ).max(),
                        b=y[0],
                        r=y[1],
                        db=db,
                        dr=dr,
                        gain=s * dr,
                        gain_margin=s * dr - 8e-8,
                        band_margin=final,
                        b_margin=b_margin,
                        db_proxy=proxy[0],
                        dr_proxy=proxy[1],
                        db_measured_proxy=measured[0],
                        dr_measured_proxy=measured[1],
                        proxy_pass=abs(proxy[0]) <= 4e-8 and s * proxy[1] >= 8e-8,
                        measured_proxy_pass=abs(measured[0]) <= 4e-8
                        and s * measured[1] >= 8e-8,
                        gain_pass=s * dr >= 8e-8 and b_margin >= 0,
                        final_pass=final >= 0 and b_margin >= 0,
                    )
                )
            cells = [int(min(cell) >= 0) for cell in components]
            code, _ = classify(bool(a["ok"][i, j]), 1, cells)
            status.append(code)
            good[i, j] = code == 1
            feas.append(
                dict(
                    key,
                    arm=arm,
                    response=code,
                    delivery=int(a["ok"][i, j]),
                    differential=test[i, j],
                    worst_final_margin=np.min(components),
                    worst_gain=gain[i, j],
                    worst_disturbance=disturbance[i, j],
                    first_failed_check=next(
                        (
                            f"{GRIDS[k // 2]}/panel{1 + k % 2}/"
                            + ("band" if v[0] < 0 else "b")
                            for k, v in enumerate(components)
                            if min(v) < 0
                        ),
                        None,
                    ),
                )
            )
        outcome = menu_status(status)
        outcomes.append(outcome)
        for p, model in enumerate(("S", "V")):
            j = int(a["choices"][i, p])
            if j >= 0 and not a["ok"][i, j]:
                raise ValueError("selected excluded arm")
            service[i, p] = int(j >= 0 and good[i, j])
            choices.append(
                dict(
                    key,
                    policy=model,
                    choice="decline" if j < 0 else ARMS[j],
                    choice_id=j,
                    menu_status=outcome,
                    passing_arms="|".join(
                        name for name, v in zip(ARMS, status, strict=True) if v == 1
                    ),
                    served=service[i, p],
                    outcome="decline"
                    if j < 0
                    else ("service" if service[i, p] else "measured_miss"),
                    work=None if j < 0 else a["work"][i, 0, j],
                    baseline=a["forecast"][i, p + 2, 0, 1, 1],
                )
            )
    diff = np.column_stack(
        [
            test[:, 0] * 1 - test[:, 3],
            test[:, 0] * 1 - test[:, 2],
            service[:, 1] - service[:, 0],
        ]
    )
    np.testing.assert_array_equal(checks["total"]["served"], service.sum(0))
    np.testing.assert_array_equal(checks["total"]["pass_counts"], test.sum(0))
    np.testing.assert_array_equal(checks["total"]["feasible_arms"], good.sum(0))
    same = a["choices"][:, 0] == a["choices"][:, 1]
    if np.any(same & (diff[:, 2] != 0)) or np.any(
        (service > 0) & ~good.any(1)[:, None]
    ):
        raise ValueError("inconsistent service")
    summaries = []
    for t, s in it.product((None, 1, 2), (None, -1, 1)):
        index = np.ones(n, bool)
        if t:
            index &= a["temp"] == t
        if s:
            index &= a["sigma"] == s
        for p, policy in enumerate(("S", "V")):
            for cohort in ("all", "feasible", "infeasible", "unknown"):
                q = index if cohort == "all" else index & (np.array(outcomes) == cohort)
                sel = a["choices"][q, p]
                d = diff[q, 2]
                summaries.append(
                    dict(
                        temperature=t,
                        sigma=s,
                        cohort=cohort,
                        policy=policy,
                        n=q.sum(),
                        decline=(sel < 0).sum(),
                        zero=(sel == 5).sum(),
                        nonzero=((sel >= 0) & (sel < 5)).sum(),
                        service=service[q, p].sum(),
                        miss=(sel >= 0).sum() - service[q, p].sum(),
                        v_wins=(d == 1).sum(),
                        s_wins=(d == -1).sum(),
                        same=same[q].sum(),
                        changed_tie=(~same[q] & (d == 0)).sum(),
                        lower_service=service[q, p].mean() if len(sel) else None,
                        upper_service=service[q, p].mean() if len(sel) else None,
                    )
                )
    if len(feas) != n * 6 or len(choices) != n * 2 or len(outcomes) != n:
        raise ValueError("lost menu or policy")
    table(
        out,
        "c-roots.csv",
        (
            dict(
                root=a["root"][i],
                menu=pack(a["menu_hash"][i]),
                status=outcomes[i],
                passing=int(good[i].sum()),
                service_S=service[i, 0],
                service_V=service[i, 1],
            )
            for i in range(n)
        ),
    )
    for prefix, rows in (
        ("menu", menu),
        ("feasibility", feas),
        ("choices", choices),
        ("summary", summaries),
    ):
        table(out, "c-" + prefix + ".csv", rows)
    save(
        out,
        "c-report.json",
        dict(
            arms=ARMS,
            calibrated_target=m,
            binary=checks["binary"],
            unknown=outcomes.count("unknown"),
            total=checks["total"],
            menu_size=np.bincount(good.sum(1), minlength=7),
            only_zero=np.sum(good[:, -1] & (good.sum(1) == 1)),
            max_delivery_residual=abs(a["vectors"][:, None] - a["delivered"]).max(),
            mean_work=a["work"][:, 0].mean(0),
            mean_gain=gain.mean(0),
            mean_disturbance=disturbance.mean(0),
            matched_dose_effects=checks["differential"],
            fine_reoptimisation_l2_max=np.linalg.norm(
                a["vectors"] - a["fine"], axis=-1
            ).max(0),
        ),
    )
    return diff


def panel_rows(a):
    for i, r in enumerate(a["root"]):
        for g, j in it.product(range(2), range(4)):
            fields = dict(
                root=r,
                grid=GRIDS[g],
                tape=j,
                panel=j // 2 + 1,
                prefix=pack(a["pin"][i]),
                issue=pack(a["issue_hash"][i]),
                sigma=a["sigma"][i],
                temperature=a["temp"][i],
            )
            for k, h in enumerate(HORIZONS):
                y = a["b"][i, g, j, k]
                yield dict(
                    fields,
                    study="B",
                    arm=None,
                    horizon=h,
                    stream=pack(a["bstream"][i, g, j]),
                    measured=True,
                    b=y[0],
                    r=y[1],
                    work=None,
                    frame=a["moving_ok"][i, g, j, k],
                )
            for k, arm in enumerate(ARMS):
                y = a["c"][i, g, k, j]
                yield dict(
                    fields,
                    study="C",
                    arm=arm,
                    horizon=64,
                    stream=pack(a["cstream"][i, g, j]),
                    measured=a["ok"][i, k],
                    b=y[0] if a["ok"][i, k] else None,
                    r=y[1] if a["ok"][i, k] else None,
                    work=a["work"][i, g, k],
                    frame=None,
                )


def read(source, out):
    report = json.loads((source / "report.json").read_text())
    checks = json.loads((source / "comparisons.json").read_text())
    census = json.loads((source / "census.json").read_text())
    if report["scientific_completion"] != "COMPLETED" or any(
        r["failure"] for r in census
    ):
        raise ValueError(
            "incomplete census. Use the original failures and withhold complete estimates"
        )
    with np.load(source / "evaluate.npz") as f:
        a = dict(f)
    np.testing.assert_array_equal(
        a["root"], sorted(r["root"] for r in census if r["phase"] == "evaluate")
    )
    dev = report["development"]["measurement"]
    out.mkdir(parents=True, exist_ok=False)
    catalog(source, out, report, census, a)
    if "reading" in a:
        save(out, "a-report.json", a_tables(out, a, dev, checks))
    else:
        with np.load(source / "observe.npz") as f:
            obs = dict(f)
        for k in ("root", "assigned", "pin", "sigma", "temp"):
            np.testing.assert_array_equal(obs[k], a[k])
        b = b_tables(out, a, obs, dev, checks)
        c = c_tables(out, a, checks)
        table(out, "matrix-panels.csv", panel_rows(a))
        table(
            out,
            "unit_scores.csv",
            (
                dict(
                    root=r,
                    sigma=a["sigma"][i],
                    temperature=a["temp"][i],
                    b_primary_r=b[i, 0],
                    b_primary_r_minus_b=b[i, 1],
                    b_primary_generic=b[i, 2],
                    b_fine_r=b[i, 3],
                    b_fine_r_minus_b=b[i, 4],
                    b_fine_generic=b[i, 5],
                    c_generic=c[i, 0],
                    c_fixed=c[i, 1],
                    c_service=c[i, 2],
                )
                for i, r in enumerate(a["root"])
            ),
        )
    save(
        out,
        "provenance.json",
        dict(
            run_id=report["run_id"],
            evidence="DEV_VISIBLE / NONPROMOTABLE",
            inputs={
                p.name: sha256(p.read_bytes()).hexdigest()
                for p in sorted(source.iterdir())
                if p.is_file()
            },
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    read(args.source, args.out)
