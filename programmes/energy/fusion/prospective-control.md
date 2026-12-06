# Prospective control in Gym–TORAX and TORAX

SPDX-License-Identifier: CC-BY-4.0

These studies test whether a measured simulator response can supply a useful action.
They serve scenario modellers who must choose a pulse before they observe its response.
Record the public source revision before you acquire any evidence.

## Decisions and comparisons

| Study | Decision at the cutoff | Prospective comparison and unit |
| --- | --- | --- |
| `gym-torax-plasma-current-control` | Choose a six-request current change that increases the mean fusion gain at states 105–110. Hold when support fails. | Compare the compiled choice, nominal hold and the fixed development winner on the same native preparation and numerical view. Report the 14 in-range and four outside-support preparations separately. |
| `torax-minimum-energy-heating` | Choose the least injected energy that attains a specified rise in core electron temperature at 40 ms within a sampled 3000 eV ceiling. | Compare with fixed nominal and high power, persistence, and a two-parameter empirical power forecast. Report achieved target fraction before paired joule savings. Count refusals, unsafe runs and misses. |

The current experiment asks whether an action works prospectively and when the compiler withholds that action.
A fixed winning pulse can match the compiler on every in-range preparation.
That result supports a useful pulse. Additional controller value requires a difference on a declared decision or constraint.

The heating experiment asks when a cheap model gives a scenario designer the same actionable answer.
In this experiment a Gaussian source represents heating with declared deposition and transport assumptions.
Injected energy is power times duration. The native episode reports the core-temperature trajectory, its endpoint and its sampled maximum.
Keep absorbed power, injected energy and electron temperature in their native units.

## Discovery, qualification and prospective use

1. Allocate separate development, qualification and efficacy preparations before the first native observation. Preserve every assignment.
2. On development preparations, measure the finite action menu on common starts in both numerical views. Fit the cheap empirical baseline on development alone.
3. Freeze the candidate response, controls, target rules and comparator choices. Publish their identities before accessing qualification outcomes.
4. Qualify the frozen response on new preparations. Preserve a failed causal control, failed numerical member or missing receiver in the qualification record.
5. Compile eligible native actions from the qualified response. Retain the admission decision and the original controller commitment before contacting its efficacy branch.
6. Apply the issued action and the predeclared comparators to matched fresh starts. Count views, actions and second requests as nested observations.
7. Retain the receiver in each native view, the paired effect per preparation, the decision reached by each comparator and the cost of each use.

For current control, the menu contains 12.4 and 12.6 MA pulses at requests 104–109, a 12.5 MA hold, and a delayed 12.6 MA pulse at requests 111–116.
The compiled controller requires the requested and accepted current to equal the committed command exactly.
For each occurrence, the applied and realized current must each be within 0.5 A of that command, including the endpoints. TORAX reconstructs realized current from the simulated flux gradient.
All four stages must be present. Their clocks, units, frames, directions and occurrence order must match. A native clipping or rejection report fails delivery. The tick retains the full measured values.
The historical result motivates the 0.0017 fusion-gain materiality threshold. Development must select the direction again.
The delayed pulse tests causal timing. Check the matched prefix through state 104 and the delayed receiver through state 110.
Report a robust effect from the worse numerical view within each preparation. Also report both native magnitudes.

For heating, predeclare temperature requests independently of the fitted response.
The compiled controller requires exact delivery at all four programmed heating-power stages.
The finite chart contains 0.5, 0.8 and 1.1 MW at equal duration. A menu minimum is conditional on these three choices.
Challenge the power-only forecast against uncertainty in deposition. Keep numerical refinement and changed physical assumptions separate.
Record when they change the chosen action, when they change only its predicted margin, and when every action misses.
Issue a second temperature request on the same prepared state and charge reused work once. Report both decisions, their computation and the shared discovery cost.

## Run and read the two public studies

Use a fresh checkout of the published `1.0.0-RC3` tag. From its root, set `FUSION_WORK` to an absolute path on your external POSIX volume. Keep both study workspaces and their original operator profiles. The native runs can take substantially more time and storage than CI.

```sh
git switch --detach 1.0.0-RC3
export RC3_SHA="$(git rev-parse '1.0.0-RC3^{commit}')"
export FUSION_WORK=/absolute/external/fusion-studies
export JAX_PLATFORMS=cpu JAX_ENABLE_X64=1
uv sync --locked --python 3.11.14 --group open-simulators
uv run --no-sync empirical-lawhood campaign fusion-control-run \
  --study gym-torax-plasma-current-control --workspace "$FUSION_WORK/current" --expected-commit "$RC3_SHA"
uv run --no-sync empirical-lawhood campaign fusion-control-run \
  --study torax-minimum-energy-heating --workspace "$FUSION_WORK/heating" --expected-commit "$RC3_SHA"
```

