# Evidence sources and corrections

These notes identify the sources for the 16 paper studies and document corrections to the historical register. The [selected-study guide](supplement.md) pairs each original result with the corresponding acquisition, reanalysis or replay. The corrections below refer to the original records.

[Manuscript](manuscript.md) · [Rerun scope](rc3-rerun-scope.md) · [Reviewed evidence register](support/evidence-register.json) · [Original register](support/evidence-register-original.json) · [Unchanged archive PDF](support/evidence-archive-supplement.pdf)

## The shared conditional structure

A response description preserves some physically relevant distinctions and can lose others. A composition requires the physical or informational interface that makes its next operation meaningful. A preparation can supply a condition that was missing at the time of inquiry or action. These relationships can be investigated in the observer as well as in the process observed.

The experiments have different targets, but they test parts of this same structure:

| Experiment | Condition or distinction at issue | Operation that investigates or supplies it |
| --- | --- | --- |
| Thermal RC and FTR-01 | The hidden branch split relevant to a selective conductance pulse; distinct from the information required for the specified time-direction statistic | Disclose or omit a prior sum; change branch rates and action class; retain the conditional state in a filter |
| Action-channel and finite-word studies | Delivered action, timing, numerical resolution and receiver-specific order effects | Compare requested and recorded channels; use matched single pulses, orders, clocks and numerical views |
| RF7 | The interface between accurate local module descriptions | Omit or measure the connecting-edge contribution |
| SCI01 and joint response calculus | Signed endpoint alignment and input–receiver cross information | Compare endpoint and contrast errors; retain the joint transfer and test its residual bound |
| R24 | Handoff measurements unavailable at the decision time | Forecast those measurements and qualify their use by the downstream law |
| R23 | A preparation inside the empirically supported domain of an unchanged law | Apply a physical constructor, then independently assess the same law |
| R25–R27 | Population transfer, later commitment and recoverable preparation headroom | Keep those downstream claims separate and test their own conditions |
| E15 | A retained empirical result and a bodily condition required for another test | Remove the result in replay; trace the selected and realised preparation into the subsequent test |

This is a structural claim about conditional relations. It does not require the investigated systems to belong to a common natural kind. Nor do the cases constitute repeated measurements of one universal effect size. Their common structure is tested through different interventions and receivers.

## E15: the observer participates in the same structure

The [pinned encounter table](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/tables/successor-test-record.json), the [replay source](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/quake-e15/replay.py) and the archive's [C0799 entry](support/evidence-archive-supplement.pdf#page=412) identify distinct parts of the realised chain. A local byte-verified copy of the encounter table is included in [support/selected-records](support/selected-records/successor-test-record.json).

1. At decision 34, participant C tests a prediction of gaining height; the recorded height gate is zero.
2. That result is retained. At decision 225, the original choice cites the earlier test.
3. Removing only that retained repair in frozen replay changes the selected action from `u5` to `u0`.
4. In the actual continuation, `u5` supplies the height condition: the recorded gate after the preparation is one.
5. At decision 226, the next action `u2` is delivered for 130 ms, the dose matches, and the heading receiver is false.

The manuscript identifies these actions as the sidestep, alternative turn and subsequent heading test. The replay source separately checks the founder-letter substitution, whose first motor divergence occurs at decision 40. That intervention is not the same as withholding C34's result at C225.

The constructive conclusion is that an empirical result can enter the selection and physical production of the conditions for another empirical test. The subsequent prediction's failure is an acquired result, not a failure to have produced the test. This makes E15 part of the main argument about conditions of inquiry.

The replay establishes a selection dependency, while the actual trajectory establishes the delivered preparation and test. It does not provide a measured physical continuation for the replay-selected alternative. Thus the constructive existence claim is distinct from a comparative claim that retaining this record reliably increases the frequency, accuracy or cumulative productivity of inquiry. That latter claim requires its own assigned comparisons.

## Corrections to the supplied register and archive

The original archive and original JSON register are preserved byte for byte. The reviewed register contains a `review_2026_12_09` object with the original file hashes, every changed field and its previous value, and the new source and claim rows. These corrections change interpretation or source binding; they add no experimental observations.

