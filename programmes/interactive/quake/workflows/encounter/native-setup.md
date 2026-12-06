# Install and start the ordinary Quake participant

SPDX-License-Identifier: CC-BY-4.0

This guide installs the selected native Quake stack.
It separates participant input from server, spectator and viewer access.
Use the installer, then follow the encounter guide for commissioning and launch.

## Prerequisites

Select a Linux computer with an SDL2/OpenGL display and enough storage for the chosen duration.
Use the existing locked EL Python environment.
Supply legitimately acquired Quake `id1/pak0.pak` and `id1/pak1.pak`.
DM6 requires the registered-game assets.
The repository supplies no proprietary assets.

On Debian or Ubuntu, install the build dependencies:

```sh
sudo apt-get update
sudo apt-get install build-essential git cmake pkg-config \
  libsdl2-dev libgl1-mesa-dev libexpat1-dev libjpeg-dev libjansson-dev \
  libminizip-dev libpcre2-dev libpng-dev libsndfile1-dev libcurl4-openssl-dev \
  zlib1g-dev
```

The optional broadcast uses a separate ezQuake spectator and OBS Studio.
Install OBS through its official instructions for the selected operating system.
No browser, broadcast or GPU service is a native participant dependency.

## Build one source-bound installation

Choose a new directory outside the EL checkout:

```sh
export EL_NATIVE=/absolute/work/quake-native-rc3
uv run --no-sync python scripts/operate_quake.py native install \
  --directory "$EL_NATIVE" --id1 /absolute/legitimate/quake/id1 --workers 4
```

The installer fetches exact revisions, applies checked source edits, and builds all three native components.
It copies the ordinary game assets and the pinned KTX bot routes into a new game directory.
It retains `installation.json`, `native-source.json`, and the complete `build.log`.
A failed command stops the installer and retains its output.
Use a new destination after diagnosing a failed build.
Do not register unrelated binaries as the selected build.

The installed declaration is [native-pins.json](../../../../../src/empirical_lawhood/package_data/quake/native-pins.json).
The build script reads that declaration directly.
The selected revisions are:

| Component | Revision | Changes |
| --- | --- | --- |
| MVDSV | `c1f9a5eff8c3dc4890207863719292eceb510daa` | Own-player clock and lifecycle context; effect expiry, duration and impulse guards. |
| KTX | `b1b23a985dc2f1452ea2a6286760deada739de1b` | Body generation; continuing-world administration; EL respawn timer ownership. Frogbot decision code remains unchanged. |
| ezQuake | `f45e596cf063801b2b053692fac368d1eccec51f` | Bounded ordinary-player packet/state bridge and finite input transport. |

These are exact inspected sources.
The MVDSV revision supersedes the older source lead in the supplied plan.
A successful build does not establish installed gameplay acceptance.
The focused commissioning route establishes the selected installation's observable contacts.

For an already fetched fresh source tree, the underlying patch command is:

```sh
uv run --no-sync python scripts/operate_quake.py native prepare \
  --checkouts /absolute/work/native-sources \
  --manifest /absolute/work/native-source.json
```

The directory must contain `mvdsv`, `ktx`, and `ezquake` at the listed commits.
The script refuses modified tracked files and unexpected source anchors.
The source changes and their SHA-256 digests enter its manifest.
Verification checks that manifest against the generated, source-checked digest census shipped with this checkout.
It also checks actual upstream checkout revisions and protocol submodules.
Changing a manifest's own hashes cannot admit a different source patch.
The exploratory-organisation revision adds a bounded ordinary received-scene projection to the native bridge.
The earlier EL respawn-ownership change is preserved.
The dedicated-client input correction changes the pinned ezQuake build's desktop-status handling.
An earlier native installation must be rebuilt in a new destination and commissioned with this source selection.

## Start a disposable commissioning world

Choose a fresh private directory for this installation test:

```sh
export EL_QK_COMMISSION=/absolute/work/quake-commissioning
mkdir -m 700 "$EL_QK_COMMISSION"
"$EL_NATIVE/bin/mvdsv" \
  -basedir "$EL_NATIVE/game" -game ktx -port 27500 \
  +exec server.cfg +sv_demorecord el-commissioning
```

