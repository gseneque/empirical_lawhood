# Analyse a recorded Quake encounter

SPDX-License-Identifier: CC-BY-4.0

This workflow reconstructs one participant's encounter from its original publications.
It gives a scientific report and the evidence for each assigned comparison.
Select an inclusive evidence cutoff before you run the analysis.

## 1. Select the original records

Use the original `quake.json` and its authorized storage profile. Run the commands from the EL checkout in the [locked base environment](../../../../../docs/using/environments.md). The analysis needs Python and access to the stored evidence. It can run after the server and client have exited.

| Encounter evidence | Selection | Coverage |
| --- | --- | --- |
| Sealed rolling blocks, as in E07–E09 | `--through-block N` | Blocks 1 through N, their journal publications and their contiguous MVD byte slices. The hot journal is outside this selection. |
| Loose publications, as in E05–E06 | `--through-checkpoint E:S` | Primary records through epoch E, segment S. Include outcomes indexed at that checkpoint. An assignment made from that checkpoint belongs to the following interval. |
| Relocated loose archive | Add `--access-profile FILE` and, when applicable, `--root-contract FILE` | Select the archive's authorized read-only profile and root. Keep the producing configuration intact. |
| Separate loose MVD | Add `--demo FILE --demo-sha256 HEX` | The named complete movie has its own coverage. Participant attribution also requires matching native guards. |
| Native server log | Add `--server-log FILE --log-bytes BYTES` | Hash the exact byte prefix. Only complete lines can match demo prints. Preserve the same byte cutoff for a repeat. |

Select a fresh output directory under an existing parent outside original encounter custody. By default, temporary checkpoint storage uses the output parent. Use `--scratch EXISTING_DIRECTORY` to select another volume. Both locations need free space while the command runs. An interrupted analysis can be repeated with the same selection.

## 2. Produce the scientific report

The following example selects the original E09 block-19 comparison. Set the two paths for your installation. Each command reads the same operator-selected world.

```sh
encounter="$QUAKE_ARCHIVE/series-09/encounter-09"
output="$HOME/quake-analysis-e09-block19"
uv run --no-sync python scripts/operate_quake.py post-encounter \
  --config "$encounter/quake.json" --through-block 19 \
  --server-log "$encounter/server.log" --log-bytes 237971 --output "$output"
```

For an earlier loose encounter, select its final checkpoint or an earlier checkpoint of interest. This E06 example includes the independently retained complete demo.

```sh
series="$HOME/quake-igus-20261127"
output="$HOME/quake-analysis-e06-47-97"
uv run --no-sync python scripts/operate_quake.py post-encounter \
  --config "$series/encounter-06/quake.json" --through-checkpoint 47:97 \
  --demo "$series/recorder-fix/native/game/ktx/demos/el-encounter-06-20261127.mvd" \
  --demo-sha256 3e0235794af839ad490735038a12f597b92bc2d575bee6f540373d421ba36ddb \
  --server-log "$series/encounter-06/server.log" --log-bytes 20357 --output "$output"
```

## 3. Verify the result

Use this command for any report. Add the optional reference for a named historical selection. It compares the original producer, final checkpoint and scientific values with the [fixed reference](post-encounter-reference.json).

```sh
uv run --no-sync python scripts/operate_quake.py post-encounter-verify --output "$output"
uv run --no-sync python scripts/operate_quake.py post-encounter-verify --output "$output" \
  --reference programmes/interactive/quake/workflows/encounter/post-encounter-reference.json
```

| Output | How to use it |
| --- | --- |
| `report.md` | Read the worldline, EL response, participant inquiry and game observations. |
| `summary.json` | Compare denominators, dispositions and common-case errors across selected encounters. A null profile measurement identifies an unavailable instrument. |
| `evidence.sqlite3` | Resolve individual inputs, issued questions, native receipts, decisions and downstream uses to their original locators. |
| `manifest.json` | Verify the original configuration and production revision, actual cutoff, analyser revision, source and lock digests, and derived file hashes. |

The verifier checks the output hashes, database integrity and census. A historical reference adds independent checks for that named prefix. To verify the originals again, repeat step 2 with a fresh output path.

## 4. Interpret the comparisons

