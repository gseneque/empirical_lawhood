# Recreate the historical response comparisons

SPDX-License-Identifier: CC-BY-4.0

This guide covers the six icf-yolo comparisons and the retained SCI01 signed-error analysis selected for the 1.0.0 paper. They test the conditions under which the historical response laws held.

Use `empirical-lawhood study response.historical` from the finalisation checkout. The command publishes the allocation, source identities, intermediate products and results under the workspace's operator profile. Report any difference from a historical observation.

| Study | Independent unit | Operations after prepare | Output |
| --- | --- | --- | --- |
| `p3a11` | Building preparation, with both requested directions nested | `reduce` | Same-step differences in requested setpoint, recorded heating setpoint and comfort displacement |
| `p3a10` | Building bundle or plasma parameter cell | `reduce` | Direct-map, persistence and reversed-training-pair errors per held preparation, and linear-part closure |
| `sci01` | E4 origin group, with parameter pairs and measurement cells nested | `reduce` | Signed-error changes before and after refresh, the original numerical eligibility masks and the complete assigned-pair census |
| `x5` | Prepared plasma cell | `develop`, `evaluate` | Three pulse-order comparisons per held cell, the early/late singles, simultaneous factorial and dose controls, each at its measured resolution |
| `rf7` | Prepared eight-node graph | `develop`, `evaluate` | Two predictions for each joined graph, with and without the measured edge between nodes 3 and 4 |
| `ra5` | Prepared plasma cell | `develop`, `evaluate`, optional `compare` on historical cells | Paired held endpoints and development-fitted three-clock maps, qualification, falsifiers and the class decision |
| `pybamm-v8` | Battery preparation | `qualify`, `develop`, `acquire`, `evaluate`, optional `compare` on historical cells | Per-cell coarse and refined window statistics and signed order contrasts |

## Select inputs and storage

The release includes the three retained building and plasma observation tables, five native design inputs and the SCI01 signed model-minus-native error vectors. Every read verifies the selected member against its source digest. Set `EL_HISTORICAL_RESPONSE_OPERANDS` to select a separate copy of the same ZIP file. Select a fresh writable workspace for each issued allocation. [Input identities and provenance](../../src/empirical_lawhood/package_data/historical_response/manifest.json)

The optional `compare` operation for P3A10, P3A11 and the exact-cell RA5 and PyBaMM studies reads the original author reference on SEMIOS after the scientific result has been published. The scientific operations through `reduce` or `evaluate` require only the release inputs.

Use the base environment for the three retained reductions and RF7. Select the locked open-simulators environment for X5, RA5 and PyBaMM. Use the same checkout, installed versions and numerical settings from preparation through evaluation. The issue records the Git revision, implementation hashes and numerical environment. When you reuse an environment from another checkout, set `PYTHONPATH="$PWD/src"` from the finalisation checkout. [Environments](environments.md)

For the historical numerical comparison, the verified host used one OpenBLAS/OMP/MKL thread, `OPENBLAS_CORETYPE=HASWELL` and `NPY_DISABLE_CPU_FEATURES=X86_V4,AVX512_ICL,AVX512_SPR`. The plasma runtime uses CPU and float64. Numerical differences on another host are recorded at full precision.

Choose `--mode retained` for P3A10, P3A11 and SCI01. Choose `--mode historical` for the RA5 and PyBaMM paper reproductions. Prepare another workspace for each recurrence run with `--mode disjoint --seed "$ALLOCATION_SEED"`. Use disjoint mode for the X5 and RF7 native repeats. Historical mode on these two workflows selects the exposed reference panel for checking the implementation.

Disjoint mode freezes all preparation coordinates at issue. RA5 retains the 16-cell factorial development pattern and 12 held patterns, with four development refinements. PyBaMM stratifies SOC and initial temperature within each role and excludes all 54 published physical pairs, including later preparations. X5 draws within the original four-parameter Latin-hypercube domain. RF7 records the effective random draw for each graph including the split offset and unit index. Supply `--previous "$PREVIOUS_WORKSPACE"` for each additional exposed allocation of the same study to exclude from a new draw.