### 1. FTR-01 source pointers and the object of the comparison

In the original register, C0032 cites S0029 and S0037. Those source entries identify `programmes/interactive/quake/experimental-inheritance.md` and `experimental-inheritance-sources.json`. They are not the thermal circuit report. The same incorrect association appears in the archive's November index on [page 72](support/evidence-archive-supplement.pdf#page=72) and the FTR-01 row on [page 99](support/evidence-archive-supplement.pdf#page=99).

The reviewed C0032 instead cites new source rows S1309 and S1310: the pinned thermal response and dissipation reports. Its claim now specifies that an earlier observation changes the **predicted selective-pulse response against the common two-sample conditional target**. Its system description now identifies all three branches, of which two are grounded. No numerical result was altered.

The response report explicitly states that the best present-only forecast is exact for its own conditional target. The common two-sample target, not an assertion that the present forecast is internally wrong, establishes the reported loss of 0.0302223 model-voltage units RMS. The extra loss is zero in the equal-rate, unchanged-conductance and additive-input controls.

C0029 and C0030 had the correct path and correlation JSON sources, S0034 and S0035, but also cited the unrelated S0029. Their auxiliary pointer is replaced by S1310. An additional S0029 association occurs in C0031, the marked-event study outside this selected 16-study scope; it is flagged in the review metadata rather than silently repaired without reviewing its proper source.

### 2. R26 structural service and later commitment

The archive's [C0037 row on page 101](support/evidence-archive-supplement.pdf#page=101) labels the receiver as later commitment but supplies the M1 structural-service counts. The pinned [R23–R27 scientific readout](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/r23-r27-scientific-results.txt) separates the endpoints explicitly:

| Primary T=2 joint-increasing comparison | Recorded result | What it measures |
| --- | --- | --- |
| M1 | Causal 97/128 versus fixed 83/128; 24 gains, 10 losses, 73 both and 21 neither; net 10.94 percentage points, simultaneous interval −23.02 to +44.89 | Structural survival and a signed impulse at the handoff; joint decision unresolved |
| M7 | Fixed clock: zero physical entrants. Causal clock: one observed entrant whose four futures all reach the competing exit; 28 other causal handoffs unresolved | Physical entry and later target commitment with zero probe force; commitment effect unresolved |

For M7, the original all-assignment causal-minus-fixed target-service range is 0 to +21.875 percentage points, with simultaneous interval −42.18 to +64.06 against a ±10-point budget. The unresolved handoffs cannot be treated as observed physical failures. Four futures per entry are nested within the independent root.

The reviewed C0037 retains the M1 counts and unresolved disposition under an explicit structural-service receiver. New C1125 records the existing M7 result separately. This increases the number of claim rows from 1,124 to 1,125; it does not add an experiment, allocation or independent root.

### 3. E15 source completion

C0799 originally identifies the series seal, replay source and release binding. The reviewed row adds S1312, the pinned encounter table that records the C225 height gate and the delivered C226 test. A review note distinguishes the founder-letter substitution from the later result-omission intervention and the actual continuation. The original numerical or experimental claims are unchanged.

## Selected study source map

