# Encounter a continuing Quake world with an EL IGUS

SPDX-License-Identifier: CC-BY-4.0

This guide operates one persistent EL participant in a populated QuakeWorld world.
It preserves ordinary inputs, actor organization, effects and their original timing.
Install the native stack, commission its interface, then start a fresh encounter.

The paired gallery workflow operates two ordinary participants and records how one participant's body can supply a condition for the other's inquiry. [Encounter 11](workflows/encounter/encounter-11.md)

Encounter 18 returns to stock E1M1 and DM6. Its three-terminal workflow follows cooperative succession, a rival changing an item’s return time and a teammate reporting a current observation. The recorder publishes an authenticated first-person reel with the scientific census. [Stock-map encounter](workflows/encounter/encounter-18.md) · [Reading the evidence and commissioning counts](workflows/encounter/stock-map-evidence.md)

Encounter 19 compares the setting seen by a sender with the setting its partner can see at receipt. Its gallery and stock-map controls follow what each participant can check and whether that check supplies a later experiment. [Making a common present](workflows/encounter/encounter-19.md)


## Scope and inherited initiation

The final actor starts a domain-neutral EL organisation with no Quake knowledge.
It has a finite declared initial-contact repertoire, typed ordinary sensory coordinates and ordinary packet/scene records.
Its conduct can create attributable records, raise a particular question, retain a scoped operation, reuse it,
or attempt to supply a missing condition for an unchanged downstream operation.
Learning is a possible second-order effect of this organisation and conduct.
There is no standing objective to maximise prediction quality, information gain, survival or a count of capabilities.
Ordinary activity can have no current question; inactivity after eligible work is exhausted is valid.
The [startup audit](startup-audit.md) gives the exact source trace, inherited choices and limits.

The actor starts with no Quake response coefficients, maps, routes, tasks, tactics or prior experience.
Its finite numerical families, record-origin work selection, bounds and body wiring are declared inheritance.
The [RC2/RC3 review](experimental-inheritance.md) and [earlier-study review](historical-inheritance.md)
inform those design choices without supplying any fitted law or encounter memory.
No reward, random explorer, neural policy or language model supplies its actions.
This is an executable candidate EL organisation; running it establishes neither qualified lawhood nor agency.
Scientific controls are later work for actual phenomena, not prerequisites to this open encounter.

One continuing world is one dependent history.
Frames, actions, bodies, reconnects and retention epochs are not independent trials.
An uneventful encounter is valid.
A broken observation path is an engineering fault.

FTR-00 and FTR-01 are complete.
Further molecular work retains its own unresolved scientific obligations.
Quake does not require a successful molecular forecast or biochemical assay.

## Prerequisites

Use the selected committed RC3 source and its locked Python environment.
Keep external output outside the checkout and `/tmp`.
The current source must match its committed census before native execution.
Use fresh configuration and work directories for this active composition.
Start a fresh actor with `el.online-organization.v5`. Its proposals bind both originating observations, the forecast comparison and the decision that used it.
The reader and viewer preserve the original v1 through v3 evidence. Live recovery requires the original source and native installation.
Verify the native installation and commission the selected source in a disposable world before the fresh run.

```sh
uv sync --locked --python 3.11.14
uv run --no-sync python scripts/operate_quake.py --help
```

Follow [native setup](workflows/encounter/native-setup.md) for pinned sources, patches, builds, licensed assets and stack configuration.
It produces a verified native installation manifest.
Use an ordinary EL player connection, standard Frogbots and ordinary human participants.
The separate spectator is only a capture source.
The native setup retains the supplied KTX Frogbots and DM6 route installation.
The configured population target counts ordinary participants; it does not promise four bots in addition to EL and people.

The application records gameplay and ordinary in-game communication.
Use the configured participant notice when inviting people to the selected server.
A chosen spectator view may be broadcast.
No chat or broadcast input returns through the viewer.

## 1. Configure a disposable commissioning run

Start the disposable server and ordinary client using the native guide.
Set these paths to the actual installation.

