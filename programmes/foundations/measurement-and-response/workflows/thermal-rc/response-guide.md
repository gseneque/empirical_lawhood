# Exact thermal circuit response

SPDX-License-Identifier: CC-BY-4.0

This guide gives instructions for the finite thermal circuit response experiment.
It tests the information required by a history-conditioned intervention contrast.
Use the exposed control before selecting a new experiment workspace.

The 24 November primary cohort completed all 1,024 evaluation roots. Its measured loss and all control results are available in the [scientific readout](../../records/thermal-rc-response.md). The retained definition now identifies exposed evidence. A new independent evaluation needs a prospectively selected disjoint root range.

## Prerequisites and first action

Select the locked CPython 3.11.14 environment, NumPy 2.4.6 and SciPy 1.17.1.
Use the matching source checkout and an external workspace.
Keep the released [dissipation definitions](guide.md) and their retained results unchanged.
This workflow registers the separate `thermal-rc-response` scientific protocol.
It uses the same recursive investigation, custody, preparation, execution and reading services.

The exposed control has eight development and sixteen evaluation roots.
These roots are conformance evidence, not the experiment's independent evaluation cohort.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export OPENBLAS_CORETYPE=HASWELL NPY_DISABLE_CPU_FEATURES=X86_V4,AVX512_ICL,AVX512_SPR
export EL_RESPONSE_WORKSPACE=/absolute/external/path/thermal-response-control
uv run --no-sync python -m empirical_lawhood.api.path_ensembles prepare --definition programmes/foundations/measurement-and-response/workflows/thermal-rc/response-smoke.json --workspace "$EL_RESPONSE_WORKSPACE" --workers 1
uv run --no-sync python -m empirical_lawhood.api.path_ensembles run --workspace "$EL_RESPONSE_WORKSPACE" --workers 1
uv run --no-sync python -m empirical_lawhood.api.path_ensembles read --workspace "$EL_RESPONSE_WORKSPACE" --portable
```

For an installed wheel, include `--project-root` with the matching extracted source on each call.
Use `recover` on the original workspace after an interruption.
Recovery retains original acquired roots and their producing receipts.

## Select and execute the experiment

Read the control's timing, numerical checks and confidence intervals.
The [original response definition](response-bridge.json) assigned 128 development and 1,024 evaluation roots. Using it in a new workspace reproduces an exposed allocation. For a fresh evaluation, copy the definition, select a disjoint root range and freeze all choices before preparation. Pass that selected file to the prepare command below.
It uses 256 conditional future draws per root and condition.
These are nested audits, not additional independent experimental roots.

```sh
export EL_RESPONSE_WORKSPACE=/absolute/external/path/thermal-response-experiment
uv run --no-sync python -m empirical_lawhood.api.path_ensembles prepare --definition programmes/foundations/measurement-and-response/workflows/thermal-rc/response-bridge.json --workspace "$EL_RESPONSE_WORKSPACE" --workers 8
uv run --no-sync python -m empirical_lawhood.api.path_ensembles run --workspace "$EL_RESPONSE_WORKSPACE" --workers 8
uv run --no-sync python -m empirical_lawhood.api.path_ensembles read --workspace "$EL_RESPONSE_WORKSPACE" --portable
```

Development freezes the predeclared model and its assessment.
These exact models have no fitted training or calibration split.
Each evaluation batch follows `prefix → observe → predict → evaluate`.
The prediction has an original receipt before the future sampler runs.
The final assessment consumes the original evaluation products and frozen development decision.
Root-addressed Philox streams preserve the numerical samples across batch and worker changes.

## Model and observations

Both grounded coordinates have unit equilibrium variance.
Their rates are 1 and 4 in dimensionless model units.
The independent driven coordinate retains the original thermal circuit's source waveform.
Its complete prefix is available to both observers.
The grounded observations are `s(-0.25)` and `s(0)`, with `s = y1 + y2`.
The present observer retains only `s(0)`.
The history observer retains both grounded samples.
Private branch allocations remain reference data.

The primary pulse changes branch 1's rate from 1 to 2 for duration 0.25.
Capacitance and temperature stay fixed.
The diffusion amplitude changes with the conductance.
The receiver is the conditional finite mean difference at horizon 0.25.
The three controls use equal initial rates, no conductance change and a prescribed additive input.
All four conditions remain inside each independent root.

For the primary condition, let `a = exp(-0.25)`, `b = exp(-1)` and `k = exp(-0.5) - exp(-0.25)`.
Then

$$
\Delta_H=k\,E[y_1(0)\mid s(-0.25),s(0)],\qquad
\Delta_P=k\,s(0)/2,
$$

$$
E[(\Delta_H-\Delta_P)^2]=\frac{k^2(a-b)^2}{2[4-(a+b)^2]}.
$$

The analytical RMS loss is approximately 0.0305472 model-voltage units.
This value is a design calculation.
It is not a retained experiment result.
No conversion to circuit-board voltage or molecular time is supplied.

## Independent checks and decisions

The dense Gaussian reference, two-state filter and scalar posterior sampler use separate implementations.
Each future replicate redraws its initial hidden state conditional on the two observations.
The arms share that initial draw and use independent future innovations.
The sampler retains standardized sufficient sums for both arm means, variances and their paired contrast.
The latent-state oracle is a separate diagnostic target.

The primary loss interval uses independent root errors with known zero Gaussian mean.
Its chi-square degrees of freedom equal the root count.
The default primary error allocation is 0.025.
The remaining 0.025 is divided across twenty-four Gaussian mean and variance checks.
Bonferroni allocation permits dependence between these checks.
Numerical equalities use the frozen `1e-10` allowance.

Every candidate is scored against the common `Delta_H` target.
Present-only calibration to `Delta_P` is reported separately.
The no-change, equal-rate and additive controls must have zero additional history loss.
The full prefix and both compressed observers must preserve the time-direction likelihood ratio within the numerical allowance.
This statement concerns the prefix only.
An entire intervened-path thermodynamic claim needs a separate reversed-protocol derivation.

| Disposition | Meaning and next action |
| --- | --- |
| `HISTORY_RELEVANT_COMPACT_FILTER_ADEQUATE` | The loss interval exceeds 0.01 and the filter passes its numerical checks. Record the scoped contribution. |
| `PRESENT_SUFFICIENT_AT_SELECTED_MARGIN` | The loss interval stays within 0.01. Retain this negative result. |
| `UNRESOLVED_ATTAINED_PRECISION` | The interval crosses 0.01. Select another acquisition only if the distinction matters. |
| `IMPLEMENTATION_CHECK_FAILED` | A numerical or statistical sampler check failed. Inspect the original operands and check before interpreting the primary result. |
| `INCOMPLETE_ASSIGNED_POPULATION` | Some assigned roots failed. Preserve their denominator and investigate the missing support. |

The reader reports assigned roots, failed roots and all condition results.
The batch census retains acquisition, observation, prediction and reference costs.
Dense conditioning and recursive-filter CPU measurements are separate components of prediction cost.
These component times are nested and must not be added twice.
The reduction's own execution receipt supplies assessment cost.

## Handoff

Retain the editable definition, source revision, original products, numerical arrays and portable readout.
Give the next consumer the observation list, initialization, update rule, intervention, receiver, horizon, uncertainty and measured cost.
A circuit result does not supply molecular populations, chemical surfaces, kinetic rates or agency.
The next molecular reference can proceed after an adverse or unresolved circuit readout.

## References and research

- [Released thermal circuit scientific record](../../records/thermal-rc-dissipation.md). Supplies the original physical reversal and observation model.
- [Schwarz, Kolomeisky and Godec, Physical Review Letters 137, 187401](https://doi.org/10.1103/gwf7-6kvr). Supplies the distinction between physical reversal and reversed observations.
- [Zheng and Lu, The Memory Hidden in Response Fluctuations, arXiv:2608.20328v2](https://arxiv.org/abs/2608.20328v2). Motivates separate aggregate and conditional-response questions.
- The Gaussian finite-pulse calculation above is independently specified. It does not assume a jump-process theorem applies to this diffusion.
