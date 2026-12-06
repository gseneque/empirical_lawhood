# View Rubisco and the Quake encounter

SPDX-License-Identifier: CC-BY-4.0

This guide starts the two-page EL Live viewer.
It presents released observations without control of an experiment.
Prepare the selected records before you start the server.

## Prerequisites and selected host

Use the selected RC3 checkout and its Python 3.11 environment.
The viewer uses the Python standard library and installed static assets.
It needs no Node package, frontend build, database, browser extension or private workbench process.
Node and Playwright are optional tools for the browser acceptance check.

The selected initial host is `http://127.0.0.1:8765`.
The two pages are `/rubisco` and `/quake`.
Keep the default loopback host for local use.
For an existing public host, proxy these exact routes through its HTTPS configuration.
Select public release fields before that deployment.
The development HTTP server does not provide account authentication or TLS.

The initial molecular source is `gp-coupled-release-20261120`.
Its released frame data and findings are in the photosynthesis records.
The completed FTR-01 circuit result appears as separate evidence context.
It supplies no molecular turnover, specificity or cost forecast.
The Quake page starts with an explicit unstarted state.

## 1. Prepare the two-page cache

Choose an empty output directory outside the checkout.
The command copies only the four selected public derivatives.
It records their exact hashes in `source-manifest.json`.
It does not read private molecular arrays or run a scientific assessment.

```sh
export EL_VIEW_CACHE=/absolute/work/el-live-view
uv run --no-sync python -m empirical_lawhood.api.live_view prepare \
  --repository "$PWD" --directory "$EL_VIEW_CACHE"
```

Expected outputs are `rubisco.json`, `quake.json`, `source-manifest.json`, `evidence/`, `bindings/` and `history/`.
The snapshot contract is `empirical-lawhood/live-view-snapshot`, version `1.2.0`.
The contract validates all rendered fields before publication.
The reader also accepts retained `1.0.0` and `1.1.0` windows.
It preserves their original fields without inventing operative state or record dependencies.
The initial Rubisco drawing is a labelled schematic.
The released derivative contains no atomic coordinates.

## 2. Serve the viewer

```sh
uv run --no-sync python -m empirical_lawhood.workbench.live_viewer \
  --directory "$EL_VIEW_CACHE" --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/rubisco`.
Open `http://127.0.0.1:8765/quake` in a second tab if required.
Direct page reloads use the same routes.
Press `Ctrl+C` to stop this viewer process.
That action does not stop the primary recorder or the native game.

The server loads prepared snapshots into memory once per changed source.
Visitor requests read that cache only.
The server does not import a native adapter, call an original scientific reader or expose a control endpoint.
All mutation requests receive HTTP 405.
`/health` reports the bounded cache and its observed load cost.
It reports viewer health only.

## 3. Attach the initial Quake encounter

Use the [Quake operating guide](../../programmes/interactive/quake/README.md) to install and configure the ordinary participant.
The encounter owner publishes `released/public-view.json` after primary publication.
That file uses `quake.encounter-view.v1`.
The actor never receives information from this viewer.

After the first primary publication, replace the unstarted selection once:

```sh
export EL_QUAKE_WORK=/absolute/work/quake-initial
uv run --no-sync python -m empirical_lawhood.api.live_view publish \
  --directory "$EL_VIEW_CACHE" \
  --source "$EL_QUAKE_WORK/released/public-view.json" \
  --programme quake --replace-selection
```

Then start the independent publisher in another terminal:

```sh
uv run --no-sync python -m empirical_lawhood.api.live_view watch \
  --directory "$EL_VIEW_CACHE" \
  --source "$EL_QUAKE_WORK/released/public-view.json" \
  --programme quake --interval 2
```

The publisher retains the same actor, encounter and dependence root across administrative epochs.
It refuses an unselected source replacement or a regressing sequence.
It accepts an identical retry without changing the original publication time.
A changed record at an existing generation and sequence is a conflict.
Skipped presentation sequences produce an explicit gap notice.
The notice does not imply that primary recording lost an event.

The recorder declares the meaning of its producer sequence.
For `checkpoint-with-emergency-slot`, even values identify authenticated checkpoints.
The following odd value can publish an emergency recorder-health notice.
That notice preserves scientific fields from the last authenticated checkpoint.
Reserved emergency slots do not create false missing-window notices.
Actual skipped checkpoint ordinals remain visible.
The producer sequence does not count scientific independent units or native events.
The viewer keeps the original observation count separately.
Its spatial worldline shows points without a line between them.
It does not infer continuity across gaps.

### Read the organisation and its conduct

An active encounter releases the organisation's `el.online-inquiry-view.v2` projection.
The outer transport field remains `learning` so retained recordings keep their original envelope.
That field name does not define the actor's purpose or supply a learning objective.
The viewer preserves released records without choosing an action, fitting a response or assessing a result.

**Selected activity and its record dependencies** shows the work actually selected by the actor.
It gives its operation, question, condition, input cutoff and available record sequences.
An ordinary exploratory contact can have no scientific question and no established operation.
Those absences remain explicit.
A historical v1 projection cannot supply this information and shows **Operative state unavailable**.