Run that command in a dedicated terminal.
The selected configuration starts DM6 with ordinary deathmatch consequences and standard Frogbots.
The explicit `el_continuing` mode prevents automatic time-limit replacement and last-player reset.
It does not disable damage, gravity, items, weapons or death.
Map voting and administrative control remain disabled for ordinary participants.
`k_fb_autoadd_limit 4` fills the ordinary participant census to four after a real player joins.
EL is that actual ordinary player connection, rather than a filler human or a server bot.
Human players can join and leave that world.

In another terminal, start the dedicated ordinary client:

```sh
export EL_QUAKE_SOCKET="$EL_QK_COMMISSION/bridge.sock"
export EL_QUAKE_BRIDGE_ID="$(uv run --no-sync python -c 'import uuid; print(uuid.uuid4().hex)')"
export EL_QUAKE_SERVER=127.0.0.1:27500
"$EL_NATIVE/bin/ezquake" \
  -nohome -basedir "$EL_NATIVE/game" +exec el-client.cfg
```

The native client opens a mode-0600 Unix socket.
It waits for the recorder's connection before joining the selected server.
Use the encounter's `commission` operation with this socket and `installation.json`.
The commissioning operation supplies an explicitly exposed finite engineering contact.
Its bytes, actor state and trajectories must not enter the final actor's retained organisation.

Do not use the dedicated client's keyboard or console as an actor input route.
The bridge suppresses keyboard/mouse movement and uses neutral controls when no effect is admitted.
The dedicated client also clears the desktop chat and away flags. MVDSV masks attack
while either flag is set. This lets a recorded button reach the game when the operator
opens a terminal, leaves the client console open or minimizes the window.
Human and spectator clients still publish their normal desktop status.
Native physics continues during that neutral input.
Do not auto-respawn the final actor with an operator key.
A respawn uses an ordinary admitted button request when such a request actually exists.

Before final launch, inspect ordinary damage/death, respawn, simultaneous primitives, chat, human departure and return.
The prepared commissioning records and source controls identify the exact expected results.
Do not claim a gameplay check from a software fixture.
The initial encounter uses the declared online EL bootstrap in the separate actor process.
Its first models contain no Quake laws, map knowledge, opponents or task objective.

## Start the fresh encounter

End the commissioning client and server normally.
Use a different output directory, a fresh socket pathname, and a fresh client bridge identifier.
The bridge never removes an existing socket pathname.
Do not carry commissioning checkpoints into the final actor.

```sh
export EL_QK_RUN=/absolute/work/quake-encounter-01
mkdir -m 700 "$EL_QK_RUN"
"$EL_NATIVE/bin/mvdsv" \
  -basedir "$EL_NATIVE/game" -game ktx -port 27500 \
  +exec server.cfg +sv_demorecord el-encounter-01
```

In a second terminal:

```sh
export EL_QUAKE_SOCKET="$EL_QK_RUN/bridge.sock"
export EL_QUAKE_BRIDGE_ID="$(uv run --no-sync python -c 'import uuid; print(uuid.uuid4().hex)')"
export EL_QUAKE_SERVER=127.0.0.1:27500
"$EL_NATIVE/bin/ezquake" \
  -nohome -basedir "$EL_NATIVE/game" +exec el-client.cfg
```

Start the encounter recorder using the manifest and CLI in the [programme guide](../../README.md).
The source bridge connects after primary custody has opened.
It supplies no first question, movement pattern, reward or task.
The configured actor owns prospective work selection and retained learning.
A human can join with an ordinary client at `127.0.0.1:27500`, or the configured LAN address.
Explain the recording and any broadcast to participants before they join.

Do not wrap the authoritative server in an automatic restart loop.
A new server process has a new unpredictable world identity.
Its loss ends the old world's continuity.
Reconnection advances native player identity while retaining only the explicitly restored actor organisation.

## Automatic respawn selection

The generated encounter configuration sets `auto_respawn` to `true`.
To disable the automatic helper, set that value to `false` before the first run.
Recovery requires the original exact configuration.

