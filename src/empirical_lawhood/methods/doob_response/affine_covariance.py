# SPDX-License-Identifier: MPL-2.0
"""Stable validated segment noise covariance for affine states and accumulated rewards."""

import numpy as np
from flint import arb_mat, ctx

from .enclosures import ball, binary_enclosure, frobenius_bound, precision_lock


def dynamic_covariance(law, tolerance):
    n, m = law.terminal_linear.shape
    d = n + m
    with precision_lock, ctx.workprec(192):
        destination = arb_mat(np.column_stack((law.terminal_linear.T, np.eye(m))).tolist())
        total = arb_mat(m, m)
        for k in reversed(range(len(law.drift))):
            a = arb_mat(np.block([[law.drift[k], np.zeros((n, m))],
                                  [law.reward_linear[k].T, np.zeros((m, m))]]).tolist())
            b = arb_mat(np.vstack((law.diffusion[k], law.reward_noise[k].T)).tolist())
            diffusion = b*b.transpose()
            # dV/dt = AV + VA^T + BB^T. Stable drift needs no growing inverse transition.
            operator = arb_mat(d*d+1, d*d+1)
            for i in range(d):
                for j in range(d):
                    row = i*d+j
                    operator[row, d*d] = diffusion[i,j]
                    for h in range(d):
                        operator[row, h*d+j] += a[i,h]
                        operator[row, i*d+h] += a[j,h]
            dt = ball(law.clock.boundaries[k+1])-ball(law.clock.boundaries[k])
            evolved = (dt*operator).exp()
            noise = arb_mat([[evolved[i*d+j,d*d] for j in range(d)] for i in range(d)])
            total += destination*noise*destination.transpose()
            destination = destination*(dt*a).exp()
        point, errors = binary_enclosure([[total[i,j] for j in range(m)] for i in range(m)])
        bound = frobenius_bound(errors)
        if bound > tolerance:
            raise ArithmeticError("affine covariance precision unresolved")
        return point, bound
