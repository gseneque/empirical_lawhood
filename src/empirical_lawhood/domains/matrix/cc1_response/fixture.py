# SPDX-License-Identifier: MPL-2.0
"""Independent first-step calculation. No production gradients or propagator.

At a Pauli triplet J we have sum J²=3I/4 and [Ja,Jb]=i epsilon_abc Jc.
The four internal action derivatives divided by n are therefore 2J,
-2 alpha J, 2 beta J and 3 mass J. The initial cross force vanishes.
Only the final cross kick depends on c, so all c-independent terms can
be cancelled symbolically before high-precision branch subtraction.
"""

from flint import ctx, arb, acb, acb_mat
from .design import CLOCK


def product(x, y):
    return (
        acb_mat(
            [[x[i // 2][j // 2] * y[i % 2][j % 2] for j in range(4)] for i in range(4)]
        )
        / 2
    )


def comm(x, z):
    return x * z - z * x


def lap(y, z):
    return sum((comm(t, comm(t, z)) for t in y), acb_mat(4, 4))


def hs(w, x):
    p = w * x
    return sum(p[i, i].real for i in range(4))


def internal(a):
    alpha = arb(a) / 2
    beta = -(alpha**2) / 9
    return -4 * (2 - 2 * alpha + 2 * beta + arb(3) / 2)


def compare(got, expected):
    scale = abs(expected) if abs(expected) > arb("1e-40") else arb(1)
    error = abs(got - expected) / scale
    if not error < arb("1e-8" if abs(expected) > arb("1e-40") else "1e-30"):
        raise ArithmeticError("CC1 high precision reference mismatch")
    return float(error.upper())


def reference(h, sign):
    h = arb(str(h))
    i = acb(0, 1)
    eye = [[1, 0], [0, 1]]
    x, y, z = [[0, 1], [1, 0]], [[0, -i], [i, 0]], [[1, 0], [0, -1]]
    b, r, v = product(z, eye), product(y, y), product(x, z)
    ys = [product(eye, a) for a in (x, y, z)]
    rho = (-h).exp()
    u = h * (1 + rho) / 2
    chi = h * (1 - rho**2).sqrt() / 2
    eta = 1 + h * u * internal(CLOCK["alpha_y"]) / 2
    eps = arb("0.01")
    amp = 6 * eps * h**3 * (1 + rho) / 8
    expected = [-amp * (u**2 * sign**2 + 24 * chi**2), amp * eta * u * sign]
    zero = [-amp * u**2 * sign**2, expected[1]]
    updated = [
        eta * t + (u * sign * v if k == 0 else acb_mat(4, 4)) for k, t in enumerate(ys)
    ]
    x0 = (1 + h * u * internal(CLOCK["alpha_x"]) / 2) * b

    def read(fields, xinit):
        branches = []
        for c in (arb(1) / 2, arb(2)):
            kicks = [
                -2 * h * c * lap(fields, xinit + j * h * u * eps * b / 2)
                for j in (1, -1)
            ]
            branches.append((kicks[0] - kicks[1]) / 2)
        direct = [hs(w, branches[1] - branches[0]) for w in (b, r)]
        projected = [-amp * hs(w, lap(fields, b)) for w in (b, r)]
        return direct, projected

    errors = []
    for xx in (x0, x0 + chi * v):
        for values in read(updated, xx):
            errors.extend(compare(a, e) for a, e in zip(values, zero, strict=True))
    total = [[arb(0), arb(0)] for _ in range(2)]
    for j in range(3):
        for l in (eye, x, y, z):
            for right in (eye, x, y, z):
                for s in (-1, 1):
                    fields = updated.copy()
                    fields[j] = fields[j] + s * arb(48).sqrt() * chi * product(l, right)
                    for row, values in zip(total, read(fields, x0), strict=True):
                        for k, a in enumerate(values):
                            row[k] += a / 96
    for row in total:
        errors.extend(compare(a, e) for a, e in zip(row, expected, strict=True))
    return dict(
        h=float(h),
        sign=sign,
        force=float(internal(CLOCK["alpha_y"])),
        zero=list(map(float, zero)),
        mean=list(map(float, expected)),
        cubature=list(map(float, total[0])),
        max_scaled_error=max(errors),
    )


def check():
    import numpy as np
    from .dynamics import manufactured, run, response

    rows = []
    with ctx.workdps(82):
        for h in (0.001, 0.0005, 0.05):
            for sign in (-1, 0, 1):
                row = reference(h, sign)
                raw = run(
                    manufactured(sign), np.zeros((1, 2, 3, 4, 4), dtype="<c16"), step=h
                )[0]
                observed = response(raw)[0][0]
                # 128 roundoffs per branch scale and a 4h force amplification
                # allowance on unit-size pre-kick state uncertainty.
                bound = (
                    128 * np.finfo(float).eps * (np.linalg.norm(raw[:, [0, 2]]) + 4 * h)
                )
                residual = np.abs(observed - row["zero"])
                if residual.max() > bound or (
                    h == 0.05 and sign and abs(observed[1]) < 100 * bound
                ):
                    raise ArithmeticError("failed CC1 native cancellation diagnostic")
                row.update(
                    native=observed.tolist(),
                    residual=residual.tolist(),
                    allowance=float(bound),
                    resolved=(abs(observed) > bound).tolist(),
                )
                rows.append(row)
    return dict(digits=82, rows=rows)


if __name__ == "__main__":
    import json

    print(json.dumps(check(), indent=2))
