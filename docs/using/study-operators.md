# Operate a registered study

SPDX-License-Identifier: CC-BY-4.0

Use the installed `empirical-lawhood study` command to operate a published study with named inputs. The workflow identifies the scientific operation and the inputs select its sources, storage and outputs. Use the programme guide for the study's environment, prerequisites and evidence limits.

## Name an experiment and cite a run

Choose a stable, lowercase name made from the substrate and the scientific question. Separate its words with hyphens. Use `matrix-sector-occurrence-and-survival` for the matrix factor comparison and `rubisco-preparation-force-response` for the molecular comparison. Put the programme, protocol revision and run identity in their own fields. [Public experiment catalogue](../../src/empirical_lawhood/package_data/experiment-names.tsv)

Search by the label in a paper. An original label can identify several studies. For instance, `E1` occurs in both the matrix and Quake programmes. The October and December R17 entries also select distinct questions. Inspect each title, programme and source before selecting an experiment.

```sh
uv run --no-sync empirical-lawhood study experiment.names list --label E1
uv run --no-sync empirical-lawhood study experiment.names list --programme energy/fusion --label R17
uv run --no-sync empirical-lawhood study experiment.names show --experiment quake-common-present
```

Use the same experiment name for a new independent acquisition of its question. Give that acquisition its own run ID. Recovery continues the original run. Give a reanalysis its own identity and cite its source observations. Register a distinct experiment when the scientific question, target population or primary comparison changes. A protocol amendment retains its exact revision in every result.

To cite a run, select the original protocol bytes or bound design manifest and the corresponding result manifest. Take the run ID and producing commit from the original run. Set `PROTOCOL` and `RESULT` to those files. Set `RUN_ID` and `PRODUCING_COMMIT` to the recorded values. The command hashes the selected files and writes the citation to standard output. Use the original study reader to verify scientific custody.

```sh
uv run --no-sync empirical-lawhood study experiment.names record \
  --experiment quake-common-present --activity acquisition --run-id "$RUN_ID" \
  --producing-commit "$PRODUCING_COMMIT" --protocol "$PROTOCOL" --evidence "$RESULT" \
  > run-citation.json
```

Publish the citation beside the evidence. In the paper, use the plain-language title and link the public name to that record. A native series, workflow, allocation or software version can have its own identifier. Preserve each in its original role. For another study, add its title, programme, source and scoped historical labels to the catalogue. Where an operator accepts a scientific selection, record the native operand it uses.

## Start with a specification

List the available workflows and inspect the arguments for one selection.

```bash
uv run --no-sync empirical-lawhood study --list
uv run --no-sync empirical-lawhood study --describe joint-description.families
uv run --no-sync empirical-lawhood study joint-description.families new --help
```

Choose a work directory for the example.

```sh
export WORK="$HOME/el-study-example"
mkdir -p "$WORK"
```

Save this JSON as `$WORK/request.json`. Running it creates the editable Gym–TORAX heating-action recipe (the December R17 study).

```json
{
  "schema": "empirical-lawhood/study-request",
  "version": "1.0.0",
  "workflow": "joint-description.families",
  "inputs": {"command": "new", "family": "gym-torax-preparation-and-heating-action", "recipe": "r17.json"}
}
```

```bash
uv run --no-sync empirical-lawhood study --spec "$WORK/request.json" --validate-spec
uv run --no-sync empirical-lawhood study --spec "$WORK/request.json"
```

The first command checks the registered workflow, input names, required arguments, types and choices. The second enters the operation. In this example it creates `r17.json` next to the specification and refuses to overwrite it. Preparation subsequently checks the actual source and environment. An operation that launches native work requires the selection and custody described in its programme guide.

Use the JSON field names and subcommand selector printed by `--describe`. Its `select` object gives the fields available for each choice. Path operands resolve relative to the request file. Use JSON integers, booleans and arrays for whole numbers, flags and repeated inputs. Supply fractional decimal operands as strings to preserve their precision. The same owner parses the named request and direct command arguments. Use the general investigation service for workflows with an ordinary experiment specification. [Configuration guide](configuration.md) · [Workflow catalogue](../reference/workflows.md)

