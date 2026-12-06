# Encounter 17 · Can a participant discover when to look?

SPDX-License-Identifier: CC-BY-4.0

E17 tests whether earlier delays change when a participant chooses to look. It also tests whether the way the participant organizes its records changes what it can measure. Predict the next probe before the signal appears, then follow the reading into any further inquiry.

**Prospective design · 30 November 2026 · local `1.0.0-RC3`.** The reference setting is a timed instrument on a stock Quake map. The comparison also applies to any world where a participant can initiate an event and choose when to sample its consequence.

## The prediction

One participant usually encounters a short delay between its action and a brief signal. Another usually encounters a long delay. On a fresh occasion, both receive the same cue and face the same physical interval. **The participant with the longer-delay history will choose to look later.** If the signal comes late, this should favour its capture. If the signal comes early, the advantage should reverse.

The choice and the capture answer different questions. A participant can select a later time and still miss the signal. The strongest EL result would be a participant that uses the captured reading to conduct a further inquiry of its own. [EL preprint, dependence and production](../../../../../../paper/manuscript.md#dependence-production-and-objectivity)

The original pairs vary the delay history of Hartle's reference observer. The extension asks when a participant benefits from direct access to an older observation that its schema might have compressed. A second live comparison varies which record carries useful information about the next signal. [Hartle's four observers and the live comparison](#which-received-records-can-guide-the-next-probe)

## What motivates the test

| Observation | What E17 takes from it |
| --- | --- |
| In Stetson and colleagues' human experiment, an extra 100 ms usually separated a voluntary keypress from a flash. The boundary between the two reported orders shifted in 24 of 25 people, by 44 ms on average. A flash shortly after the press could be reported as preceding it. | Change the history, then compare responses at the same physical test interval. The human outcome was a reported temporal order. E17 measures when the participant elects to sample. [Stetson et al., experiment 1 and figures 2–3](https://eagleman.com/papers/StetsonetalNeuron2006.pdf) |
| At E16 choice C118 in P004, 4.530 s had elapsed since socket receipt on the host. C's client clock showed 3.694 s since registration. Its four-second rule still admitted B's letter. Removing the letter in replay changed C's choice from the lift contact to a pitch movement. In the room, C obtained the lift and made its 126 ms measurement. | The four-second lifetime came from the designers. E17 puts the **choice of sampling time** in the participant's hands. A replay identifies dependence at a choice. The live receipt establishes what that choice delivered. Receipt clocks · C118 and the physical return |
| In that parent world, E's test at E59 later changed its choice of preparation at E74. D supplied power. E obtained its 156 ms measurement at E75, and the predicted heading failed to recur. | A measurement can answer a question by contradicting its forecast. Trace the receipt through to the question that used it. E59 and E74–75 |

## One held-out occasion per history

1. **Start an independent pair.** Give two separate live worlds the same initial body, instrument, participant rules, starting memory and within-pair tie seed. Use a fresh seed for each pair. Randomly assign the short-delay history to one station and the long-delay history to the other. Each participant contributes one dependent worldline. The pair supplies one independent comparison.
2. **Supply an observable history.** Offer each participant 12 opportunities to activate the instrument with an ordinary contact. Each accepted activation gives a cue, then a brief signal of one of two values. During exposure, the open receiver can register both events on the participant's clock. Vary the spacing between offers. Match the offer schedule, signal values, widths and delay jitter across the pair. Shift only the action-to-signal delay on the first 11 offers. Use a common intermediate delay on the twelfth. When both receive that last signal, simply repeating the last interval predicts the same time for both. Record actual receipts, passes and occupied decisions.
3. **Present a common test.** After the exposure offers, give both participants one fresh activation opportunity in the same apparatus state. Retain their respective memories. On activation, each receives the same cue. Conceal one common physical test delay for the pair. Balance early and late test delays across pairs independently of station. Draw a fresh signal value shared by the pair. The current delay, value and earlier treatment label belong to the investigator.
4. **Let the participant choose when to look.** On its regular decision ticks the participant can schedule one read of fixed width, or pass. The reference observer can see the registered cue directly. It selects a wait from its decision tick within a range spanning both delays. Seal the request before the earliest possible signal. Express its planned onset relative to cue registration on the same local clock in the readout. During the test, the sampling channel is the participant's only access to the signal. Record its chosen and delivered intervals separately.
5. **Follow any further use.** Where a participant already has a separate question, record its identity, missing condition, original operation, dose and receiver before the reading. Trace whether the reading changed a preparation and whether the later measurement actually ran. Close that observation at the question's original horizon. Count a covered absence as an answer. A participant with no such question still contributes to the timing and capture comparisons.

The participant can retain timestamped observations, compare intervals and choose a future read. Both histories get the same general method, time resolution and range of choices, including intermediate times. The participant's own records supply the evidence for choosing a delay. Its own inquiries determine any further use. The pulse is an experimental feature of the instrument. Stock map geometry supplies the setting.

## Physical time and participant access

On separate commissioning worlds, measure native tick resolution, cue delivery, decision latency and the timing error of a scheduled read. Choose a short delay that permits commitment after cue receipt. Separate the two signal intervals enough that a single read cannot cover both, including the measured timing error. Demonstrate a live capture and a covered miss at each delay with the same sampling width. Freeze the delays, jitter, pulse and read widths, admissible offset range, cutoffs and source revision before scientific allocation.

| Record | Evidence it supplies |
| --- | --- |
| Native contact, cue issue, signal onset and end, and actual sampling ticks | The interval the world produced, the signal's value and whether the read sampled it. Matched intervals must agree within the tolerance frozen at commissioning. |
| Packet identity, host monotonic dispatch and socket receipt, client registration and participant decision cutoff | Which cue and prior records the participant could use. Measure elapsed time within each clock. Bind observations across clocks by event identity. |
| Prospective probe offset, request admission, executed interval and ordinary returned reading | The timing decision, its delivery and what arrived. A catch requires a native sample during the signal and receipt of the matching value. |
| Earliest informative feedback, subsequent choice and original downstream receiver | Whether the timing choice preceded feedback and whether a separate inquiry consumed the reading. |

At each test choice, replay the same decision after removing access to the earlier cue-to-signal intervals and estimates derived from them. Preserve the current cue, other observations, method and tie seed. Compare the choice with predictions from a fixed timer and from the last received interval alone. Reserve claims about missed opportunities for the two live worlds. Quake protocol timing diagram · Clock definitions and recording boundaries · Earlier one-choice replay source, C14

## Readout and stopping point

The short- and long-history comparison has **32 independently seeded pairs**, with 16 at each common test delay. Review observability after eight assigned pairs, four at each delay. Inspect delivery, pre-signal commitment, missed offers and blind matching at that review. Each offer closes at its registered native deadline, including when a participant is occupied. Keep every assignment. Conclude after each pair's one held-out opportunity and its bounded follow-up. A change to the instrument or timing rule starts a separately identified series.

Report all assigned pairs, then how many received the cue, committed in time, executed a read, captured the signal and obtained a downstream assessment. Show passes, refusals, late or missing reads, ambiguous timing and interrupted worlds at the stage where they occurred. A verified miss requires an executed read and native coverage. For each usable pair, publish the long-history minus short-history **chosen offset in milliseconds**. For each test delay, show which member caught the signal, including both, neither and unknown.

Report how many exposure intervals each participant actually received, including the final common interval. Assignment measures the effect of offering those histories. The replay tests dependence on the retained intervals at the decision. If the native test delays fail the matching tolerance, retain the pair and mark the common-interval comparison unevaluable. Credit capture to timing choice when the different commitments place one executed read inside the signal and the other outside. Record a difference caused by transport delay as a delivery effect.

| Readout | Interpretation |
| --- | --- |
| **A repeatable timing shift** | Use one calibrated read width as the minimum material shift. Count pairs in which the long-history member committed at least that much later. Report the fraction of all assigned pairs and a 95% exact binomial interval. A lower bound above one half supports a recurring shift of that size. |
| **The timing opened access** | A verified catch beside a covered miss establishes access on that occasion. Among such pairs, the predicted winner is the short-history member at early signals and the long-history member at late signals. Give its win fraction and 95% exact binomial interval separately at each delay. Lower bounds above one half in both strata support a recurring capture advantage. Show whether unresolved receipts could reverse either result. |
| **A further inquiry used the reading** | Trace the case from the acquired interval through the scheduled read, actual receipt, changed preparation and later assessment. Report the number of eligible questions as well as completed cases. |
| **Negative or unresolved** | For the timing result, also give the upper bound obtained by crediting every unscorable pair with the predicted shift. An upper bound below one half counts against a recurring shift of the specified size. Bounds spanning one half leave it undecided. A choice shift without a capture advantage supports timing sensitivity alone. Scarce downstream questions leave further use open. |

## Which received records can guide the next probe?

Hartle varies the information available to the computation that chooses an action. His reference robot reads the newest observation and a schema, a summary built from its history. In E17 the observable is a probe, its receipt and any later use. Hartle's conjecture about the usefulness and cost of these organizations supplies a comparison we can make in one apparatus. [Reference robot, §II](https://arxiv.org/html/gr-qc/0403001v2#S2) · [Different Organizations of Temporal Information, §V.A](https://arxiv.org/html/gr-qc/0403001v2#S5.SS1)

Sample the ordinary receiver at a fixed interval $h$ on the participant's local clock. At a decision tick, $P_0$ contains the newest sample and $P_j$ the sample from $j$ ticks earlier. Each sample carries its receipt frontier and an explicit gap when data were unavailable. This cadence is E17's operational analogue of Hartle's proper-time sampling interval. The server and host keep their own clocks.

| Organization | Direct inputs to the chooser at one tick | A distinguishing observation |
| --- | --- | --- |
| **Reference (§II)** | $P_0$ and the schema. A separate process updates the schema from incoming samples. | An older mark can change the probe if a useful distinction survives in the schema. |
| **Split Screen (SS)** | $P_0$, one fixed older register $P_J$, and the schema. Intermediate records can contribute through the schema. | With the current mark and schema held fixed, changing the older direct input can change the probe. |
| **Always Behind (AB)** | One fixed older register $P_K$ and the schema. The schema updater still receives the newest ordinary sample. | A recent mark can influence the choice through the schema before it reaches the direct register. Every contributing receipt precedes the decision. |
| **No Schema (NS)** | All retained registers $P_0$ through $P_n$ have equal direct access. All inference occurs at decision time. The chooser discards derived summaries after the choice. | The chooser can recover a distinction from individual records. Whether it does so within the available decision time is measurable. |

Set $1 \le J = K \le n$ so the older direct sample has the same age, $J h$, for SS and AB. Size the register bank to cover the 12 planned exposures through commitment. Record actual gaps or overwritten samples. Freeze the cadence, lag, capacity, schema fields and retention before allocation.

In the three schema organizations, the same updater (Hartle's $U$) processes the current sample before the chooser ($C$) runs. Give all four the same ordinary receiver, probe choices, EL comparison operations, decision cadence and resource limits. Route exposure and test records through the assigned organization from the first receipt. For NS, reconstruct an outstanding inquiry from its eligible records and audit actuator bookkeeping for hidden timing inputs.

**Same received history.** On each original short- and long-history prefix, feed the actual receipts in order through all four organizations up to the test cutoff. Record the first choice that would have differed. After that choice, the common input is supplied by replay. This estimates the response to identical records and retains the original 32 independent pairs. Only an executed live read can establish capture.

### When current and older marks matter

Use the same timed instrument in **16 additional, independently seeded sets of four live worlds**. Each set contains all four organizations, randomly assigned to stations. The worlds share an offer schedule, pulse widths, candidate probe times and the apparatus rule. Each participant can initiate an exposure or pass. Match received histories explicitly when attributing a difference to access at a decision.

An activation produces an advance mark and then a cue mark. Each mark has two possible values. At the first tick containing the cue in $P_0$, the advance mark should occupy $P_J$. The instrument stores the advance mark in its own physical state. Its pulse still has a fresh, independently chosen value that the participant can obtain only by sampling at test.

| Hidden timing rule | Prediction on a fresh cue |
| --- | --- |
| **Current mark sufficient** | The cue mark alone selects the early or late pulse. Changing the advance mark at the same cue leaves the useful probe time unchanged. The reference has direct access to the needed cue. AB can incur delay if its schema omits that cue. |
| **Both marks informative** | Agreement between the two marks selects one pulse time and disagreement selects the other. At the same cue, changing only the advance mark reverses the useful probe time. SS has both observations directly at that tick. A reference schema that retains the earlier distinction can also succeed. |

Randomly assign eight sets to each rule. Across the 12 exposure offers, present each of the four mark combinations three times in concealed order. Counterbalance which mark or agreement calls for a late probe. For the single held-out offer, balance the four combinations and allocate four early and four late pulses per rule. Each quartet faces the same marks, mapping, pulse time and value on an accepted offer. The participant receives ordinary marks and outcomes. Only the apparatus and its independent recorder know the rule, assignment and native pulse times.

Vary the time of the cue after activation. Offer the same wait-from-now action on regular ticks through blank periods. Keep the native cutoff and cue-relative clock in the recorder so scheduler metadata cannot announce the cue. During commissioning, establish that even AB has a free decision after direct cue access and before the earliest pulse. Record actual lost opportunities. Use measured receipt ticks to establish which marks occupied each register when the participant committed.

### Evidence for an effect of organization

Record the direct register identities and ages, schema version and update frontier at each decision. Bind a committed read to its native sample and ordinary receipt. For the reference replay, rebuild the schema without the advance mark and preserve the current direct input. For SS, remove the older direct input while holding its schema fixed. For AB, withhold the recent mark from the schema update while preserving its delayed direct input. For NS, omit the advance mark from its register and recompute the choice.

The primary comparison is SS against the reference. Does access to the older mark change the chosen offset and yield a catch beside a covered miss preferentially under the two-mark rule? Report the paired capture difference under each rule and the difference between those advantages. Show the counts of both catching, each alone, neither and unknown. Test the directional difference by permuting rule assignments across quartets within the allocation constraints. Give bounds for unresolved receipts. A schema that retains the useful distinction can yield equal capture even when the two organizations reach it by different routes.

To test acquisition, reassign the earlier measured delays among exposure mark pairs in a decision replay. Preserve the offered delays and the held-out marks, ages and cutoff. Rebuild derived estimates from that prefix. A changed commitment provides evidence that the participant used an association acquired during exposure. Only a live capture followed by the registered downstream assessment establishes the stronger EL consequence.

For AB, report the native cue time, first direct access and commitment. Calculate elapsed intervals on their respective clocks. For all four organizations, measure register reads, peak retained bytes, CPU time and elapsed decision latency. Include the cost of schema updates during exposure. Report costs alongside capture at the common deadline. Similar capture with a different measured cost speaks to Hartle's efficiency conjecture for this apparatus.

Review the first four assigned sets, two per rule, for register alignment, blind timing and receipt coverage. Close at 16 sets after their one test offer and bounded downstream follow-up. Each set supplies one independent comparison across its four worldlines. Report passes, genuine deadline losses, transport failures and missing receipts separately. Sparse paired contrasts leave comparative advantage unresolved. Credit further inquiry only when the captured value enters a separately acquired question and its measurement runs.

Historical specification SHA-256 `e828dc69dc56655dabe148be393cdeb55ab8db1cffa66e4fd20421c8ffcac410`. The original release bindings identify the protocol used for the historical allocation. New encounters bind this published specification.
