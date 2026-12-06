# Driven rotor preparation and friction response

SPDX-License-Identifier: CC-BY-4.0

One independent preparation supplies a unit-variance Gaussian velocity and an independent uniform angle. With unit force, mass and temperature, the instrument propagates velocity and its weighted integral jointly. Each root supplies every horizon, friction arm and initial view. Development fits an intercept and the permitted initial observation. Evaluation uses the frozen coefficients. The physical forward-mean derivative supplies the common numerator. The paired empirical derivative has its own interval.

| Definition | Development | Evaluation | Batch | Purpose |
| --- | ---: | ---: | ---: | --- |
| [Smoke](smoke.json) | 64 | 128 | 32 | Conformance and original readback |
| [A1](experiment.json) | 4,096 | 16,384 | 512 | Preparation retention with simultaneous precision assessment |
| [A1 precision option](precision.json) | 4,096 | 81,920 | 512 | Separately selectable disjoint cohort for the ±0.03 full-view comparison |

The three panels and six horizons share a 0.05 family allowance over at most 64 intervals per panel and horizon. For a Gaussian full-view residual, the relative standard error of its sample variance is approximately `sqrt(2/(N−1))`. The corresponding central fractional half-width is about 0.045 at 16,384 and 0.020 at 81,920. The smaller cohort can distinguish much of the short-horizon ordering while leaving full-view equivalence unresolved. The precision option needs a separate execution selection. Choose the design before seeing either evaluation. Both use a 0.03 fraction margin and a variance margin of the larger of 0.05 times the reference variance and 1e−12 in squared functional units.

Select the accepted checkout, the locked numerical environment and a new workspace on the authorized external volume. Set `EL_ROTOR_DEFINITION` to the selected file and `EL_ROTOR_WORKSPACE` to that workspace. The runner verifies the authored source and lock. A full cohort requires its own execution selection.

```sh
uv run --no-sync python -m empirical_lawhood.api.path_ensembles prepare --definition "$EL_ROTOR_DEFINITION" --workspace "$EL_ROTOR_WORKSPACE" --workers 1
uv run --no-sync python -m empirical_lawhood.api.path_ensembles run --workspace "$EL_ROTOR_WORKSPACE" --workers 1
uv run --no-sync python -m empirical_lawhood.api.path_ensembles read --workspace "$EL_ROTOR_WORKSPACE" --portable
```

After an interruption, select `recover` with the same workspace and source. Each of the full, sign, noisy and absent views has a separate variance and recovered-fraction interval. The zero-clock, pure-martingale and equilibrium controls have their own outcomes. A fraction with zero dissipation is undefined. The receiver comparison applies to this fixed additive functional. [Issued history study](history.md)
