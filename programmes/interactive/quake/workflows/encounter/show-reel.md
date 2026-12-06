# Make a Quake encounter show reel

SPDX-License-Identifier: CC-BY-4.0

This guide gives instructions for a film of a recorded Quake encounter.
The film shows the investigator’s question, finding and observations beside the participant’s view.
Start with the [editable example](show-reel.example.json).

## Prerequisites

Use the RC3 source checkout and CPython 3.11.14.
Select the encounter configuration, its storage profile and the investigator’s witnesses.
Obtain the verified [native installation](native-setup.md) and its licensed Quake PAK files.
The capture build requires the retained ezQuake source, CMake cache and original build prerequisites.
On Linux, install FFmpeg with libx264 and AAC, FFprobe, Xvfb, xvfb-run, xauth, Mesa software GL and woff2_decompress.
Ubuntu supplies the last tool in the woff2 package.
The checkout supplies the Inter font.

```sh
uv sync --locked --python 3.11.14 --group quake-reel
```

Select a durable output parent outside the checkout and the encounter stores.
Use fresh names for each plan, capture build and film.
Set `REEL_ROOT` to that parent and `QUAKE_INSTALLATION` to the verified `installation.json`.
Run the following commands from the checkout.

## Build the capture client once

```sh
mkdir -p "$REEL_ROOT/scratch"
uv run --no-sync python scripts/operate_quake.py native replay \
  --capture --installation "$QUAKE_INSTALLATION" \
  --destination "$REEL_ROOT/playback" --scratch "$REEL_ROOT/scratch"
```

The build writes `replay.json` and a separate executable.
Each capture uses a private virtual display, local MVD playback and the selected first-person camera.

## Prepare the recipe

The example selects two recorded jump requests from encounter-07.
Copy it to your work directory.

```sh
cp programmes/interactive/quake/workflows/encounter/show-reel.example.json "$REEL_ROOT/recipe.json"
```

For a new encounter, replace its text and witnesses.
Set the source `config` path to the original `quake.json`.
Relative input paths resolve from the recipe’s directory.
Give each source a label, map name, player name and zero-based slot.
Select one demo form per source.

| Source | `demo` field |
| --- | --- |
| Loose original | `{"path":"source.mvd","sha256":"…"}` |
| Rolling encounter with a final closure | `{"closed":true}` |
| First N sealed blocks of a continuing or interrupted encounter | `{"sealed_blocks":10}` |

A prefix always starts at block one.
Record the source document path and SHA-256 digest in `documents` for each selected audit.
For a relocated loose archive, select its read-only `access_profile` and typed `root_contract`.
The contract binds the original publication namespace to the selected replica.
Follow [retained storage access](../../../../../docs/using/configuration.md#retained-storage-access-selections).

Write the question, finding and scope for each chapter.
Give each scene an ID, source, title, observation and frame count.
Select at least one original witness.

| Witness | Meaning |
| --- | --- |
| `{"trial":"trial.1167"}` | Inquiry selection at the actor’s recorded information cutoff, with the available assessments |
| `{"request":"el.906"}` | Request with its ordered native terminal, or its recorded cutoff when a terminal is unavailable |
| `{"event":[15,103,41966]}` | Recorder sequence in the selected epoch and segment |

Use `start_ms` for an absolute MVD start.
Alternatively, use `lead_ms` for the time before the first witness.
All edit times use milliseconds from the demo origin.
Each frame lasts 1/30 second.
Each cue uses `frame`, `demo_ms` or `witness`.
The witness index starts at zero.
Order the cues by their resolved frame.
Use a cue at frame zero for an opening caption.

## Resolve the evidence

```sh
uv run --no-sync python scripts/operate_quake.py reel-plan \
  --recipe "$REEL_ROOT/recipe.json" --output "$REEL_ROOT/plan"
```

Read `plan/plan.json` before rendering.
It records the actor, dependence root, source revision, input digests, cutoffs, outcomes and clock bounds.
Each omitted scene has a reason.
Keep unavailable and failed outcomes visible in the scientific account.
A witnessed absence can be an admitted scene.
A gap exceeding 120 ms between native markers prevents alignment across that gap.
An unchanged image or silent interval can remain in the film.

## Render and inspect the film

```sh
uv run --no-sync python scripts/operate_quake.py reel-render \
  --plan "$REEL_ROOT/plan" --playback "$REEL_ROOT/playback" \
  --output "$REEL_ROOT/film" --scratch "$REEL_ROOT/scratch"
```

The renderer reopens the selected evidence.
It checks the map, player, body, request frontier and clock of each frame.
Keep the complete film directory.

| Output | Use |
| --- | --- |
| `show-reel.mp4` | View the 1920 × 1080 film, its chapter marks and stereo game audio. |
| `recipe.json` and `plan.json` | Inspect the investigator’s text, evidence, timing and omissions. |
| `traces/*.jsonl` | Locate each presented frame in the original MVD by clock, native guard and byte offset. |
| `manifest.json` | Inspect the input and output digests, playback build, audio lengths and decoded-frame checks. |

Publication requires a full video and audio decode.
The first and last decoded frame of each cut must also match the corresponding composition.
A failed render publishes no film directory.
Change the recipe and resolve a fresh plan to change a cut.
Run the same selected plan again with a fresh output name to repeat the film.

## References and research

The design uses the Inter typeface, dark surface and gold accent of the [EL Blog](https://empiricallawhood.org/).
The [brand provenance](../../../../../src/empirical_lawhood/workbench/assets/brand-provenance.json) identifies the installed font.
The [Quake programme](../../README.md) describes the independent unit and the limits of the scientific evidence.