The helper requires a delivered dead-body observation and the corresponding native body identity.
It submits a bounded ordinary button contact through the same recorder, expiry and application guards as every other contact.
The original request declares `runtime_auto_respawn` as its origin.
It is an inherited substrate accommodation, not an EL-selected experiment or a learned respawn rule.
Unknown effects prevent another automatic request.

The pinned KTX game ordinarily forces a respawn after a native delay.
The patch disables that forced branch only for the `el_actor=EL-IGUS` participant in the selected continuing mode.
Thus `auto_respawn: false` has a real effect.
Ordinary button-driven respawn remains possible, including a button selected by the learner.
Other participants retain their native forced-respawn rule.

## Action and timing contract

[The typed action declaration](../../../../../src/empirical_lawhood/domains/quake/native_contracts.py) is the single ordinary-command census.
The patch generator derives the native command lists from it.
It exposes simultaneous forward, side and vertical movement, three view angles, buttons and byte impulses.
Buttons include attack, jump, use and the client's attack2 bit.
The selected game determines which ordinary bits and impulses have an effect.
The transport does not encode tactics or manoeuvres.

Movement is quantized through the client's ordinary `MakeChar` rule and bounded to -508 through 508.
View angles use the normal pitch bounds and 16-bit angle encoding.
The original request remains separate from that encoding.
The finite `duration_ms` is a maximum integration allowance, capped at 250 ms per request.
A native frame larger than the remaining allowance receives neutral controls for its complete duration.
Therefore, a requested 100 ms may produce a smaller actual integrated duration.
The receipt reports requested, client-encoded and server-integrated amounts separately.
It never adds time to compensate for a late worker.

Every request binds the client instance, world boot identity, map generation, native connection and body generation.
The native server checks its own clock, identity and duration budget at application.
It checks again after game pre-think, where death or respawn may change the body.
Revocation clears the old entity's button and impulse fields before later processing.
The own receipt also retains `server_prethink_contacts` separately from integrated movement milliseconds.
A valid button may cause respawn during pre-think, followed by correct suppression of new-body movement.
That is a real contact with zero later physics integration; its terminal receipt is partial, never a false nonapplication.
One impulse is admitted once per finite request, including native command splitting.
The server preserves ordinary speed checks and the ordinary new-command weapon path.
Receipts bind the original request ID and sequence to cumulative contact and integration counts.
They also retain first and last server-dispatch clock values for those events.
These are actual server simulation coordinates at dispatch, not an invented continuous integration interval or client prediction-time mapping.
An impulse occurs once, while movement, angles and buttons repeat in each admitted native command.
Receipts retain both `requested_impulse` and `server_received_impulse`.
Positive movement duration cannot establish delivery of an impulse from a lost first packet.
The generic `control_values_received` fact is false for that case, and the response is unevaluable for that selected intervention.

The EL path disables historical user-command recovery from dropped network packets.
A missing effect is not reconstructed by resending an impulse or old movement.
This changes loss-recovery behaviour relative to an unmodified human client.
It provides no additional movement time or bot retry.
Retain the resulting missing or partial contact as such.
Do not describe packet-loss behaviour as identical to the stock client.

After a recorder reconnect, the surviving native client can announce its latest finite disposition again.
It waits for a fresh own-context server packet before that announcement.
The request identity and actual application timestamps remain unchanged, and the record states `reannouncement: true` and `effect_replayed: false`.
No command is resent.
Superseded or mismatched-world effects remain unresolved.

The upstream ownership audit follows these paths:

| Native path | Observed ownership at the selected source |
| --- | --- |
| `MVDSV SV_RunCmd` | Speed-check exemptions and blocked-movement retries require `isBot`; EL remains an ordinary network player. |
| `KTX BotStartFrame` | Rocket-jump selection, weapons, firing and movement commands occur inside the Frogbot branch. |
| `KTX BotPreThink` / `BotsThinkTime` | Shared bookkeeping remains native. Combat-jump and automatic action selection require the bot flag. |
| `KTX BotClientEntersEvent` | Shared bot-target bookkeeping exists for ordinary participants, but remains server-private. The actor receives none of these fields. |
| `KTX ClientDisconnect` / `CheckDefMap` | The selected continuing mode and map lock suppress administrative reset when people leave. |
| `ezQuake CL_SendCmd` | Actor primitives enter ordinary encoding, prediction ancestry and network transmission. No server bot-command API is used. |