```sh
export EL_QUAKE_SOCKET=/absolute/runtime/el-quake.sock
export EL_QUAKE_INSTALLATION=/absolute/native/installation.json
export EL_QUAKE_COMMISSION=/absolute/work/quake-commission
uv run --no-sync python scripts/operate_quake.py initialize \
  --project-root "$PWD" --work-root "$EL_QUAKE_COMMISSION" \
  --socket "$EL_QUAKE_SOCKET" --encounter-id quake-commission \
  --duration-seconds 120
uv run --no-sync python - <<'PY'
import json, os
from pathlib import Path
path = Path(os.environ['EL_QUAKE_COMMISSION']) / 'quake.json'
value = json.loads(path.read_text())
value['native_build_manifest'] = os.environ['EL_QUAKE_INSTALLATION']
path.write_text(json.dumps(value, indent=2) + '\n')
PY
uv run --no-sync python scripts/operate_quake.py commission \
  --config "$EL_QUAKE_COMMISSION/quake.json" --seconds 120
```

The commissioning route uses a separate actor and directory.
Fresh configurations select two held requests of 32 and 48 ms on the same living body, followed by an ordinary zero-duration `scores` command. The report retains three original requests and terminal receipts, with onset-to-onset and end-to-onset spacing on the server simulation clock.
The report distinguishes client acceptance, actual integrated duration and unresolved contact.

A passing report requires ordinary observations, continuous recording, both measured held applications and the command dispatch receipt.
The actual integrated duration must be positive and must not exceed the requested allowance.
A final partial duration is permissible when the native frame grid cannot use the remaining allowance.
A partial prefix without a terminal receipt remains pending.
A receipt establishes native application, not a successful gameplay consequence.

Retain the native guide's disposable parity, human-departure and resource observations with this run.
Use the primary report to inspect actual elapsed time, persistence time, retained input bytes and peak batch size.
A short commissioning run does not establish multi-day capacity.
The existing free-space reserve and selected duration remain operational stops.

## 2. Start a fresh continuing world and actor

End the disposable server and client.
Start a fresh DM6 server with the selected bots and ordinary human access.
Use the same verified binaries, assets and configuration.
Do not import commissioning actor state.

```sh
export EL_QUAKE_WORK=/absolute/work/quake-encounter-01
export EL_QUAKE_SOCKET=/absolute/runtime/el-quake-final.sock
uv run --no-sync python scripts/operate_quake.py initialize \
  --project-root "$PWD" --work-root "$EL_QUAKE_WORK" \
  --socket "$EL_QUAKE_SOCKET" --encounter-id quake-encounter-01 \
  --duration-seconds 86400
uv run --no-sync python - <<'PY'
import json, os
from pathlib import Path
path = Path(os.environ['EL_QUAKE_WORK']) / 'quake.json'
value = json.loads(path.read_text())
value['native_build_manifest'] = os.environ['EL_QUAKE_INSTALLATION']
value['commissioning_config'] = str(Path(os.environ['EL_QUAKE_COMMISSION']) / 'quake.json')
# The disclosed automatic-respawn helper defaults to True.
# Set False here to disable that helper; EL retains ordinary button access.
value['auto_respawn'] = True
path.write_text(json.dumps(value, indent=2) + '\n')
PY
uv run --no-sync python scripts/operate_quake.py run \
  --config "$EL_QUAKE_WORK/quake.json"
```

The final route authenticates commissioning through its original external profile and immutable report.
It does not trust a copied JSON success flag.
The native installation and producing source must match the commissioned selection.
The recorder starts before the final actor receives its first ordinary input.
The final organization is new and empty; commissioning observations, actions and actor state are excluded.
The report lists scientific contacts separately from inherited automatic-respawn contacts.

The selected duration is an operational ceiling, not an actor-lifetime limit.
Change it before a new encounter or select an explicit recovery duration.
The default reserve is one GiB in the external storage profile.
Choose a larger reserve from the measured installation, recording and temporary-storage demands.

Ordinary deaths and respawns preserve actor organization.
Old-body requests cannot apply to a replacement body.
A default-on `auto_respawn` helper submits an ordinary bounded button request from fresh dead-body evidence.
Each request is marked `runtime_auto_respawn`, uses the same durable ledger and native authority checks,
and is excluded from the learner's scientific selection and transition attribution.
Unknown helper outcomes block new contacts; the helper never repeats an uncertain old request.
The recorder excludes observations through the helper's terminal receipt in native message order.
If a later observation still shows the same dead body after the client's and server's half-second intervals,
the helper can issue a new button press with a new request identity.
Disabling the helper does not disable buttons selected through EL inquiry.
A native server restart or world-generation change ends the current history.
Do not relabel the replacement world as uninterrupted continuation.

