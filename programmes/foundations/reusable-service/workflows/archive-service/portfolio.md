# Reproduce the two archive programmes and their extension

SPDX-License-Identifier: CC-BY-4.0

This procedure executes 24 original turns, six receiver questions and two extension arms.
Each group uses the same producing commit.
Select a clean checkout and the authorised EL disk.

## Inputs and execution

Use the RC3 Linux environment, including locked NumPy, SciPy and python-flint.
Mount the original EL volume with UUID `75f13dbb-18e0-4d6b-8470-78eecc5dcaa2`.
The v1 selections include source bytes, original parent assessments, R packages and executable identities.
The materials reductions also check the two Poppler executables.
Keep the ten original parent assessments and the historical prepared turns on that volume.
The public papers identify the field sources. Their tables alone cannot reproduce the selected archive bytes. [Rubisco input lock](v1/configs/rubisco-crank-inputs.json) · [Materials input lock](v1/configs/superconductivity-crank-inputs.json) · [Environment](../../../../../docs/using/environments.md)

Use a different output label for each full run.
Set `UV_PROJECT_ENVIRONMENT` to the installed absolute RC3 environment path if the clean checkout lacks its own environment.
Place the checkout on the Python search path when sharing an editable environment.
The example permits four simultaneous panels. Each panel validates its own artefacts with one worker.

```sh
export PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
archive=/media/chevre/EL/empirical-lawhood/artifacts
study="$archive/archive-services/rc3-full-01"
uv run --no-sync empirical-lawhood study service.portfolio run "$study" --inputs "$archive" --workers 4
uv run --no-sync empirical-lawhood study service.portfolio verify "$study"
```

The operator checks 153 source identities. It reconstructs the authenticated producer layout under `v1-producer/` in the new external study workspace.
Those paths contribute to the original scientific identity. The operator refuses conflicting bytes.
Every new numerical preparation has its own directory under the domain's `crank` directory.
All native panels, receipts, extension records and cost accounts go to the new study directory.
The producer validates one turn's returned assessments before issuing a dependent turn. [Source and return lock](v1/source-lock.json) · [Portfolio operator](../../../../../src/empirical_lawhood/api/archive_portfolio.py)

| Group | Issued scientific decision | Acceptance and exposed limits |
| --- | --- | --- |
| Rubisco v1 | Twelve registered turns on enzyme, leaf, historical and search decisions. | Recompute 5,437 assigned rows. Require the original comparison, all five products per turn, 16 panel pairs and three authenticated native operations per pair. Each turn retains its own units, parameters and unknowns. [Rubisco questions and thresholds](v1/configs/rubisco-crank-v1.json) |
| Superconductivity v1 | Twelve turns on shortlists, structures, isotope controls, gaps and dispatch. | Recompute 95,370 assigned rows. Apply the same identity and receipt rules to 128 panel pairs. Each missing measurement remains in its assigned population. [Materials questions and thresholds](v1/configs/superconductivity-crank-v1.json) |
| R6a, R6b, R6c | Minimise worst-case donor identification work, test reuse at a new error allowance, then ask which form wins at a held brine condition. | Exhaust the finite design menu. Require all supported answers to agree for identification. The service floor is 99% decidable. Prices are declared work units. |
| S6a, S6b, S6c | Compare archived crossing descriptions, reuse one at a second gate and escalate a missing gate sample to the full curve. | Use strict 5 K and 10 K gates. Require zero observed errors and 99% coverage among all 242 assignments for the dependable service. Count every abstention, missing reference, scalar and eigenvalue read. |
| Both receiver programmes | Inspect the scientific answer and acquisition, retention and later delivery work. | Require 29 deterministic scientific outputs or assessment projections, both native comparisons and closed cost inventories. CPU and wall times are observations on each run. [Receiver configuration](../../../../../configs/archive-service/december-2026.json) · [Return identities](../../../../../configs/archive-service/receiver-return-lock.json) · [Receiver evidence](guide.md) |

## Rubisco extension

Ask whether retaining early product identity improves prediction of later oxygen count after a change of preparation.
Use the R1b parent at 10 µM dissolved CO₂ and 200 µM O₂.
Keep its eight rates fixed. Start A at stationarity and B entirely in E0.
The assigned units are independent simulated sites. The archive provides no site-resolved enzyme traces for this question.

