# Understand the exploratory EL organisation

SPDX-License-Identifier: CC-BY-4.0

This guide describes the machinery inherited by `OnlineIGUS` and its numeric `OnlineELOrganization` base and what an encounter can change.
It connects delivered records, interventions, retained operations and later use.
Read the implementation limits before interpreting an apparent regularity in the viewer.

## Purpose and scientific interpretation

The participant encounters Quake as its simulated universe.
It receives no Quake laws, routes, tactics, enemy labels, success target or response coefficients.
The investigation asks what organisation becomes possible through that encounter.
It does not prescribe the relation, capability or behavioural outcome that must appear first.

Organisation, intervention and reuse are the primary activities.
An operation can become available because an earlier encounter supplied a usable relation or its conditions.
Retaining that relation can change subsequent conduct without another fit.
Parameter estimation is a subordinate operation performed for a particular question.
Learning is a possible consequence of that process, not the standing objective that ranks every action.

The implementation has no information-gain, prediction-loss, novelty, survival, frag, entropy or repertoire-size objective for selecting conduct.
It also has no reinforcement learner, neural policy, language model or imported gameplay planner.
The method has finite inherited machinery. It is not an unrestricted discovery engine.
The absence of supplied world knowledge does not imply the absence of an instrument, numerical family or contact procedure.

The retained [RC2/RC3 review](../../programmes/interactive/quake/experimental-inheritance.md) covers R01–R27, five synthesis studies and FTR-01.
The [historical review](../../programmes/interactive/quake/historical-inheritance.md) covers E1–E6 and the SCI01/SCI02 lineage.
These results inform method choices. They supply no Quake response parameters, preparation recipes or expected outcomes.
Their independent units and limitations remain those of the original studies.

## Foundational reading and its implementation consequence

Gell-Mann and Hartle place an IGUS within the universe whose regularities it exploits.
Their account connects records, coarse descriptions, prediction and behaviour within histories.
It does not make an external trainer's task score the definition of an IGUS.
The relevant inheritance is the physical and historical situation of a record-using participant.

Hartle's discussions of records and pasts caution against treating a stored representation as the past itself.
The organisation receives causally delivered records with limited provenance and timing.
Its retained description concerns a particular consequence under particular conditions.
A record's storage, its explanatory interpretation and its operative use are different claims.

The simulated IGUS's worldline is its ordered, body-coupled encounter history, including its record uses and interventions.
The current information cutoff describes what has actually become available to that participant.
Retained earlier observations and prospective response functions have different causal roles.
The viewer's avatar-position path is one projection of that history, not the complete organisation.
Host time, client prediction time and observed delivery order are not silently equated with one physical clock.
This is a declared mapping for the simulation, not a relativistic or quantum reconstruction.

