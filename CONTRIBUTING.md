# Contributing

SPDX-License-Identifier: CC-BY-4.0

This guide gives instructions for contributions of code, scientific procedures and documentation.
It gives the required checks, evidence limits and license for a proposed change.
Use it to prepare a change for review.

## Choose your contribution

The three routine jobs have complete public recipes:

| Contribution | Guide |
| --- | --- |
| Scientific investigation | [Define, prepare, execute and inspect](docs/v1.0/define-investigation.md) |
| Reusable method | [Calculation and one extension declaration](docs/v1.0/add-method.md) |
| Domain or native substrate | [Representations and optional native contracts](docs/v1.0/add-domain.md) |

Use the [public API reference](docs/v1.0/public-api.md) and [package ownership rules](docs/v1.0/architecture.md).
Shared infrastructure changes follow [framework maintenance](docs/v1.0/framework-maintenance.md).
Retired Python paths are removed in v1.0; do not add aliases or compatibility wrappers.
Historical scientific records retain their versioned readers and original identities.

The installed study command owns researcher selections. The checkout maintenance command groups generator, verification, environment and release tasks. [Commands and ownership](docs/using/study-operators.md)

## Documentation policy

The technical writing standard is [ASD-STE100 Issue 9](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf), dated 15 January 2025.
Use this policy for maintained documents, experiment guides, source guides and generated prose.
The manuscript uses its abstract for orientation and retains its scientific structure.

Start each document with three short sentences about its task, purpose and reader action.
Use the dictionary's approved word meanings, parts of speech and verb forms.
Use [defined scientific and software terms](docs/reference/glossary.md) in their stated contexts.
Classify technical nouns under rule 1.5 and technical verbs under rule 1.12.
Technical words still obey the standard's grammar and word-use rules.
If an approved word has the same meaning, use that word.
Use one term for each meaning.
In Issue 9, `CHECK` is an approved noun.
Use “make sure” or the precise glossary verb for the action.
Use `CONNECT` for a physical connection.
For record relationships, use “bind” in its defined technical meaning.
Do not expand a technical verb into a general dictionary exception.
Write code identifiers exactly.

Write active instructions with one action per sentence.
Put a necessary condition before the instruction.
Write procedural sentences with 20 words or fewer.
Write descriptive sentences with 25 words or fewer.
Use the standard's counting rules in section 8.

Count identifiers, quoted text, numbers with units and hyphenated terms as single items where that rule applies.
Count text inside parentheses separately as well as one item in the enclosing sentence.
In a vertical list, count the introduction and each item separately.

Use only simple verb forms and the dictionary’s approved forms.
Use an -ing form only within a defined technical noun.
Avoid contractions, omitted articles and ambiguous phrasal verbs.
Give an object's meaning before its details.
Keep each paragraph about one topic, with at most six sentences.
Write two sentences instead of using a semicolon.
Use a vertical list for a complex set of conditions.
Use a note for information alone.
For an actual safety instruction, identify the risk level and explain the consequence.

Put prerequisites and the first action before background.
Give the expected output, stops and next action.
Keep evidence limits beside the claims and actions they constrain.
Add **References and research** when the document depends on external work.
Change the owning template or command metadata for generated text.
Keep mathematical operands, units, cutoffs, independent units and negative findings during prose edits.

### Authoring template

```markdown
# Scientific task

This guide gives instructions for <the task>.
It supports <the workflow and purpose>.
Use it to <the first useful action>.

## Prerequisites

<Required software, editable inputs, permissions and input identity.>

## First action

<One instruction.>
<Exact command.>

## Output and stops

<Expected files or records, their interpretation and the first honest stop.>
<Evidence limit and next action.>

## References and research

<Primary source, DOI or URL, version and its role in this procedure.>
```

### Review and exceptions

