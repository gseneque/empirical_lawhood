---
title: The conditional structure of empirical lawhood
author: Gareth Seneque
lang: en-GB
bibliography: references.bib
csl: references.csl
link-citations: true
link-bibliography: true
publication-title-block: true
---

# Abstract

We identify and test a conditional structure of empirical lawhood: responses can supply conditions for further prediction, intervention and inquiry. In simulations, a voltage record preserved the full time-reversal likelihood ratio while omitting information about a selective conductance-pulse response. Improved endpoint predictions could worsen contrast accuracy; accurate isolated graph models failed when joined without their interface. Plasma maps composed without stationarity, and pulse order affected battery observables differently. A partial response algebra and joint response calculus express these distinctions and interfaces. Forecasting a fixed predictor’s inputs reduced loss by about one third in two prospective cohorts. On one waveform, physical preparation brought all 32 states within its supported domain; retrospective checks found feasible actions under every schedule. In a secondary matrix comparison, 127 of 128 preformed systems entered a specified region when structure determined handoff timing, versus 35 under fixed timing. Each schedule recorded 48 target commitments per 512 assigned future slots. The separate primary commitment comparison remained unresolved. Withholding a retained result changed an information-gathering and utilising system’s choice in replay. On the observed trajectory, its sidestep enabled another test whose prediction failed. The investigator’s acquisition and use of empirical results instantiate this same conditional structure.

# Introduction

An empirical test requires a physical arrangement in which the proposed relationship can be distinguished from alternatives. Measurements must retain relevant distinctions; interventions must reach the intended process; predictions must concern the response actually read. Some of these requirements can be supplied by earlier inquiry. A measured relationship can specify a preparation, a preparation can enable a further test, and its outcome can change the next intervention. What physical and mathematical structure permits this continuation?

We call the organisation of these requirements and their possible suppliers the *conditional structure of empirical lawhood*. It includes the conditions under which a response can be represented, the interfaces through which established relationships can be composed, and the interventions through which further conditions can be produced. The same question applies to an investigator that retains empirical results and uses them to select actions. Such records and actions can participate in the production of the conditions for subsequent inquiry.

An *empirical response law* is a relationship governing the response of a physical process to a specified class of interventions, whose validity has been established to a stated extent by observation or experiment. We distinguish the physical relationship, its mathematical representation, and the evidence warranting use of that representation. Several representations may preserve the same relationship. One representation may preserve a response at one receiver—the observable being read—while losing another. An untested preparation may lie outside the available warrant even when the physical relationship continues to hold there. A derived relationship can earn empirical warrant as well as a fitted one; this usage therefore differs from Mill's restriction of an empirical law to a regularity whose derivation is unknown [@mill1843, book III, ch. XVI].

Here *discovery* establishes a previously unknown response relationship or a condition governing its validity, representation, composition or use. *Composition* derives a further relationship from established ones through an operation whose physical interface and uncertainty support the proposed conclusion. *Construction* deliberately produces a condition required for a response, its warranted use, or an empirical test. The construction of a preparation within a predictor's measured scope is distinguishable from making a response feasible from a preparation where it was previously unavailable. Both the physical effect and the evidentiary distinction can be tested.

The ingredients have substantial precedents. Response theory relates perturbations to observables under explicit physical assumptions [@kubo1957; @maes2020]. Input–output model reduction and goal-oriented error estimation direct approximation and error assessment towards quantities required by particular uses [@gugercin2008; @becker2001]. Hacking [@hacking1983] made the production of experimental phenomena central to scientific practice. Hartle [@hartle1996; @hartle2005] placed conditional scientific knowledge and information-gathering and utilising systems within physical theory. These accounts motivate a question about how the requirements for a response, and the processes that supply them, are related.