The native receipt states are:

| State | Meaning |
| --- | --- |
| `accepted_by_client` | The client accepted the finite request. Native application remains unconfirmed. |
| `encoded_for_transport_application_unconfirmed` | The client encoded its permitted frames. This is not a server receipt. |
| `partially_applied`, `terminal: false` | The server reports an actual integration prefix. More of the finite request may still apply. |
| `applied`, `terminal: true` | The selected integration allowance or ordinary command dispatch is confirmed. Consequences remain separate. |
| `partially_applied`, `terminal: true` | Native expiry closes a known partial contact. The smaller duration is retained. |
| `not_applied`, `terminal: true` | Native expiry and the retained request frontier establish nonapplication. |
| `refused`, `terminal: true` | The client refused the request before admission. A well-formed request retains its ID, sequence, requested duration and impulse. Applied duration and pre-think contacts are both zero. |
| Missing or superseded receipt | The effect remains uncertain. No replay is permitted. |

The `operation` command returns contact replies and ordered terminal receipts.
Each ordered terminal links to its original primary segment and event sequence.
When the same native packet also answered the synchronous request, it appears once.
Older encounters can take longer to inspect because the reader searches their original segments.

The recorder checkpoints its actor before each contact. Large actor states use a
full archive at least every 32 checkpoints within an epoch. Intervening checkpoints
can reference equal byte ranges in that single authenticated base. The status, read
and recovery commands verify the digest of the reconstructed full state.
At the selected duration the recorder uses the last half second (or one tenth of a shorter run, whichever is less)
to receive outstanding replies. The run report includes the maximum client-state delivery age and the
number of states delivered after the 500 ms freshness limit.

For a planned shutdown, stop the recorder first and wait for its closure report before closing the client or server.
An unexpected bridge closure ends the recording with a nonzero exit and a retained continuity gap.
Use `status` to inspect the last checkpoint. Starting a different server world requires a fresh encounter.

An ordinary command uses a separate zero-duration contact.
The command census covers the selected matchless player's communication and permitted status/vote controls.
It excludes administration, cheat assignment, route inspection, spectator control, demo downloads and arbitrary console evaluation.
A server refusal is a genuine ordinary result.
Protocol negotiation and client userinfo remain native client duties outside the actor command surface.
The server retains their original handling; this is not a general sandbox for an operator typing into a native console.
Weapons and ordinary respawn remain available through the primitive surface from the start.

The generic method receives eleven opaque actuator declarations from the [adapter](../../../../../src/empirical_lawhood/adapters/quake/observations.py).
Six axes admit fractions from `-1` to `1`. Finite initiation uses the endpoints and zero.
Three axes map to native movement with gain 508.
Three axes add 15 degrees per selected unit to the current native input view angles.
Zero preserves the current view angle.
Four binary coordinates map independently to the ordinary button bits.
The last coordinate exposes every byte impulse, 0 through 255, as a categorical choice.
Numeric contacts default to 64 ms. Constructed held contacts select 1–250 ms. Movement rounds to the nearest multiple of four native units, ties to even. An allowed ordinary command uses zero duration and a separate dispatch receipt. Native commissioning measures two held contacts against the server integration clock and verifies a zero-duration `scores` dispatch.
These coefficients declare actuator wiring and timing, not learned world laws or game tactics.
The native adapter refuses a selection when the current input angle reference is unavailable.

## Observation contract and information boundaries

The selected representation is **structured ordinary-client information**.
It is not a claim of pixel-identical human perception.
The native bridge records accepted server packet bytes before parsing and adds the client's own current state.
Those packet bytes retain ordinary entities, sounds, damage, events, item/stat updates, communication and later corrections.
Protocol precaches and automatic client negotiation are declared interface inheritance.
Client-state snapshots require a changed prediction clock, accepted-packet frontier or body generation.
The bridge does not duplicate unchanged state at the native frame limiter's polling rate.
It excludes spectator and demo-playback state from this participant route.
Every accepted ordinary server packet remains a separate retained input.