| Question | Evidence, denominator and comparison |
| --- | --- |
| What reached the participant? | `inputs` records native sequence, arrival, checkpoint-attested availability, assistance exposure and discontinuities. `worldline` adds client-predicted position, velocity, view and health. Scope body numbers by world and connection. |
| What did the participant request? | `request_ledger` links the prospective proposal and native operands to the first ordered terminal receipt. `receipts` retains acknowledgements and later announcements separately. Repertoire counts use signed coordinates and command verbs in four primary-sequence intervals. Durations and literal command arguments remain in the evidence. |
| Where could an inquiry act? | `opportunity_ledger` gives original dispositions at the factual cutoffs. Some earlier profiles have no opportunity ledger. A held choice, pending request, refusal, partial dose and open request have distinct meanings. |
| Did an EL response predict an observed change? | Use every issued scalar forecast. Score the participant and persistence at the same measured dose and horizon. Use the declared actuator gain for view angles. Compare displacement to available starting velocity. The mean for each comparator has its own admitted count. |
| Did another description help on this contact? | Use alternatives sealed before the contact and their original training samples. Score both on the same receiver, dose, horizon and admissible context. Record missing operands, training and support. |
| What did the participant remember and use? | `scenes` measures collection membership, tenure and freshness at selection. `scene_consequences` rereads the ordinary collections that subsequently witnessed each assigned relative term. It reports the changes of the received other, the predicted self and their difference. Each row preserves its original frontiers or the reason a pair is unavailable. |
| Did a constructed condition enable a later inquiry? | `condition_supply` separates a supplier outcome from the consumer's required entry and later assessment. `uses` binds an earlier nomination and positive receipt to the question that actually used them. An occurrence and an observed absence are both scored. |
| Was part of a procedure dispensable? | Reapply the participant's frozen exposure comparison to its nominated arms. Keep incomplete, mismatched and open arms. A factual-choice replay checks the original proposal digest and mode search before changing one rule at that cutoff. A consequence under the alternative requires a separate exposure. |
| What did the game observer see? | `demo_events` records framed MVD offsets, native guard brackets, weapon counters and ordered exact log matches. A participant counter requires compatible slot and native-user evidence. A request link also requires matching world, generation, body and issued ordinal. |

### Height and the value of a past observation

Select the first unmasked, delivered, living state with vertical speed at or below −100 Quake units/s. Predict height on the first state 0.250–0.275 represented client seconds later. Retain each interrupted or incomplete window. Complete windows use the same body and continuous observations with adjacent times at most 0.20 seconds apart.

Compare unchanged height, measured velocity and nominal downward acceleration of 800 Quake units/s². A fourth forecast uses a bracketed velocity observation at least 0.25 seconds earlier. The participant's timed-history method supplies both witness sequences. Actual endpoint speed classifies the result retrospectively.

The fifth forecast remembers the latest observed transition from negative to zero vertical speed in the same horizontal 64-unit square. The cell indices use floor division in native world coordinates. Admit an earlier stop at or below the current height. Clip the gravity prediction at that height. Preserve unavailable cells and above-origin stops. A stop does not identify a native collision surface.

For forward evaluation, split at half the primary sequence. Require another 0.30 seconds on the represented clock in the later interval. Each forecast can use only earlier observations. Keep the same fixed rule across both intervals. Each encounter supplies one dependent history. The rule is an investigator's retrospective diagnostic.

## 5. Follow a particular witness

Open the published database read-only. These SQL queries select original IDs and doses, later use by the originating question, and prior stopping-height witnesses.

```sql
SELECT id, origin, cutoff, requested_ms, terminal_sequence, terminal_status, server_applied_ms
FROM request_ledger WHERE id = 'el.1951';

SELECT trial, json_extract(result,'$.ticket.request') AS operand,
       json_extract(result,'$.later_status') AS outcome
FROM uses ORDER BY trial;

SELECT trial,term,status,json_extract(result,'$.cutoff') AS issued_at,
       json_extract(result,'$.sides[0].sequence') AS earlier_outcome_input,
       json_extract(result,'$.sides[1].sequence') AS later_outcome_input,
       json_extract(result,'$.delta') AS measured_changes
FROM scene_consequences WHERE trial = 'trial.499';

SELECT start, end, json_extract(result,'$.local_stop[0]') AS earlier_sequence,
       json_extract(result,'$.predictions.stopping_height') AS forecast_increment
FROM motion WHERE json_extract(result,'$.stop_support') = 'admitted' ORDER BY start;

SELECT offset, milliseconds, json_extract(result,'$.bracketed_request') AS request_and_body
FROM demo_events WHERE kind = 'weapon-counter' AND json_extract(result,'$.weapon') = 'rl';
```

Locate a primary input with its segment path, sequence and payload digest. Use the request or trial path and its checkpoint digest for the participant's selected operands. A source-clock value, an availability time, a movie time and a server time each describe a different measurement.

## 6. Extend the workflow

Declare the observer, operand availability, receiver, horizon, unit, denominator, baseline and treatment of incomplete outcomes. Preserve the original ID and cutoff in each new evidence row. Keep native decoding in the [Quake adapter](../../../../../src/empirical_lawhood/adapters/quake/encounter_prefix.py). Put game-specific candidate dynamics in the [Quake domain](../../../../../src/empirical_lawhood/domains/quake/encounter_motion.py). Use [shared scientific methods](../../../../../src/empirical_lawhood/methods/encounter_inquiry_readout.py) for portable calculations.

Register the calculation in the [offline readouts](../../../../../src/empirical_lawhood/api/quake_post_readouts.py). Add the result to the [report](../../../../../src/empirical_lawhood/api/quake_post_report.py). Add a small test that distinguishes a successful use from a plausible false attribution. Select an independently established value from the [historical comparison](post-encounter-reference.json) when available.
