# One earlier voltage sample changes the predicted response to a conductance pulse

**24 November 2026 · FTR-01 · Exact three-branch thermal RC model**

Dropping the grounded-voltage sum from one quarter time unit before the pulse cost **0.0302223 model-voltage units RMS** on 1,024 independent evaluation roots. The prespecified 97.5% interval was **[0.0287940, 0.0317940]**, wholly above the 0.01 usefulness margin. A two-state filter using both samples reproduced the independent conditional response on every root, with maximum error **1.25 × 10⁻¹⁶**. All numerical controls and all 24 held-out sampler checks passed. The registered decision was `HISTORY_RELEVANT_COMPACT_FILTER_ADEQUATE`. [Original portable readout](thermal-rc-response.json)

![Issued present-only predictions plotted against the two-sample conditional response for all 1,024 roots, beside the RMS loss interval and three control results.](thermal-rc-response.png)

## The physical question

The earlier dissipation study found that the driven voltage preserved the full forward/reverse prefix likelihood ratio even when the grounded sum had predictive memory. It left open whether that memory mattered for a signed intervention. FTR-01 gave the two observers the same driven prefix and the same precisely specified pulse. Only their access to the earlier grounded sum differed. The receiver was the treated-minus-control conditional mean of the grounded sum one quarter time unit after issue. All times and voltages are in model units. [Earlier thermal RC findings](thermal-rc-dissipation.md) · [Experiment definition](../workflows/thermal-rc/response-bridge.json)

The two grounded voltages start independently at equilibrium with unit variance. Branches 1 and 2 relax at rates 1 and 4. At time zero the treatment doubles branch 1's conductance for 0.25 time units. Capacitance and temperature stay fixed, so the diffusion amplitude changes with the rate. Both observers receive the full 17-sample driven prefix. The present observer receives the grounded sum at zero. The history observer also receives the sum at −0.25. Grounded branch voltages remain private at issue.

Let $P=s(0)$, $U=s(-0.25)$, $a=e^{-0.25}$, $b=e^{-1}$ and $k=e^{-0.5}-e^{-0.25}$. The best present forecast is $kP/2$. The history forecast is

$$
\Delta_H=k\left[\frac P2 + \frac{a-b}{4-(a+b)^2}\left(U-\frac{a+b}{2}P\right)\right].
$$

The quantity in the inner parentheses is the part of the earlier sum that the present sum cannot predict. It gives information about how much voltage is currently in the branch that will receive the pulse. The exact population RMS of the omitted term is **0.0305472**, inside the measured interval. When the two rates agree, the coefficient of the earlier observation is zero. [Derivation and filter guide](../workflows/thermal-rc/response-guide.md)

## What the four forecasts delivered

All columns below use the same two-observation target within each condition. The entries are RMS errors across the 1,024 held-out roots, in model-voltage units. The constant is the exact unconditional mean. [Per-condition scores, calibration and full-precision values](thermal-rc-response.json)

| Condition | Constant | Best present | Dense two-sample forecast | Recursive filter |
|---|---:|---:|---:|---:|
| Unequal rates, conductance pulse | 0.125138 | **0.030222** | 2.05 × 10⁻¹⁷ | 2.62 × 10⁻¹⁷ |
| Equal rates, same pulse | 0.121500 | 0 | 1.39 × 10⁻¹⁷ | 3.05 × 10⁻¹⁸ |
| Unchanged conductance | 0 | 0 | 0 | 0 |
| Prescribed additive input | 0 | 0 | 0 | 0 |

The best present forecast matched its own conditional target exactly in every condition. Equal rates still produced a response that depended on the present voltage, hence the constant's error of 0.121500. The earlier sample added zero in that control. Unchanged conductance gave zero response. The additive input gave the same **+0.2211992** shift for every history.

In the primary condition the exact population-average response is **zero**. Across the realized cohort the history-conditioned responses averaged **+0.008969** (across-root standard error 0.003902), with 537 positive and 487 negative. The independent sampled paired futures averaged **+0.006012**. These signed averages answer a different question from the RMS loss incurred on individual histories. Even the two-sample observer leaves hidden-state uncertainty. Its RMS difference from the private realized-state oracle was 0.116980. Only the history-conditioned target entered the primary decision. [All held-out root values](thermal-rc-response-roots.csv) · [Original-array audit](thermal-rc-response-audit.json)

## Independence, timing and checks

The fixed allocation contained 128 development roots (624112400–624112527) and 1,024 evaluation roots (624112528–624113551). All were evaluable. The development loss was 0.0283951 [0.0248958, 0.0329865]. Development froze an exact, unfitted model. Its roots and the earlier 16-root exposed control were excluded from the held-out interval. Each of the 16 evaluation batches followed prefix acquisition, observation, issue and future evaluation in that order. All 68 operations succeeded on their first attempt. A fresh read verified all 66 binary companions, their internal array manifests, the permitted observations and the equality of issued and scored forecasts. [Original receipts and batch census](thermal-rc-response.json) · [Array audit](thermal-rc-response-audit.json)