Examine sentence structure, dictionary meanings and glossary usage as well as length.
Record each document's review coverage and unresolved findings in the external maintainer packet.
[Software aids](https://www.asd-ste100.org/STEsoftware.html) assist review.
A link check, word count or AI rewrite alone does not establish ASD-STE100 compliance.

These exceptions apply only to the identified content:

| Surface | Permitted exception |
|---|---|
| Command blocks, paths, returned values and code identifiers | Exact executable spelling and syntax |
| Equations and scientific notation | Exact mathematical symbols, operands and units |
| Quoted text and bibliography entries | Exact source wording, names and titles |
| License texts, contribution-license terms and upstream notices | Exact legal or required attribution wording |
| README mission metaphor | The requested Neptune, Toyota and civilisational-engine framing |
| Changelog and bibliography organization | Chronological entries or reference structure instead of the procedure template |

Surrounding explanations still follow this policy.
An exception does not change scientific meaning or excuse an inherited internal program name.
Keep frozen historical documents in their original source archive.
Label original record names as historical provenance when a maintained guide must cite them.
Use scientific task names for current actions.

## References and research

ASD Simplified Technical English Maintenance Group (2025), [*ASD-STE100 Simplified Technical English*](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf), Issue 9, 15 January 2025.
This specification gives the technical writing rules used in this policy.

ASD (undated), [*STE software*](https://www.asd-ste100.org/STEsoftware.html).
This source gives information about software aids for authors.
A software aid does not establish compliance with the specification.

## Development and release checks

Choose the [contributor guide](docs/v1.0/README.md) for the change and run its focused checks. The release maintainer runs the [portable and installed checks](docs/release/release-artifacts.md) on the selected source.

### Contributor checklist

Use the documentation URL in your installed distribution's metadata.
It identifies the instructions at that distribution's exact source commit.
For a source contribution, select that checkout and its locked environment.
Use the [supported interfaces](docs/development/compatibility.md#four-supported-surfaces).
Implement repository extensions through the [extension recipe](docs/development/extending-the-engine.md).

1. Declare the scientific contract, independent unit, cutoff, units and falsifier.
2. Keep observations, views and arms within their actual independent units.
3. State source, input, resource, execution and reveal prerequisites at their owning boundaries.
4. Select a documented route and explicit external output paths.
5. Run affected checks and retain their exact source and results.
6. Run the affected tests and select the [CI or extended profile](docs/development/ci.md) for the change.
7. Prepare the guide with the [authoring template](#authoring-template).
8. Record unresolved scientific and software findings beside their claims.
9. Submit the guide to the release documentation maintainer for final language review.

The release documentation maintainer owns final ASD-STE100 review and its external review record.
The author supplies scientific definitions and exact commands for that review.
An automated documentation check does not replace that review.
The release coordinator verifies acceptance before selecting a release.

### Supported repository route

Use the [programme index](programmes/README.md), [workflow catalogue](docs/reference/workflows.md), [configuration guide](docs/using/configuration.md)
and [results guide](docs/using/results-and-failures.md) as the public contributor conventions.
The root [agent instructions](AGENTS.md) give the same source map and preservation rules.
For a routine calculation, follow the [method recipe](docs/v1.0/add-method.md).
For a domain or native adapter, follow the [domain recipe](docs/v1.0/add-domain.md).
Keep local results and the additional issued-provider work distinct.
For a descriptive analysis route, reuse bounded source and array contracts with its own declared protocol and complete result census.
Retain source/environment identities, failures and independent scientific falsifiers.
Its completion receipt is development custody, not a study grant or qualification.

Run the affected focused tests with the already-selected locked environment:

```sh
uv run --no-sync pytest -m 'not native and not held' --fail-on-skip tests/test_workflow_discovery.py tests/test_worked_rc_extension.py
uv run --no-sync python scripts/maintain.py generate workflows --check
uv run --no-sync python scripts/maintain.py generate schemas --check
uv run --no-sync python scripts/check_documentation.py
```

The extension guide gives aggregate generator order. Inspect every generated diff.
Use [test profiles](docs/development/testing.md) for required optional/held boundaries with genuine prerequisites.
Push and PR CI use the bounded `ci` profile with exact installed-artifact checks.
Select integration and scale profiles explicitly for the corresponding workflow or capacity claims.
The [profile guide](docs/development/testing.md) defines their complete partitions and module shards.
A bounded CI pass does not establish complete portable critical coverage.
After the candidate settles, the [release procedure](docs/release/release-artifacts.md) runs the complete selected correctness and artifact gate.
The portable profile includes the installed worked example and states its evidence limits.
A separately selected scientific acquisition requires its own inputs, workflow acceptance, capacity and authority.
Final review binds retained scientific results without reacquiring them.
Do not repeat the full suite for a later prose-only edit. Bind that edit and its affected checks separately.
Preserve failed checks and genuine scientific negatives. Tests and synthetic authority establish software behavior, not scientific qualification.


Use the [tested Linux environment](docs/using/environments.md). From an unactivated
shell in the checkout:

```sh
uv sync --locked --python 3.11.14 --group reactor-example
uv run --no-sync ruff check src tests scripts
uv run --no-sync python scripts/maintain.py generate extensions --check
uv run --no-sync python scripts/maintain.py generate bindings --check
uv run --no-sync python scripts/maintain.py generate cli-reference --check
uv run --no-sync python scripts/maintain.py generate reference-fixture --check
uv run --no-sync python scripts/maintain.py generate operator-examples --check
uv run --no-sync python scripts/maintain.py generate workflows --check
uv run --no-sync python scripts/maintain.py generate schemas --check
uv run --no-sync python scripts/maintain.py generate integration-examples --check
uv run --no-sync python scripts/maintain.py generate recursive-examples --check
uv run --no-sync python scripts/maintain.py generate matrix-examples --check
uv run --no-sync python scripts/maintain.py generate rubisco-examples --check
uv run --no-sync python scripts/check_documentation.py
```

During editing, use the existing focused tests for the changed behavior.
For a single precommit portable suite, settle and stage the reviewed source.
Run the candidate checker before the final commit:

```sh
uv run --no-sync python scripts/maintain.py release candidate --output-dir /path/to/new-candidate-packet
```

Require passing tests, coverage and unchanged candidate bytes.
Commit that exact staged tree locally.
Use its evidence for the exact committed source.
The candidate and release tools use the sole checkout and verify the selected source.
They record the actual status and local plan separately.
An empty Git status is not a prerequisite.
Preserve any existing local plans in their declared custody.
Select new check, release and environment destinations outside the checkout.
Verify their actual filesystem, write access and capacity before the gate.
Use the [environment and storage guide](docs/using/environments.md#select-storage-and-reuse-an-environment) when selecting those destinations.

```sh
uv run --no-sync python scripts/maintain.py release committed --profile portable \
  --portable-evidence /path/to/new-candidate-packet/precommit-portable-evidence.json \
  --output-dir /path/to/new-release-packet
```

The artifact runner authenticates the original complete portable gate without repeating its tests.
It installs the locked environment and does generator and static-error checks.
It builds the wheel through the sdist and exercises the installed entry point outside the checkout.
Its manifest binds source, any selected tag, environment, logs, package inventory and artifact hashes.
The runner publishes no artifacts and changes no tags.

Keep the selected packet.
Select artifacts by their recorded hashes.
The [artifact guide](docs/release/release-artifacts.md) also gives the combined gate and failed-packet procedure.

[Native and held-input profiles](docs/development/testing.md) use separate jobs.
A selected profile fails when its required dependency or input is absent.
Portable results give evidence for only the portable profile.
Synthetic approvals under `tests/` provide software conformance fixtures.
They grant no operator authority.
For schema or provider changes, follow the [extension recipe](docs/development/extending-the-engine.md).

## Licensing of contributions

Unless explicitly agreed otherwise before submission, a contribution is made under the license applying to the destination file or directory:

- software and executable experimental machinery: **MPL-2.0**;
- project-authored documentation, manuscript material, and figures: **CC-BY-4.0**;
- project-generated evidence and data contributed to `evidence/`: **CC0-1.0**.

By submitting a contribution, you represent that you created it or otherwise have sufficient rights to contribute it under the applicable license.

Do not add third-party material with unknown provenance or license.
Make sure that its terms let you use it as intended.

## Source-file notices

New MPL-covered source files should include:

```
SPDX-License-Identifier: MPL-2.0
```

Where practical, they may also include the MPL Exhibit A notice.

## Reproducibility and evidence

Document the environment, entry point and required inputs for executable additions.
Read the [reproducibility guidance](REPRODUCIBILITY.md).

Routine scientific primary outputs, receipts and authorization records remain in guarded external custody.
Keep these records outside the source repository.
A released derivative requires review, complete provenance, permitted redistribution and an explicit evidence ceiling.
Record its exact producing source, configuration, inputs, environment and verification records.
Keep negative outcomes and causal cutoffs.
Keep private keys and raw held archives outside the repository.
Read the [release status](docs/release/release-status.md) and [scientific integrity guide](docs/reference/scientific-integrity.md).

The template at `configs/templates/evidence-provenance.yaml` may be adapted for a released evidence tranche.

## Third-party dependencies

For vendored or copied third-party material, record at minimum:

- upstream project or source
- source URL or identifier
- version or commit
- upstream license
- local path
- modifications, if any

See the [licensing and provenance policy](docs/reference/licensing.md).

## Registry and reference generators

The first two tools generate installed registries from the declarations under `methods/`, `domains/` and `adapters/`.
They need no external scientific input or service.
Install the Python dependencies declared in `pyproject.toml`.
From the target source checkout, use these commands:

```sh
uv run --no-sync python scripts/maintain.py generate extensions
uv run --no-sync python scripts/maintain.py generate bindings
```

Use that order.
The first tool reads the `EXTENSION` declarations in `extension.py` and writes `src/empirical_lawhood/execution/generated_extension_bundles.py`.
The second reads the executable declarations from those modules and the discovery aggregate.
It writes `src/empirical_lawhood/adapters/composition/generated_executable_bindings.py`.
For a drift check without writes, use:

```sh
uv run --no-sync python scripts/maintain.py generate extensions --check
uv run --no-sync python scripts/maintain.py generate bindings --check
```

The CLI reference generator reads the installed Click tree and exact metadata.
It writes `docs/reference/cli.md`.
It needs the target package and declared Python dependencies.
It needs no external scientific data or service.
Use:

```sh
uv run --no-sync python scripts/maintain.py generate cli-reference
uv run --no-sync python scripts/maintain.py generate cli-reference --check
```

`uv run --no-sync python scripts/maintain.py generate reference-fixture` regenerates the synthetic target reference campaign.
Its `--check` option compares the existing fixture.
The generator uses target typed constructors and test-only approvals.
`scripts/check_documentation.py` validates local Markdown and HTML destinations against shipped files.
It checks checkout imports, the public maintenance command and the unactivated-shell convention.
It checks maintained local Markdown anchors.
External URLs and PDF viewer fragments require separate review.

`python scripts/maintain.py generate operator-examples --check` verifies the four inert, explicitly
exposed [input examples](docs/reference/input-contracts.md).
The workflow and configuration-schema generators own their public projections.
Generate those projections before integration examples: the latter bind the
complete package, including generated resources, and the selected dependency lock.
When those bindings change, regenerate the current editable exposed examples.
Their scientific operands and effective streams remain unchanged; regeneration
creates no fresh units. Preserve any retained scientific inputs separately in
their original custody. The generator needs no historical input chain or
succession manifests.
`python scripts/maintain.py generate recursive-examples --check` verifies the recursive inquiry fixtures.
`api.operator_handoff` supplies the reviewed-record persistence and replay
helpers used by the [operator walkthrough](programmes/foundations/measurement-and-response/workflows/reactor-response/operation.md).
It supplies no authority decision, signing key, or automatic native execution.
