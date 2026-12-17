# SPDX-License-Identifier: MPL-2.0
"""Endpoint axes are coupling, sign (+,0,-), horizon and two matrix indices."""

from dataclasses import replace
from decimal import Decimal
import numpy as np
from ..matrix_history_analysis.algebra import LEFT, RIGHT, PAULI, IDENTITY, BASIS
from ..six_matrix_response.model import SixMatrixState
from ..six_matrix_response.parameter_history import (
    initial_parameter_state,
    advance_parameter_pair,
    split_parameter_innovations,
)
from ..six_matrix_response.simulation import (
    BAOABGradientCache,
    baoab_step_with_hermitian_noise,
    hermitian_noise,
)
from .design import rng, coordinate, fingerprint

B = LEFT[2]
R = np.kron(PAULI[1], PAULI[1]) / 2
V = np.kron(PAULI[0], PAULI[2]) / 2
XX = np.kron(PAULI[0], PAULI[0]) / 2
RECEIVERS = np.array([B, R])
HS = np.array([*BASIS, IDENTITY / 2])
COUPLINGS = (Decimal("0.5"), Decimal("2"))


def manufactured(sign):
    c = coordinate()
    p = np.zeros((2, 3, 4, 4), dtype="<c16")
    p[1, 0] = sign * V
    return SixMatrixState(
        2, np.stack((LEFT, RIGHT)), p, 0, float(c.target_x), float(c.target_y)
    )


def transform(x):
    y = (2 * B) @ x @ (2 * B)
    y[..., 0, :2, :, :] *= -1
    return y


def pack(s):
    return np.stack((s.positions, s.momenta))


def restore(a):
    return replace(manufactured(0), positions=a[0], momenta=a[1], step_index=256)


def tapes(root, purpose, tape, length):
    streams = []
    for suffix in ("coarse", "bridge"):
        gen = rng(root, purpose + "/" + suffix, tape)
        streams.append(np.array([hermitian_noise(rng=gen, q=2) for _ in range(length)]))
    return streams


def grids(coarse, bridge):
    return coarse, np.asarray(
        [
            split_parameter_innovations(coordinate(), x, z)
            for x, z in zip(coarse, bridge, strict=True)
        ]
    ).reshape((-1, 2, 3, 4, 4))


def prepare(root, temp):
    c = coordinate(temp)
    p = f = initial_parameter_state(c)
    points = [[pack(p), pack(f)]]
    a, b = BAOABGradientCache(), BAOABGradientCache()
    streams = tapes(root, "preparation", 0, 256)
    intermediate = []
    for t, (x, z) in enumerate(zip(*streams, strict=True), 1):
        p, i, f = advance_parameter_pair(
            p,
            f,
            coordinate=c,
            coarse_step=t,
            coarse_noise=x,
            bridge_noise=z,
            primary_cache=a,
            fine_cache=b,
        )
        intermediate.append(pack(i))
        if not t % 16:
            points.append([pack(p), pack(f)])
    return dict(
        lattice=np.array(points),
        intermediate=np.array(intermediate),
        preparation_seed=fingerprint(noise=streams),
    )


def pulse(state, member, view, noise, cache, kick):
    def half(s):
        if kick is None:
            return s
        p = s.momenta.copy()
        p[0, 2] += kick
        return replace(s, momenta=p)

    return half(
        baoab_step_with_hermitian_noise(
            half(state),
            member=member,
            numerical_view=view,
            next_alpha_tilde_x=state.alpha_tilde_x,
            next_alpha_tilde_y=state.alpha_tilde_y,
            standardized_noise=noise,
            gradient_cache=cache,
        )
    )


def run(
    state,
    noise,
    refinement=1,
    *,
    amplitude=0.01,
    direction=B,
    couplings=COUPLINGS,
    full=False,
    step=None,
    reverse=False,
    hold=False,
):
    c = coordinate()
    view = c.primary_view if refinement == 1 else c.fine_view
    if step is not None:
        view = replace(view, timestep=Decimal(str(step)))
    saves = [
        t
        for t in (1, 16 * refinement, 64 * refinement, 128 * refinement)
        if t <= len(noise)
    ]
    out = np.empty((2, 3, len(saves), 4, 4), dtype="<c16")
    held, paths = (
        [],
        np.empty((2, 3, len(saves), *pack(state).shape), dtype="<c16")
        if full
        else None,
    )
    for j, coupling in enumerate(couplings):
        m = replace(
            c.member,
            cross_coupling_gamma=coupling,
            member_id="matrix.cc1.assay." + str(j),
        )
        for k in [2, 1, 0] if reverse else [0, 1, 2]:
            cache = BAOABGradientCache()
            kick = (1 - k) * amplitude * float(view.timestep) / 2 * direction
            s = state
            for t, x in enumerate(noise, 1):
                s = pulse(
                    s,
                    m,
                    view,
                    x,
                    cache,
                    kick if t <= 16 * refinement and k != 1 else None,
                )
                if hold and k == 1 and not t % (16 * refinement):
                    held.append(s.positions[1])
                if t in saves:
                    idx = (j, k, saves.index(t))
                    out[idx] = s.momenta[0, 2]
                    if full:
                        paths[idx] = pack(s)
    return out, paths, np.array(held).reshape(2, -1, 4, 4) if held else None


def response(endpoints, receivers=RECEIVERS):
    increments = endpoints[:, [0, 2]] - endpoints[:, 1:2]

    def read(d):
        v = np.einsum("whj,cthj->ctw", receivers.conj(), d).real / 2
        return v[1] - v[0]

    direct = read(endpoints[:, 0] - endpoints[:, 2])
    if np.max(abs(direct - read(increments[:, 0] - increments[:, 1]))) > 1e-13:
        raise ArithmeticError("inconsistent HOLD reconstruction")
    return direct, increments