## 3. Inspect and export original records

These commands are read-only.
They neither contact the game nor replay actions.

```sh
uv run --no-sync python scripts/operate_quake.py status \
  --config "$EL_QUAKE_WORK/quake.json"
uv run --no-sync python scripts/operate_quake.py read \
  --config "$EL_QUAKE_WORK/quake.json" --epoch 1 --first 1 --count 4
uv run --no-sync python scripts/operate_quake.py operation \
  --config "$EL_QUAKE_WORK/quake.json" --request-id actual-retained-request-id
uv run --no-sync python scripts/operate_quake.py export \
  --config "$EL_QUAKE_WORK/quake.json" --epoch 1 --first 1 --count 4 \
  --output /absolute/work/quake-episode-01.json
```

`status` reads the last authenticated checkpoint.
For a complete bounded encounter, follow the [post-encounter analysis](workflows/encounter/post-encounter.md).
It does not infer current health from old files.
`read` and `export` include original primary segments, actual actor-delivery checkpoints and bounded prehistory.
`operation` reads one actual retained request, its prospective scientific proposal when present,
and at most sixteen receipts.
For a v3, v4 or v5 scientific request, `scientific_outcomes` lists up to sixteen linked records with their checkpoint references.
A supplier request can include a later consumer assessment or an expired requirement. Each bounded list reports its omitted count.
Scientific request IDs have the form `el.1`; helper IDs have the form `respawn.1`.
Select an ID that actually appears in the retained checkpoint or projection.
A v4 or v5 receiver trial has its own `trial_id`. Use `uv run --no-sync python scripts/operate_quake.py inquiry --config "$EL_QUAKE_WORK/quake.json" --trial-id trial.7` with a recorded ID to read its prospective selection, source cutoff and later outcome. This also works for passive observation windows.
For a v5 supply attempt, the same inquiry read returns the frozen pair, its consumer and their separate assessments.
The three operation reads expose the actual stage requests, native delivery and measured spacing. A stopped attempt can have fewer requests.

Choose at most sixteen segments per call.
Missing records, incomplete publication and stream gaps retain their original disposition.

The native raw JSON bytes remain inside each event's `raw_json` field.
Original network-packet bytes remain in the client message's `packet_hex` field.
Channel arrival, actor availability and native represented time have separate meanings.
The client connection does not establish a complete authoritative-world history.
The scientific checkpoint retains current organization, bounded response samples,
scoped operation packages, their frozen models and requirements, prospective questions/predictions,
assessments, ordinary-record availability and condition-construction records.
Availability alone is not recorded as causal use. Use records name the selected operation and the relevant record dependencies.
Native application is separate evidence from any predicted gameplay consequence.
Actual native frame integration can be shorter than the requested maximum duration;
the learner retains and conditions its response function on that measured dose rather than substituting the nominal allowance.

## 4. Stop and recover deliberately

Use an ordinary interrupt or the explicit recorder stop request.
Neither operation resets the server or injects a gameplay command.

```sh
uv run --no-sync python scripts/operate_quake.py stop \
  --config "$EL_QUAKE_WORK/quake.json"
uv run --no-sync python scripts/operate_quake.py status \
  --config "$EL_QUAKE_WORK/quake.json"
```

Recovery is explicit.
It requires the original configuration, current matching source and verified native installation.
It restores only the last authenticated actor organization.
It preserves unknown contacts and incomplete epochs.
It records the process interruption as a gap.

```sh
uv run --no-sync python scripts/operate_quake.py recover \
  --config "$EL_QUAKE_WORK/quake.json" --seconds 3600
```