The current generic organisation consumes twenty anonymous typed coordinates from the adapter.
They contain own predicted position, velocity and view angles, followed by ordinary delivered HUD, inventory and weapon-animation state.
Angles are periodic, weapon/model/frame identities are categorical, and inventory is a bitset.
Categorical values are not supplied as metric distances, and angular differences respect the declared period.
The adapter retains each coordinate's native origin and unit declaration outside the generic method.
Missing data remain missing.
The method receives opaque identities, source time and context identifiers, rather than native field names, map labels or game rewards.
Body changes break transition attribution while scoped retained operations remain part of the continuing organisation.
The actuator uses `input_view_angles` from `cl.viewangles`; sensory view angles use the separately predicted `cl.simangles`.

The native bridge additionally supplies `ordinary_scene` only when its received packet frontier changes.
Its player collection uses the current parsed client frame, excludes the own player and rejects stale player records.
Its entity collection uses the valid received delta frame, including the pinned client's replacement-delta path.
That cache can still represent an earlier accepted entity frame when a later update is unusable.
The native `entity_packet` provenance retains that frontier; collection availability is not a claim of a fresh authoritative-world observation.
It never reads the authoritative server entity array or queries map/collision geometry.
Each player row contains the ordinary slot identity, origin, velocity, model, frame, skin and effects.
Each entity row contains the ordinary entity identity, origin, angles, model, frame, skin and effects.
These are received protocol/cache values, not interpreted opponents, objects, affordances or goals.
The generic method receives opaque collection records `r1` and `r2`; it does not inherit a scene-specific parser or tactics.
The exact schema and bounds are in the [adapter](../../../../../src/empirical_lawhood/adapters/quake/observations.py).

The projection contains at most 1,024 entity rows.
An invalid or over-limit entity frame explicitly supplies an unavailable value, never a silently truncated complete scene.
An empty complete collection means observed emptiness; no newly supplied scene means no new scene record.
Unavailable values revoke the corresponding current record.
The original accepted packet bytes remain separately retained and delivered as opaque `r0` records, bounded to one legal packet.
The generic organisation can retain these records and make an exact record distinction a scoped condition after a failed use.
Mere receipt or a changing packet digest supplies no intrinsic reward and is not called semantic use.
No claim is made to decode packet bytes into acoustic, linguistic or other rich concepts.

A server PVS packet can contain an entity obscured by geometry or outside the current camera.
Such ordinarily delivered state is available in this selected representation.
It must not be labelled rendered visibility.
The actor receives no map file, Frogbot route, server entity array or private collision query.
Sounds remain their exact protocol records and indices, rather than a claim of decoded acoustic perception.
The source census does not omit them merely because they lack a displayed marker.

Own clock, body, connection and effect-consumption metadata are an explicit interface extension.
They appear in the ordinary packet bytes and are actor-visible.
They disclose no other participant's hidden state or future outcome.
Do not label those bytes investigator-only.
MVD, spectator imagery, YouTube chat and full native logs remain outside the actor route.

The source records distinguish:

- `client_time`: the client's monotonic publication time.
- `received_monotonic_ns`: the Python receiver's actual arrival time.
- `server_time`: the latest received own-context server clock, with its world identity.
- `represented_client_prediction_time`: the client's prediction-time coordinate for its displayed own state.
- `incoming_sequence`, `incoming_acknowledged` and `outgoing_sequence`: ordinary estimator and command ancestry.

No exact mapping between these clocks is invented.
An old server context is not a fresh world observation.
A correction arrives as a new packet and cannot replace an earlier actor input.
The native acceptance clock and request expiry use actual server coordinates.

The socket and its parent directory restrict peer access.
The actor process receives the socket and its own custody directory.
Run it under a dedicated operating-system identity or a selected process sandbox when untrusted actor code is introduced.
The shipped generic learner has no plug-in loader, filesystem exploration or native engine handle.
Python object boundaries alone do not constitute an adversarial operating-system sandbox.