Quake accepts the public name at its native series entry. For example, inspect the shared-setting operation with the following command.

```sh
uv run --no-sync python scripts/operate_quake.py series quake-common-present prepare --help
```

## Select the scientific owner

| Selection | Scope and prerequisites |
| --- | --- |
| `rubisco.*` | Choose the kinetic or response procedure, preparation, retained-output assessment, transfer or source-bound continuation. Each selection uses its existing scientific service. A mutant `verify` reads a complete signed handover using the independently obtained issuer digest. Fresh work requires an operator storage profile, clean project revision and the original selected inputs. The `read` operation can issue signed reports and meter its costs. [Photosynthesis programme](../../programmes/biology/photosynthesis/README.md) |
| `response.historical` | Recreate the original plasma, battery and graph comparisons, or reduce the original retained building and plasma rows. [Historical response studies](historical-response-studies.md) |
| `battery.*` | Select continuation, precision assessment or refined inquiry. Bind the source preflight, selected prior receipts, custody locations and fresh output label. [Battery charging](../../programmes/energy/battery-charging/README.md) |
| `matrix.*` | Use the classical, model-free or receiver definitions, replay released operands or select a new native cohort. Original R25/R26 service replay and closed-panel reduction require the named clean producer checkout and its locked Python runtime. [Matrix programme](../../programmes/foundations/emergent-structure/README.md) · [Producer revisions and commands](../../programmes/foundations/emergent-structure/workflows/preparation-and-reuse/guide.md) |
| `joint-description.families` | Select a family, write its recipe, then prepare, author, run, recover or inspect the assigned investigation in its workspace. [Programme catalogue](../../programmes/README.md) |
| `service.*` | Operate the equal-service comparator, two archive receivers or the larger archive portfolio. Use the release checkout for shipped public operands. Native replay requires the producer and selected storage described in the guide. [Archive service](../../programmes/foundations/reusable-service/workflows/archive-service/guide.md) |

Fusion uses its programme specifications and the existing investigation and control mechanisms. Quake uses a single checkout launcher because its native engine, assets, and original role programs depend on that checkout. Its published operations and their prerequisites are documented together. [Fusion rerun specifications](../release/rc3-reruns.md) · [Quake operator](../../programmes/interactive/quake/AGENTS.md)

For a new `rubisco.continuation`, select the directory containing each original portfolio file at `SOURCE_ID/FILENAME` and the primary and cycle source files at their published basenames. Battery continuation takes the original manufacturer PDF in `manufacturer_source`. Both check the original content identities before scientific use. [Rubisco source inventory](../../src/empirical_lawhood/domains/rubisco/rubisco_portfolio_inquiry/source_manifest.py)

## Maintain a checkout

Use `python scripts/maintain.py --help` and then `python scripts/maintain.py GROUP --help` to list the checkout's registered maintenance tasks. Pass `--help` after a target to see its operands. Build and environment tasks that run before installation use the standard Python interpreter. For installed dependencies select the documented environment and use `uv run --no-sync`.

| Group | Owner and purpose |
| --- | --- |
| `generate` | Public schema, bindings, CLI reference, workflow catalogue and disclosed example projections. The `projections` target runs dependent generators in order. The `rubisco-examples` target checks or creates the full pair of disclosed study examples. |
| `release` and `check` | Committed-source CI, candidate and installed-artifact checks, frozen-input verification, coverage declarations and checks on a worked extension. |
| `environment` | Build, verify or restore the selected native environments and export locked requirements. |
| `evidence` | Verify and export the original selected source bytes or record a producing source selection. |
| `benchmark` | Measure a selected framework operation, including recursive validation, progress, memory and retained custody. |
| `example` | Exercise the external operator recipe and its handoffs. Runnable contributor examples live under [examples](../../examples/). |

The documentation check remains available as `uv run --no-sync python scripts/check_documentation.py`. Run the bounded release gate with the profile and paths in the contributor guide. [Contributor checks](../../CONTRIBUTING.md#development-and-release-checks)
