# Issued rotor history forecasts

SPDX-License-Identifier: CC-BY-4.0

Each definition fixes one issue time halfway to its terminal horizon. Nine equally spaced prefix observations include the initial and issue times. The same independent standard normal sensor innovations supply paired noise variances 0, 1 and 16. The exact state includes accrued integral, velocity and initial velocity. Noisy receivers see the operator-selected observation columns. The recursive receiver carries three means and six covariance entries. The exact full-history comparison conditions the joint Gaussian directly.

| Horizon | Definition | Issue time |
| ---: | --- | ---: |
| 0.1 | [Short](history-01.json) | 0.05 |
| 0.3 | [Intermediate](history-03.json) | 0.15 |
| 1 | [One relaxation time](history-1.json) | 0.5 |
| 3 | [Three relaxation times](history-3.json) | 1.5 |
| 10 | [Long](history-10.json) | 5 |

The [smoke](history-smoke.json) has 8 development and 16 evaluation roots. Each full definition has 128 development and 4,096 independent evaluation roots. Use the [public prepare, run and read procedure](guide.md) for each selected definition in its own external workspace. Prefix, observe and predict are original receipts. The suffix worker takes the prefix and the issued prediction. It first acquires outcomes after issue at nominal friction and at a fixed pair of friction changes. The delivered contrasts concern the conditional mean on the nominal prefix. An observed-filtration path score remains unidentified.

The return gives per-view squared prediction errors, physical-to-observed and observed-to-compressed losses, the paired cross term, signed errors against the physical perturbation and component CPU time. The predeclared numerical allowance for dense versus recursive agreement is `1e-10`. The loss margin is 0.01 in squared functional units. Whole-root intervals retain pairing across sensors and suffix arms. An interval crossing a margin returns unresolved precision.
