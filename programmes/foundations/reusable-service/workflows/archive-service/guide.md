# Test the work needed to deliver an archive decision

SPDX-License-Identifier: CC-BY-4.0

This study measures the work required for two scientific uses.
It tests a finite optimum for Rubisco and a screening frontier for superconductivity.
Select the original archive and a clean producing checkout. [Run the complete RC3 programme](portfolio.md)

## Inputs and receivers

Use the RC3 Python environment on Linux with NumPy. The authoring code uses the registered equal-service workflow. Its native worker needs a clean source checkout. The source selection with the original SHA-256 values specifies two CSV tables and one content-addressed AiiDA array per available curve. The input kit occupies less than 2 MiB of file contents. It can reside on a different volume or at a different absolute path. [Configuration](../../../../../configs/archive-service/december-2026.json) · [Environment setup](../../../../../docs/using/environments.md) · [Equal-service workflow](../equal-service/guide.md)

| Receiver | What the result accepts | What a researcher can inspect |
| --- | --- | --- |
| Arctic Rubisco modeller | A finite library of six kinetic substitutions. The observation is the form ordering for a specified model, gas mixture, temperature and per-rate error. A policy must return the correct answer for every supported observation. | A fixed panel, an adaptive tree with the next gas setting at each branch, indistinguishable donor pairs, and the least work under each unit-price scenario. A second decision asks which form wins at a held brine condition. |
| Isotropic screening team | A strict temperature gate for an archived workchain. The reference is the sampled linearized eigenvalue crossing, with bounds for curves entirely on one side of unity under the conventional crossing assumption. | UUID-keyed decisions, missing curves, false positives and negatives, coverage, numbers of scalars and eigenvalues inspected, and measured cost. A second gate can consume the same crossing description. |

The Rubisco grid derives from the published Arctic model and alternative paired donor parameters. The materials inputs are the derived workchain index and original EPW objects from Materials Cloud v4. Both derived tables and all 240 curve objects are in the RC3 reviewer evidence. Create the checked input layout from the software checkout with the command below. The materials archive includes the original simulation data, workchain identities and stored extractor. [Harrison et al.](https://doi.org/10.1128/aem.00604-25) · [Bercx et al. archive](https://archive.materialscloud.org/records/0kqen-w8h90)

From the repository root, set `service_inputs` to a fresh directory and point `--inputs` to the extracted edition’s `evidence/` directory, or use the in-tree copy.

```sh
uv run --no-sync empirical-lawhood study service.receivers pack-inputs --reviewer \
  --inputs paper/reviewer/evidence --workspace "$service_inputs"
```

## Run and read

From the source checkout, use the existing Python environment. Set the three example paths to an external parent, the portable input directory and the clean RC3 native checkout.

```sh
service_root=/absolute/external/receiver-studies
service_inputs=/absolute/external/receiver-inputs
native_checkout=/absolute/clean/empirical_lawhood
uv run --no-sync empirical-lawhood study service.receivers run \
  --workspace "$service_root/run-01" --inputs "$service_inputs" --native-project "$native_checkout"
uv run --no-sync empirical-lawhood study service.receivers verify \
  --workspace "$service_root/run-01" --native-project "$native_checkout"
```

The operator writes the selection before evaluation. Each use commits a separate policy request before its new computer work. Each policy receives the same scientific use. One policy prepares from the original bytes each time. The second retains its first description and authenticates the parent, scope, units, receiver and use on its next request. An incompatible crop or specimen request must fail admission. A policy that returns irreducible uncertainty can still answer a design-feasibility question.

Inspect these paths inside the new workspace.

| Path | Interpretation |
| --- | --- |
| `selection.json`, `config.json` | Selected code digests, runtime, native commit, closed menu and input digests. |
| `artifacts/rubisco/finite-menu/output.json` | All 64 design regimes and joint minima. Work is one unit per gas setting and zero or two extra units on the first use of each temperature along a path. This price is a sensitivity. |
| `artifacts/rubisco/form-order/output.json` | Proxy experiments excluding the target condition, the direct-read comparator, and the nominal decision. The second roster adds the published parameterisation to the six donor substitutions. The anoxic target is the process control. |
| `artifacts/superconductivity/screen-frontier.json` | Scores per gate on the entire assignment and a one-run frontier for CPU, errors and abstentions on verified units. Each timing buys decisions at both gates. |
| `artifacts/DOMAIN/POLICY/output.json` | Per-workchain candidates in the screening policy directories. The full-curve output provides the receiver-level reference. |
| `artifacts/DOMAIN/use*.assessment.json`, `analysis.json`, `comparison.json` in each domain | Issued use, parent, attained fractions and elapsed time. The typed comparison reports first, later and cumulative policy costs. The two uses share one dependence root per archive. |
| `artifacts/DOMAIN/native-read/stdout.log`, `equal-service-DOMAIN/artifacts/investigation/` | Independent native read, original product and worker receipt. |
| `artifacts/whole-study/cost/`, each stage's `cost/`, `inventory.json` | Full launch and disjoint stage measurements, retained original meters and closed file inventory. The outer measurement includes native preparation, execution and the separate read. Leave it separate from its enclosed costs. |

Inspect the retained failure and its exit status if a process stops. Restart the experiment in a new named directory. The elapsed clock covers serial wall time, CPU covers waited-for work and the process high-water value measures peak memory. The policy's controller CPU and delivery process CPU are disjoint from the acquisition. Publication of the final inventory and the subsequent verification command lie outside the study clock. Historical solver generation, operator labour, hardware depreciation and prices require additional sources.

## Prepare a portable input handoff

The holder can package the two source tables and the selected curve objects for the six receiver questions.

```sh
uv run --no-sync empirical-lawhood study service.receivers pack-inputs \
  --inputs /absolute/original/artifacts --workspace /absolute/new/input-kit
```

Use the same clean checkout for the service operator and its native workers.
The full programme also requires the original v1 archives, R environments and authorised EL storage profile.
The complete source selection and reproduction command are in the [portfolio procedure](portfolio.md).

## References and research

The finite optimization tracks which models each observation can still represent. Fixed panels cover every pair needing different receiver answers. Adaptive policies minimize the work of the most expensive attainable branch. Conditional and empirical results have different verification requirements. [Finite optimizer](../../../../../src/empirical_lawhood/methods/finite_observation.py) · [Rubisco receiver](../../../../../src/empirical_lawhood/domains/rubisco/donor_service.py) · [Materials receiver](../../../../../src/empirical_lawhood/domains/materials/superconductivity/transition_service.py)

The application retains measurements through the shared work-cost owner and submits the authenticated comparison to the registered native protocol. [Application](../../../../../src/empirical_lawhood/api/archive_services.py) · [Cost custody](../../../../../docs/development/work-cost-accounting.md) · [Reusable description experiments](../../../../../docs/v1.0/joint-description-experiments.md)


## Export the recorded v1 source

From the release checkout, select a fresh output directory for the recorded source members, companion code and checksum manifest.

```bash
uv run --no-sync python scripts/maintain.py evidence archive-sources --output "$WORK/sources"
```

The command authenticates each of the 153 original file bodies against the published source lock. To include the original native registration commit as a Git bundle, also select its retained checkout with `--native-project`. The bundle requires the base recorded in the manifest. [Original lock](v1/source-lock.json)