- Issue 2,048 training sites from A. Freeze the two fitted tables before scoring 2,048 independent A controls and 2,048 B sites. All three PCG64 streams have different fixed seeds.
- Observe every site from 0 to 0.5 s. Count later oxygen products from 0.5 to 1 s. Retain every silent prefix and every zero count.
- Learn empirical means of later oxygen count using silence or the last event's half-window. The resolved receiver also retains the last product identity.
- Separately project the exact filtered change in expected later count at each early event, using its half-window and optionally its mark. Independent sites supply the uncertainty units.
- Require eight training sites per forecast cell, or eight training events per consequence cell. Report the common support for each comparison. Use each supported event once and aggregate its loss by site.
- For the primary held B decision require 99% paired site coverage. Compute the two-sided 95% paired Student interval for pooled minus resolved mean squared prediction error. The fitted training tables stay fixed.
- Call improvement when the lower limit exceeds 0.0001 squared counts per site. Reverse the rule for deterioration. Call practical equivalence when the interval lies wholly inside the symmetric margin. Otherwise return inconclusive. These are study design tolerances. A physical assay needs its own margin, exposure qualification and independent preparations.
- Compare full timed prefixes against both exact marked-history filters to absolute tolerance 1e−10 counts. Both productive edges return to E0. Test the resulting equality even when the fitted coarse tables differ.
- Use the Doob bracket for the response of later oxygen count to a log change in the productive EO→E0 rate at fixed preparation. Check against a central difference of step 1e−4. Require absolute difference plus numerical enclosure radius at most 1e−6.

The comparative matrix work motivates the pooled-versus-resolved observable. This run acquires new simulated paths under the archived Rubisco model.
Each result retains event times, both exact forecasts, observed terminal counts, training support and the held-preparation verdict. [Extension configuration](../../../../../configs/archive-service/extension-2026-12.json) · [Rubisco implementation](../../../../../src/empirical_lawhood/domains/rubisco/product_history_transfer.py) · [Marked-history method](../../../measurement-and-response/workflows/marked-history-control/guide.md)

## Superconductivity extension

Ask which source-matched specimens two bounded dispatch policies would measure, and what experimental decision coverage the archive can establish.
Use 242 distinct structure accessions and their original EPW workchain UUIDs.
The field comparator uses the published strict isotropic 5 K gate. The four-slot cap and descending crossing rank are pilot choices. [Bercx et al.](https://arxiv.org/html/2503.10943v2) · [Materials Cloud release v4](https://archive.materialscloud.org/records/0kqen-w8h90)

1. Reconstruct the sampled crossing or bound from each verified curve. Use only the structure accession, workchain and qualified curve description to issue nominations.
2. Nominate the four largest qualifying numerical crossings. The alternative retains the first two, adds the closest numerical crossing at or below 5 K and adds one unresolved accession. Resolve ties by accession. The unresolved arm takes the lexicographically first eligible accession.
3. Draw one accession uniformly without replacement from each nonempty remaining stratum. The strata contain gate-qualified structures and all others. Record the seed, stratum size through its selection probability, and every inclusion probability. Nominations have probability one in common adjudication.
4. Issue eight unique blinded requests. Each policy has four nominations and shares the two audit draws. Include each common specimen once in the request list. Withhold policy and nomination reason from the receipt form.
5. Open the 37 historical S5c dispositions after sealing the requests. Match the two published positive controls by structure accession and prepared specimen. Keep all 242 in the denominator.
6. Report the fraction of assigned structures with correct lab-supported decisions. For known cases count a nomination as above-gate and an omission as at-or-below. Bound all missing labels both ways. Report prospective coverage separately. An empty prospective return gives zero adjudications and a correct-fraction bound of [0, 1].
7. An experimental return needs the accession, specimen, phase, ambient pressure, probe criterion and usable temperature range across 5 K. Retain failed attempts. Design-weighted gains need measured outcomes among sampled omissions. Equal-work comparison needs recorded computer, staff, preparation and facility costs under common caps or prices.

The result contains prospective request forms, inclusion probabilities, retrospective controls and missing-reference bounds.
Eight requests specify capacity. New physical measurements and laboratory costs require an experimental partner. [Extension implementation](../../../../../src/empirical_lawhood/domains/materials/superconductivity/specimen_screen.py) · [TlBi₂ control](https://arxiv.org/abs/2204.04863) · [BaBi₃ control](https://arxiv.org/abs/1406.2956)

## Read the result

Read `result.json` for the producing commit, panel counts, extension identities and disjoint stage measurements.
Read `selection.json` for the exact source locks and archive path.
The run executes each extension twice in separate processes and requires byte equality for requests, observations and results.
Each v1 panel pair runs the forward, observe and assess operations. The cold reader authenticates all three receipts.
The six-question group has its own native comparisons and scientific result projections.
The extension uses the published scientific methods and retained process cost accounts. Its results use deterministic file identities.

Read `artifacts/costs/STAGE/cost/` for elapsed seconds, child CPU including reaped descendants and largest process peak RSS.
Read each stage's stdout and stderr for failures and native progress. Keep a failed attempt in its original directory.
The six-question service contains nested stage accounts. Count the outer stage once when reporting total computer work.
Historical solver generation, human time and physical measurement prices require independent accounts. [Work-cost conventions](../../../../../docs/development/work-cost-accounting.md)
