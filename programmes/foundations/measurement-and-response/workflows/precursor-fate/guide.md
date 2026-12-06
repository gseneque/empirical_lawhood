# Assess precursor history, productive fate and waiting time

SPDX-License-Identifier: CC-BY-4.0

This guide executes the conditional finite-state fate/time investigation.
It compares issued predictions with an exact backward solution and independent event samples.
Use this workflow only when its selected receiver answers an unresolved foundations or molecular-method question.

## Prerequisites

Use the locked base environment from the selected source checkout.
The workflow requires NumPy and SciPy, with no native molecular engine.
Select an external workspace and a permitted resource allocation.
The examples specify dimensionless model time, not molecular seconds.
This workflow supplies no Rubisco preparation weights, kinetic rates or candidate effect.

## First action

Run the small exposed control through the ordinary recursive investigation route:

```sh
export EL_SOURCE="$PWD"
export EL_FATE_ROOT=/absolute/work/precursor-fate-smoke
uv run --no-sync python -m empirical_lawhood.api.path_ensembles prepare \
  --project-root "$EL_SOURCE" --workspace "$EL_FATE_ROOT" \
  --definition programmes/foundations/measurement-and-response/workflows/precursor-fate/smoke.json
uv run --no-sync python -m empirical_lawhood.api.path_ensembles run \
  --project-root "$EL_SOURCE" --workspace "$EL_FATE_ROOT" --workers 1
uv run --no-sync python -m empirical_lawhood.api.path_ensembles read \
  --project-root "$EL_SOURCE" --workspace "$EL_FATE_ROOT" --portable
```

For the selected scientific execution, use [experiment.json](experiment.json) and a new workspace.
Freeze its definition before evaluation.
The supplied allocation contains 128 development roots and 4,096 separate evaluation roots.
Change allocation and precision from development evidence before opening evaluation.
The example's bounded loss intervals can remain wide at this allocation.
A wide interval remains unresolved.

Use `recover` with the same workspace for interrupted work.
The reader uses original products and receipts without another simulation.

## Model, observations and causal stages

Two hidden precursor modes have different exponential preparation rates.
Both give the same entry mark.
The observed waiting time supplies information about the incoming mode.
An entered preparation stays in its mode until the common issue cutoff.
Both observers receive that same current clock and entry status.
Only the history observer retains the earlier entry timestamp.
This explicit stable-holding protocol prevents current time alone from revealing the preparation wait.
A persistent material parameter changes preparation rates and continuation rates.
Two parameter values form nested views within each independent root.

The continuation generator contains carbon, oxygen and unproductive exits.
A finite intervention changes the carbon exit rates with a mode-dependent effect.
A control gives equal continuation laws in both modes.
Another control makes the intervention identical to its control arm.
A rare-dwell condition adds an inactive state with a configurable release rate.

The shared recursive route enforces these stages:

1. Acquire a preparation prefix, including privileged hidden-state reference values.
2. Produce an observer record containing the entry mark, common issue clock and observed waiting time.
3. Issue the constant/present and history-filter predictions from that observer record.
4. Sample future arms from the retained original initial mode.
5. Assess the issued predictions and independent event outcomes.

The predictor receives no hidden mode, future exit, investigator weight or future clock.
Both future arms share their original initial mode.
Their future innovations are independent.
Per-root and per-purpose random streams preserve results across batch and worker selections.

The current mark has no informative variation among entered paths.
The best constant and best present predictor therefore coincide in this model.
The equal-law control can retain hidden uncertainty while history adds no response information.

## Receiver and complete outcome census

The primary vector contains finite-horizon carbon, oxygen and unproductive-return contrasts and the restricted return-time contrast.
All candidates use the same history-conditioned reference.
The domain retains preparation wait, holding time, continuation time and their readiness-to-return sum.
The sum of preparation wait and holding time is the common issue cutoff.

The backward equations supply finite-horizon probabilities and integrated survival time.
The event sampler independently draws holding times and destinations.
A singular nonreturn generator retains an unresolved untruncated mean.
Finite-horizon censoring cannot supply a finite untruncated mean by itself.

| Code | Meaning |
| --- | --- |
| `-3` | No entry before the preparation cutoff. |
| `-2` | Computational event limit reached. This is not physical censoring. |
| `-1` | Entered, with no selected exit before the continuation horizon. |
| `0` | Carbon exit. |
| `1` | Oxygen exit. |
| `2` | Unproductive return. |

The output retains every assigned root and each nested material/control view.
Views, arms, transitions and repeated waits do not create independent units.
A computational failure remains in the census and prevents an unqualified sampled readout.

## Mixture shift, reference precision and cost

Development and evaluation have separate target preparation mixtures.
The proposal mixture can oversample a rare incoming mode.
Every proposal mode must have positive probability.
The assessor uses the known target/proposal weight and retains no-entry roots in the assigned denominator.

Bounded independent-root Hoeffding intervals use a simultaneous Bonferroni allocation across the specified loss table.
One-dimensional quadrature supplies a separate model-exact population loss and its reported numerical allowance.
The sampled interval and the analytical model result retain distinct labels.
The default usefulness margins are 0.02 for fate contrasts and 0.05 for restricted time.
The execution definition can select another receiver or precision before evaluation.

The output separates changed incoming weights from mode-conditional continuation contrasts.
This supports interpretation of preparation effects without assuming that continuation laws changed identically.
Original operation receipts retain CPU time, wall time and produced arrays.
Each acquisition also retains its phase cost and event count.
Use these records in the equal-service ledger.
A second use requires its own original allocation and actual measured cost.

## Implementation owners and acceptance

| Owner | Responsibility |
| --- | --- |
| [Absorbing-jump method](../../../../../src/empirical_lawhood/methods/absorbing_jump.py) | Generator checks, backward equations, event sampling and waiting-time inference. |
| [Precursor domain](../../../../../src/empirical_lawhood/domains/kinetics/precursor_fate/experiment.py) | Preparation law, interventions, observations, receivers and assessment. |
| [Extension](../../../../../src/empirical_lawhood/domains/kinetics/precursor_fate/extension.py) | Registered public scientific definition and recursive operations. |
| [Focused checks](../../../../../tests/test_absorbing_jump.py) | Scalar exponential oracle, nonreturn tail, independent sampler, batch invariance and causal input separation. |

A useful history result must reach the selected fate/time receiver on the evaluation mixture.
Report a sufficient constant, an unresolved interval or a cheaper direct method at its actual scope.
Do not reinterpret this numerical model as enzyme evidence.

## References and research

- [Coordinated foundations programme](../../../../../programmes/README.md). Programme context and current evidence scopes.
- [Recursive investigation](../../../../../docs/v1.0/define-investigation.md). Existing authoring, execution, original reading and recovery owners.
- [Physical first passages](../../../../biology/photosynthesis/workflows/rubisco-response/physical-first-passages.md). Molecular entrance, censoring and clock requirements remain separate.