Each root contains all four conditions. Within each condition, each of 256 future pairs redraws the hidden initial state from its posterior given both observations. The arms share that draw and have independent subsequent thermal innovations. This gives 262,144 paired futures per condition, or 1,048,576 across the evaluation cohort. The primary Gaussian-scale interval uses **1,024 degrees of freedom**, since the independent root error has known zero mean. Of the family error budget 0.05, the primary interval uses 0.025. The other 0.025 is split over the 24 Gaussian mean and variance checks. [Frozen design and decision rules](../workflows/thermal-rc/response-guide.md)

| Held-out check | Observed result |
|---|---:|
| Full prefix log ratio versus present-compressed or history-compressed ratio, maximum difference | 6.22 × 10⁻¹⁴ |
| Grounded contribution to prefix time direction, maximum magnitude | 1.07 × 10⁻¹⁴ |
| Dense forecast versus independent scalar reference, maximum error | 1.11 × 10⁻¹⁶ |
| Recursive filter versus independent scalar reference, maximum error | 1.25 × 10⁻¹⁶ |
| Extra loss from dropping history in the three controls, maximum absolute error | 0 |
| Standardized future mean and variance checks | 24 of 24 passed |

The deterministic allowance was 10⁻¹⁰. In the primary condition, standardized mean residuals were +0.001981 for control, −0.000540 for treatment and −0.001777 for the paired contrast. Their simultaneous variance intervals were [0.983648, 1.001628], [0.995820, 1.014023] and [0.989378, 1.007463], respectively. The independent array audit recomputed all 24 tests from the retained sufficient sums and reconstructed the primary loss interval. The prefix result concerns physical reversal of the unperturbed prefix. The thermodynamics of an entire intervened path would require its own reverse protocol. [All mean and variance intervals](thermal-rc-response.json)

## What the next investigation can use

Initialize the grounded filter at mean $(0,0)$ and covariance $I$. On the first sum, update with observation row $H=(1,1)$ and exact gain $K=\Sigma H^\top/(H\Sigma H^\top)$ for state covariance $\Sigma$. Propagate the mean with $A=\operatorname{diag}(a,b)$ and the covariance with $A\Sigma A^\top+I-AA^\top$. Apply the same sum update at zero, then return $k$ times the first posterior mean. The covariance update at each observation is $(I-KH)\Sigma$. On all held-out roots an independent residual calculation recovered the issued posterior mean and covariance within 5.56 × 10⁻¹⁶. [Response calculations](../../../../src/empirical_lawhood/methods/linear_gaussian_response.py) · [Root-level checks](thermal-rc-response-audit.json)

This supplies a concrete instance of the preprint's question about which observations a downstream response law requires. Two descriptions preserved time-direction information equally well, yet the earlier sum mattered when one hidden branch was selectively perturbed. The compact update supplies that missing condition in this model. The attained precision settles this margin and horizon. FTR-00 bound the four *Galdieria partita* WT/I95M constructions across Met1 and Val1. Their productive rates, natural precursor weights and paired turnover/specificity decision remain open. The next decision-changing molecular observation in the work order is a matched force and relative-energy reference on previously returned nuclei at the disputed proton/water preparation. [Preprint](../../../../paper/manuscript.md) · [Molecular precursor findings](../../../biology/photosynthesis/records/gp-precursor-release.md)

## Cost and provenance

| Metered operation | Whole-command CPU seconds | Elapsed seconds |
|---|---:|---:|
| Prepare | 11.94 | 12.70 |
| Run the joint cohort and assess | 278.27 | 139.46 |
| Cold-read original | 27.59 | 12.04 |
| Cold-read portable projection | 27.95 | 11.83 |
| Recheck original numerical arrays | 69.90 | 17.63 |

The scientific operations recorded **41.3721 CPU seconds** inside the run. Held-out component CPU times were 0.4065 s for native prefix generation, 0.0083 s for extracting the observations, 1.0950 s for issuing all forecasts and 2.3591 s for the conditional references. Of the issue time, dense conditioning used 0.7091 s and filtering used 0.3074 s. The final assessment recorded 0.5823 CPU s. The whole-run maximum RSS statistic was 423,828 KiB. The 66 binary companions occupy 1,342,301 bytes. The original workspace held 12,067,166 apparent file bytes after reading. Paid compute was **USD 0**. Staff time, electricity and depreciation are unpriced. The shared run supplies no standalone policy-cost comparison or measured saving on a second use. [Per-stage measurements](thermal-rc-response.json)

Run `recursive.98905c3253bcb466ccc617e0` used clean source `4f500041a8122d041ddb43700faffd555e8a1136`, CPython 3.11.14, NumPy 2.4.6 and SciPy 1.17.1, with eight local workers and single-thread numerical libraries. The portable record fixes the source, dependency lock, execution plan, assessment and receipt digests. Its scope is predeclared numerical development with disjoint evaluation. The reader records `qualification=NOT_ESTABLISHED` and `scientific_authority=NONE`. Physical-board and biological qualification require their own observations. [Portable record](thermal-rc-response.json) · [Preparation and reading procedure](../workflows/thermal-rc/response-guide.md)
