# Compare the cost of equal scientific service

SPDX-License-Identifier: CC-BY-4.0

This guide compares two policies with the same scientific service.
It preserves original costs, missing measurements and later reuse.
Select the original accounts and the complete assigned case census first.

## Prerequisites

Use the locked base environment and an external workspace.
Retain original work accounts through `api.work_costs`.
Retain policy requests before their acquired outcomes become available.
Each event index belongs to one declared exact clock.
Map uncertain cross-clock times through their owning protocol before this comparison.

The canonical input type is `methods.equal_service.extension.ComparisonConfig`.
The generated `equal-service-analysis` schema describes every field.
Both policies use one `Service` for each assigned case.
Select binary decision or quantitative forecast explicitly.
Use log-T half-width 0.320 and log-S half-width 0.068 for the current molecular planning receiver.
A precision target alone does not establish the sign of an effect.

Keep these source roles distinct:

- `Acquisition` binds one actual disjoint work account and its returned, failed or censored result.
- `PolicyRequest` binds its original pre-reveal commitment and permitted information at issue.
- `Delivery` binds the original scientific assessment, attained precision and service fraction.
- `Delivery.overhead` binds construction, qualification, decision, recovery and audit work outside the selected acquisitions.
- `PairedCase` retains the common service and actual independent dependence root.
- `Delivery.reused_acquisition_ids` identifies earlier work actually acquired by that same policy and consumed by a later, prospectively selected use. The dependence root must remain the same.

Unknown overhead remains unknown. It does not become zero.
Report elapsed and idle wall time from whole-policy observations.
Do not sum concurrent wall durations or peak memory.
CPU time, device time, transfer, storage, dollars and human effort retain separate units.

## Prepare original measurements

Use `api.equal_service.acquisition_from_retained_account` with the original account reader.
It reads the original receipts and cost sources through `api.work_costs`.
It derives cost values and their source identity without native execution.

Write the selected `ComparisonConfig.canonical_bytes()` to an external file.
Supply a JSON source map with one entry for every acquisition and known overhead account.
Each entry has `operator_profile` and `directory` fields with absolute original paths.
The preparation verifies every account, source value and physical-work overlap.
It also rejects overlapping provider billing windows across accounts.

```sh
uv run --no-sync empirical-lawhood study service.comparison prepare \
  --workspace /absolute/work/ftr-cost-comparison \
  --analysis /absolute/inputs/comparison.json \
  --cost-sources /absolute/inputs/cost-sources.json
uv run --no-sync empirical-lawhood study service.comparison run \
  --workspace /absolute/work/ftr-cost-comparison
uv run --no-sync empirical-lawhood study service.comparison read \
  --workspace /absolute/work/ftr-cost-comparison
```

The source map and the input configuration are scientific selections.
Do not change generated operation IDs, source hashes or receipts.
The `recover` operation uses the same workspace and original custody.

## Interpret the result

Policy order is explicit. The reported difference is second-policy cost minus first-policy cost.
Use `policy.el` then `policy.reference` for the FTR comparison.
A shared acquisition enters the actual account once.
Each policy that requested it receives its full standalone charge.
The method reports first-use, later-use and cumulative costs separately.
Repeated uses remain within the same dependence root.

An unfinished service retains spend and its attained disposition.
Its cost to complete remains censored.
A missing cost keeps the corresponding total unpriced.
The method never fills an unexecuted counterfactual branch.
An omitted-unit request requires a positive, explicit audit inclusion probability.
Use the owning scientific assessor to propagate the actual audit outcomes and weights.

Optional deterministic per-root cost ceilings supply simultaneous Hoeffding intervals.
The comparison allocates alpha across metrics and use summaries.
The stated ceilings apply to each complete policy cost within a root.
If a ceiling is absent, the result reports a descriptive difference without a population interval.
A bound crossing zero leaves a saving unresolved.
A second molecular use is required for a molecular reuse claim.

## Exposed software example

`methods.equal_service.examples.example_comparison()` supplies a synthetic two-policy case.
Its `evidence_scope` is `EXPOSED_TEST_FIXTURE`.
It needs no original account source map and makes no measured scientific or financial claim.
Use it only for focused installation validation.

## References and research

The Rubisco and superconductivity investigations use original measured work and test delivery to a second receiver use. [Run the archive comparisons](../archive-service/guide.md)

- [Work-cost owner](../../../../../src/empirical_lawhood/execution/work_costs.py): original inclusive/exclusive measurements and bills.
- [Original cost custody](../../../../../src/empirical_lawhood/api/work_costs.py): authenticated source reads and retained accounts.
- [Investigation lifecycle](../../../../../docs/v1.0/define-investigation.md): prepare, author, run, read and recover.
- Hoeffding, W. (1963), Probability Inequalities for Sums of Bounded Random Variables, *JASA* 58, 13–30. <https://doi.org/10.1080/01621459.1963.10500830>. Supplies the bounded independent-root inequality.