A response has two roles in this structure: it is an outcome under its own conditions, and it can supply a condition for a further response or its warranted use. [Figure](#fig:conditional-structure) shows these roles. The adequacy of the two descriptions in isolation does not establish that continuation. Their joint use must preserve the relevant distinctions, account for the physical interface and satisfy the downstream conditions at the claimed accuracy. The condition-producing response is subject to the same analysis. When the responses include retaining a result, selecting an action and preparing a further test, inquiry itself instantiates the structure. We examine this claim through controlled separations, mathematical counterexamples, prospective prediction and preparation, and an intervention on a retained record within an investigator. The quantitative results concern the specified numerical physical models and game dynamics. The wider experimental programme is described in *Empirical Lawhood* [@el060]. The [selected-study evidence guide](supplement.pdf#page=1){.online-copy} records the preparations, comparisons and uncertainty.

![**The conditional structure of empirical lawhood.** A response can supply an input or physical condition required by a further relationship. Retention and composition must preserve the distinctions relevant to that continuation. An investigator participates when a retained result affects an intervention that supplies a condition for a later test. Each connection has its own physical and evidentiary requirements; the diagram does not assume that every proposed continuation is available.](figures/a-logical-relationships.svg){id="fig:conditional-structure" width=100% alt="The conditional structure includes the investigator's records, interventions and further tests."}

# Results

## A history sufficient for one question can lose a different response

In the three-branch thermal resistor–capacitor model, one branch is driven and two are grounded. Before intervention the grounded branches are stationary and reversible. Their contributions to the forward/reverse log likelihood ratio cancel path by path. The driven voltage alone therefore preserves the full ratio for the observed time window, even when the grounded branches relax at different rates. On the disjoint full panel of 65,536 independently generated circuit histories, the maximum observed absolute discrepancy between the driven-only and full log ratios was approximately $1.013\times10^{-13}$ ([evidence guide, study 1](supplement.pdf#nameddest=study-01)). The physical reverse process starts at the forward terminal law and runs the drive backwards. Identifying that process is essential under coarse observation [@schwarz2026]. The circuit construction separately asks whether a record preserving that ratio preserves the response to a selective pulse [@thermal-reversal].

For the selective conductance pulse, we doubled the conductance of the first grounded branch for one quarter of a model time unit. Both observers saw the driven-voltage history and the present sum of the two grounded voltages. One also saw that sum a quarter-unit earlier. The comparison target was the treated-minus-control conditional mean of the sum at the end of the pulse, conditioned on both observations. At relaxation rates 1 and 4, the same present sum is compatible with different voltages in the branch receiving the pulse. The earlier sum carries information about that split.

On the original panel of 1,024 independently generated circuit histories, omitting the earlier sample gave a root-mean-square (RMS) discrepancy of 0.0302223 model-voltage units against the two-sample target (prespecified 97.5% interval 0.0287940–0.0317940; usefulness margin 0.01). On 1,024 disjoint histories the RMS discrepancy was 0.03177 (97.5% interval 0.03027–0.03342). On the original panel, direct conditioning on the two observations and a two-state Gaussian filter recovered the same target; the largest filter error was $1.25\times10^{-16}$ ([evidence guide, study 2](supplement.pdf#nameddest=study-02)). The present-only forecast remained the correct conditional mean for its own information. The experiment measures the distinction it cannot retain when asked to recover the more informed target [@thermal-pulse].

Equalising the relaxation rates removed the value of the earlier sample even though a present-dependent pulse response remained. Leaving conductance unchanged gave zero response. A prescribed additive input gave the same positive shift for every history. The conditional expression in [equation](#eq:conditional-pulse) predicts these distinctions ([Supplementary Note 3](supplementary-derivations.pdf#nameddest=note-03)). The information required for the pulse response therefore depends on the physical intervention and branch dynamics. A property preserved by a description for one question cannot be assigned to that description for every subsequent use.

## Joint responses require information that separate descriptions can lose

In the coupling-contrast reanalysis, we compared retained observations at two coupling strengths, 2 and 0.5, in a classical dynamical model of six coupled Hermitian matrices, at the same temperature, friction, force and receiver. The analysis compared a reduced model updated at tick 32 with its frozen counterpart and asked whether the difference between its two tick-64 predictions improved. Ticks are native integration steps. In one matched pair, the two endpoint errors fell from 0.00466931 to 0.00369931 and from 0.00465897 to 0.00438040. The error of their difference rose from 0.00079945 to 0.00212223. Before the update, the signed endpoint errors had largely cancelled [@sci01-matched].

Only 16 of 64 assigned parameter pairs had usable origins, in four independent groups. At tick 64 those pairs supplied 256 matched reduced-model cells, of which 16 were numerically unevaluable. Reanalysis of the retained observations reproduced all 1,024 matched rows across both horizons and model descriptions. At tick 64 the contrast worsened in 237 of the 240 eligible input-only cells. In 197 it worsened even though both endpoint errors fell, with reversals in each of the four usable origin groups ([evidence guide, study 9](supplement.pdf#nameddest=study-09)). Updating the full model improved both endpoints and their contrast in all 256 retained cells [@sci01-accounting; @sci01-matched]. The signed-error identity in [equation](#eq:signed-errors) identifies the joint term omitted by separate error magnitudes.

A comparison of input-only and joint input–receiver reductions found 20,486 reversals in 81,920 evaluable input-only cells, with at least one on each of the 80 independently initialised matrix histories (roots) ([evidence guide, study 10](supplement.pdf#nameddest=study-10)). The joint reduction and full model had zero reversals in 81,920 cells each. These totals come from the archived per-root counts. The input-only and joint reductions used position ranks 24 and 48, respectively. Both the receiver directions and the representation size changed in this comparison [@november-census; @successor-assessment].

An exact two-mode example establishes a related obstruction independently of that comparison. Separate input and receiver spectral weights do not determine their cross response: a relative sign can change the transfer while preserving every individual spectral weight. A joint matrix-valued measure retains the missing cross term ([Supplementary Note 4](supplementary-derivations.pdf#nameddest=note-04)). The obstruction determines a requirement on the information preserved; several representations could satisfy it. The [joint response calculus](#methods-joint-response) makes that requirement explicit in [equation](#eq:cross-response) and supplies a residual bound under stated operator assumptions in [equation](#eq:resolvent-bound) ([Supplementary Note 5](supplementary-derivations.pdf#nameddest=note-05)).

## Composition requires the physical interface and the intended continuation

![**Requirements identified by controlled comparisons.** **a,** On the original 1,024 circuit histories, the selective conductance pulse quantifies the discrepancy introduced by omitting a prior measurement. **b,** The original eight held graphs give the errors with the connecting edge omitted or measured. **c,** The original 32 matched evaluation roots give the fixed predictor’s validity under each preparation schedule. Native reacquisition reproduced the panels in **c**.](figures/b-experimental-tests.svg){id="fig:experimental-tests" width=100% alt="Original circuit, graph and six-matrix cohorts show the consequences of retaining history, measuring an interface and physically preparing a supported input."}

A setpoint experiment distinguished the requested intervention from its delivered effect. In BOPTEST, a building simulation, the recorded setpoint was unchanged in all 48 comparisons for requested changes of $-1$ and $+1$ K across 24 preparations. Yet distance from the comfort range changed by more than 0.01 K in eight comparisons across seven preparations, by as much as 0.542 K ([evidence guide, study 3](supplement.pdf#nameddest=study-03)). The receiver alone could not identify the delivered action. In Gym-TORAX, a plasma simulation, all 36 pulse-order differences across 12 held-out preparations lay below the numerical floor at 10 s: the largest was 0.00010529 against a floor of approximately 0.0083197. This resolution left the nominated commutativity claim undecided ([evidence guide, study 4](supplement.pdf#nameddest=study-04)). Delivery, clocks and resolution entered the [partial response algebra](#methods-partial-composition) developed in response to these experiments [@p3a10-p3a11; @torax-x5].

The connecting-edge test isolated the interface between graph modules ([Figure](#fig:experimental-tests)). Models of two disconnected modules reproduced their development dynamics to within $5.55\times10^{-16}$. Restoring the connecting edge in the system while omitting it from the joined model gave a mean maximum error of 0.01656 across eight held-out preparations (95% bootstrap interval 0.01594–0.01725; nominal bound $2.73\times10^{-9}$). The largest errors occurred at the ends of the missing edge. Measuring the interface reduced the mean maximum error to 0.000654. All eight preparations then satisfied the resulting bound of 0.02275. On eight disjoint graphs, every joined model again met its bound with the edge measured and exceeded it with the edge omitted ([evidence guide, study 5](supplement.pdf#nameddest=study-05)). Accurate isolated descriptions had omitted the contribution required for their [physical connection](#methods-partial-composition) [@graph-rf7].

Temporal closure and stationarity separated in further tests. Refitting the original BOPTEST and Gym-TORAX observations recovered median closure residuals of 0.02538 and 0.1111 for the linear parts of their fitted maps. The fitted maps improved prediction over persistence in 6 of 22 eligible building preparations and all 12 plasma preparations ([evidence guide, study 6](supplement.pdf#nameddest=study-06)). In a separate three-clock plasma experiment, the full affine maps composed within tolerance on the original 12 held preparations and on 12 disjoint preparations. On the latter panel the closure error was 0.0002772 against a tolerance of 0.0213051. Map distances for equal-duration intervals with different starting times were 1.33110 and 1.25025 on the original and disjoint panels, respectively, against a stationarity limit of 0.35 ([evidence guide, study 7](supplement.pdf#nameddest=study-07)) [@p3a10-p3a11; @torax-ra5].

In the PyBaMM battery model, we measured sample-mean discharge capacity and maximum cell temperature over $300<t\leq600$ seconds of each 900-second episode. For each receiver we subtracted the temperature-then-current result from the current-then-temperature result. The mean capacity contrast across the 18 original held cells was zero in both solver views. On 18 disjoint cells the coarse and refined means were $+5.56\times10^{-18}$ and $-2.22\times10^{-17}$ A·h. Capacity agreed at the tested resolution. Maximum temperature was lower under current-then-temperature on every cell in both views and panels. Mean temperature contrasts were $-0.006457$ and $-0.006873$ K on the original cells and $-0.006467$ and $-0.006883$ K on the disjoint cells. These descriptive means use all assigned cells ([evidence guide, study 8](supplement.pdf#nameddest=study-08)). Substituting one action sequence for another requires [equivalence for the intended continuation](#methods-retained-distinctions). The two receivers gave different answers on the same battery episodes [@battery-v8].

## Supplying the conditions for prospective use

![**Two ways to supply a downstream requirement.** **a,** An upstream forecast supplies $F$ with predictions of the 24 handoff measurements. The loss reductions refer to the two published 64-root evaluations. **b,** A physical operation changes the preparation before the handoff is measured. The counts refer to the published 32-root evaluation on the fixed waveform. Native reruns reacquired these cohorts. Reanalysis recovered the original choice and service results.](figures/c-forecast-and-preparation.svg){id="fig:forecast-and-preparation" width=100% alt="Forecasting supplies inputs before preparation. A physical intervention supplies a state within the fixed predictor’s supported domain."}

In the six-matrix model, an established predictor $F$ used 24 measurements of a prepared state to predict two signed responses and changes in quantities that a later action had to preserve. Each task asked for the smallest available pulse that placed one response in a requested range while limiting change in the other. Two studies held its coefficients fixed within their comparisons. In the first, an upstream forecast supplied the predictor’s inputs before they could be measured. The resulting prediction error is decomposed in [equation](#eq:handoff-error). In the second, a physical intervention brought the preparation within the predictor’s empirically supported domain, as specified in [equation](#eq:supported-preparation). [Figure](#fig:forecast-and-preparation) shows the two operations.

**Forecasting the inputs to a fixed predictor.** An upstream map $U$ predicted the prepared state from the observed prefix and assigned preparation. The observer used $F(U(h))$, with $h$ the observed prefix, to choose actions for two requests before the preparation ran. The cached comparison supplied the mean prepared description to the same $F$. A separate calculation supplied the actual handoff measurements once available. The composed forecast had its own bounds calibrated on 32 independent roots. Qualification of the component predictor was not assumed to transfer automatically to the composition. [Table](#tbl:r24) gives the loss and service for each completed cohort ([evidence guide, study 11](supplement.pdf#nameddest=study-11)) [@preparation-results; @r24-roots].

| Cohort | Cached loss | Composed loss | Both served, cached | Both served, composed |
|:--|--:|--:|--:|--:|
| First evaluation | 0.02888 | 0.01912 | 60/64 | 62/64 |
| Disjoint evaluation | 0.02479 | 0.01671 | 57/64 | 58/64 |

: **Forecast loss and two-request service.** {id="tbl:r24"}

::: {.table-note}
Each completed cohort contains 64 independent roots. Loss is mean squared error in the two signed responses divided by the squared 0.01 response scale. Service counts roots on which both requests succeeded. Paired whole-root 90% intervals for composed minus cached loss were $[-0.013878,-0.005852]$ (first evaluation) and $[-0.011482,-0.004861]$ (disjoint evaluation). Both used the same calibration.
:::

The native rerun reacquired all 32 original calibration roots and both 64-root evaluation cohorts. Reconstruction from the original sealed choices recovered the loss reductions of 33.79% and 32.60%. Neither completed cohort had a root with a failed admitted request (one-sided 95% upper bound 4.57% per cohort). The additional two-request service over cached reuse remained unresolved. An earlier allocation stopped after 16 of 64 prefixes had started and produced no completed outcomes; its service and risk remained unevaluable.

**Physically preparing a state within the predictor’s supported domain.** Three schedules began from the same noisy prefix under one bath waveform. The nominated negative excursion, continued evolution and positive excursion had equal duration. The predictor's coefficients, uncertainty bounds and support rule remained fixed. All eight qualification roots were assessed. Seven met the specified support-crossing criterion, exceeding the required six. On the 32 original evaluation roots, 29 met the crossing criterion and the negative excursion satisfied all seven validity checks on all 32. Native reacquisition matched the original panel hashes on all 40 qualification and evaluation roots. Both comparison preparations passed the other six checks and failed support on every root. [Table](#tbl:r23) gives the root and request-pair counts for each schedule ([evidence guide, study 12](supplement.pdf#nameddest=study-12)) [@r23-specification; @preparation-results].

| Schedule | Valid roots | Covered pairs | Pairs served with support bypassed | Feasible after reveal |
|:--|--:|--:|--:|--:|
| Hold | 0/32 | 0 | 7,914 | 8,192 |
| Negative | 32/32 | 7,966 | 7,966 | 8,192 |
| Positive | 0/32 | 0 | 7,951 | 8,192 |

: **Prospective validity and service by preparation schedule.** {id="tbl:r23"}

::: {.table-note}
Each schedule used the same 32 independent roots and 8,192 request pairs (256 per root). Covered pairs required both tasks to succeed under all seven checks. The last two columns use outcomes available only after the choice. The 95% interval for the service difference pairs schedules within whole roots.
:::

The negative excursion gained 97.24 percentage points of covered service over continued evolution (paired whole-root 95% interval 96.89–97.58). There were zero false-admission roots in 32, with a one-sided 95% upper bound of 8.94%. In a separate sensitivity analysis, a tighter numerical-discrepancy envelope retained 29 roots and 7,219 covered pairs.

The preparation also changed the physical response: a matched assay gave a mean signed change of $+0.0002943$ native Hilbert–Schmidt units relative to continued evolution. Yet a search of the action menu after reveal found a feasible action for every request pair in every arm. The constructor supplied a preparation from which the unchanged predictor could identify usable actions before their outcomes were known. Its principal contribution was prospective applicability. The support-bypass and feasibility controls distinguish this from producing a newly feasible response.

**Transfer across bath waveforms.** On 32 historical waveforms the best schedule selected after reveal gained 3.601 percentage points of covered service over continued evolution (whole-waveform 95% interval 0.354–9.912). On 32 disjoint waveforms it gained 0.525 points (0.354–0.720). The nominated negative excursion attained or tied the best result on every waveform. Both observed means fell below the five-point entry threshold for confirmation. On historical waveform 019 all three schedules delivered all 256 request pairs, but only the negative excursion passed the prediction-interval coverage check. That crossing accounted for 256 of the 295 additional covered pairs on the historical panel. The other 39 historical and all 43 fresh gains arose where both schedules passed all seven checks and the negative excursion admitted a request declined under continued evolution ([evidence guide, study 13](supplement.pdf#nameddest=study-13)).

**Commitment after a structural handoff.** Two policies timed the handoff at a fixed tick or when an observed structural condition was met. On the primary joint-increasing preparation at model temperature $T=2$, causal and fixed timing delivered the specified structure on 88 and 85 of 128 fresh roots, respectively. Neither clock yielded an observed physical entrant. Entry was unresolved for 39 causal assignments. The simultaneous interval for the causal-minus-fixed difference in target service was $[-42.18,72.65]$ percentage points. The primary commitment effect remained unresolved ([evidence guide, study 14](supplement.pdf#nameddest=study-14)). The historical causal arm had one entrant, whose four futures all reached the competing exit, and 28 unresolved entries.

On the secondary preformed preparation at the same temperature, both clocks delivered structure on all 128 of the same fresh roots. Physical entry occurred on 127 roots under causal timing and 35 under fixed timing. Each clock yielded 48 observed target commitments per 512 assigned future slots. Among futures following observed entry, the counts were 48/508 and 48/140, respectively. Four futures belonged to each entrant ([evidence guide, study 14](supplement.pdf#nameddest=study-14)).

**Adaptive choice among preparation schedules.** Continued evolution met the full-menu criteria on 23 of 24 development roots. None of the nine schedules rescued the remaining root. Refitting the selector on the retained observations recovered three additional joint successes in 6,144 request pairs, all on one root. Adaptive preparation did not enter confirmation ([evidence guide, study 15](supplement.pdf#nameddest=study-15)). A supplier's benefit, structural admission and subsequent dynamical commitment therefore require [separate evidence](#methods-response-targets) [@screen-results].

## Producing the conditions of a further empirical test

The information-gathering and utilising system (IGUS) experiment places the investigator's retained results inside the same organisation of requirements and suppliers [@hartle2005]. A software participant in Quake acquired observations through an ordinary game client, retained experimental results, and used them in selecting actions. Its environment, available observations, action delivery and records could be distinguished in the external experimental trace. We followed one participant through a single continuing encounter.

At decision 34, the participant tested a prediction of gaining height and observed no rise. That result remained available at decision 225, when the participant selected a sidestep. Both the frozen and current participant implementations selected the sidestep on the recorded prefix and a turn when that single result was withheld. This intervention on the record establishes a dependency of the choice on the earlier empirical result. The altered decision was not propagated as an alternative physical trajectory.

In the realised encounter, the sidestep supplied the height condition for a further test. At decision 226, the participant delivered a 130 ms turn and the predicted heading change failed to recur. The observed continuation therefore establishes production of the preparation, delivery of the next test and its adverse outcome ([Figure](#fig:inquiry-conditions), [evidence guide, study 16](supplement.pdf#nameddest=study-16)). The [intervention on the decision record](#methods-investigator) establishes the record's contribution to selection; it does not supply an alternative physical trajectory or show that every route to the later test required that record [@e15-encounter; @e15-replay].

![**The conditional structure within an investigator.** In one Quake encounter, the frozen and current participant implementations both selected a sidestep at decision 225 with the earlier result present and a turn with it withheld. On the realised trajectory, the sidestep supplied the height condition for the 130 ms turn at decision 226. Its predicted heading change failed. The replay measured the choice, and the encounter supplied the physical continuation.](figures/d-inquiry-conditions.svg){id="fig:inquiry-conditions" width=100% alt="Both participant replays change the choice when one result is withheld. The recorded sidestep supplies the height condition for a later test."}

This is a constructive instance of the proposed structure within inquiry. A result of one test participates in selecting an intervention whose realised response supplies a condition for another. The operands include an adverse observation and a candidate prediction; every retained item need not already be an established law. What is constructed in this encounter is an opportunity to obtain further empirical evidence. Its existence is distinct from a population claim about improved discovery rates or indefinite continuation.

# Discussion

The experiments identify parts of a common conditional structure. Retained history, joint error alignment, physical interfaces, temporal organisation and supported preparations determine whether a proposed continuation preserves a response or makes its use possible. The negative results rule out specific implications between these achievements. The derivations identify missing quantities and conditions under which the desired conclusion follows. Further comparisons test whether those quantities can be retained or those conditions supplied. On the preformed matrix panel, the timing change yielded 92 more observed entries and the same number of observed target commitments. Producing the entry condition and obtaining the subsequent response therefore require separate tests.

The structure also includes the investigator. In the Quake encounter, a prior result contributes to selecting an intervention, its realised response supplies a preparation, and that preparation permits another empirical comparison. The final prediction fails. The organisation has nonetheless produced a new result from a test whose conditions were supplied through earlier inquiry. This places the acquisition and use of empirical results within the subject matter of the account, while leaving the accuracy of each candidate relationship open to its own test.

Generality here concerns dependencies and admissible operations. A retained description must preserve distinctions relevant to its intended continuations; composition must supply the physical interface and control its joint error; a constructor must produce the condition it is intended to supply. The physical means differ between a circuit, a matrix process, a graph interface and an investigator acting in a game world. Their common description does not assert a shared material kind, or imply that a representation adequate in one setting remains adequate in another.

This account connects several established lines of work. Woodward [@woodward2000] locates explanatory value in the range of changes under which a relationship remains invariant. Hacking [@hacking1983] describes experiments that produce the phenomena they investigate. Pattee [@pattee2001] examines physical relations between measurement, stored symbols and control. Hartle [@hartle1996] distinguishes conditional knowledge of particular subsystems from the general dynamical framework, and Hartle [@hartle2005] includes the organisation of records and action within a physical investigator. EL asks how such requirements are related, which can be supplied by other responses, and what happens when the supplying process is itself part of inquiry.

Constructor theory likewise investigates the physical regularities permitting information, preparation and measurement [@deutsch2015]. Its possible and impossible tasks, formulated with limiting accuracy and repeatability, address a different level from the finite domains, resolutions and evidence considered here. The physical-preparation study makes a distinction pertinent to that comparison: physically feasible responses may already exist while a particular investigator lacks a warranted prospective choice. Preparing the coupled arrangement of substrate, available measurements and fixed predictor can change that availability.

The mathematical ingredients used to express these dependencies include established conditioning, spectral, projection and dual-residual methods. Together these methods express which distinctions a continuation must retain, which interfaces it must supply, and which physical conditions can be made available through further response. The empirical contribution is the identification and testing of the conditional structure through controlled failures, recovered predictions, prospective suppliers and an investigator's enacted continuation. This includes identifying where the chosen mathematical route is inapplicable, as in the native Hessians that were not positive definite, and where a proposed constructive continuation fails its entry rule or remains unresolved.

The scope remains specific. Numerical models establish relationships within their stated dynamics and protocols. The Quake encounter supplies one realised constructive instance. Its decision replay tests the effect of withholding one result from the record. A general increase in inquiry across lineages remains unmeasured. Forecasting the predictor’s inputs improves prediction while its additional service gain remains unresolved. Physical preparation establishes applicability on the tested waveform, with separate transfer studies retaining adverse or unresolved results. These limits are themselves conditions on the operations being claimed.

The resulting account treats the conditions of response as objects that can be investigated and, in some cases, supplied through further response. When the same organisation includes retained evidence, action selection and the production of another test, empirical inquiry becomes one of its physical realisations. The discovery, composition and construction of response laws can therefore include the discovery and construction of conditions for further discovery.

# Methods

## Response targets, conditions and empirical warrant {#methods-response-targets}

For a preparation $p$, delivered intervention $a$, reference action $0$, observable $J_r$ and horizon $\tau$, one possible target is the signed mean response

::: {id="eq:mean-response"}
$$
\mathcal R^\star_\tau(p,a;r)
=\mathbb E_{p,a}[J_r(X_\tau)]-\mathbb E_{p,0}[J_r(X_\tau)].
$$
:::

The expectation averages the future variation specified by the preparation and protocol. Conditional predictions further specify the information on which they condition. Comparisons between descriptions must use a common target; changing the conditioning information can change the target itself.

We retain the programme notation $L(D,H,A,R,T)$ for a response description over eligible preparations $D$, available histories $H$, interventions $A$, receivers $R$ and horizons $T$. Targets can also be distributions, path quantities or finite contrasts. A claim specifies its independent unit, comparator, discrepancy, resolution and evaluation population [@description-protocol; @description-results].

A conditional specification can be written schematically as

::: {id="eq:conditional-use"}
$$
\Gamma_\ell \ \Longrightarrow\
d\!\left(Q_\ell,\widehat Q_\ell\right)\leq\epsilon_\ell,
$$
:::

where $\Gamma_\ell$ states the physical and representational hypotheses, $Q_\ell$ is the target and $\widehat Q_\ell$ its prediction. A hypothesis may provide a sufficient condition for a derivation; necessity is established separately, relative to a specified information restriction or intervention class. An empirical support rule records the evaluated scope of use. A statistical coverage or population statement replaces the deterministic inequality where appropriate. The empirical evidence supporting a specification is a separate record. Finite evaluation establishes its stated extent of support; it does not turn a measured support boundary into the exact physical boundary of the relationship.

The structure investigated here relates such specifications to their suppliers. A preparation operation $C$ can have as its target entry into $\mathcal D_\ell$, the set of preparations whose measured descriptions lie within the supported domain:

::: {id="eq:supported-preparation"}
$$
\Gamma_C(p)\ \Longrightarrow\ T_C(p)\in\mathcal D_\ell.
$$
:::

For a stochastic preparation, this statement becomes a specified probability or population claim. It has its own conditions and evidence. An upstream prediction can instead supply information needed by $\widehat Q_\ell$. Composition is defined for the proposed use only where the actual interface, remaining hypotheses and combined uncertainty support it. The supplying operation's own requirements can be investigated in the same way. The recursion lies in the physical dependence: a condition required by one operation can be an outcome of another, whose conditions can be investigated in turn. This account assumes neither that every requirement can be supplied nor that every later prediction succeeds.

## Retained distinctions and continuation {#methods-retained-distinctions}

Let $Q(h)$ be an exact target on a specified family of histories and let $\phi(h)$ be the retained description. A set-theoretic function $\ell$ on the image of $\phi$, with $Q=\ell\circ\phi$, exists exactly when

::: {id="eq:factorisation"}
$$
\phi(h_1)=\phi(h_2)\ \Longrightarrow\ Q(h_1)=Q(h_2)
$$
:::

throughout that family. Existence alone does not provide a computable, learnable or empirically warranted reconstruction. If two histories given the same description have target values separated by distance $d$, the triangle inequality gives error at least $d/2$ on one of them for any common deterministic forecast. This is an impossibility statement for that information restriction, not a claim that a particular measurement is the unique way to recover the missing distinction.

For a fixed family $\mathcal W$ of queries specifying action sequences, receivers and horizons, write $h\sim_{\mathcal W}h'$ when the same members of $\mathcal W$ are admissible from both histories and their response targets agree on all those members. Admissibility is part of the comparison: agreement only on a varying intersection of available queries need not define an equivalence relation. Equality for one query family does not establish equality for another. For a specified continuation, sufficiency concerns the composed target and its admissibility. Substitution within a subsequent operation therefore requires agreement for the composed queries. Approximate pairwise agreement need not be transitive, and stochastic interfaces may require conditional distributions and dependence information rather than point estimates alone. Related predictive equivalences underlie the structural treatment of input–output processes by Barnett and Crutchfield [@barnett2015].

For the selective conductance pulse, let $P=s(0)$ and $U=s(-0.25)$ be the present and earlier grounded sums. Write $a=e^{-0.25}$, $b=e^{-1}$ for the unperturbed decay factors and $k=e^{-0.5}-e^{-0.25}$ for the change in the first factor during treatment. With independent stationary unit-variance grounded branches, the present-only forecast is $kP/2$. Gaussian conditioning gives

::: {id="eq:conditional-pulse"}
$$
\Delta_H=\frac{kP}{2}
+\frac{k(a-b)}{4-(a+b)^2}
\left(U-\frac{a+b}{2}P\right).
$$
:::

The parenthesised quantity is the earlier sum left unexplained by the present sum. Equal rates set its coefficient to zero. The dense conditional calculation and recursive filter preserve the same response relationship in different representations.

## Finite actions and partial composition {#methods-partial-composition}

A sequence of delivered actions forms a word. Concatenation requires each intermediate preparation to support the next action. We distinguish the action requested from what the system accepted, applied and realised, retaining the corresponding times. For actions $U_a,U_b$ separated by free evolution $P_\delta$, the order comparison is between $U_bP_\delta U_a$ and $U_aP_\delta U_b$.

Let $Y_w$ be the receiver value at a common horizon following word $w$ from the same prepared history. Simultaneous interaction is $Y_{a+b}-Y_a-Y_b+Y_0$. For sequential order, $Y_{ab}-Y_{ba}$ is compared with the timing contrast estimated from single pulses in the early and late slots. This accounts for the different relaxation times of the individual pulses. The residual is an order contrast for that receiver and protocol; it is not automatically a generator commutator. A small contrast supports only the equivalence claim allowed by delivery evidence, resolution and the declared domain. Individually invisible receiver effects can still combine into a visible order effect [@torax-x5; @word-calculations].

Write $L_2\odot L_1$ for a proposed composition where the first relationship supplies the input or condition required by the second. Boundary potentials and currents provide an established exact example for passive linear networks [@baez2018]. The connecting-edge test examines an analogous requirement that the joined description retain its actual interface. Neither local fit nor a common notation supplies that interface by itself.

For the forecast of the predictor’s inputs, let $\hat x=U(h)$ be the forecast handoff, $x$ the observed handoff and $y$ the realised response. The exact error separates as

::: {id="eq:handoff-error"}
$$
F(\hat x)-y=\big[F(\hat x)-F(x)\big]+\big[F(x)-y\big].
$$
:::

Both terms are evaluated on the same root after the handoff is observed. For signed $X$ in the disjoint cohort, their RMS values were 0.001096 and 0.000544 native Hilbert–Schmidt units; the RMS of their signed sum was 0.001181. The first term was larger for both signed responses in both cohorts. Adding component magnitudes discards the signed cross term: $\mathbb E[(e_1+e_2)^2]=\mathbb E[e_1^2]+\mathbb E[e_2^2]+2\mathbb E[e_1e_2]$. This cross moment includes both covariance and the product of the error means.

## Joint response calculus {#methods-joint-response}

For signed endpoint errors $e_h,e_l$ in the coupling-contrast reanalysis,

::: {id="eq:signed-errors"}
$$
\lVert e_h-e_l\rVert^2
=\lVert e_h\rVert^2+\lVert e_l\rVert^2
-2\operatorname{Re}\langle e_h,e_l\rangle.
$$
:::

Separate magnitudes omit their alignment. This exact identity explains how both endpoints can improve while the contrast worsens; it does not by itself prescribe a uniquely successful reduction.

The spectral treatment of Krylov dynamics by Murugan, Van Zyl and Watanabe [@murugan2026] prompted a question about a different target: transfer between distinct physical input and receiver directions. Let $K=\operatorname{diag}(1,2)$, $b_\pm=(1,\pm1)^\mathsf T/\sqrt2$ and $c=b_+$. Each input has spectral weight $1/2$ at each eigenvalue, but

::: {id="eq:cross-response"}
$$
c^\mathsf T(zI-K)^{-1}b_\pm
=\frac12\left(\frac1{z-1}\ \pm\ \frac1{z-2}\right).
$$
:::

The separate scalar spectral measures cannot determine the relative sign in this cross response. This counterexample concerns the information required for a transfer, rather than a failure of a scalar measure to describe its own seed autocorrelation.

For a fixed finite-dimensional self-adjoint $K$ with spectral resolution $E_K$, set $V=[c,b]$. The matrix-valued measure $dM=V^\dagger dE_KV$ retains the off-diagonal entry $c^\dagger dE_Kb$. Integrating that entry against $(z-\lambda)^{-1}$ gives $c^\dagger(zI-K)^{-1}b$. Matrix spectral measures and their recursions are established mathematics [@damanik2008], as is reduction directed at input–output transfer [@gugercin2008]. The physical question determines the ports and the accuracy required.

For $\operatorname{Im}z\neq0$, put $B=zI-K$. Trial vectors $x,y$ have residuals $r_p=b-Bx$ and $r_d=c-B^\dagger y$. The corrected estimate $\eta=c^\dagger x+y^\dagger r_p$ satisfies

::: {id="eq:resolvent-bound"}
$$
c^\dagger B^{-1}b-\eta=r_d^\dagger B^{-1}r_p,
\qquad
\left|c^\dagger B^{-1}b-\eta\right|
\leq\frac{\lVert r_d\rVert\lVert r_p\rVert}{|\operatorname{Im}z|}.
$$
:::

The identity applies to any trial vectors with these residuals. Its use of a dual problem to control a selected output belongs to the broader tradition of goal-oriented error estimation [@becker2001].

In the comparison of input-only and joint input–receiver reductions, all 80 selected native-Hessian resolvent errors lay within their bounds ([evidence guide, study 10](supplement.pdf#nameddest=study-10)). Observed errors ranged from 0.001628 to 0.110023; bounds ranged from 0.131207 to 4.819403. Each acquired prefix had rank 75 of 96. These checks establish containment for the implemented comparison; a downstream tolerance can require tighter bounds. The Hessian was not positive definite in 67 of the 80 selected snapshots, where the Gaussian-compliance route was explicitly inapplicable. Self-adjointness suffices for the stated nonreal resolvent bound. Positive definiteness alone would not establish the stronger physical assumptions of a globally quadratic canonical ensemble [@successor-assessment; @joint-calculus].

A second derivation identifies different required quantities. For a canonical ensemble with a fixed underlying potential, harmonic restraint $k(q-s)^2/2$, fixed inverse temperature $\beta$ and differentiation under the integral, $\partial_s\langle q\rangle_s=\beta k\,\operatorname{Var}_s(q)$. With the same temperature and stiffness in two ensembles,

::: {id="eq:anchored-mean"}
$$
\Delta\mu(s)=\Delta\mu(s_0)
+\beta k\int_{s_0}^{s}\Delta v(u)\,du.
$$
:::

A centred fluctuation spectrum omits the mean anchor $\Delta\mu(s_0)$. Finite-grid use also requires quadrature and input-error bounds. In the Rubisco development this derivation specifies measurements required for a proposed mean-response prediction; it does not establish molecular reaction rates [@joint-calculus].

## Prospective preparation {#methods-prospective-preparation}

In the forecasting study, we fixed the upstream forecast before evaluation and calibrated composed, cached, direct and observed-handoff predictions separately. Each root supplied two requests and choices or refusals committed before physical preparation. Two numerical views, two future draws and multiple actions were paired observations within a root. Prediction comparisons used whole-root resampling; service comparisons used discordant roots. Interrupted assignments remained in the census.

In the physical-preparation study, we ran each schedule for 400 ticks from the same prefix. Preparation followed the fixed nominal bath waveform with independent innovations at 0.002 times the ordinary amplitude through tick 4496; the subsequent assays used fresh full-strength ordinary innovations. Mean backward force rates over ticks 4464–4496, in native force per model-time unit, were 260.596 for continued evolution, 251.178 for the negative excursion and 276.685 for the positive excursion, against an upper support face of 252.063. Qualification required all eight complete roots to pass numerical agreement and at least six to cross the specified support face in both views. A crossing required continued evolution to exceed the face and the negative excursion to fall inside support, with both margins exceeding between-view disagreement. The seven evaluation checks concerned support, numerical agreement, point error, interval width, branch preservation, preparation work and realised coverage. Choices were sealed at tick 4496; outcomes were measured through tick 4688. Support bypass and action-menu searches after reveal distinguish prospective warrant from physical feasibility. An initial eight-root qualification attempt stopped before the handoff and supplied no assay; eight distinct replacement roots supplied the qualification used for evaluation.

In the structural-handoff study, the fixed clock offered the handoff at tick 1152. The causal clock used the first eligible trailing 128-tick window on a 16-tick grid by tick 1152. Two assays began from the same checkpoint. Structural delivery required the specified structure to be present at handoff and survive every tested branch, with a signed impulse of at least 0.10 actuator units on each of two panels.

For the commitment assay, let $d$ be the scalar projection of the matrix positions onto a fixed physical axis minus the same projection of the ideal reference. At each structurally admitted handoff we switched to terminal couplings and applied zero probe force. We recorded physical entry when $|d|\leq 0.025$ within 1,024 reference ticks of handoff. From each entry we followed four futures for up to 4.096 model-time units. Target and competing commitment required a dwell of 16 reference ticks at $d\geq 0.1$ and $d\leq -0.1$, respectively.

Target service used all assigned roots. Conditional incidence used the observed entrants under each clock. The simultaneous paired-root Hoeffding bounds used a nominal programme error allowance of 0.05, with 0.01 allocated to structural service and 0.011 to commitment. Each allowance was divided across its declared comparisons. Unresolved entries retained their worst-case completion bounds.

## The investigator’s record {#methods-investigator}

For inquiry, write the relevant configuration schematically as $(p,m)$: the investigated preparation and the participant's physically retained record. A choice $a=\pi(m,o)$ depends on that record and current observations $o$. Delivered actions alter the preparation and subsequent observations; the record can then be updated. This notation imposes no Markov sufficiency on the chosen description. It identifies the additional interfaces whose realised dependencies must be established. Hartle's physical IGUS model supplies a precedent for placing memory, prediction and action in this account [@hartle2005].

The Quake decision replay compares the decision on the recorded prefix with the decision under omission of one retained test result. The later physical transition is evaluated only on the actual continuation. The participant's available observations remain distinct from the external record of the game world. A false candidate prediction can be retained and tested; its truth is distinct from the causal role of the record and from the delivery of its test condition.

## Study preparations and evidence {#methods-evidence}

Where we regenerated preparations, we distinguish a new set of independent roots from reacquisition of the original roots. Reanalysis uses retained observations, and decision replay uses the recorded history available at the time of choice. For the input-only and joint reduction comparison, we checked the archived counts for each root and the saved error–bound pairs. The reported 80-root panel comes from the original acquisition ([evidence guide, study 10](supplement.pdf#nameddest=study-10)).

Two further prospective cohorts stopped before acquisition because the handoff needed to identify and independently verify each candidate was incomplete. Forecast calibration acquired 0 of 32 roots and fixed-waveform qualification acquired 0 of 8. Their respective 64- and 32-root evaluations stayed unopened ([evidence guide, study 11](supplement.pdf#nameddest=study-11) and [study 12](supplement.pdf#nameddest=study-12)).

## Data availability

The evidence for all 16 studies is available in a single [Zenodo dataset (DOI 10.5281/zenodo.25076274)](https://doi.org/10.5281/zenodo.25076274) [@study-evidence]. Extract `EL-1.0.0-reviewer-evidence.zip` and open `START-HERE.html`. Select a study by its name in the paper to find its original records, subsequent comparisons and outcomes.

The [selected-study evidence guide](supplement.pdf#page=1){.online-copy} gives the preparations, producing revisions and uncertainty for each comparison. The [Supplementary Information](supplementary-derivations.pdf#page=1){.online-copy} gives the mathematical derivations. The [historical evidence archive](evidence-archive-supplement.pdf#page=1){.online-copy} indexes the July–December 2026 records.

## Code availability

The [instructions for reproducing all 16 studies from the EL 1.0.0 release](https://github.com/gseneque/empirical_lawhood/blob/1.0.0/paper/v1.0.0/reproduce.md) give the checkout command, public inputs, procedures and results to inspect for native acquisition, analysis of retained observations and decision replay.

<!-- At deposit, add the version-specific software archive identifier when assigned. -->

## Author contributions

Gareth Seneque conceived the project, developed its methodology, directed the investigation and software development, interpreted the formal analyses and revised the manuscript.

## Funding

This research received no external funding.

## Conflict of interest declaration

The author declares no competing interests.

## Use of artificial intelligence

The author specified the research objectives, admissible interventions and criteria for accepting returns, directed the work and is accountable for its interpretation and all claims. OpenAI ChatGPT & Codex assisted with implementation, analysis, plotting code, critical review and drafting. The June–December 2026 usage record identifies GPT-5.3, GPT-5.6, GPT-6 and GPT-6.1, GPT-6.2 variants. AI outputs were treated as proposals requiring verification against primary sources, mathematical assumptions, code and experimental records.

# References

::: {#refs}
:::