Read the verified summary from retained bytes. Add `--full` to return the assignments, forecasts, delivery references, receivers, reasons and measured costs. Add `--verify-originals` to authenticate original native publications, task receipts, commitments and ticks in the workspace. Compare the summary digest with the deposited release selection. Under `artifacts/operational/run-source-entries/`, the source receipt identifies the producing commit, complete source census, dependency lock and numerical runtime. A new workspace assigns its own run ID before native contact. Resuming the workspace reuses that ID and authenticates completed contacts. An interrupted contact with an intent and no receipt requires inspecting its original workspace.

```sh
uv run --no-sync empirical-lawhood campaign fusion-control-read \
  --study gym-torax-plasma-current-control --workspace "$FUSION_WORK/current" --expected-commit "$RC3_SHA"
uv run --no-sync empirical-lawhood campaign fusion-control-read \
  --study torax-minimum-energy-heating --workspace "$FUSION_WORK/heating" --expected-commit "$RC3_SHA" --full --verify-originals
```

The default readout gives the public experiment name, programme, protocol fingerprint, producing commit and native run ID. Retain that readout beside the full scientific record. For the public evidence deposit, redirect `fusion-control-read --full` to a file and publish its SHA-256, source commit and study name. A reviewer can verify this file and recompute its preparation-level comparisons from another directory with the base EL installation. Set `RC3_SHA` and `REPORT_SHA256` to the exact values in the release selection.

```sh
uv run --no-sync empirical-lawhood campaign fusion-control-read \
  --study torax-minimum-energy-heating --report-file /absolute/download/heating.json \
  --expected-commit "$RC3_SHA" --report-sha256 "$REPORT_SHA256"
```

This portable check scores the retained decision rows. Original native episodes, receipt verification and new simulator execution have the separate routes above. The release register will carry the download links when the public runs finish.

Each study assigns six development, twelve qualification, fourteen in-range efficacy and four outside-support preparations. Initial temperature scales are stratified within 0.998–1.002 and 1.014–1.019 respectively. Both numerical views belong to one preparation. Evaluate the prespecified map on every qualification root before release to the compiler. Development envelopes describe this finite cohort. For current, use the one-sided 95% Student lower bound on the preparation-level mean gain and check the sampled q95 floor of 95% of its value at state 104.

The heating requests are 450 and 900 eV at 40 ms. The three available pulses cost 20, 32 and 44 kJ. Apply the 3000 eV sampled ceiling in both views. The simulator assigns absorbed fractions 0.65 and 0.88. Downstream policies either see the assigned fraction or must qualify under both. The empirical baseline fits an intercept and power slope to the same development observations. Persistence predicts zero rise and can refuse both requests. Identical fixed-policy branches on a common preparation and view reuse their original native acquisition. Every issued compiled action has its own delivery. Costs record elapsed time, process CPU and original payload bytes for each native contact and compilation request. Compare the second request's measured incremental cost with the first and report the acquisition shared by both. A counterfactual full rebuild has no measured runtime in this protocol.

## Receiver records and evidence limits

The reusable output for a modeller is one row per preparation, request, policy and view.
It identifies the information available at decision time, predicted margins, action commitment, actual delivery, observed effect and reason for any missing value.
Report the full assigned population alongside every complete-pair estimate. An unresolved comparison has an unknown effect.
Keep acquisition, checking, compilation and repeat-use costs visible. A full-menu hindsight score can describe regret after reveal.

The independent published comparison that motivates the cheap baseline concerns electron-temperature profiles on DIII-D.
This benchmark tests the same decision principle in two simulators. A claim about outperforming a published controller needs its task, information and resources.
The original R22 physical exposure search supplied no matching outcome for its 36 requests. That observation cannot score a new counterfactual.
The 30 MAST shots from 8 April 2010 are a separate sampling frame for a future test of delivered beam power and Thomson timing.
A logged shot can score its delivered action when the clocks and exposure qualify.

See the [RC3 rerun register](../../../docs/release/rc3-reruns.md) for release status.
Read the [earlier current comparison](../../../paper/reviewer/evidence/README.md#historical-comparison-sources) and the [R17 and R22 results](../../shared-records/joint-description-results.md) for background.

## References and research

- Citrin and colleagues describe TORAX transport simulation, numerical verification and scenario optimisation. [TORAX paper](https://arxiv.org/abs/2406.06718)
- Abbate and colleagues compare integrated transport predictions with a two-parameter empirical temperature baseline on DIII-D. [Multi-discharge validation](https://doi.org/10.1063/5.0190908)
- UKAEA records the deliberately modulated MAST run and its assigned shots. [Run-day catalogue](https://opendata.ukaea.uk/mast-data/?ccfe-ta=978)