## Operate a study

Set `PAPER_WORKSPACE`, `RECURRENCE_WORKSPACE` and `ALLOCATION_SEED` to your selected operands. For example, the two RA5 runs each fit and freeze their own development observations.

```sh
uv run --no-sync empirical-lawhood study response.historical ra5 prepare --mode historical --workspace "$PAPER_WORKSPACE"
uv run --no-sync empirical-lawhood study response.historical ra5 develop --workspace "$PAPER_WORKSPACE"
uv run --no-sync empirical-lawhood study response.historical ra5 evaluate --workspace "$PAPER_WORKSPACE"

uv run --no-sync empirical-lawhood study response.historical ra5 prepare --mode disjoint --seed "$ALLOCATION_SEED" --previous "$PAPER_WORKSPACE" --workspace "$RECURRENCE_WORKSPACE"
uv run --no-sync empirical-lawhood study response.historical ra5 develop --workspace "$RECURRENCE_WORKSPACE"
uv run --no-sync empirical-lawhood study response.historical ra5 evaluate --workspace "$RECURRENCE_WORKSPACE"
```

Substitute the study name and its operations from the table. `read` returns the most advanced published report. The workspace keeps the issue, freeze, result and comparison separately. An interrupted stage can use the completed episode publications when resumed. A failed development qualification records its reasons and closes held entry.

In RA5, the identity trajectories at clocks 116, 121 and 126 determine the three affine fits. The closure statistic compares the two-step prediction to the observed held endpoint. Stationarity compares the full equal-duration development maps, including intercepts. Each held cell has its own observed endpoint and its direct, two-step and wrong-horizon predictions. A failed word stays in the census. Available identity-word endpoints remain visible if the full panel is unevaluable.

In PyBaMM, `qualify` runs four cells and the two restart canaries. `develop` records the original current-only word selection over eight cells. The formal order panel remains defined when no current-only word qualifies. `acquire` seals the 18 primary cells in both views and returns the primary index digest and any technical-loss receipts. `evaluate` forms the I→T minus T→I contrast after subtraction of the same-cell HOLD. The receivers are sample mean discharge capacity and maximum cell temperature over **300 < t ≤ 600 s** of each 900 s episode. The word chart retains source-input delivery checks and partial or invalid outcomes.

The three PyBaMM evaluation reserves are available for reviewed, outcome-blind technical loss of an entire primary bundle. If any technical losses occurred, pass `--reserve-decisions FILE` to `evaluate` before reveal. The JSON object contains `primary_index_sha256` from `acquire` and a `replacements` array. Each replacement specifies `primary`, `reserve`, `failed_episode_sha256`, a written `reason`, `unrelated_to_state_or_action` set to true and `protected_outcome_used` set to false. An empty array records a decision to retain all primary assignments. Scientific terminations, partial scientific observations and delivery failures stay in the original census. Issuing `evaluate` directly on a complete primary panel also seals its acquisition before reduction.

In X5, the study uses the original selected interior medium (75% of late heating). Development re-estimates the matched NBI numerical floor at 1, 0.5 and 0.25 s internal timesteps. The 36 held comparisons share 12 cells. Each row reports resolution of the individual singles, the AB/BA difference and the deviation from the single-pulse superposition. The report leaves the broader C8 grade unevaluated.

After X5 development, check the requested and applied pulses against the matched interior comparator. The following command saves the timing record and opens held evaluation only when the check passes.

```sh
uv run --no-sync python examples/x5_development_timing.py "$X5_WORKSPACE" > "$X5_WORKSPACE/scratch/development-timing.json" &&
    uv run --no-sync empirical-lawhood study response.historical x5 evaluate --workspace "$X5_WORKSPACE"
```

The example checks the 115 s dose controls and every port window in the order and factorial words. The first changed ledger sample must occur two seconds after the window starts. The applied ledger must return two seconds after the window ends. Read the failed windows if the command returns a nonzero status. [Development timing example](../../examples/x5_development_timing.py)

The November matrix parent uses its own classical-series reader and original EL_3 profile. [Classical matrix series](../v1.0/classical-matrix-series.md)