All release links below are pinned to RC3 commit `ef165bb1e735d393ecde6ed892c7304bbc414714`. A released copy is not automatically the revision that produced the experiment. Source records for the historical `icf-yolo` material identify repository paths and archival revisions, but no public repository owner was assumed. The five historical reports were subsequently recovered and matched to their recorded SHA-256 digests. The [companion dataset](https://doi.org/10.5281/zenodo.25076274) indexes those copies in `index/studies.json`. The [selected-study evidence guide](supplement.md) identifies the reports and the results obtained from the current code.

| Scope no. | Comparison | Source pointer and archive location | Review finding and provenance |
| ---: | --- | --- | --- |
| 1 | Thermal RC dissipation and memory | C0029–C0030, S0034–S0035; archive p. 98; added S1310 [report][thermal-dissipation] | Correct JSON paths; unrelated auxiliary S0029 replaced. Report distinguishes complete-panel producer `3e1c2a9d8` from precision-panel producer `7c26e4e50` and the later RC3 released copy. |
| 2 | FTR-01 pulse | C0032, archive p. 99; added S1309 [report][thermal-response] | Original S0029/S0037 point to Quake. Correct report fetched; producer `4f500041a8122d041ddb43700faffd555e8a1136` is stated in the report. |
| 3 | BOPTEST P3A11 | S0430, `docs/results/cross-substrate-supplementary-posthoc-v1.md`; archive source index p. 629 | ID resolves to the intended report path. Archived report revision `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`; original numerical subsection not independently retrieved. C0479 on p. 269 indexes another claim from the same report, not every P3A11 statistic. |
| 4 | Gym-TORAX X5 | S0370, `docs/results/gym-torax-mesoscopic-response-v1.md`; archive pp. 195–201 and source index p. 620 | Correct report-path mapping. X5 protocol revision `26b65d9d` is identified by the supplied manuscript; source archival revision is `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`. These are different provenance roles. |
| 5 | RF7 graph interface | C0437, S0364, `docs/results/response-formalization-and-topological-substrate-tranche-v1.md`; archive p. 254 and source index p. 619 | Correct report-path mapping. The draft identifies RF7 revision `05c82a1a`; the register binds the later archived report at `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`. The register's broad claim concerns four proposed maps, not solely the interface-error statistic. |
| 6 | P3A10 propagators | S0430, same report as item 3 | Correct report-path mapping; retained post-hoc analysis. Its linear-map closure statistics must be distinguished from the fresh full-affine RA5 comparison. |
| 7 | RA5 three-clock composition | S0259, `docs/results/gym-torax-response-algebra-v1.md`; archive p. 188 and source index p. 604 | Correct report-path mapping. C0297's broad response-algebra hypothesis is unsupported; that programme disposition does not replace the separate closure and stationarity comparisons. Source archival revision is `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`. |
| 8 | PyBaMM v8 action words | S0454, `docs/results/staged-gym-torax-multiaxis-pybamm-boptest-successor-v8-closeout-v1.md`; archive p. 203 and source index p. 632 | Correct v8 report-path mapping at `70ad6708799f0e8070526ef15c1da4870e080238`. C0346 indexes restart agreement; the particular capacity/temperature order contrasts require their own source subsection. No numerical reanalysis was performed here. |
| 9 | SCI01 matched refresh | C0039–C0040, S0044–S0045; archive p. 101; [retained protocol][sci01-protocol], [accounting][sci01-accounting] | Both pinned files fetched. They specify zero new native acquisitions for the retained analyses, 64 assigned pairs, 16 usable pairs and four usable groups. The prose's detailed reversal counts require the matched output, not the protocol alone. |
| 10 | November successor | S0052 [root census][november-census] and S0053 [assessment][successor-assessment]; archive p. 106 and source index p. 575 | Both pinned files fetched. The two comparisons share the 80 roots. Retrieval of the census was not a rerun of every numerical case. |
| 11 | R24 | C0035, S0038 and S0040; archive p. 100; [results][preparation-results] and [operands][r24-operands] | Both pinned paths fetched. Continued and disjoint producers are `04efc8b773603fac4cf02c7d8756c2086895d409` and `bf20f4db28ef22a1303f3356809fcd6f16169c5d`; the report retains the interrupted and recovered allocations separately. |
| 12 | R23 | C0034, S0038 and S0039; archive p. 100; [operands][r23-operands] | Paths fetched and the named comparison confirmed. Fixed-law applicability, support bypass and post-reveal feasibility are distinct readouts. |
| 13 | R25 | C0036, S0038 and S0041; archive p. 100; [operands][r25-operands] | Paths fetched. The source states that the observed development mean missed the entry rule while its interval admitted a larger population effect; held confirmation stayed unopened. |
| 14 | R26 | Original C0037, S0038 and S0042; archive p. 101; [operands][r26-operands]; added S1311 [endpoint report][r23-r27] | Paths fetched. Corrected M1/M7 conflation as described above. C1125 is a new index row for an existing result. |
| 15 | R27 | C0038, S0038 and S0043; archive p. 101; [operands][r27-operands] | Paths fetched. Original assessment reuses exposed measurements and adds no native updates; conditional calibration and confirmation stayed unopened. |
| 16 | E15 | C0799, S0071–S0072 and S0750; archive p. 412; added S1312 [encounter table][e15-table] | Seal, replay and release binding fetched. The table and replay assertions agree on C225 actions, the achieved height gate and C226's delivered dose and failed receiver. Producer `62fca0167f7868c6f829b21ebd868c65e9627b23` is a working-tree base, with exact acquisition files separately bound. |

The machine-readable [source retrieval audit](support/selected-source-fetch-audit.json) records successful fetches and Git blob identifiers for the selected released sources. It is a source-pointer check, not a claim that all native arrays or historical experiments were recomputed.

### Archival details for the manuscript references

The numbered references identify the report or publication at the passage it supports. The following locators accompany the study rows above.

| Manuscript comparison | Source and version |
| --- | --- |
| July action delivery, order and graph interface | X5 protocol `26b65d9d` specifies the early and late single pulses. The partial-algebra design is *Response-algebra and structural-universality tranche v1*, revision `e241e3c2`. The RF7 result is at `05c82a1a`. The five historical report copies have their own archival revisions and digests below. |
| SCI01 matched errors | The 6 November report *SCI01: three retained analyses for the paper* is `matrix-sci01-paper-handoff-20261106-01/report.html`, SHA-256 `ef7e0f82bf7a71e6a874d0307d884ab9c5ed6bb706d68e685b633553616658bd`. Its [public extract](https://empiricallawhood.org/how-the-method-developed/comparing-prediction-errors/) reproduces the example and identifies the preceding 5 November handoff. The underlying `matrix-sci01-matched-20261106-03/analysis/summary.json` has SHA-256 `c50128c84954e176563dea4ce4421e7fe1cc7064542d9aa0d20b7c7fee0417c3`. The matched-cell CSV has SHA-256 `558ea29082501eaf85aa00d82c170f6145cdf7bca64474e49e89d81d4ef20798`. The [November census][november-census] and [native-Hessian assessment](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/classical-successor-assessment.txt#L138) concern the subsequent 80-root study. |
| Joint-response derivation | *Joint response calculus for receiver admittance and Rubisco prediction*, 10 November 2026, Parts I, III and V. The [released mathematical account](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/docs/development/joint-response-calculus.md) gives the residual construction and the assumptions for finite-grid mean transport. |
| R24 and R23 | The [R24 calibration and prospective results](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/preparation-and-reuse-results.md#L63), [individual R24 root outcomes](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/preparation-and-reuse-r24-roots.md), [R23 independent evaluation](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/preparation-and-reuse-results.md#L7) and [R23 original evaluation operands][r23-operands] identify the cohorts and receipts. The producing revisions for the two R24 cohorts are in row 11. |
| Earlier edition and other copies of cited works | The [edition 0.60 deposit](https://doi.org/10.5281/zenodo.23083988) identifies the earlier paper. Author manuscripts are also available for [Barnett and Crutchfield (2015)](https://arxiv.org/abs/1412.2690) and [Hartle (2005)](https://arxiv.org/abs/gr-qc/0403001). |

## How the evidence bears on the revised claims

**A condition can be necessary for a specified representation without being the only physical means to the response.** FTR-01 supplies a concrete information restriction and a quantitative obstruction; direct branch measurements would change the available description. The condition travels with the prediction target.

**Composition preserves a specified response only under its own conditions.** RF7 supplies a physical interface; action-word experiments distinguish timing, delivery and receiver; R24 tests an uncertain input interface and calibrates the resulting composition. Qualification of each component alone does not settle the composed claim.

**Construction can change applicability without creating physical feasibility.** R23's comparison arms already possess feasible actions after reveal. The negative excursion changes the preparation so that the same fixed law can support prospective decisions. The support boundary marks empirical warrant, not a proven physical discontinuity of the response.

**Construction of a test is an empirical achievement even when its prediction fails.** E15's record-dependent selection, delivered preparation and subsequent adverse result establish that chain. A separate population comparison is needed for a claimed increase in successful inquiry or cumulative capability.

**Negative and unresolved returns have different logical roles.** A counterexample can refute an implication. An unresolved bound or failed entry does not establish the contrary physical proposition. R25's development gate, R26's M7 interval and R27's menu-specific lack of headroom must retain those meanings.

## Integrity and remaining limits

The four newly indexed source copies in `support/selected-records/` were fetched from the pinned RC3 revision and their local bytes checked against the returned Git blob SHA. Their SHA-256 digests are in S1309–S1312. The original PDF and original register were copied without alteration and verified byte for byte.

The original archive contains 754 PDF pages in the supplied file. Page references in this note address that unchanged file. No rebuilt archive is presented as though the historical record had always contained the corrected source pointers or endpoint labels.

The source review covered the comparisons selected for this paper. The original register contains 1,124 claim rows. The [selected-study guide](supplement.md) records the subsequent acquisitions, reanalyses and replays with their own preparation counts, producing revisions and outcomes.

[thermal-dissipation]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/measurement-and-response/records/thermal-rc-dissipation.md
[thermal-response]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/measurement-and-response/records/thermal-rc-response.md
[sci01-protocol]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/matrix-sci01-retained-refresh-v1.md
[sci01-accounting]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/matrix-sci01-matched-accounting-v1.md
[november-census]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/november-synthesis.json
[successor-assessment]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/classical-successor-assessment.txt
[preparation-results]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/records/preparation-and-reuse-results.md
[r23-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r23.json
[r24-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r24.json
[r25-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r25.json
[r26-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r26.json
[r27-operands]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands/r27.json
[r23-r27]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/evidence/foundations/r23-r27-scientific-results.txt
[e15-table]: https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/paper/reviewer/tables/successor-test-record.json


<a id="historical-source-bindings-for-the-manuscript-footnotes"></a>

## Historical source bindings for the manuscript references
These bindings identify the exact historical report bytes in the supplied register. The originals were not retrieved through the current GitHub connection. Repository search and the complete installed-repository search found no accessible `icf-yolo` repository. The historical revision also did not resolve in the current `gseneque/empirical_lawhood` repository. A targeted search of the accessible saved files by report filename, experiment identifier, distinctive numerical values and archived revision did not recover the original reports or a supplied extract containing the selected numerical results. This is a retrieval limitation, not a claim that those records do not exist. A report revision is distinct from the producing or protocol revisions named elsewhere.

A subsequent check against the local `icf-yolo` repository matched all five report files to the SHA-256 digests below at the listed archival revisions. These citations identify the files in the original archive. A public URL for this set of historical report files is still pending.

### S0370
- Repository label: `icf-yolo`.
- Path: `docs/results/gym-torax-mesoscopic-response-v1.md`.
- Archived report revision: `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`.
- SHA-256: `535e5a0383ce12aac832a3f93ddf3b34dce34e6cf05e1a753ac72dd547313d68`.
### S0430
- Repository label: `icf-yolo`.
- Path: `docs/results/cross-substrate-supplementary-posthoc-v1.md`.
- Archived report revision: `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`.
- SHA-256: `5811552307961d1430b724fe1cc84c57c5d78bb371b1dc58ee83c333df32fca1`.
### S0364
- Repository label: `icf-yolo`.
- Path: `docs/results/response-formalization-and-topological-substrate-tranche-v1.md`.
- Archived report revision: `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`.
- SHA-256: `88a13ac06b293eb434b63652f4f9b0ae00f3759845bf2fc1c5b6dfb9365448a2`.
### S0259
- Repository label: `icf-yolo`.
- Path: `docs/results/gym-torax-response-algebra-v1.md`.
- Archived report revision: `19cbeebe3b2bf7e31aa9ba11dd7034f3ca350e59`.
- SHA-256: `52f6fb6ca78428369b60613454f88c02011f2c8fc533f2bd98f17d16370e5fff`.
### S0454
- Repository label: `icf-yolo`.
- Path: `docs/results/staged-gym-torax-multiaxis-pybamm-boptest-successor-v8-closeout-v1.md`.
- Archived report revision: `70ad6708799f0e8070526ef15c1da4870e080238`.
- SHA-256: `dc420fa0fb5badafc60b89847bba86f51c3671144b37205a78777f37eff81ac7`.