Sources: [Gell-Mann and Hartle, Quantum Mechanics in the Light of Quantum Cosmology](https://arxiv.org/abs/1803.04605);
[Hartle, Quantum Pasts and the Utility of History](https://arxiv.org/abs/gr-qc/9712001);
[Hartle, The Physics of Now](https://arxiv.org/abs/gr-qc/0403001);
[Hartle, Why Our Universe is Comprehensible](https://arxiv.org/abs/1612.01952).
The selected project does not treat a robotics derivative of this literature as its foundation.
Nor does it claim to implement quantum histories in the Quake engine.

Kolchinsky and Wolpert distinguish ordinary statistical dependence from information that matters to a system under an operational intervention.
Their maintained-existence construction uses a specified viability measure.
The useful influence here is the counterfactual question about what a retained distinction makes possible for the participant.
The chemotaxis example motivates attention to information's role, beyond its mere presence or predictability.
Gradient-related sensing matters through the bacterium's resulting movement towards food.
The analogous question here concerns a retained distinction's role in subsequent organisation and use.
It does not provide this actor with food, survival or a prescribed low-entropy state as its universal purpose.

Source: [Semantic information, autonomous agency and non-equilibrium statistical physics](https://doi.org/10.1098/rsfs.2018.0041).
The implementation does not compute that paper's semantic-information measure.
It also does not replace the project's open question with the paper's selected viability functional.
A displayed dependency is an inspectable candidate for later analysis, not a measured semantic-information quantity.

EL supplies the operational discipline between those ideas and this implementation.
It retains the description, intervention, receiver, scope and evidence needed to attempt another use.
A failed prerequisite can become a question about supplying the conditions of that use.
Learning can occur within this organisation, without becoming its primary purpose.
The [manuscript](../../paper/manuscript.md) gives the project's own construction and its scientific limits.

## What starts empty

A fresh organisation has no samples, coefficients, operative repertoire, prior questions or inherited encounter records.
Its first action requires a delivered sensory observation and the declared control interface.
The finite initiation starts with neutral contact. Ordinary intake can open an observation-only inquiry before that contact.

The inherited components are explicit:

| Component | Selected implementation | Scientific role |
| --- | --- | --- |
| Measurement interface | Opaque channel identities, declared data kinds, missing values and separate ordinary records | Defines what this body can receive. It does not supply meanings for the observed regularities. |
| Contact grammar | Neutral contact, four interleaved rounds of single-control alternatives, then question-selected contacts | Makes interventions possible before response relations exist. This is a declared initial procedure. |
| Work scheduling | Fair service of open questions, available operations and ordinary contacts | Lets recorded consequences organise conduct without a global reward. |
| Description families | Receiver-local current state; all current channels; all current channels with a previous-observation difference | Provides a finite menu of competing descriptions. Each relation owns its selected family. |
| Estimator | Existing affine operator fitting with ridge `0.05` | Estimates a selected receiver response when a recorded question needs a candidate. |
| Assessment | A sealed response function, measured delivery, later receiver and explicit support checks | Distinguishes a proposed relation from its observed use. |
| Retention | Bounded frozen operation packages, anchors, questions and ordinary records | Keeps an earlier distinction available for later conduct. |
| Construction | A supported operation can attempt a missing present-observation condition | Connects condition supply to a separate unchanged downstream use. |

These choices are research inheritance, not discoveries attributed to the actor.
The numerical profile below is an implementation selection, not an empirically qualified universal EL prescription.

## What the body receives

The current Quake adapter supplies twenty own-client coordinates.
They come from ordinary client prediction, delivered HUD/stat caches and the delivered own-player animation state.
The generic method receives opaque identities rather than native field names.

| Data kind | Treatment |
| --- | --- |
| Numeric | Empirical centring and range scaling, with an explicit missingness indicator |
| Periodic | Sine/cosine state encoding and wrapped increments; Quake view coordinates declare a 360-degree period |
| Categorical | Observed category indicators and an unknown-category indicator; integer category codes have no numerical order |
| Bitset | Separate bit indicators; Quake inventory uses the declared 32-bit representation |
| Ordinary bytes or collections | Retained values and exact content distinctions; no invented scalar geometry or supplied semantic classifier |

The native bridge also delivers ordinary received packet bytes and current received player/entity records.
The adapter exposes these through a separate typed record port.
They are client-receivable data, not server-only state or hidden opponent state.
Native source names remain visible in operator provenance, outside the generic actor.

Receiving a packet does not establish an interpretation of its protocol.
Retaining a player/entity collection does not establish an opponent concept, object representation or scene understanding.
A failed use can open a question on two different values of the same ordinary record.
The question freezes each input sequence, record kind, value digest, source payload digest, availability and clock/body scope.
The inherited packet rule requires the original observation. The collection rule admits the same complete content at a later delivery in the current scope.
A later matching observation has its own witness. Reopening and transfer preserve the originating pair and predicate.
A revoked record or a different current value leaves the requirement unresolved.
It does not infer a decoder, visual ontology, useful object identity or acoustic meaning from those records.
Its fitted response targets are numeric or periodic coordinates.

The interface is broader than a fixed own-state vector but remains an inherited instrument.
It is not human-identical pixels, audio and perception.
Missing projections remain unavailable. They do not become zero, an empty scene or an inferred world fact.
The [startup audit](../../programmes/interactive/quake/startup-audit.md) states the concrete native origins and remaining installation boundary.

The control interface declares eleven opaque controls.
The Quake body maps them to three movement axes, three relative view axes, four button bits and one categorical impulse byte.
Movement gain is `508`, view increment is `15` degrees and the default numeric contact allowance is `64 ms`.
Every mapped primitive has finite declared values and a neutral value.
These are actuator choices, not a learned movement policy or an assertion about what a control accomplishes.

## How records organise conduct

An ordinary completed contact can open a receiver-specific question.
The procedure rotates its starting coordinate when considering changed numeric or periodic receivers.
If none changed, it can consider the first available numeric receiver.
It retains the question before selecting a subsequent intervention.
It does not attach a retrospective hypothesis to the contact that produced the observation.

Each question identifies a control selection, one receiver, a description family and its originating input sequence.
Failed prospective use can open a competing description.
Use outside a retained package's scope can open a separately versioned local relation.
Failure of one relation does not change every operation's description.

Within the numeric method, the scheduler serves three kinds of work.

1. It services open questions in their retained order of selection and origin.
2. It reuses available operations, checking their conditions before use.
3. It makes the next ordinary contact in the declared finite grammar.

A pending joined use takes priority because it belongs to a specific supplied condition.
Otherwise, the cursor rotates between those work categories.
When a category has no eligible work, the next category can proceed.
The contact cursor and question order are disclosed scheduling inheritance.
They do not estimate information value, expected reward or global usefulness.
The initial contact enumeration runs once over the organisation's lifetime.
It does not wrap into an endless compulsory contact cycle.
Continuity breaks do not replenish that initial contact allowance.
After that enumeration, only actual retained work can select another intervention.
If no such work is available, the organisation holds and continues receiving observations.

An ordinary contact has no question or prediction when neither exists.
Reuse can occur without fitting a model.
A failed relation, unavailable receiver, unmet condition or unproductive repetition remains an encounter outcome.
No minimum number of discoveries, successful interventions or new questions is a launch requirement.

## Questions that arise during observation

Every 0.10 seconds of represented client prediction time, the participant can consider another available source. A pair of fresh observations supplies a typed direction, recurrence, category transition, bit transition or change in membership of a received collection. Earlier observed values can supply the endpoints of a range. An earlier event on another source can supply the first term of an ordered receiver. Player slots and entity numbers identify rows at their delivered packet frontiers. An empty complete collection, an unavailable collection and an interval without an update have distinct evidential consequences.

The question binds its originating sequences and digests, body, clock, expression and horizon. Duplicates retain their separate occurrences. Active leases are six seconds and deferred work expires after ten seconds. A pending receiver trial keeps its slot. The recorder retains admissions, coalescences, capacity decisions and expiries in the delivery checkpoint’s `question_activity`, including entries outside the viewer’s sixteen-row display. Numeric questions requiring an unavailable exact record yield the contact opportunity.

At successive eligible decisions the participant can service numeric work, watch a nominated receiver, or construct a contact for one. A pending condition-supply join takes precedence. The horizon is fixed from observed timing within 0.25–2 seconds. A passive window starts at selection. The plan selects an observation phase before contact. A post-delivery window starts with the first later observation after the terminal receipt. A delayed receiver requires a fresh antecedent and then a distinct later consequent within the sealed interval. A simultaneous receiver requires both transitions in the same frame. A gap over 0.20 seconds, a missing value, an unseen antecedent and an observed absence have separate dispositions.

The event forecast assigns probability one to recurrence. This is an inherited hypothesis to test. The participant seals the available historical frequencies before contact. The Brier comparison uses fully observed earlier windows for the same question, horizon, contact design, measured doses and, for ordered contacts, measured spacing. Censored intervals and missing comparators are recorded separately. The numeric method continues to use its sealed persistence comparison.

Questions can select a variation on an earlier measured contact, compatible controls overlaid from two measured responses, a conditional ordered pair, or an allowed ordinary command. A pair binds both parent contacts, their measured doses and their observed consequences. A second stage needs a confirmed first delivery, a fresh same-body observation satisfying the sealed condition and a decision within 1.25 seconds of the first. The recorder issues a distinct request for each stage. Server integration timestamps measure the spacing that actually occurred. Command dispatch has zero held duration. Ordinary observations provide any later consequence.

The order of service, admissible expressions, magnitude and duration bounds, mapping from occurrence indices into command literals, and recurrence hypothesis are investigator choices. The participant can retain a witnessed pair and test its use in another inquiry. [Participant](../../src/empirical_lawhood/methods/online_igus.py) · [Receiver construction](../../src/empirical_lawhood/methods/online_receivers.py) · [Contact construction](../../src/empirical_lawhood/methods/online_contacts.py)

## When a retained pair can supply another inquiry

A held parameter change, an overlay, or an ordered pair can select an observation interval during delivery. Eligible contact designs alternate between this interval and the post-delivery interval. A delayed receiver retains its post-delivery interval. For a pair, the selected interval concerns the second input.

The first ordinary sample after ordered client acceptance opens the within-delivery interval. It ends at the last sample before terminal delivery or at the selected horizon, whichever comes first. Each source needs a fresh transition inside that interval. A witness remains provisional until the terminal receipt confirms delivery. The actor records inadequate coverage, refusal and interruption separately. A client observation and a server integration keep their own clocks.

A witnessed pair becomes a candidate with an immutable identity. Its definition binds the earlier contacts, operands, gate, time limits, observation phase, receipts, measured spacing and output witness. A fresh question for the gate permits a separate prospective retest. Supply requires a successful retest in the current body and continuity interval.

A distinct open question can select a third contact from an earlier measured response. The participant freezes that contact, its question, receiver and entry conditions before the first supplier contact. The earlier contact must have started at the output value witnessed in the retest. A matching entry value on the first gate's source becomes an additional requirement at use. Other first-stage conditions expire after the second contact starts. These entry conditions specify the selected test. Their causal necessity remains an empirical question.

The participant records which entry values already hold. It waits for measured delivery and the pair's output. Before the third contact, it requires fresh compatible measurements and a witness at most 1.25 seconds old. It assesses the consumer's own receiver in a separate post-delivery window. A pair can supply its output even when the consumer subsequently fails. An uncertain effect blocks further contact. A body or clock break closes the attempt and revokes its execution authority.

The actor retains up to twelve candidate pairs. Each keeps aggregate dispositions, four recent uses and its latest successful retest. At capacity, the least recently selected candidate yields its slot. Up to 256 comparison cells survive question expiry, with eight per exposure. Eviction removes the oldest affected cell. Measured dose, source-clock span during delivery and server-clock spacing select the applicable prior cell. Interrupted and censored windows remain outside its frequency denominator. The original inquiry records retain every disposition. [Procedure memory](../../src/empirical_lawhood/methods/online_procedures.py)

## Retained operations and competing descriptions

An operation is more than the latest coefficient array.
It retains its controls, receiver-specific response function, description, empirical anchors, use conditions and evidence links.
Its committed function remains unchanged through later reuse.
A separately versioned package represents a revised relation.

| Family | Inputs | Scope of the choice |
| --- | --- | --- |
| `0` | Selected receiver's current value and missingness, plus declared controls and dose features | First local candidate for this receiver and intervention |
| `1` | All current sensor channels with their declared encodings, plus controls and dose features | A competing current-description candidate after failed use |
| `2` | Family `1`, previous-observation differences, their missingness and the observed interval | A competing history-sensitive candidate for this operation |

The history family adds one previous observation, not an arbitrary history or exact physical-state reconstruction.
FTR-01 establishes that a particular history can matter for a particular response in its thermal circuit.
It does not establish that one difference is sufficient for Quake.
Nor does it justify a global history switch for every operation.

The estimator fits a selected receiver's increment rate against the retained delivered samples.
It needs at least two valid response samples for a new fit.
It uses actual measured native duration, elapsed source time and empirically scaled coordinates.
Numeric scaling uses the retained start/end range, or one when that range is no greater than `1e-9`.
Periodic scaling uses the declared period.
The function includes an affine intercept, state features, control features, dose and control-dose interactions.
It does not receive the synthetic-world coefficients used in software tests.

Support and outcome assessment remain separate from fitting error.
The current method retains at most eight same-control empirical anchors per package.
Its local radius comes from the median observed displacement under the selected input description, with a floor of `1e-6`.
This is a local empirical rule, not a calibrated confidence region.
Exact ordinary-record conditions are additional requirements, not numerical coordinates in that radius.
Scope also identifies the source clock and body context.
A history-sensitive package checks the previous observation's interval as well as its differences.
That interval must remain between half and twice the retained interval.

Richer descriptions can be unavailable, unsupported or unsuccessful.
The finite affine menu cannot express every interaction, memory dependence or perceptual distinction.
The implementation retains these limits instead of declaring a discovered universal model.

## Prospective use and effect evidence

Before contact, the proposal fixes the question if present, operation, response function, input cutoff and intended receiver.
It also fixes the relevant scope, controls and requested duration.
The response function is sealed before the outcome enters working samples.

Native delivery is separate evidence.
The terminal receipt must identify the original request and establish a positive measured duration.
It must also establish that the required control values were received.
A terminal partial application remains its measured partial dose.
Unknown, zero, refused or unbound delivery does not produce a nominal-action training example.

The receiver is the first strictly later selected sensory observation after the ordered terminal receipt.
It must retain the same source-clock and body context as the intervention's start.
The response is the selected receiver's increment per elapsed source-clock time.
That horizon is observed after delivery. It is not equated with the requested contact allowance.

Assessment evaluates the same sealed function at the measured native duration.
It occurs before the outcome is appended to the fitting window.
Every predicted coordinate must be available.
Discarding missing predicted coordinates cannot turn incomplete evidence into a pass.

The proposal seals the receiver, context, clock, cutoff, duration convention, horizon window and loss.
Persistence predicts zero increment for this same contact. Both forecasts use the same measured duration, realised horizon, receiver and normalisation.
The assessment reports whether the absolute normalised increment error met the fixed local tolerance of 0.01.
It also reports the persistence error minus the candidate error and whether the candidate did better, tied or did worse.
The inherited service rule gives provisional eligibility when the error is at most `max(0.01, 0.8 × persistence error)`.
The recorded `passed` and `failed` dispositions apply to this service rule. Out-of-scope and unevaluable contacts retain their dispositions.
The measured horizon must lie between half the retained minimum and twice the retained maximum horizon.
The current context must also satisfy the operation's support and ordinary-record requirements.
These are disclosed method tolerances. They are not learned task rewards or calibrated coverage guarantees.

One supported prospective comparison gives the package provisional eligibility for reuse.
The viewer calls this local prospective support.
This single comparison establishes neither replication nor a qualified law.
Failed use refutes the current package and can open a competing description.
Missing or unsupported use cannot increase its current support.
Old successful evidence remains part of its history.

The software distinguishes unpredicted acquisition, passed use, failed use, outside-support use and missing receiver evidence.
No frame, life, action, checkpoint or administrative epoch becomes an independent replicate by being counted separately.
The evidence ceiling is local adaptive evidence from one dependent history.
No `ResponseLaw` acquires qualified status through this loop.
Known delivery establishes that a contact occurred; it does not isolate its causal contribution from everything else in the world.
Other participants and unrepresented state can affect the same later receiver.
These conditional relations are therefore not automatically identified causal laws.
A later phenomenon can motivate the specific controls needed to distinguish competing causal explanations.

## Supplying a condition and using it

A retained operation may be useful only near one of its observed contexts.
If the current condition is absent, the organisation can seek an available supplier.
The supplier must have prospective support and current applicability.
Its prediction must cover the required receiver coordinates and reach the frozen target tolerance.

The requirement preserves the downstream controls, target, required coordinates, tolerance and committed response function.
The supplier selection records each option examined in service order, the candidate and persistence admission for that option, and the number still unexamined.
The recorded contrast concerns eligibility for this decision. Quake supplies an outcome only for the selected contact.
The operation reader links the supplier request, observed supply, consumer request or expiry, and the later consumer assessment.
Ordinary reuse and open-question tests record their actual selection basis. A subsequent accurate forecast can accompany either kind of contact.
The supplier's later observation determines whether the condition was actually supplied.
A missing coordinate leaves that requirement unresolved.
A supplier prediction alone does not establish construction.

The following decision checks the condition again before joined use.
The downstream use assesses the unchanged frozen function.
Fitting, retaining or observing the supplier does not silently replace that function.
Construction and the subsequent consumer assessment remain separate linked events.

This implementation supplies present-observation conditions.
It cannot construct an absent past interval by moving close to a current state.
It also cannot create an unavailable exact ordinary-record distinction by numerical proximity.
Such conditions remain unresolved while other supported work can continue.

Each fitted operation predicts one receiver.
A supplier can therefore cover a one-coordinate requirement directly.
It does not automatically cover a multi-coordinate requirement from a broader description.
The code refuses an incomplete supplier rather than inventing a joint effect model.
This is a deliberate current capability limit, not evidence that broader composition is impossible.

R23 supports separating preparation from unchanged downstream use in its original setting.
SCI02-C and R26 show why better information, condition supply, physical entry and useful consequences need separate records.
R25 and R27 show why preparation benefit and selection value must not be assumed.
The actor inherits those distinctions, not the studies' physical recipes.

## Bounded working state and custody

The checkpoint uses `el.online-organization.v5`.
The emitted organisation projection uses `el.online-inquiry-view.v5`.
An older actor checkpoint is not silently promoted into the changed method.
The viewer can still read the original historical projection without relabelling it as this implementation.

| Resource | Bound or selected default |
| --- | --- |
| Completed response samples | 128 |
| Retained operations | 32 |
| Active questions | 16 numeric and 16 event questions |
| Deferred questions | 16 per family, oldest eligible first |
| Event comparison history | Eight delivery conditions per active question |
| Empirical anchors per operation | 8 |
| Ordinary working records | 16, each at most 192 KiB of canonical value |
| Display records per collection | 16 |
| Action statistics | 256 |
| Receipt identities | 128 |
| Sensor coordinates | At most 128; current Quake adapter supplies 20 |
| Control channels | At most 32; current Quake adapter supplies 11 |
| Finite values per control | At most 1,024; impulse declares 256 |
| Observed categorical sensor vocabulary | At most 32 categories per coordinate, plus an unknown-category indicator |
| Ridge coefficient | `0.05` |
| Empirical radius floor | `1e-6` |
| Numerical support comparison allowance | `1e-9` |
| Changed-receiver detection threshold | Absolute observed rate above `1e-12` |
| Provisional reuse eligibility | One supported prospective comparison |

The repertoire can preserve a function after its originating samples leave the fitting window.
Retention is finite. It does not preserve every operation indefinitely.
The participant constructs the complete replacement before releasing an eligible slot.
It protects both packages of a pending supply or joined use. A failed construction records its deferral and preserves existing references.
The viewer shows counts of deferred work and expired decision opportunities. The operation reader authenticates individual outcomes in their producing checkpoints.
Original evidence remains in primary custody after working-state eviction.

The external artifact plane owns full records, proposals, contacts and checkpoints.
Primary recording precedes actor delivery.
The exact proposal, request and contact-bearing checkpoint precede native contact.
Queued observations retain their order relative to receipt evidence.
Unknown effects are never replayed to repair an absent receipt.

The method has no archive reader, server-state query, native bridge handle or wall-clock API.
Its checkpoint carries only the declared working state and delivered evidence.
Scientific numeric values use round-trip decimal strings in persisted records.
Restore validation rejects declared resource-bound violations.

A recording gap or body/clock discontinuity clears the interrupted transition.
It revokes current applicability and keeps retained packages as historical candidates.
Any proposed transfer needs fresh observations in the current context.
A retained relation cannot establish a new body's applicability through a matching coordinate alone.
Fitting uses samples from the current clock and body context.
A previously supported frozen function can instead become an explicitly linked transfer candidate.
That candidate requires fresh same-context anchors and a new prospective use before provisional availability.
Its `transfer_from` identity preserves the distinction between inherited evidence and current applicability.

Automatic respawn is an explicit infrastructure toggle, enabled by default.
Its exposure is separately attributed and breaks action-effect continuity.
It is not a learned survival goal or an intervention attributed to the organisation.
The meaning of continuity across death and re-instantiation remains future scientific work.
The initial launch does not require resolving that larger question.

Checkpoint size depends on retained feature dimensions, anchors and ordinary record values.
The historical v1 checkpoint cost fixture is not a storage estimate for this v5 state.
The operator should inspect actual artifact growth during the installed encounter.

## What the viewer can claim

The viewer reads released projections. It cannot write actor state or supply observations to the actor.
It shows actual conduct, active work, retained operations, records, requirements and subsequent assessments.
Record and operation identities link a distinction to the uses that required it.
Those links make organisation inspectable without pretending that every contact has a question.
The function's provenance includes fitting-row start/end records and their measured-delivery receipt events.
History-dependent fitting also includes the previous-observation records it used.
Operation dependencies include those fit sources, current anchors and any ordinary-record conditions.
A transferred function keeps its original fit dependencies while its new package identifies the fresh scope evidence.
Selected work also identifies its current observation, originating question and relevant downstream requirement records.
The public projection permits at most 2,048 sequence dependencies per record and remains within its separate byte bound.

An ordinary record is not labelled semantic merely because it is stored or correlated with something.
The display can show that a retained distinction participated in a condition or operation.
Whether that dependence has the intended stronger scientific significance remains an interpretive and later experimental question.
This implementation does not compute the semantic-information measure from Kolchinsky and Wolpert.
It also does not define the actor's purpose as minimising entropy or preserving a specified low-entropy state.

The display distinguishes an actual actor question from the operator's broad encounter question.
It keeps absent evidence absent and distinguishes missing conditions, supplied conditions and later consumer outcomes.
It does not convert local eligibility into competence, utility, independent confirmation or a qualified law.

## Focused verification and remaining experiment

The [method checks](../../tests/test_online_el.py) use an independently implemented synthetic fixture.
Its coefficients belong to the test universe and never enter the actor.
Checks exercise causal work selection, retained reuse, sealed functions, measured partial dose, unavailable effects and missing receivers.
They also exercise unchanged downstream use, bounded state, restoration and local description changes.
The runtime and viewer checks exercise their actual public compositions and typed projections.

These are software checks, not a scientific comparator campaign.
They establish neither Quake discovery nor a native-game result.
No scientific study was reacquired for the documentary review.
The work did not run CI or the complete test suite.

The remaining initial work is installation and configuration of the native Quake and viewer dependencies, followed by the open encounter.
Repetition, inactivity, unexpected organisation, failed descriptions and unavailable capabilities are possible outcomes.
Scientific controls should follow a concrete new phenomenon or interpretive uncertainty.
There is no fixed witness, benchmark improvement, compulsory comparison or qualified-law requirement before the first launch.

## References and research

- [EL manuscript](../../paper/manuscript.md): response packages, failed requirements, construction and prospective joined use.
- [RC2/RC3 evidence-to-decision ledger](../../programmes/interactive/quake/experimental-inheritance.md): R01–R27, five synthesis studies and FTR-01.
- [Earlier evidence-to-decision ledger](../../programmes/interactive/quake/historical-inheritance.md): E1–E6 and SCI01/SCI02 successors.
- [Source-review index](../../programmes/interactive/quake/experimental-inheritance-sources.json): inspected original source identities and authenticated report members.
- [Method source](../../src/empirical_lawhood/methods/online_el.py): exact selected algorithm and numerical profile.
- [Quake observation adapter](../../src/empirical_lawhood/adapters/quake/observations.py): instrument and actuator declarations.
- [Focused method checks](../../tests/test_online_el.py): implementation fixtures and failure cases.
- [Startup audit](../../programmes/interactive/quake/startup-audit.md): concrete composition and inherited interfaces.
- [Causal time](encounter-time.md): occurrence, delivery and conservative clock meanings.

## Situated inquiry

The optional Quake profile `participant-coarse-graining-v1` selects the v6 participant. It admits matched positive single-stage parameter deliveries alongside numerical contacts into 128 chronological construction places. Numerical fitting has its own 128 places. A fresh body or a break in continuity requires new physical witnesses. Previously retained procedure definitions and tested numerical operations have their own re-entry conditions. [Situated participant](../../src/empirical_lawhood/methods/situated_igus.py)

An unserved numerical question can receive one further six-second lease under pressure. A missing parent with an earlier measured operand can open a request for reacquisition. Distinct earlier consequences of comparable contacts can nominate a source-clock lookback or one further measured coordinate. Fresh positions in the received scene can supply bounded relative traces. Independently witnessed downstream windows on either side of a continuous entry can nominate an interval, subject to a veto from a comparable observed absence. [History and scene measurements](../../src/empirical_lawhood/methods/online_graining.py) · [Consumer comparison](../../src/empirical_lawhood/methods/online_procedures.py)

Each selection opportunity records its cutoff, predecision checkpoint, search and disposition. Issued numerical forecasts seal an offline comparison recipe, including the original fit operands and receiver scale. A receiver-only forecast can pair with an earlier refinement of its own question held in either the question queue or the operation repertoire. Both uses must have the same ordinary-record condition. The investigator can replay a factual choice and compare the implicated rule or paired forecast without contributing input to the participant. Each subsequent comparison starts at its own factual cutoff. [Readback operations](../../programmes/interactive/quake/workflows/encounter/native-setup.md#situated-participant-and-decision-replay)
