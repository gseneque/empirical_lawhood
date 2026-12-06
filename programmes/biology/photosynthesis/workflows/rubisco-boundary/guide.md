# Assess local Rubisco exposure and prospective delivery

SPDX-License-Identifier: CC-BY-4.0

This guide assesses the boundary conditions that an enzyme actually receives.
It compares commanded exposure, a causal delivery forecast and independent local observations.
Select the actual assay records and receiver error allowances before execution.

## Prerequisites

Use the locked base environment and the selected source checkout.
Supply independent preparation identities, material identities, original source bytes and a common physical clock.
Use concentrations in `mol/m3`, fluxes in `mol/m3/s` and times in seconds.
Record active enzyme as activated-site concentration.
An optimiser iteration or provider runtime cannot replace this clock.

The supported input is a source-bound JSON definition.
The input helper preserves its original UTF-8 bytes and SHA-256 in the canonical evidence record.
Every assigned preparation remains present, including missing prefixes or outcomes.
Input documents use a declared 64 MiB operational profile.
Split a larger acquisition into documented scientific selections instead of silently truncating it.

## First action

Use the exposed analytical fixture to check the complete installed route:

```sh
export EL_SOURCE="$PWD"
export EL_BOUNDARY_ROOT=/absolute/work/rubisco-boundary-smoke
uv run --no-sync python -m empirical_lawhood.api.rubisco_boundary prepare \
  --project-root "$EL_SOURCE" --workspace "$EL_BOUNDARY_ROOT" \
  --definition programmes/biology/photosynthesis/workflows/rubisco-boundary/exposed-example.json
uv run --no-sync python -m empirical_lawhood.api.rubisco_boundary run \
  --project-root "$EL_SOURCE" --workspace "$EL_BOUNDARY_ROOT"
uv run --no-sync python -m empirical_lawhood.api.rubisco_boundary read \
  --project-root "$EL_SOURCE" --workspace "$EL_BOUNDARY_ROOT"
```

The example contains an analytical positive control, an adverse observation and a missing outcome.
Its values are exposed numerical fixtures, not acquired Rubisco observations.
For actual execution, copy the definition and replace its explicit source, model, uncertainty and assay operands.
Choose a new workspace for the new definition.
Use `recover` with the same workspace after interruption.

## Input and information cutoff

The top-level definition contains `schema`, `scope`, `model`, `tolerances` and `units`.
Each unit contains its identifier, permitted prediction prefix and separate observation outcome.
The canonical input records preserve their distinct scientific roles.
The forecast worker receives the prefixes and earlier model/calibration records.
The assessor receives the retained forecast and original outcomes.

| Input | Meaning |
| --- | --- |
| `scope` | Population, original source, receiver, physical clock, exact units and purified or named-cellular condition. |
| `model.enzyme` | Frozen competitive CO2/O2 kinetic model with `kcat_c`, `kcat_o`, `kc`, `ko` and `kr`. |
| `model.transfer_rates` | Positive first-order delivery rates for CO2, O2 and RuBP. |
| `model.transfer_error_bounds` | Supplied calibrated rate uncertainty. The source of the bound remains explicit. |
| `model.calibration` | Earlier observed command, local exposure, flux, active load, times and actual availability. |
| Prefix | Planned command, measured initial exposure, active load, issue cutoff and input availability. |
| Prefix uncertainty | Local and flux errors, bounded sensing delay, source of calibration bounds and log-T/log-S exposure sensitivities. |
| Outcome | Independent local exposure and productive C/O flux, with actual source, sample availability and source clock. |
| `tolerances` | Log-T/log-S allocations, integral mass-balance allowance and local/flux forecast allowances. |

A `null` prefix or outcome retains an unevaluable assigned preparation.
A later calibration, initial observation or command cannot enter an earlier forecast.
An optional `history_flux_prediction` must already exist at that forecast's issue cutoff.
It is an issued comparison, not a model fitted to the outcomes being assessed.

## Delivery model and selected calibration