Eight bounded panels retain the organisation's records:

| Panel | Released content and its limit |
| --- | --- |
| Retained operations | Encountered relations, their required descriptions, local support and actual uses |
| Available records and their use | Available distinctions, their record sequences and the operations that require them; storage alone establishes no causal use |
| Recorded questions | Questions actually opened by the organisation, their input cutoffs and dispositions; ordinary conduct need not have a question |
| Sealed predictions | Predictions retained before the later assessment input |
| Later assessments | Recorded errors or missing outcomes, with their original proposal references |
| Regularities and applicability | Local candidate status and reported support; no independent qualification |
| Prerequisites and construction | Proposed, constructed, failed or unresolved conditions, including separate joined-use meaning |
| Selected actions | Recorded participant choices, purposes and record links; selection alone establishes no delivery or effect |

Open an entry's **Exact released record** to inspect its identifiers and numeric values.
Decimal strings retain their original digits.
Missing predictions, observations and errors remain unavailable.

Prediction rates use the requested intervention duration.
The organisation seals a response function before contact when it proposes a prediction.
The later assessment uses that frozen function with the measured delivered duration.
Thus its conditional rate can differ from the earlier displayed requested-duration rate.
The released support fields state both durations.

Each panel contains at most sixteen released entries.
The primary recorder owns the full sequence of published organisation checkpoints.

Displayed counts describe observations, transitions and prospective assessments within one continuing encounter.
The page does not use model updates as a progress measure.
These counts are not independent replications, a reward or a general learning score.
A locally supported candidate does not become a qualified response law through display.
A proposed prerequisite connection remains distinct from successful construction and from its downstream joined use.
An unchanged retained relation, the supplier's actual outcome and its later use have separate source records and identifiers.
The viewer shows these links only when the original source supplies them.
Missing, failed and unevaluable uses remain visible.

The automatic respawn setting appears separately from organisation-selected actions.
Its default is enabled.
To disable it, set `auto_respawn` to `false` in the selected encounter configuration before commissioning.
The [Quake operating guide](../../programmes/interactive/quake/README.md) gives the configuration and restart procedure.
The viewer has no control that changes this setting.
Automatic respawn is participant infrastructure, not a learned policy or an experimental success.

An absent projection shows **No organisation state has been released for this display window**.
It says nothing about activity beyond the released window.
A recorded or interrupted encounter retains its last released organisation with the original timing and status.
Recorder failure remains visible beside those retained records.

The initial encounter is exploratory.
No required discovery, skill, score or successful supply/use chain is a launch acceptance condition.
The [experimental inheritance](../../programmes/interactive/quake/experimental-inheritance.md) and
[older inheritance](../../programmes/interactive/quake/historical-inheritance.md) explain why reductions,
constructibility, delivery and realised use need separate readouts.
New scientific controls belong to later work when an encountered phenomenon motivates them.

## 4. Configure the broadcast

Set `youtube_video_id` in the selected Quake configuration before the encounter starts.
Use the eleven-character video ID, not a stream key or a private URL.
The encounter owner releases that ID with its camera binding.
The page uses the YouTube iframe API with controls, inline playback and the current page origin.
Autoplay is disabled.

Configure the broadcast and camera on the actual installation.
Confirm that the selected video permits embedding.
The player viewport remains at least 200 by 200 CSS pixels.
An unavailable player leaves the worldline and source records usable.
Paused, rewound, ended and restarted playback never relabels the EL status as synchronized.
This release always labels video/native alignment as unknown.
It does not offer an unsupported aligned mode.

For the installation acceptance, test the selected real broadcast.
Observe normal play, pause, rewind, end, restart and blocked embedding.
Confirm the actor and camera names.
If actor tracking fails, retain the unavailable or explicitly selected overview state.
Do not replace the tracked participant silently.

## 5. Read time and evidence correctly

| Display | Meaning |
| --- | --- |
| Activity | The source's unstarted, active, idle, completed, interrupted, unavailable or recorded state |
| Evidence disposition | The original scientific scope and current conclusion |
| Last substantive observation | The selected source date or actual observation timestamp |
| Actor availability age | Time since the recorded delivery to the actor; not native occurrence time |
| Viewer contact | The last successful HTTP read; not new scientific work |
| Published | The presentation publication timestamp; not molecular or native time |
| Recording | The recorder's own state and released coverage |
| Video | Independent media playback with unknown native-time alignment |

The default Quake freshness allowance is 120 seconds.
The dated Rubisco allowance is one day, but its exact UTC alignment is unavailable.
The Rubisco page therefore retains a dated result and unknown exact age.
A known age interval wholly beyond the allowance is stale.
An interval that crosses the allowance has uncertain freshness.
An interval ending exactly at the allowance remains within it.

Visible pages update source age each second, even when polling is paused.
Hidden tabs stop polling.
On return, the page computes source age before it requests another snapshot.
One active feed request is permitted at a time.
Failures back off from two seconds to a maximum of thirty seconds.
Source or generation changes clear the former fields.