## Passive capture and recorder independence

Use a separate spectator client process from the selected build.
Remove the actor bridge variables from its environment:

```sh
env -u EL_QUAKE_SOCKET -u EL_QUAKE_BRIDGE_ID -u EL_QUAKE_SERVER \
  EL_QUAKE_OBSERVER_USERID=VERIFIED_NATIVE_USERID \
  "$EL_NATIVE/bin/ezquake" \
  -nohome -basedir "$EL_NATIVE/game" +spectator 1 +cl_hightrack 0 +connect 127.0.0.1:27500
```

Replace `VERIFIED_NATIVE_USERID` with the actor's current numeric `connection_generation` from the recorder.
After the spectator joins, run `users` in its console and verify that userid belongs to the ordinary `EL-IGUS` participant.
Then run `track VERIFIED_NATIVE_USERID` with that numeric value.
The passive native guard checks both userid and the observed `el_actor=EL-IGUS` userinfo.
It refuses another target and unlocks permanently for that observer process when the participant disappears, the slot is reused, or the observer loses its server connection.
It never selects another player as a substitute.
After an actor reconnect, verify the new recorded connection identity and start a new spectator process with the new userid.
This is explicit observer configuration, not automatic actor identity discovery.
Keep the public tracking label unknown until capture has actually been checked; an unlocked view is `overview` or `unavailable`, not actor tracking.
Record a camera change or tracking loss.
Select `actor-tracked`, `overview`, or `unavailable` from the actually verified capture state.
Bind the camera reference and capture segment in the released media configuration.
Test the selected YouTube identifier in the viewer after enabling embedding.
Configure OBS to capture this spectator and publish to the selected YouTube stream.
Keep stream credentials outside the source tree and projection JSON.
The viewer consumes only the public video identifier.
A video outage does not stop the native participant or primary recorder.

MVD records go to `game/ktx/demos`.
The selected configuration removes the engine's default per-file and directory recording ceilings.
Select the actual disk budget and stop policy in the encounter manifest.
The primary recorder enforces its own resource ceiling.
MVD does not replace actor-delivered packets, request custody, retained organisation or complete authoritative-state recording.

## Verification and limitations

The RC3 handoff archive preserves the prior source selection's `native-validation.json` and
`native-ktx-respawn.json` in `handoff/verification/quake-active/`.
Their full-translation-unit syntax checks do not certify the newly edited scene function.
This revision inspected the exact pinned ezQuake headers and replacement-delta declarations and
compiled the actual new scene function against a disclosed minimal native/JSON seam.
That focused fixture checks own/stale-player exclusion, complete versus unavailable collections,
legacy and replacement-delta entity paths, and over-limit refusal.
The changed adapter tests check type declarations, raw bytes and explicit record unavailability.
The [focused native/interface tests](../../../../../tests/test_quake_client_bridge.py) contain these executable checks.
The archived implementation verification packet records their actual commands and limits.
The exact changed bridge digest is bound in the shipped native source census.
A complete native build and the installed socket/gameplay checks remain dependency commissioning on the selected host.
The new source has not been accepted through an old installation's successful flag.

No game assets, native gameplay session, OBS broadcast or YouTube stream were acquired or run during implementation.
Those checks belong to dependency installation and configuration on the selected host.
No full test suite or CI was run.

## References and research