A missing cursor can be rebuilt from authenticated checkpoints during recovery.
A corrupt primary record refuses.
An orphan epoch remains in place and the successor uses a fresh administrative epoch.
No archived observation or uncertain action is replayed.
The interruption clears current transition attribution while retaining previously learned, scoped organization.
New effects require fresh ordinary sensory context and a retired native pending-effect frontier.
An unresolved old contact blocks new contact and is never repeated to discover its outcome.
Fresh observations can resume inquiry after those conditions are met; the historical gap remains visible.

## 5. Connect the two-page viewer

The recorder publishes a bounded `released/public-view.json` projection.
It contains public source references, actual status, worldline samples and timing limits.
The organisation view shows selected work, retained questions when present, predictions, assessments,
candidate regularities, conditions of use, actual actions, operation repertoire and operative records.
The availability of a record is distinct from a record used by a selected operation.
Counters of model fitting do not serve as a progress measure.
The automatic-respawn setting and last helper contact are displayed separately.
It contains no effect authority, raw chat, private filesystem paths or native-control endpoint.
Publication failure leaves primary recording and the game running.

Use the viewer's documented prepare, publish, watch and serve commands.
Select `"youtube_video_id"` in the encounter configuration before the run if a stream is used.
The separate OBS/ezQuake capture process supplies that YouTube stream.
Its default alignment with actor status is unknown.
A live video is not evidence that its frames coincide with the latest EL status.

## Records and resource bounds

| Record or resource | Meaning |
| --- | --- |
| `manifest.json` | Original source, native installation, configuration and declared inheritance |
| `epochs/<n>/epoch.json` | Administrative boundary with the same world, actor and dependence root |
| `epochs/<n>/segments/<m>.json` | Immutable bounded original client deliveries and explicit gaps |
| `epochs/<n>/checkpoints/<m>.json` | Actual actor-delivery times, retained organization and pending effects |
| `operations/<request-hash>/` | Durable ordinary request, original receipts and exact prospective EL proposal when scientifically selected |
| `cursor.json` | Rebuildable latest-checkpoint selector; primary records remain authoritative |
| `public-view.json` | Disposable public projection; never an input to the actor |
| 128 response samples | The online organization's bounded response memory, separate from the investigator archive |
| 16 records per scientific category | Bounded working questions, predictions, assessments, prerequisites and actions |
| 256 action-statistics entries | Bounded retained response-use summaries; current response samples retain their entries |
| 32 messages per segment by default | Bounded publication batch; configurable within the accepted 64-message profile |
| 128 segments per epoch by default | Retention rollover frequency; epochs do not limit total actor lifetime |
| 16 unresolved effects by default | Pending-contact bound; completed terminal contacts leave the active frontier |
| 256 KiB per native message | Audited transport bound; oversized messages fail visibly |
| 1,024 messages and 8 MiB | Maximum queued raw intake while the recorder persists a batch. The socket reader can hold one additional bounded message while it waits for space. |

The socket reader timestamps each received message before buffering it.
The actor receives the original ordered inputs after primary publication.
A closed connection preserves the buffered prefix and records a gap when intake ends.

## Validation and limits

The focused Python controls use original guarded artifact publication and cold reading.
They cover causal delivery, source gaps, body/world identity, pending contact and interrupted rollover.
The actual online organization learns synthetic response samples, fits candidates and retains prospective assessments across rollover and recovery.
They also exercise the real viewer projection adapter.
Native engine fixtures and the installed commissioning route have separate evidence.

This implementation supplies an executable online inquiry and learning mechanism.
It does not establish an actual installed-game learning result, qualified empirical law, agency or a future interesting event.
Native compilation, installation, asset selection and actual commissioning remain local setup work.
A successful source build is not evidence of sustainable multi-day operation.
No full test suite, CI run, remote GPU task or fresh scientific acquisition is required by this handoff.

## References and research

- [Startup audit](startup-audit.md): selected active initiation, scientific choices and inherited organization.
- [Make a show reel](workflows/encounter/show-reel.md) from a loose demo or sealed encounter blocks.
- [Native setup](workflows/encounter/native-setup.md): pinned primary source, patch trace, licensed assets and installed checks.
- [Continuing-source contracts](../../../docs/development/continuing-sources.md): existing finite scientific ownership and unknown-effect semantics.
- [Package ownership](../../../docs/v1.0/architecture.md): the scientific, execution, storage and application boundaries.
