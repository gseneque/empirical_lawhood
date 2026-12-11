# Run the 16 paper experiments on your own storage

SPDX-License-Identifier: CC-BY-4.0

Follow this guide to reproduce each of the 16 reported comparisons. The study numbers match the [selected-study evidence guide](supplement.md) and the [companion dataset](https://doi.org/10.5281/zenodo.25076274). Extract `EL-1.0.0-reviewer-evidence.zip` and open `START-HERE.html` to find the records by study name. Each entry identifies the public inputs, the command and the result to inspect.

## Set up once

Use Linux x86-64 with a CPU, Git, Bash and uv. Start with a full checkout of the tagged release. The setup below records its commit with your results.

```bash
git clone --branch 1.0.0 https://github.com/gseneque/empirical_lawhood.git
cd empirical_lawhood
```

Some studies generate new trajectories on your disk. Others analyse supplied observations or replay a recorded decision. Study 10 includes a short run for sizing the full matrix acquisition.

Set `PAPER_RUNS` to a new absolute directory on your own disk, outside the checkout and outside `/tmp`. Use a path without symbolic links. Keep the checkout and environments fixed during a run. The code creates its own per-study workspaces. [Environment guide](../../docs/using/environments.md) · [Storage configuration](../../docs/using/configuration.md)

```bash
# Edit this one path for your disk. Run the blocks in the same Bash shell.
export PAPER_RUNS=/absolute/path/on/your/disk/el-paper-1.0.0
set -euo pipefail
mkdir -p "$PAPER_RUNS/reads" "$PAPER_RUNS/definitions" "$PAPER_RUNS/envs"
export UV_CACHE_DIR="$PAPER_RUNS/cache/uv" PYTHONPATH="$PWD/src"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 POLARS_MAX_THREADS=1
export OPENBLAS_CORETYPE=HASWELL NPY_DISABLE_CPU_FEATURES=X86_V4,AVX512_ICL,AVX512_SPR
export JAX_ENABLE_X64=1 JAX_PLATFORMS=cpu PYBAMM_DISABLE_TELEMETRY=true
git rev-parse HEAD > "$PAPER_RUNS/reads/source-commit.txt"
UV_PROJECT_ENVIRONMENT="$PAPER_RUNS/envs/base" uv sync --locked --python 3.11.14 --group dev --group build --group reactor-example
UV_PROJECT_ENVIRONMENT="$PAPER_RUNS/envs/sim" uv sync --locked --python 3.11.14 --no-default-groups --group open-simulators
base() { UV_PROJECT_ENVIRONMENT="$PAPER_RUNS/envs/base" uv run --no-sync "$@"; }
sim()  { UV_PROJECT_ENVIRONMENT="$PAPER_RUNS/envs/sim" uv run --no-sync "$@"; }
hist() {
    case "$1" in
        x5|ra5|pybamm-v8) sim empirical-lawhood study response.historical "$@" ;;
        *) base empirical-lawhood study response.historical "$@" ;;
    esac
}
matrix() { base empirical-lawhood study matrix.preparation-reuse "$@"; }
sim empirical-lawhood doctor --route open-simulators --format json
```

The six icf-yolo studies use IDs 3–8. Their input tables and simulator designs ship with EL, together with the signed SCI01 observations. The scientific commands below use those public bytes. The optional author-archive `compare` operation reads a separate historical reference. [Nine public input identities](../../src/empirical_lawhood/package_data/historical_response/manifest.json) · [Historical workflows](../../docs/using/historical-response-studies.md)

## Choose the comparison

| No. | Paper experiment | What the reviewer runs | Independent unit or recorded history |
| --- | --- | --- | --- |
| 1 | Thermal RC dissipation and voltage memory | Native full-path and precision panels, then driven-voltage projection | 65,536 and 1,048,576 held circuit roots |
| 2 | Selective conductance pulse | Native held comparison with three controls | 1,024 held circuit histories |
| 3 | Delivery of a requested building setpoint change | Reduce the shipped BOPTEST observations | 24 building preparations |
| 4 | Order of pulses at two plasma ports | Generate disjoint cells, verify development pulse timing, evaluate | 12 development and 12 held plasma cells |
| 5 | Connecting-edge test in coupled graph modules | Generate graphs and compare two interface predictions | 8 development and 8 held graphs |
| 6 | Propagation of building and plasma responses | Refit the building and plasma observation tables | 24 assigned building preparations and 12 plasma cells |
| 7 | Temporal closure at three plasma observation times | Exact paper cells and a second, disjoint panel | 16 development and 12 held plasma cells per panel |
| 8 | Order of current and temperature pulses in a battery | Exact paper cells and a second, disjoint panel | 18 primary battery preparations per evaluation |
| 9 | Coupling-contrast reanalysis after a model update | Reduce signed errors with the original pair and eligibility census | 16 assigned E4 origin groups, 64 parameter pairs |
| 10 | Comparison of input-only and joint input–receiver reductions | Native production from the released training, calibration and confirmation definition | 32 + 32 + 80 matrix roots |
| 11 | Forecasting the inputs to a fixed predictor | Reacquire the published calibration and both evaluation cohorts, then recover their sealed choices | 32 + 64 + 64 roots |
| 12 | Physically preparing a state within the predictor’s supported domain | Reacquire the published qualification and evaluation, then recompute service | 8 + 32 fixed-waveform roots |
| 13 | Transfer across bath waveforms | Recompute the historical screen and execute the paper rerun's native development panel | 32 waveform pairs per development cohort |
| 14 | Commitment after a structural handoff | Recompute the historical result, run the capacity pilot and its paired native confirmation | 1 capacity root, then 128 confirmation roots |
| 15 | Adaptive choice among preparation schedules | Refit the selector on the released measurements | 24 development roots |
| 16 | Quake encounter and decision replay | Replay a recorded decision with and without the earlier result | One realised participant history |

The published seeds recreate the corresponding paper or rerun cohort. A new recurrence test needs a new allocation. Keep its denominator and result separate. Within a root, keep words, clocks, refinements and futures paired. A failed qualification, an interrupted assignment or an unresolved comparison belongs in the readout.

### 1 and 2. Thermal RC and FTR-01

This block recreates the three author-rerun allocations. Set `RC_ALLOCATION=historical` to select the three original root ranges instead. Use a new output tree when changing allocation. The full-path and precision experiments have different receivers. [Full path and precision](../../programmes/foundations/measurement-and-response/workflows/thermal-rc/guide.md) · [Conductance pulse](../../programmes/foundations/measurement-and-response/workflows/thermal-rc/response-guide.md)

```bash
export RC_ALLOCATION=wave
base python - <<'PY'
import json, os
from pathlib import Path
source = Path("programmes/foundations/measurement-and-response/workflows/thermal-rc")
dest = Path(os.environ["PAPER_RUNS"]) / "definitions"
mode = os.environ["RC_ALLOCATION"]
if mode not in ("wave", "historical"):
    raise ValueError("Select wave or historical")
for name, first in (("experiment", 1503100000), ("correlation-precision", 1519100000), ("response-bridge", 1531100000)):
    raw = (source / (name + ".json")).read_bytes()
    if mode == "wave":
        data = json.loads(raw)
        data["first_root"] = first
        raw = (json.dumps(data, indent=2) + "\n").encode()
    with (dest / (name + ".json")).open("xb") as out:
        out.write(raw)
PY
paths() { base python -m empirical_lawhood.api.path_ensembles "$@"; }
for id in experiment correlation-precision response-bridge; do
    ws="$PAPER_RUNS/$id"
    paths prepare --definition "$PAPER_RUNS/definitions/$id.json" --workspace "$ws" --workers 4
    paths run --workspace "$ws" --workers 4
    paths read --workspace "$ws" --portable > "$PAPER_RUNS/reads/$id.json"
done
base python examples/paper_reruns/thermal_driven_voltage.py --workspace "$PAPER_RUNS/experiment" \
    --readout "$PAPER_RUNS/reads/experiment.json" --definition "$PAPER_RUNS/definitions/experiment.json" \
    > "$PAPER_RUNS/reads/driven-voltage.json"
```

For study 1, compare the full path ratio with the driven-voltage-only ratio on each held path. Inspect grounded-voltage memory and the positive-phase precision interval separately. The rerun's maximum discrepancy was 1.01 × 10⁻¹³. Its precision interval was [0.22893, 0.27453]. For study 2, inspect the present-only RMS loss against the history-conditioned response and the 0.01 margin. The rerun returned 0.03177 model volts, with interval [0.03027, 0.03342].

### 3, 6 and 9. Retained building, plasma and matrix observations

```bash
for id in p3a11 p3a10 sci01; do
    ws="$PAPER_RUNS/$id"
    hist "$id" prepare --mode retained --workspace "$ws"
    hist "$id" reduce --workspace "$ws"
    hist "$id" read --workspace "$ws" > "$PAPER_RUNS/reads/$id.json"
done
```

For **P3A11**, compare requested setpoint, recorded heating setpoint and comfort displacement by direction. All 48 recorded heating-setpoint contrasts were zero. For **P3A10**, compare direct prediction, persistence and reversed training pairs by held preparation. Two assigned buildings lacked a valid triple. Direct prediction beat persistence on 6/22 eligible buildings and 12/12 plasma cells.

For **SCI01**, retain the 48 unavailable pairs alongside the 16 usable pairs from four origin groups. In `by_method_horizon`, select horizon 64 and `ORIGINAL_NUMERICAL_GATES_PASS`. The input-only update worsened the contrast in 237/240 eligible cells. In 197 of those 240, both endpoints improved. The full update had zero such reversals in 256 eligible cells. The separate `ALL_RETAINED` input-only count of 209/256 includes 16 numerically unevaluable cells. The dataset records both populations in `studies/09/matched-results.json`. Regenerating the upstream E4 fits and trajectories is a different experiment. [Matched-error operands](../../programmes/foundations/emergent-structure/records/matrix-sci01-matched-accounting-v1.md)

### 4 and 5. X5 pulse order and RF7 graph interface

```bash
ws="$PAPER_RUNS/x5"
hist x5 prepare --mode disjoint --seed 1362479803 --workspace "$ws"
hist x5 develop --workspace "$ws"
sim python examples/x5_development_timing.py "$ws" > "$PAPER_RUNS/reads/x5-development-timing.json"
hist x5 evaluate --workspace "$ws"
hist x5 read --workspace "$ws" > "$PAPER_RUNS/reads/x5.json"

ws="$PAPER_RUNS/rf7"
hist rf7 prepare --mode disjoint --seed 1597834621 --workspace "$ws"
hist rf7 develop --workspace "$ws"
hist rf7 evaluate --workspace "$ws"
hist rf7 read --workspace "$ws" > "$PAPER_RUNS/reads/rf7.json"
```

X5 requires the matched numerical floor and measured request, application and return times before held evaluation. Inspect both single pulses and paired orders. On the rerun, 0/72 single pulses and 0/36 order differences exceeded the floor of 0.00831974457. In RF7, all eight held graphs met the bound with the edge measured. Each exceeded it with the edge omitted. To reacquire the original X5 or RF7 panel, use `prepare --mode historical` in another workspace and omit `--seed`. [Original designs, gates and outputs](../../docs/using/historical-response-studies.md)

### 7 and 8. RA5 and PyBaMM on exact and disjoint cells

Issue separate workspaces for both panels. Each fits its own development data. The seeds below reproduce the published disjoint comparison. For new recurrence, select a new seed and pass earlier exposed allocations with repeated `--previous` arguments.

```bash
for id in ra5 pybamm-v8; do
    paper="$PAPER_RUNS/$id-paper"
    other="$PAPER_RUNS/$id-disjoint"
    case "$id" in ra5) seed=1726349501 ;; pybamm-v8) seed=1840251733 ;; esac
    hist "$id" prepare --mode historical --workspace "$paper"
    hist "$id" prepare --mode disjoint --seed "$seed" --previous "$paper" --workspace "$other"
    for ws in "$paper" "$other"; do
        if [ "$id" = pybamm-v8 ]; then hist "$id" qualify --workspace "$ws"; fi
        hist "$id" develop --workspace "$ws"
        if [ "$id" = pybamm-v8 ]; then
            hist "$id" acquire --workspace "$ws"
        else
            hist "$id" evaluate --workspace "$ws"
            hist "$id" read --workspace "$ws" > "$PAPER_RUNS/reads/$(basename "$ws").json"
        fi
    done
done
```

For each battery panel inspect `artifacts/pybamm-v8/evaluation/primary-index.json` and the acquisition summary before reveal. For a complete primary panel, run the commands below. For technical loss, supply `--reserve-decisions FILE` at evaluation using the recorded primary digest and reviewed whole-bundle decisions. Keep the original assignments and scientific terminations. [Reserve procedure and schema](../../docs/using/historical-response-studies.md)

```bash
for panel in pybamm-v8-paper pybamm-v8-disjoint; do
    hist pybamm-v8 evaluate --workspace "$PAPER_RUNS/$panel"
    hist pybamm-v8 read --workspace "$PAPER_RUNS/$panel" > "$PAPER_RUNS/reads/$panel.json"
done
```

For **RA5**, compare the two-step and direct endpoints at clocks 116, 121 and 126. The exact-cell two-step RMSE was 0.000184918. The disjoint value was 0.000277214. Both passed closure. Equal-duration maps exceeded the 0.35 stationarity threshold on both panels.

For **PyBaMM**, calculate sample-mean discharge capacity and maximum cell temperature over **300 < t ≤ 600 s** of each 900 s episode. Compare current-then-temperature with temperature-then-current after the same-cell HOLD subtraction. The refined temperature contrasts averaged −0.00687292 K on the exact cells and −0.00688294 K on the disjoint cells. Report the separate non-target gate and both numerical views.

### 10. Input-only and joint matrix reductions

Use the shipped full definition to generate the trajectories on your disk. The paper reports the historical trajectories. Their storage requirements limited the author’s current-code check to preparation and shortened controls. The full definition assigns 144 roots across training, calibration and confirmation. Run it as follows. [Production and recovery](../../docs/v1.0/classical-matrix-series.md) · [Production definition](../../programmes/foundations/emergent-structure/workflows/classical-series/experiment.json)

```bash
classical() { base empirical-lawhood study matrix.classical --project-root "$PWD" "$@"; }
ws="$PAPER_RUNS/november"
classical --workspace "$ws" --definition programmes/foundations/emergent-structure/workflows/classical-series/experiment.json --prepare-only
classical --workspace "$ws" --operation execute
classical --workspace "$ws" --operation read
```

Inspect `scratch/result.json`. The 32 training, 32 calibration and 80 confirmation roots contain 6,336 nested cases across coordinates and preparations. The published census records 20,486 input-only reversals and zero joint or full-model reversals across 80 confirmation roots. All 80 measured resolvent errors fell within their conditional bounds. Compare by whole root and retain each method’s rank and eligibility premises. [Historical root rows](../reviewer/evidence/foundations/november-synthesis.json) · [Successor assessment](../reviewer/evidence/foundations/classical-successor-assessment.txt)

A smoke definition is available for sizing. The authors' 60 GiB allowance concerned archived reanalysis. Fresh production has host- and setting-dependent storage requirements. [Sizing and completion](../../docs/v1.0/classical-matrix-series.md)

### 11 and 12. R24 forecast handoff and R23 constructed applicability

These commands acquire each published root from its public seed and compare both numerical views with the original identities. R24's `disjoint` selector names the second **historical** evaluation. The original proposer and author storage are unnecessary for these public runs. [Numerical replay and sealed reconstruction](../../programmes/foundations/emergent-structure/workflows/preparation-and-reuse/guide.md)

```bash
for cohort in calibration retained disjoint; do
    matrix --study r24 --native-cohort "$cohort" --workers 4 --output-directory "$PAPER_RUNS/r24-native"
done
matrix --study r24 --from-seals --workers 4 --output-directory "$PAPER_RUNS/r24-seals"
for cohort in Q E; do
    matrix --study r23 --native-cohort "$cohort" --workers 4 --output-directory "$PAPER_RUNS/r23-native"
done
matrix --study r23 --output-directory "$PAPER_RUNS/r23-service"
```

For **R24**, inspect the three native cohort reports and `r24-seals/r24.json`. On the two published 64-root evaluations, composed versus cached reuse served both requests on 62 versus 60 and 58 versus 57 roots. Prediction loss fell by approximately one third in each. The ordered test left additional service unresolved. Retain the separately interrupted 64-root assignment.

For **R23**, inspect both native cohort reports and `r23-service/r23.json`. The original qualification crossed on 7/8, opening its E32. The negative excursion covered 7,966/8,192 request pairs at evaluation. Both controls covered zero.

For a **new protected issue**, the reviewer supplies their own candidate-specific proposer, custody and independent checker records. R23 starts with eight new roots. At least six crossings open E32. R24 requires a new 32-root calibration before its 64-root prospective evaluation. The author reruns stopped both new issues before acquisition. [R23 issue procedure](../../programmes/foundations/emergent-structure/workflows/preparation-applicability/guide.md) · [R24 nomination, calibration and issue](../../programmes/foundations/emergent-structure/workflows/finite-response-law/guide.md)

### 13. R25 transfer across waveforms

Recompute the historical development screen and then acquire the published Wave 1 panel on current EL. The driver reconstructs the fixed lower law and pre-run exposure census from released operands. The waveform and bootstrap seeds are 1786243949 and 1896324717. [Waveform design and conditional confirmation](../../programmes/foundations/emergent-structure/records/matrix-waveform-preparation.md) · [Input reconstruction](../../examples/paper_reruns/r25_development_inputs.py)

```bash
matrix --study r25 --output-directory "$PAPER_RUNS/r25-historical"
for op in prepare run read; do
    base python examples/paper_reruns/r25_wave_development.py "$op" --workspace "$PAPER_RUNS/r25-development" --workers 4 \
        > "$PAPER_RUNS/reads/r25-$op.json"
done
```

Inspect `scientific_result` in `reads/r25-read.json`. The largest observed service gain over HOLD was 295/8,192 pairs on the historical 32 waveforms and 43/8,192 on the 32 disjoint waveforms. Both fell below the five-percentage-point development threshold. Confirmation therefore stayed closed on both allocations. In the dataset, `studies/13/waveform-analysis.json` identifies the historical waveform 019 coverage crossing. It accounts for 256 of the 295 additional covered pairs.

### 14. Commitment after a structural handoff

Read the historical operands first. Freeze the pilot and confirmation seed rosters before running the one-root capacity pilot. Bind the 128-root definition to the completed local pilot. The helper changes the seeds and the development-parent digest in the released design. [Handoff and commitment protocol](../../programmes/foundations/emergent-structure/records/matrix-handoff-entry.md) · [Allocation helper](../../examples/paper_reruns/r26_inputs.py)

```bash
matrix --study r26 --output-directory "$PAPER_RUNS/r26-historical"
defs="$PAPER_RUNS/definitions/r26"
pilot="$PAPER_RUNS/r26-development"
confirm="$PAPER_RUNS/r26-confirmation"
model() { base empirical-lawhood study matrix.model-free --project-root "$PWD" --maximum-parallel-tasks 4 "$@"; }
base python examples/paper_reruns/r26_inputs.py freeze --directory "$defs"
model --operation run --workspace "$pilot" --definition "$defs/development.json"
model --operation read --workspace "$pilot"
base python examples/paper_reruns/r26_inputs.py bind-parent --directory "$defs" --parent-workspace "$pilot"
model --operation confirm --workspace "$confirm" --definition "$defs/confirmation.json" --parent-workspace "$pilot"
model --operation read --workspace "$confirm"
```

Inspect `scratch/result.json` in each workspace. The confirmation has 514 operations on 128 paired roots. On joint-increasing preparations at T=2, causal versus fixed structural delivery was 97 versus 83 historically and 88 versus 85 on the 128 confirmation roots. The paired advantage remained unresolved. Neither clock yielded an observed physical entrant on that primary confirmation arm. Retain unresolved handoffs in the all-assignment bounds. Four futures share one entering root.

For the secondary preformed preparation at $T=2$, read the two clock rows from the same confirmation. The native result calls this preparation `baseline` and the causal clock `triggered`.

```bash
base python - "$confirm/scratch/result.json" <<'PY'
import json
import sys
from pathlib import Path

study = json.loads(Path(sys.argv[1]).read_bytes())["scientific_result"]
module = study["population_summaries"]["M7"]["result"]["modules"]["M7"]
cases = {row["case_id"]: row for row in module["entry_and_passage"]}
for clock in ("triggered", "fixed"):
    row = cases[f"high-temperature.baseline.{clock}"]
    slots = row["assigned_replica_slots"]
    bounds = row["target_service_per_original_assignment"]["completion_bounds"]
    counts = [round(rate * slots) for rate in bounds]
    print(clock, "entries", row["entered_roots"], "/", row["assigned_roots"],
          "future slots after entry", row["eligible_future_slots"],
          "target count bounds", counts, "of", slots, "assigned slots")
PY
```

The two rows give 127/128 and 35/128 entries. Both target count bounds are [48, 48] across 512 assigned future slots. The respective denominators after entry are 508 and 140. In the dataset, `studies/14/rerun.json` records the direct counts under `slots` for the same two case IDs. Compare `ENTERED` and `target_futures`.

### 15. R27 adaptive preparation

```bash
matrix --study r27 --output-directory "$PAPER_RUNS/r27"
```

Inspect `r27/r27.json`. The original experiment refitted a selector on 24 exposed roots. The selector and fixed policy served 5,966 and 5,963 of 6,144 request pairs. The result kept subsequent calibration and confirmation closed. [Released operands and reader](../../programmes/foundations/emergent-structure/workflows/preparation-and-reuse/guide.md)

### 16. Quake E15 participant C, lineage L05

Run both implementations on the recorded history. The ordinary replay imports the frozen participant. The second command loads the checkout's participant first and verifies its source path. [Replay and assertions](../reviewer/evidence/quake-e15/replay.py)

```bash
replay=paper/reviewer/evidence/quake-e15/replay.py
base python "$replay" > "$PAPER_RUNS/reads/e15-frozen.txt"
base python - "$replay" > "$PAPER_RUNS/reads/e15-current.txt" <<'PY'
import runpy, sys
from pathlib import Path
import empirical_lawhood.methods.practice_igus as participant
if Path(participant.__file__).resolve() != Path("src/empirical_lawhood/methods/practice_igus.py").resolve():
    raise RuntimeError("Selected participant is outside this checkout")
runpy.run_path(sys.argv[1], run_name="__main__")
PY
```

At C225 the retained C34 result selected `u5`. Withholding it selected `u0`. The observed C226 action delivered 130 ms and had a false receiver. The alternative continuation has no observed physical outcome.

## Keep the evidence

Keep the source commit, locked environment, issued definitions, workspace, readouts and any technical-loss records. Compare root counts and dispositions before comparing rounded numbers. Each historical-response workspace publishes its scientific products under `artifacts/<study>`. The recursive matrix readers return `scratch/result.json`. For model-free and classical matrix studies, a separate read verifies the retained products. Use the workflow's recovery operation on the original workspace after an interrupted recursive run. [Results and failures](../../docs/using/results-and-failures.md)