- [MVDSV selected source](https://github.com/QW-Group/mvdsv/tree/c1f9a5eff8c3dc4890207863719292eceb510daa): `sv_user.c`, `sv_send.c`, `server.h`, and its build definition.
- [KTX selected source](https://github.com/QW-Group/ktx/tree/b1b23a985dc2f1452ea2a6286760deada739de1b): ordinary command flags, lifecycle, Frogbot ownership and DM6 routes.
- [ezQuake selected source](https://github.com/QW-Group/ezquake-source/tree/f45e596cf063801b2b053692fac368d1eccec51f): packet parsing, user-command encoding, native frame clocks and build definition.
- [OBS official quick start](https://obsproject.com/kb/quick-start-guide): separate native capture and broadcast setup.
- [YouTube embedded player parameters](https://developers.google.com/youtube/player_parameters): the viewer's public video identifier and player behaviour.

## Record a day with five-minute XZ blocks

Select a new encounter and its commissioning world. Select the same verified native installation for both. Put the native game directory, demo and final archive on the recording volume.

Set `duration_seconds` to `86400` for the encounter. In the operator profile, bind the required mount, its volume identity and its free-space floor. Add this selection to each encounter configuration. Give each world its own demo, private staging directory, source identity and Unix socket.

```json
"rolling_retention": {
  "format": "quake-xz6-v1",
  "block_seconds": 300,
  "demo": "/selected/native/game/ktx/demos/encounter.mvd",
  "staging_directory": "/selected/fast-disk/private-encounter-staging"
}
```

Create the staging directory with mode 0700. Set `released_projection` to its `released/public-view.json`. The journal makes primary records durable before actor delivery and contact. Its active and queued journals have a combined two-GiB limit. The recorder checks the configured free-space floor on both volumes. The final projection, run report, original native demo slices and verified XZ blocks reside on the recording volume. Keep the selected staging directory through recovery and closure. A fast recording volume can also host the journal directly when the configuration omits `staging_directory`.

Run the three roles in separate terminals, using the same configuration and loopback port.

```sh
uv run --no-sync python scripts/operate_quake.py rolling-role --config "$EL_QUAKE_CONFIG" --port 27502 server
uv run --no-sync python scripts/operate_quake.py rolling-role --config "$EL_QUAKE_CONFIG" --port 27502 client
uv run --no-sync python scripts/operate_quake.py rolling-role --config "$EL_QUAKE_CONFIG" --port 27502 recorder
```

Use the `commission` role in the disposable world. At the selected duration, the recorder closes its evidence and the launcher closes its server. The server terminal verifies the complete native demo before it releases the raw copy. The client window can then close. If the recorder stops early, preserve the same client and server for an explicit `recover` decision. Recovery retains its gap and uses the remaining original time window.

Inspect block counts and storage with `archive-status`. After a server interruption, `finalize-demo` retries the verification of the original raw file. The server lock protects a demo in use. Restore a finished run to a new destination with space for the original loose files.

```sh
uv run --no-sync python scripts/operate_quake.py archive-status --config "$EL_QUAKE_CONFIG"
uv run --no-sync python scripts/operate_quake.py restore-archive --config "$EL_QUAKE_CONFIG" --output /selected/new-restoration
```

Use `restore-demo --config CONFIG --output NEW_MOVIE.mvd` to recover the native recording alone.
This operation needs space for one movie.

The usual `status`, `read`, `operation` and `inquiry` operations read both hot and sealed originals. To convert an earlier loose encounter, use `archive-closed --config CONFIG --demo ORIGINAL.mvd --output NEW_ARCHIVE`. Use `restore-closed --archive NEW_ARCHIVE --output NEW_DIRECTORY` to reproduce and compare its complete file catalogue and demo. The source stays under its original storage profile.

For a long movie, build the optional playback executable with `scripts/operate_quake.py native replay --installation INSTALLATION --destination NEW_DIRECTORY --scratch BUILD_PARENT`. Open the restored MVD with that executable. It uses the native buffered file reader. The build recipe uses the verified ezQuake source and records its separate executable digest.

### Situated participant and decision replay

Set `inquiry_profile` to `participant-coarse-graining-v1` in the fresh and disposable commissioning configurations to select the situated participant. The manifest records its instrument digest. Commission the selected source and native installation together. Each new scientific world starts with empty participant memory.

Two read-only operations follow the choices and comparisons to their original operands. Select the checkpoint carrying the decision record, or the native request ID of an issued numerical forecast.

```sh
uv run --no-sync python scripts/operate_quake.py decisions --config "$EL_QUAKE_CONFIG" --epoch 1 --segment 2
uv run --no-sync python scripts/operate_quake.py compare-forecast --config "$EL_QUAKE_CONFIG" --request-id el.1
```

The decision reader checks the full proposal against the recorded digest and identifies inhibited opportunities. Its local rule comparisons start at the factual cutoff. The forecast reader reports coverage, receipt-conditioned errors and missing comparators. [Participant design](../../../../../docs/development/online-el-organization.md)

### Component omission and return to an originating question

Select `participant-procedure-omission-v1` for both the commissioning world and the new encounter.
Set `commissioning_profile` to `held-pair-command-and-signed-pitch`.
The fixture verifies eight ordinary pitch observations between client acceptance and the terminal receipt.
It retains the signed input, predicted view and measured delivery for each target.
These include the two signed stops and a wrapped target.

A blocked question can reserve a numerical turn to measure an earlier operand.
One subsequent construction turn can use that measurement for the originating question.
A newly nominated scene question can reserve one existing row tenure for at most six source seconds.
Each collection retains its eight-place limit.

A compound contact with two measured origins or a retained gated pair can supply an omission inquiry.
The participant keeps its receiver, gate, requested durations and observation phase.
It removes one active control from one step.
Two disjoint matched pairs must each exhibit the receiver event, with opposite orders.
A matched disagreement ends the inquiry.
The selection of a simpler contact requires a later eligible opportunity on the same entry conditions.
The original procedure and its measured history remain accessible.

Read the participant's assignments and the separately specified pitch comparison through a verified block.
The comparison counts the requests in each order and reports combinations without a matched control.

```sh
uv run --no-sync python scripts/operate_quake.py component-readout --config "$EL_QUAKE_CONFIG" --through-block 1
```

The public decision reader also compares ordinary and reserved service at the same recorded cutoff.
A scene rotation record identifies the row retained and the row that gave up its place.
One continuing encounter supplies one dependent worldline.

## Preparing encounters 15 through 19

Use a clean checkout, the locked environment and a licensed Quake installation. Set `EL_QUAKE_WORK` to an absolute writable work directory, `EL_QUAKE_E14_INSTALLATION` to the E14 native clock installation’s `installation.json`, and `EL_QUAKE_MAP_TOOLS` to the selected map-tools ZIP. The production preparers take an absolute `EL_QUAKE_OPERATOR_PROFILE` and an optional `EL_QUAKE_ARCHIVE_NAME` (default `quake-igus`). The profile selects the guarded volume and free-space floor. Preserve each native manifest and the resulting release binding. For old E13/E14 pairs that specify a previous protocol digest, point `EL_QUAKE_ORIGINAL_PROTOCOLS` at the original specifications; the stored digest remains authoritative.

Use the single encounter operator for practice (E15), succession (E16), timing (E17), stock (E18) and present (E19). Each study lists its build, preparation and readout commands under `series STUDY --help`. For a prepared series, run its generated `launch` with the selected role. That launcher uses the operator and package from its frozen release, including the original launcher for a historical release. The recorder preserves ordinary-player receipts and separately labels the server and operator records. Stop at the assigned cutoff and keep interrupted worlds in the census. [Protocol texts](protocols/) · [Post-encounter analysis](post-encounter.md)

```sh
uv run --no-sync python scripts/operate_quake.py series timing build --help
uv run --no-sync python scripts/operate_quake.py series timing prepare --help
uv run --no-sync python scripts/operate_quake.py series stock verify --help
"$series_directory/launch" recorder
```


E16 inherits a specific E15 apparatus. For the original route, supply the original `release-15/` and `native-release/` directories in the selected workspace, or set `EL_QUAKE_E15_RELEASE` and `EL_QUAKE_E15_NATIVE` to their absolute paths. The default binding is `2acc46f67c810a0eb8208656249538ea63b1c37d2afcaef582560556e09d0f00`. For a newly commissioned series, freeze E15, independently record its binding digest in the run selection, then set `EL_QUAKE_E15_BINDING_SHA256` to that value before building E16. The builder checks the manifest and the exact apparatus source against that binding. The resulting E16 manifest records the selected parent. Keep the two E16 historical commissioning assessments and their original E15 data available for the separate inheritance check.
