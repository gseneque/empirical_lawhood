---
title: Selected-study evidence guide
lang: en-GB
---

Companion to [*The conditional structure of empirical lawhood*](https://doi.org/10.5281/zenodo.25075522), version 1.0.0. The [manuscript](manuscript.pdf#page=1){.online-copy} reports these 16 comparisons. The [Supplementary Information](supplementary-derivations.pdf#page=1){.online-copy} gives the assumptions and derivations. The [full historical evidence archive](evidence-archive-supplement.pdf#page=1){.online-copy} is the separately preserved 754-page original. Download all four PDFs into one directory to follow the file links offline.

## Find a comparison

| Question | Studies |
|:----------------------|:-------------------------------------------------------------|
| Which observations preserve the response? | [1 · Circuit reversal and memory](#study-01), [2 · Selective conductance pulse](#study-02), [3 · Building setpoint delivery](#study-03), [4 · Plasma pulse order](#study-04) |
| Which distinctions permit composition? | [5 · Connecting-edge test](#study-05), [6 · Local response propagation](#study-06), [7 · Three-time plasma closure](#study-07), [8 · Battery pulse order](#study-08), [9 · Coupling-contrast reanalysis](#study-09), [10 · Input-only and joint reductions](#study-10) |
| What supplies a condition for further use? | [11 · Forecasting predictor inputs](#study-11), [12 · Preparing a supported state](#study-12), [13 · Transfer across waveforms](#study-13), [14 · Handoff and later commitment](#study-14), [15 · Adaptive preparation choice](#study-15) |
| What supplies a condition for further inquiry? | [16 · Quake encounter and decision replay](#study-16) |

## How to read an entry

Each entry identifies the physical preparation, independent unit, producing revision, applicable uncertainty and outcome. Archive IDs lead to the original records. Read **SUPPORTED**, **UNSUPPORTED** and **UNEVALUABLE** against the named claim. Where a protocol returned **UNRESOLVED**, the corresponding claim is UNEVALUABLE under its decision rule. A cohort stopped before acquisition has no measured outcome.

An original-root reacquisition reruns the simulator on the published inputs. A disjoint panel tests recurrence on new preparations. Retained analyses and decision replays reuse the recorded observations. Requests, numerical views and futures within a root share that root. Report revisions can postdate execution. The [historical source bindings](#historical-bindings) identify five original reports.

Download the [companion dataset (DOI 10.5281/zenodo.25076274)](https://doi.org/10.5281/zenodo.25076274).

Extract `EL-1.0.0-reviewer-evidence.zip` and open `START-HERE.html`. Select a study by name to find the records cited below. The [16-study reproduction guide](https://github.com/gseneque/empirical_lawhood/blob/1.0.0/paper/v1.0.0/reproduce.md) gives the release checkout, inputs and commands. The ZIP includes an offline copy of the guide and records source revisions and SHA-256 digests in `provenance.json`.

## 1. Time reversal and voltage memory in a thermal circuit {#study-01 .guide-page}

**Archive ID** C0029–C0030 (claim records) · [Complete and precision panels][thermal-dissipation] · [C0029–C0030, archive p. 98](evidence-archive-supplement.pdf#page=98).

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** Complete panel. Three RC branches, 65,536 independent evaluation triplets. Equal and unequal grounded relaxation rates. | `3e1c2a9d8` | Lag-two covariance intervals: unequal [0.06935, 0.09003]; equal [−0.00945, 0.00257]. | SUPPORTED. Driven voltage preserved the path ratio. Grounded memory depended on the rates. |
| **Historical.** Precision panel. 1,048,576 new evaluation triplets; driven phase 0. | `7c26e4e50` | Estimate 0.26228 [0.23912, 0.28544]; equivalence margin ±0.025 about 0.250. | UNEVALUABLE for equivalence to 0.250. |
| **Disjoint full panel.** 65,536 independent held triplets. Compare the driven voltage with all three branches. | `856397da7` | Maximum absolute log-ratio difference $1.013\times10^{-13}$. Unequal-rate lag-two covariance 0.09033 [0.07999, 0.10067]. | SUPPORTED for path-ratio preservation and grounded memory on this panel. |
| **Disjoint precision panel.** 1,048,576 independent held triplets. | `856397da7` | Positive-phase rate 0.25173, 95% interval [0.22893, 0.27453]. Equivalence band [0.225, 0.275]. | SUPPORTED for positive-phase equivalence on the fresh panel. The published precision interval crossed the upper limit. |

The evidence folder is `studies/01/`. `driven-voltage.json` compares both path projections. `historical-precision.json` and `rerun-precision.json` give the two precision decisions.

## 2. Selective conductance pulse {#study-02 .guide-page}

**Archive ID** FTR-01 · [Pulse report and producer][thermal-response] · [C0032, archive p. 99](evidence-archive-supplement.pdf#page=99). The original C0032 source pointers name unrelated Quake records. The reviewed register identifies the pulse report as S1309.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** 1,024 independent histories. Double the first grounded conductance for 0.25 time units at rates 1 and 4. Withhold the earlier grounded sum. | `4f500041a812` | RMS discrepancy 0.0302223 model-voltage units; 97.5% interval [0.0287940, 0.0317940]. Margin 0.01. | SUPPORTED for loss against the two-observation target. All 1,024 histories were evaluable. |
| **Disjoint native panel.** 1,024 held circuit histories. Futures are paired within each history. | `856397da7` | RMS 0.03177 model-voltage units, 97.5% interval [0.03027, 0.03342]. Margin 0.01. | SUPPORTED for loss against the two-observation target. Equal-rate, unchanged-conductance and additive controls each had zero excess RMS loss. |

The evidence folder is `studies/02/`. `historical.json` and `rerun.json` give the pulse and control measurements.

## 3. Delivery of a requested building setpoint change {#study-03 .guide-page}

**Archive ID** BOPTEST P3A11 · [S0430, archive p. 629](evidence-archive-supplement.pdf#page=629). The two branches share a preparation.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** 24 retained building preparations, requested −1 and +1 K changes and the recorded heating setpoint. | `2c9c7faac0a7` (post-hoc analysis) | 48/48 branch contrasts had zero measured/requested RMS ratio. Eight contrasts on seven preparations exceeded 0.01 K comfort displacement; maximum 0.542 K. | SUPPORTED for the recorded setpoint/receiver distinction. Other actuator channels were unobserved. |
| **Retained reanalysis.** Both requested directions on all 24 original preparations. | `800199389` | All 48 recorded setpoint contrasts were zero. Eight directions on seven preparations exceeded 0.01 K in comfort displacement. Maximum 0.542014 K. | SUPPORTED for the distinction between the recorded setpoint and the comfort receiver. |

The evidence folder is `studies/03/`. `directions.json` gives the paired observations. `comparison.json` compares all 48 rows with the original reduction.

## 4. Order of pulses at two plasma ports {#study-04}

**Archive ID** Gym-TORAX X5 · [S0370, archive p. 620](evidence-archive-supplement.pdf#page=620), under *Composition*. The design revision is `26b65d9d`; S0370 records the implementation used in the terminal execution chain.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** 12 held plasma preparations, both pulse orders, early/late single pulses and a no-action reference, read at 10 s. | `ae022bfa6bd9` (frozen implementation) | 36 nested order differences ranged from 0.00003773 to 0.00010529. The numerical floor was approximately 0.0083197. | UNEVALUABLE for nontrivial commutativity at this resolution. |
| **Disjoint native panel.** 12 development and 12 held plasma cells. Three port pairs per held cell. | `800199389` | Maximum order difference 0.000105303. Zero of 36 order differences and zero of 72 single pulses exceeded 0.00831974457. | UNEVALUABLE for nontrivial commutativity. Both orders delivered matched doses on every held comparison. |

The evidence folder is `studies/04/`. `historical.json` and `rerun.json` give the two panels. `floor-and-singles.json` records the resolution controls.

## 5. Connecting-edge test in coupled graph modules {#study-05 .guide-page}

**Archive ID** RF7 · [S0364, archive p. 619](evidence-archive-supplement.pdf#page=619). [C0437](evidence-archive-supplement.pdf#page=254) covers a wider group of maps.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** Eight held graphs. Join two fitted modules with the connecting edge omitted or measured. | icf-yolo `05c82a1afe61` | Omitted edge: mean maximum error 0.01656, 95% bootstrap interval [0.01594, 0.01725], bound $2.73 \times 10^{-9}$. Measured edge: mean 0.000654, bound 0.02275. | All eight graphs exceeded the omitted-edge bound (UNSUPPORTED) and met the measured-edge bound (SUPPORTED). |
| **Disjoint native panel.** Eight development and eight held graphs. Five challenge words per held graph. | `856397da7` | Mean maximum errors (95% graph bootstrap) were 0.02184 [0.01829, 0.02539] with the edge omitted and 0.0006423 [0.0005374, 0.0007739] with it measured. | UNSUPPORTED for the omitted-edge bound ($2.73\times10^{-9}$) on 8/8. SUPPORTED for the measured-edge bound (0.0217424) on 8/8. |

In `studies/05/`, `historical-and-rerun.json` compares panels and `held-result.json` gives the fresh measurements.

## 6. Propagation of building and plasma responses {#study-06}

**Archive ID** P3A10 · [S0430, archive p. 629](evidence-archive-supplement.pdf#page=629). The closure calculation uses the linear parts of the maps.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** Original building and plasma panels. Compare fitted propagation with persistence. | `2c9c7faac0a7` (post-hoc analysis) | Median closure residuals 0.02538 (BOPTEST) and 0.1111 (Gym-TORAX). Prediction improved on 6/22 and 12/12 preparations, respectively. | SUPPORTED for the panel contrast. Uniform building improvement was UNSUPPORTED. |
| **Retained refit.** 24 assigned buildings and 12 plasma preparations. Two buildings lacked valid triples. | `800199389` | All 34 eligible rows matched. Median residuals were 0.025379 and 0.111131. | SUPPORTED on 6/22 eligible buildings and 12/12 plasma cells. Two building outcomes are UNEVALUABLE. |

In `studies/06/`, `held-rows.json` gives the assignments and `comparison.json` the original-row check.

## 7. Temporal closure at three plasma observation times {#study-07 .guide-page}

**Archive ID** Gym-TORAX RA5 · [S0259, archive p. 604](evidence-archive-supplement.pdf#page=604). [C0297](evidence-archive-supplement.pdf#page=188) indexes the broader nomination.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** 16 development and 12 held physical cells. Three observation times, both affine terms, original four-cell refinement subset. | `0ce19a19d51e` | Three-time closure RMSE 0.000184918 against 0.0213090. Equal-lag Frobenius discrepancy 1.33110 against 0.35. | SUPPORTED for three-time affine closure; UNSUPPORTED for equal-lag stationarity. |
| **Exact cells.** 16 development and 12 held plasma cells. Four development cells also supplied refinement checks. | `800199389` | Closure RMSE 0.000184918 against 0.0213090. Equal-duration map distance 1.33110 against 0.35. | SUPPORTED for closure. UNSUPPORTED for equal-duration stationarity. |
| **Disjoint cells.** 16 development and 12 held cells under the same three clocks. | `800199389` | Closure RMSE 0.000277214 against 0.0213051. Equal-duration map distance 1.25025 against 0.35. | SUPPORTED for closure. UNSUPPORTED for stationarity on the fresh panel. |

The evidence folder is `studies/07/`. `exact.json` and `disjoint.json` give the two panels. Their fitted maps are in `exact-fits.json` and `disjoint-fits.json`.

## 8. Order of current and temperature pulses in a battery {#study-08 .guide-page}

**Archive ID** PyBaMM v8 · [S0454, archive p. 632](evidence-archive-supplement.pdf#page=632), PyBaMM order results. [C0346](evidence-archive-supplement.pdf#page=203) concerns restart agreement.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** Eight development and 18 primary held preparations. Reverse current and ambient-temperature pulses in each numerical view. Measure sample-mean discharge capacity and maximum cell temperature over $300<t\leq600$ s of each 900 s episode. | icf-yolo `0872aa23326c` (simulation and analysis). | Cohort-mean capacity contrast 0 A·h in both views. Temperature contrasts −0.006457 and −0.006873 K. The two numerical views are paired. | SUPPORTED for receiver-dependent order sensitivity on this panel. |
| **Exact cells.** 18 original held preparations. The two solver views are paired. | `800199389` | Mean capacity contrasts 0 and 0 A·h. Mean temperature contrasts −0.00645705 and −0.00687292 K (coarse, refined). | SUPPORTED for negative temperature contrasts in 18/18 cells in each view. All 72 cell-by-view receiver contrasts matched the archive. |
| **Disjoint cells.** 18 held preparations. Both panels completed all 504 assigned primary episodes. | `800199389` | Mean capacity contrasts $+5.56\times10^{-18}$ and $-2.22\times10^{-17}$ A·h. Mean temperature contrasts −0.00646695 and −0.00688294 K. | SUPPORTED for negative temperature contrasts in 18/18 cells in each view. Individual capacity contrasts had magnitude at most $2\times10^{-16}$ A·h across both panels. |

The means use all 18 assigned cells. Both orders passed the non-target checks on 18/18 cells in each coarse panel. In the refined view, a strict all-clock lower limit of zero on discharge capacity left 11/18 exact and 6/18 fresh cells passing both orders. Temperature contrasts were negative on all 11 and all six, respectively.

The evidence folder is `studies/08/`. `exact.json` and `disjoint.json` give the receiver contrasts. `non-target-gates.json` gives the gate-conditioned subsets.

## 9. Coupling-contrast reanalysis after a model update {#study-09 .guide-page}

**Archive ID** SCI01 · [Matched accounting][sci01-accounting] · [6 November matched comparison][sci01-extract] · [C0039–C0040, archive p. 101](evidence-archive-supplement.pdf#page=101).

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** Retained six-matrix origins, coupling 2 versus 0.5. Update at tick 32, compare both endpoints and their signed difference at tick 64. | Modified EL bases `a4f155d3a9b3` (acquisition), `ea10c3ce0517` (refresh), `c53b841c77cb` (matched analysis). File hashes identify the executed code. | 16/64 assigned pairs in four independent groups. Of 256 nested reduced-model cells, 16 were numerically unevaluable. | SUPPORTED for the counterexample. The contrast worsened in 237/240 evaluable cells, including 197 where both endpoints improved. |
| **Retained reanalysis.** Same four usable origin groups of 16 assigned, with 16 of 64 parameter pairs available. | `800199389` | All 1,024 matched rows reproduced. At tick 64 the input-only update gave 197/240 eligible reversals, in 4/4 groups. Full update 0/256. | SUPPORTED for the signed-error counterexample. The 48 unavailable pairs supplied no new origins or measurements. |

The evidence folder is `studies/09/`. `matched-operands.json.gz` contains the signed errors and masks. `matched-results.json` gives the assignment and reversal counts.

## 10. Comparison of input-only and joint input–receiver reductions {#study-10 .guide-page}

**Archive ID** production-02 (acquisition run) · [Root-level census][november-census] · [successor assessment][successor-assessment] · [archive p. 106](evidence-archive-supplement.pdf#page=106). Both historical comparisons share their 80 roots. The production-02 snapshot records code-source SHA-256 `2587dda207502402755fddae38ae7c7c6db9a5ba7b5c8d97905eb6f5da986848`.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** 80 independent roots. Compare input-only, joint input–receiver and full representations on matched cells. | Working-tree base `7f7016182bad`, modified checkout. | At least one reversal on 80/80 roots with input only, versus 0/80 for joint and full. Input-only and joint position ranks were 24 and 48. | SUPPORTED for the observed reversal contrast. The rank difference limits attribution. |
| **Historical.** Same 80 roots. Score native-Hessian resolvent errors against the residual bounds. | Same native source. Historical reanalysis controller `ae40dd01a27a`. | Errors 0.001628–0.110023; bounds 0.131207–4.819403. The Hessian lacked positive definiteness on 67/80 snapshots. | SUPPORTED for containment on all 80 roots. The Gaussian-compliance route was inapplicable on 67. |
| **Archived census check.** Sum the published per-root counts, on the same 80 roots. | RC3 census `ef165bb1e` | 20,486 reversals in 81,920 evaluable input-only cells. Joint and full each had zero in 81,920. | SUPPORTED for the archived counts. All 80 roots had an input-only reversal. |
| **Archived bound check.** Compare each saved resolvent error with its saved bound. | Same RC3 census | 80/80 recorded errors within bounds. Both November endpoints share these roots. | SUPPORTED for containment on the historical measurements. Current full-production reproduction is UNEVALUABLE. |

The author reruns omitted full November production because of its storage footprint. The reviewer procedure generates 32 training, 32 calibration and 80 held roots from the published definition.

The evidence folder is `studies/10/`. `november-synthesis.json` contains the per-root census and bounds. `classical-successor-assessment.txt` describes eligibility and the rank comparison.

## 11. Forecasting the inputs to a fixed predictor {#study-11 .guide-page}

**Archive ID** R24 · [Root records][r24-roots] · [comparisons and revisions][preparation-results] · [C0035, archive p. 100](evidence-archive-supplement.pdf#page=100). The original 32-root calibration used EL `dbad93dca5b3`. Loss intervals below are paired whole-root 90% intervals for composed minus cached loss.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** First allocation: 64 assigned roots, 16 prefixes started, no completed receipts. | Separate interrupted allocation. Its execution revision is unverified. | 16 prefixes started, 48 unopened. No completed service or risk measurement. | UNEVALUABLE for service and risk. |
| **Historical.** Continued cohort: import the sealed forecasts and choices on 64 roots, then acquire the unopened futures. | `cb9686158` (parents); `04efc8b77360` (continuation) | Loss difference [−0.013878, −0.005852]. Both requests served on 62/64 versus 60/64 cached. | SUPPORTED for lower loss. Additional service gain UNEVALUABLE. |
| **Historical.** Second published cohort, 64 separately allocated roots, two requests per root; same fixed law. | `bf20f4db28ef` | Loss difference [−0.011482, −0.004861]. Both requests served on 58/64 versus 57/64 cached. | SUPPORTED for lower loss. Additional service gain UNEVALUABLE. |
| **Original-root native reacquisition.** 32 calibration roots, 64 continued evaluation roots and 64 in the second published cohort. | `1e2973aa4` | All 160 roots matched their native records in both numerical views. | SUPPORTED for reproduction of the measured panels. |
| **Retained choices.** Reconstruct the original choices and reveals on the two published 64-root evaluations. | `1e2973aa4` | Loss reductions 33.79% and 32.60%. Composed versus cached joint service 62 versus 60 and 58 versus 57. Ordered $p=0.25$ and $0.50$. | SUPPORTED for lower loss. Additional two-request service remained unresolved (UNEVALUABLE). |
| **Separate prospective calibration.** 32 proposed roots, with 64 further evaluation roots reserved. | `1e2973aa4` (candidate) | 0/32 acquired. Evaluation stayed unopened. | UNEVALUABLE for fresh prediction and service. Issue stopped at the candidate-specific handoff. |

The evidence folder is `studies/11/`. `calibration.json`, `retained.json` and `disjoint.json` give the original-root reacquisitions. `sealed-results.json` gives the loss and service comparisons. `prospective-stop.json` records the separate issue.

## 12. Physically preparing a state within the predictor’s supported domain {#study-12 .guide-page}

**Archive ID** R23 · [Preparation comparisons][preparation-results] · [evaluation operands][r23-operands] · [C0034, archive p. 100](evidence-archive-supplement.pdf#page=100).

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** D016 waveform; hold, negative and positive schedules on matched prefixes. Eight qualification and 32 independent evaluation roots; 256 request pairs per evaluation root. | EL `7023200eb47e` (completed qualification and evaluation). | Negative minus hold covered service: 97.24 percentage points (paired whole-root 95% interval 96.89–97.58). Zero false-admission roots; one-sided 95% upper bound 8.94%. | SUPPORTED for prospective applicability: 32/32 roots passed all checks under the negative schedule, 0/32 under each control. Feasible actions existed after reveal in all arms. |
| **Original-root native reacquisition.** Eight qualification and 32 evaluation roots under D016. | `856397da7` | 40/40 native panel hashes matched. The specified crossing occurred on 7/8 qualification roots (six required) and 29/32 evaluation roots. | SUPPORTED for numerical reproduction on the original assignments. |
| **Retained service.** Same 32 roots, 256 request pairs per root and schedule. | `856397da7` | Negative, hold and positive covered 7,966, 0 and 0 of 8,192 pairs. The post-reveal menu contained feasible actions for 8,192 pairs in each arm. | SUPPORTED for applicability of the fixed predictor. The separate tighter numerical-discrepancy envelope retained 29 roots and 7,219 covered pairs. |
| **Separate prospective qualification.** Eight proposed roots with the same nominal waveform. | `856397da7` (candidate) | 0/8 acquired. The conditional 32-root evaluation stayed unopened. | UNEVALUABLE for recurrence on fresh roots. Issue stopped at the candidate-specific handoff. |

The interrupted first historical qualification acquired eight prefixes and no assay. It supplied no crossing count.

The evidence folder is `studies/12/`. `Q.json` and `E.json` give the matched native panels. `service.json` gives the original allocations, crossings and service controls. `prospective-stop.json` records the separate issue.

## 13. Transfer across bath waveforms {#study-13 .guide-page}

**Archive ID** R25 · [Waveform operands][r25-operands] · [development result][preparation-results] · [C0036, archive p. 100](evidence-archive-supplement.pdf#page=100).

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** 32 development waveforms. Choose the best schedule after observing a waveform’s outcomes and compare with unchanged evolution; 8,192 nested request pairs. | Clean source snapshot `2369c6236460`, bound to the retained closeout. | Mean gain 3.60 percentage points (whole-waveform 95% interval 0.35–9.91); five-point development entry rule. | UNSUPPORTED for crossing the development gate. Held confirmation stayed unopened; its outcome is UNEVALUABLE. |
| **Disjoint native screen.** 32 waveforms, 256 paired requests per waveform. | `856397da7` | Best observed schedule minus hold 0.5249 percentage points [0.3540, 0.7202], 95% whole-waveform interval. Gain 43/8,192 pairs. | UNSUPPORTED for the five-point entry rule. The 128-waveform confirmation stayed unopened (UNEVALUABLE). |
| **Retained screen.** Original 32 waveforms. The negative excursion attained or tied the best schedule on every waveform in both screens. | `856397da7` | Historical gain 295/8,192 pairs. On waveform 019 all schedules delivered 256 pairs. Only the negative excursion passed interval coverage. | SUPPORTED for the source of 256 additional covered pairs. The other 39 historical and all 43 fresh gains arose on jointly valid schedules. |
| **Known-waveform replay.** Reacquire historical 019 from the public inputs. | `856397da7` | 46,992 native intervals. Handoff, response and preparation-work arrays matched exactly. | SUPPORTED for numerical reproduction of this realisation. It adds zero independent waveforms. |

The evidence folder is `studies/13/`. `historical.json` and `development.json` give the screens. `waveform-analysis.json` gives the per-waveform counts, individual requests and the 019 replay.

## 14. Commitment after a structural handoff {#study-14 .guide-page}

**Archive ID** R26 · [Handoff operands][r26-operands] · [separate M1 and M7 endpoints][r23-r27]. [C0037, archive p. 101](evidence-archive-supplement.pdf#page=101) gives M1 counts under an M7 label. The reviewed register indexes M7 as C1125.

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** M1 on 128 paired roots. Compare structural delivery under causal and fixed clocks. | Clean source snapshot `7aae07c03170`, bound to the retained closeout. | 97/128 versus 83/128; 24 gains and ten losses. Net 10.94 percentage points; simultaneous paired interval [−23.02, 44.89]. | UNEVALUABLE for the joint decision on structural service. |
| **Historical.** M7 on the same roots at T = 2 under joint-increasing preparation. Four nested futures per observed entrant. | Same source snapshot `7aae07c03170`. | Fixed: zero entries; causal: one entrant, four competing exits and 28 unresolved handoffs. Simultaneous target-service interval [−42.18, 64.06] percentage points. | UNEVALUABLE for subsequent commitment; no root entered under both primary policies. |
| **Native confirmation, primary.** One development root, then 128 separate formation roots. Both clocks use the same roots at $T=2$. | `1e2973aa4` | Causal versus fixed structural delivery 88/128 versus 85/128. Paired difference +2.34 percentage points, simultaneous interval [−31.61, 36.30]. | UNEVALUABLE for the joint structural-service decision (UNRESOLVED). |
| **Physical entry and target commitment, primary.** Same 128 assignments. Four futures per entrant. | `1e2973aa4` | Zero observed entries under either clock. Causal entry was unresolved on 39 roots. Simultaneous target-service difference [−42.18, 72.65] percentage points. | UNEVALUABLE for the primary commitment effect (UNRESOLVED). All 128 assignments enter the bound. |
| **Preformed preparation, secondary.** Same 128 roots at $T=2$. Causal and fixed timing each delivered structure on 128/128. | `1e2973aa4` | Entry 127/128 versus 35/128. Each clock gave 48 target commitments per 512 assigned future slots. Conditional on entry, 48/508 versus 48/140. | SUPPORTED for the observed entry difference on this cohort. The historical preformed arms gave 126 versus 36 entries and 58 versus 50 target commitments. |

**Simultaneous bounds.** Of the programme error allowance of 0.05, [structural service](https://github.com/gseneque/empirical_lawhood/blob/1.0.0/src/empirical_lawhood/domains/matrix/model_free/structural_service_design.py) used 0.01 and [commitment](https://github.com/gseneque/empirical_lawhood/blob/1.0.0/src/empirical_lawhood/domains/matrix/model_free/receiver_equilibrium_events.py) used 0.011 across 243 comparisons ($\alpha_{\mathrm{cell}}=0.011/243$). Paired-root Hoeffding bounds retained worst-case completions for unresolved entries.

The evidence folder is `studies/14/`. `historical.json` and `rerun.json` give all assignments, clock-specific entries, nested futures, missing entries and simultaneous bounds.

## 15. Adaptive choice among preparation schedules {#study-15 .guide-page}

**Archive ID** R27 · [Selector operands][r27-operands] · [screen and entry rules][preparation-results] · [C0038, archive p. 101](evidence-archive-supplement.pdf#page=101).

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** 24 exposed development roots in four outer folds, nine schedules. Compare adaptive choice with the training-selected fixed policy. | icf-yolo `a63e872c85cc` (screen), EL `6daa8ac012f6` (report). | Hold already adequate on 23/24. No schedule rescued the remaining root. Three additional successes in 6,144 pairs; gain 0.048828125 percentage points against five. | UNSUPPORTED for entering confirmation. Conditional calibration and confirmation stayed unopened. |
| **Retained selector refit.** 24 original development roots, nine schedules, four outer folds. | `856397da7` | Selector and fixed policy served 5,966 and 5,963 of 6,144 pairs. All three extra pairs came from one root. Mean gain 0.04883 percentage points. | UNSUPPORTED for entry to confirmation. Full-menu adequacy held under continued evolution on 23/24 roots. No schedule rescued the remaining root. |

The evidence folder is `studies/15/`. `refit.json` gives all 24 held-fold choices and joint-service counts.

## 16. Quake encounter and decision replay {#study-16 .guide-page}

**Archive ID** E15 (encounter), L05 (lineage), C (participant) · [Encounter table][e15-table] · [frozen replay][e15-replay] · [release binding][e15-binding] · [C0799, archive p. 412](evidence-archive-supplement.pdf#page=412).

| Record and preparation | Producing revision | Uncertainty or bound | Outcome |
|:-----------------------------------------------|:---------------------|:----------------------------------|:---------------------------------|
| **Historical.** Decision replay in E15, lineage L05, participant C. Withhold the decision-34 height-test result from the same decision-225 prefix. | `62fca0167f78` (working-tree base; acquisition files bound separately) | One continuing history. The altered choice was not propagated; no alternative physical outcome was measured. | SUPPORTED for dependence of the choice: the selected sidestep became a turn in frozen replay. |
| **Historical.** Observed continuation of the same encounter. The sidestep delivered the height condition for the decision-226 test. | Same working-tree base and bound acquisition files. | One recorded delivery of a 130 ms turn. Decision events share their lineage. | SUPPORTED for delivery of the next test. Its predicted heading change was UNSUPPORTED. |
| **Decision replay.** Frozen and current participants received the same recorded prefix of one encounter. | `856397da7` | Both selected the sidestep at decision 225 with the decision-34 result present. Both selected a turn when that result was withheld. | SUPPORTED for dependence of this choice on the retained result. |
| **Observed continuation.** Audit decision 226 on that same realised history. | `856397da7` | The sidestep supplied the height condition. The subsequent 130 ms turn was delivered at the requested dose. | SUPPORTED for test delivery. The predicted heading change was UNSUPPORTED. The alternative continuation was unobserved. |

The evidence folder is `studies/16/`. `frozen.txt` and `current.txt` record the replays. `encounter.json` identifies the realised continuation.

## Historical source bindings {#historical-bindings .guide-page}

The original archive contains 1,124 indexed claim rows and six dated indexes from July through December 2026. The separate reviewed register in the source edition contains 1,125 rows. Its additional row records the previously reported R26 M7 outcome. Corrections to the FTR-01, R26 and E15 source pointers are reflected in the study entries. The archived page numbers refer to the original PDF.

The [companion dataset](https://doi.org/10.5281/zenodo.25076274) includes all five reports under `history/icf-yolo/`. The study index in `START-HERE.html` links each study to its original report. The revisions and SHA-256 digests below identify the archived report files. Each study entry gives the evidence for its execution revision.

**S0370** · `docs/results/gym-torax-mesoscopic-response-v1.md`\
Report revision `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`\
SHA-256 `535e5a0383ce12aac832a3f93ddf3b34dce34e6cf05e1a753ac72dd547313d68`

**S0430** · `docs/results/cross-substrate-supplementary-posthoc-v1.md`\
Report revision `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`\
SHA-256 `5811552307961d1430b724fe1cc84c57c5d78bb371b1dc58ee83c333df32fca1`

**S0364** · `docs/results/response-formalization-and-topological-substrate-tranche-v1.md`\
Report revision `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`\
SHA-256 `88a13ac06b293eb434b63652f4f9b0ae00f3759845bf2fc1c5b6dfb9365448a2`

**S0259** · `docs/results/gym-torax-response-algebra-v1.md`\
Report revision `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`\
SHA-256 `52f6fb6ca78428369b60613454f88c02011f2c8fc533f2bd98f17d16370e5fff`

**S0454** · `docs/results/staged-gym-torax-multiaxis-pybamm-boptest-successor-v8-closeout-v1.md`\
Report revision `70ad6708799f0e8070526ef15c1da4870e080238`\
SHA-256 `dc420fa0fb5badafc60b89847bba86f51c3671144b37205a78777f37eff81ac7`

[thermal-dissipation]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/measurement-and-response/records/thermal-rc-dissipation.md
[thermal-response]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/measurement-and-response/records/thermal-rc-response.md
[sci01-accounting]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/matrix-sci01-matched-accounting-v1.md
[november-census]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/november-synthesis.json
[successor-assessment]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/classical-successor-assessment.txt
[preparation-results]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/preparation-and-reuse-results.md
[r23-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r23.json
[r25-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r25.json
[r26-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r26.json
[r27-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r27.json
[r23-r27]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/r23-r27-scientific-results.txt
[e15-table]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/tables/successor-test-record.json
[sci01-extract]: https://empiricallawhood.org/how-the-method-developed/comparing-prediction-errors/
[r24-roots]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/preparation-and-reuse-r24-roots.md
[e15-replay]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/quake-e15/replay.py
[e15-binding]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/quake-e15/release-binding.json