The prospective model uses

$$
\dot{c}=k(c_{\mathrm{command}}-c)-\nu J(c,E).
$$

Here `E` is activated-site concentration and `nu` is the CO2/O2/RuBP consumption stoichiometry.
The source command is constant on each declared interval.
The model predicts its own uptake from the frozen competitive enzyme model.
Future measured uptake and future local exposure are not forecast inputs.

Select `fit_transfer` only when a new causal delivery model is required.
The fit uses earlier calibration records and the independent integral mass balance.
Its diagnostics report blank, load-at-fixed-command and supply-at-matched-load controls.
A point fit supplies no qualified uncertainty bound by itself.
Retain the calibrated uncertainty source required by the later receiver.

The forecast retains transfer-parameter corner trajectories as sensitivity diagnostics.
Those corners are not a certified enclosure of a nonlinear dynamical model.
The held-out comparison assesses the actual resulting forecast at the supplied measurement uncertainty.
Hold out a changed supply or load from fitting.
A successful fit on its calibration records does not close that prospective comparison.

## Readout and next action

The assessor independently evaluates integral mass balance.
It propagates local exposure error, bounded delay and supplied sensitivities to log-T/log-S error bounds.
The delay bound includes the frozen enzyme model's absolute consumption cap.
Its concentration envelope includes commanded exposure, measured local exposure plus its declared error, and the selected initial exposure plus that error.
This envelope is conditional on the declared nonnegative-consumption delivery law and supported calibration bounds.
A clamp closes only when those bounds fit the selected receiver allowances and mass balance passes.

If the clamp does not close, inspect the held-out composed forecast.
Its local-exposure and flux errors retain measurement-error allowances.
A failed or missing comparison remains adverse or unevaluable.
Select the next supply or load observation from that result.
No native acquisition occurs in this supplied-evidence analysis workflow.

The output compares flux errors from commanded exposure, prospective composition and retrospective measured local exposure.
If supplied, it also compares the previously issued history forecast.
Attribution describes those matched records only.
A remaining error advantage does not establish a general memory order or an intrinsic molecular mechanism.

For cellular use, supply a named host and actual trophic/light, processing, assembly, localisation and active-abundance evidence.
Also identify the carbon-gain receiver and compartment evidence.
The workflow refuses an unnamed cellular scope.
It does not infer harvest volume, cellular carbon gain or a pyrenoid model from purified kinetics.

## Implementation owners and acceptance

| Owner | Responsibility |
| --- | --- |
| [Causal delivery method](../../../../../src/empirical_lawhood/methods/causal_delivery.py) | Integrator, enzyme consumption, independent balance and transfer fit. |
| [Boundary records](../../../../../src/empirical_lawhood/domains/rubisco/rubisco_boundary/records.py) | Source bytes, units, scope, causal operands and complete census. |
| [Boundary science](../../../../../src/empirical_lawhood/domains/rubisco/rubisco_boundary/science.py) | Issued forecasts and observation-based assessment. |
| [Public API](../../../../../src/empirical_lawhood/api/rubisco_boundary.py) | Original-input preparation and retained-result presentation. |
| [Focused checks](../../../../../tests/test_rubisco_boundary.py) | Independent exponential oracle, transport fit, future-input refusal and adverse/missing outcomes. |

An original retained read must reproduce the actual findings without recalculation.
Numerical completion and biological qualification remain distinct.
Use the findings as inputs to the molecular forecast and equal-service comparison at their actual scope.

## References and research

- [Investigation authoring](../../../../../docs/v1.0/define-investigation.md). Shared recursive lifecycle and original result custody.
- [Physical rate assessment](../rubisco-response/physical-rate-assessment.md). Productive-rate admission and kinetic interpretation.
- Gérard et al. (2026), [Impact of CP12 deletion on inorganic carbon acquisition and Rubisco partitioning](https://doi.org/10.1093/jxb/erag050). Motivates separation of local delivery and intrinsic enzyme kinetics.