The molecular plot contains all 248 released frame values.
Its horizontal axis is molecular model time in femtoseconds.
Its vertical axis is the maximum magnesium contact in ångströms.
Colours distinguish the eight named paths.
Lines join adjacent selected samples for display only.
The exact-value table preserves every source value and reference.
Four constructions and repeated frames do not become biological replication.

The renderer also accepts explicitly selected finite atomic coordinates.
Each atom needs its original identifier, residue, element and source reference.
Each displayed bond must name two selected atoms.
The static projection uses the supplied x/y coordinates.
It calculates no force, energy, bond assignment or trajectory.

## 6. Source replacement, withdrawal and recovery

For a new permitted run, first prepare its released `LiveViewSnapshot` through its owning reader.
Do that scientific read outside the refresh path.
Preserve exact values, source identity, evidence limits, material identity and timestamps.
Pass the prepared snapshot to `publish --programme rubisco` or `publish --programme quake`.
Supply a new generation and `--replace-selection` when the selected source changes.
No visitor control can make that selection.

A new Quake generation needs the same explicit replacement command from step 3.
Restart `watch` after that replacement.
Do not use a later publication time to repair a source timestamp.
Do not edit old immutable display windows in place.

To withdraw a displayed source:

```sh
uv run --no-sync python -m empirical_lawhood.api.live_view withdraw \
  --directory "$EL_VIEW_CACHE" --programme quake \
  --reason "The source release has been withdrawn."
```

Stop the publisher before a withdrawal.
Withdrawal clears the selected snapshot and its retained public display windows.
It also removes that programme's released evidence from the HTTP manifest.
The source's primary custody remains unchanged.
An expired release receives HTTP 410 and clears the displayed fields.
Missing, malformed or unbound current files receive HTTP 503.
The server does not expose raw internal errors or local paths.

A publisher outage leaves the last valid file dated.
A server outage affects presentation only.
After a restart, the cache independently verifies the selected publication receipt and evidence hashes.
To restore a permitted old display window, select its content as a new generation.
Retain its original observation time and label it recorded.
To roll back the app, restore its source revision and restart the viewer process.
Keep the data contract version compatible with that revision.

## 7. Bounds and focused verification

The selected presentation bounds are explicit display limits:

| Item | Bound |
| --- | ---: |
| One snapshot | 1 MiB |
| One selected released source/evidence file | 4 MiB |
| Worldline event window | 64 events |
| Organisation entries | 16 per record panel |
| Operative dependency sequences | 2,048 per selected work or operative record, each no later than its input cutoff; no truncation |
| Released organisation projection | 256 KiB |
| Spatial or molecular plotted samples | 256 points |
| Selected atomic coordinates | 256 atoms and 512 explicit bonds |
| Retained display windows | 32 per programme |
| Server cache refresh | 1 second |
| Normal browser poll | 2 seconds, active tab only |

These bounds do not truncate the primary recorder or constrain an actor lifetime.
Large public histories require a selected display window.
The coverage text states that selection.
Unknown source values and totals remain unknown.

Run these focused checks:

```sh
uv run --no-sync pytest -q tests/test_live_viewer.py
node frontend/check-live-viewer-model.mjs
```

The Python controls include a real released Rubisco record and the actual actor-to-viewer projection route.
They verify passivity, clock meaning, exact values, conflicts, ordering, expiry, source replacement and retained windows.
The JavaScript controls test source age below, at and above the allowance.
They include a 119-second observation displayed at 500 seconds under a 120-second allowance.

When Playwright and a compatible Chromium are installed, start the viewer and run:

```sh
node frontend/check-live-viewer.mjs \
  --url http://127.0.0.1:8765 \
  --output-directory /absolute/work/viewer-browser-check \
  --playwright /absolute/path/to/playwright/index.mjs
```

By default, the harness uses the Chromium installed by that Playwright package.
Use `--chromium /absolute/path/to/chromium` only for an explicitly selected compatible executable.

The harness uses the actual served pages at 320, 390, 736, 1024 and 1440 CSS-pixel widths.
It includes keyboard navigation, 200% zoom, source-value rendering and passive network checks.
Its test fixtures are software controls, not native encounter evidence.
The delivered source has no browser-rendered acceptance claim from this environment.
Chromium was absent and the permitted download returned HTTP 403.
The separate cloud preview was also unavailable under its URL policy.
Complete these installation-dependent checks on the selected local host.
Keep real broadcast commissioning separate from the disclosed player-state fixtures.

## References and research

- [Public molecular findings](../../programmes/biology/photosynthesis/records/gp-precursor-release.md) and [exact frame data](../../programmes/biology/photosynthesis/records/gp-precursor-release.json).
- [Completed FTR-01 circuit result](../../programmes/foundations/measurement-and-response/records/thermal-rc-response.md).
- Google, [YouTube player parameters](https://developers.google.com/youtube/player_parameters), consulted 25 November 2026.
- Google, [YouTube iframe API](https://developers.google.com/youtube/iframe_api_reference), consulted 25 November 2026.
  These sources define the embedding and player-state interface, not native-clock alignment.
