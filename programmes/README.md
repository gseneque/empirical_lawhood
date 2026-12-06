# Explore the research programmes

SPDX-License-Identifier: CC-BY-4.0

This index groups the research by its scientific questions.
Each programme brings together findings, study designs, source records and supported workflows.
Choose a question below, or [run the first example](../docs/getting-started.md).

The five foundations synthesis studies ask when information lost from an observation matters to a later prediction. The results span stochastic matrices, a thermal circuit and a monitored chain. [Studies 1–5 and their run guides](foundations/README.md#foundations-synthesis-studies)

| Group | Programme | Scientific question |
|---|---|---|
| [Foundations](foundations/README.md) | [Emergent structure](foundations/emergent-structure/README.md) | When does structure support useful response prediction, and can preparation extend that use? |
| Foundations | [Measurement and response](foundations/measurement-and-response/README.md) | What must a measurement preserve, and can one operation supply another's requirements? |
| [Materials](materials/README.md) | [Room-temperature superconductivity](materials/superconductivity/README.md) | Which descriptions and preparation conditions could support a useful superconducting material? |
| [Energy](energy/README.md) | [Battery charging](energy/battery-charging/README.md) | What state and response knowledge permits a dependable later charging decision? |
| Energy | [Fusion](energy/fusion/README.md) | Which delivered interventions and observations support useful plasma control? |
| Energy | [Electricity grids](energy/electricity-grids/README.md) | Which network actions achieve the required operating outcome? |
| Energy | [Buildings](energy/buildings/README.md) | When does knowledge of a building improve comfort and energy decisions? |
| [Biology](biology/README.md) | [Photosynthesis — Rubisco](biology/photosynthesis/README.md) | Can an enzyme change improve carbon fixation while preserving discrimination against oxygen? |
| Biology | [Cell responses](biology/cell-responses/README.md) | Which observations support useful interventions in a new biological context? |
| Interactive | [Quake encounter](interactive/quake/README.md) | What does the inherited EL organisation actually do in a continuing ordinary-player world? |

## Read a programme

Start with the programme overview and its study table.
Each table links the **study design**, **findings**, **run guide** and **evidence availability**.
Software availability and scientific support are stated separately.
A historical result can exist without a public reproduction route.

A **study design (protocol)** specifies the question, independent units,
observations, analysis and outcome rules. Its status identifies whether it is
proposed, frozen for a named study or superseded.
A **run guide** gives commands and editable inputs for a supported operation.
A **finding** records what happened under the selected design, including
negative, missing and unevaluable outcomes.

Each programme owns three main locations:

- `workflows/`: task guides and their editable inputs.
- `records/`: scientific designs, results, source assessments and retained decisions.
- `reference/`, where needed: programme-specific technical formats.

Workflow directories are task bundles, not independent experiments or run archives.
Several workflows can contribute to one study.
The shared [recursive inquiry procedure](../docs/using/recursive-inquiry.md)
uses RC, battery and materials inputs from their respective programmes.
[Shared records](shared-records/README.md) preserve dated reports involving several programmes.

Search the experiment catalogue by public name or original label. Each entry gives its programme, title and scientific source. [Experiment catalogue](../src/empirical_lawhood/package_data/experiment-names.tsv) · [Lookup and citation](../docs/using/study-operators.md#name-an-experiment-and-cite-a-run)

## Use the engine

Follow the [researcher procedure](../docs/using/designing-and-running-an-experiment.md#researcher-procedure)
after choosing a supported guide.
Select its environment, operator profile and explicit input/output destinations.
Use the [workflow catalogue](../docs/reference/workflows.md) for all installed
workflow IDs and the [capability register](../docs/reference/capabilities.md)
for retained routes and their missing prerequisites.
The [paper source register](../paper/SOURCES.md) maps all twenty-two preprint
study families to current software and original evidence availability.

The RC3 rerun register maps the original paper, December studies and installed workflow guides to their inputs and accessible operations. [Rerun register](../docs/release/rc3-reruns.md)
