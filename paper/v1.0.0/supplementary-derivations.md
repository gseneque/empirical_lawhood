---
title: Supplementary Information
subtitle: Mathematical derivations
lang: en-GB
---

Companion to [*The conditional structure of empirical lawhood*](https://doi.org/10.5281/zenodo.25075522). Read the [manuscript](manuscript.pdf#page=1){.online-copy} and the [selected-study evidence guide](supplement.pdf#page=1){.online-copy} for the experimental comparisons.

These seven notes give the proofs, derivations and assumptions used in the manuscript. Algebraic validity, satisfaction of physical hypotheses, and empirical warrant for using a prediction remain separate questions.

## Supplementary Note 1. Factorisation through a retained description {#note-01}

Let $H$ be a specified family of histories, $\phi:H\to Z$ a description and $Q:H\to Y$ an exact target. A set-theoretic function $\ell:\phi(H)\to Y$ satisfying $Q=\ell\circ\phi$ exists if and only if $Q$ is constant on each fibre of $\phi$.

**Proof.** Necessity follows by substituting $\phi(h_1)=\phi(h_2)$ into the factorisation. For sufficiency, define $\ell(z)=Q(h)$ for any $h$ with $\phi(h)=z$. Fibre constancy makes this definition independent of the representative. It also makes $\ell$ unique on $\phi(H)$. The argument establishes neither computability nor learnability; measurable factorisation requires appropriate measurable-space assumptions.

If two targets sharing one description have metric distance $d$, any common deterministic forecast $q$ obeys

$$
d\leq \operatorname{dist}(Q(h_1),q)+\operatorname{dist}(q,Q(h_2)).
$$

At least one error is therefore at least $d/2$. Empirical estimates of the targets require their own uncertainty account.

## Supplementary Note 2. Admissibility and continuation {#note-02}

For a fixed query family $\mathcal W$, record both which queries are admissible from a history and their target values. Equality of these records defines an equivalence relation. Equality only on a varying intersection of admissible queries need not do so.

A query includes its action sequence, receiver and horizon. Equivalence for $\mathcal W$ does not establish equivalence for an enlarged family containing a further operation followed by a query. Substitution requires the composed queries and their admissibility to be covered. Pairwise approximate equality need not be transitive. In stochastic systems, agreement of conditional means alone need not preserve distributions or dependencies required by a continuation. [Barnett and Crutchfield (2015)](https://doi.org/10.1007/s10955-015-1327-5) provide related input–output predictive equivalences; the manuscript makes no claim that an arbitrary reduced description is Markov sufficient.

## Supplementary Note 3. Gaussian conditioning for the selective conductance pulse {#note-03 .guide-page}

Let the two grounded voltages $V_1,V_2$ be independent, zero-mean stationary Gaussian branches with unit variance. Set $P=V_1(0)+V_2(0)$ and $U=V_1(-\Delta)+V_2(-\Delta)$, with $\Delta=0.25$. Their lag factors are $a=e^{-0.25}$ and $b=e^{-1}$. Thus

$$
\operatorname{Cov}(P,U)=a+b,\qquad
\operatorname{Var}(P)=\operatorname{Var}(U)=2,
$$

and $\operatorname{Cov}(V_1(0),P)=1$, $\operatorname{Cov}(V_1(0),U)=a$. Conditioning first on $P$ gives $\mathbb E[V_1(0)\mid P]=P/2$. The remaining covariance with $U$ is $(a-b)/2$, while $\operatorname{Var}(U\mid P)=[4-(a+b)^2]/2$. Therefore

$$
\mathbb E[V_1(0)\mid P,U]
=\frac P2+\frac{a-b}{4-(a+b)^2}
\left(U-\frac{a+b}{2}P\right).
$$

The selective pulse changes the first branch's mean decay factor by $k=e^{-0.5}-e^{-0.25}$. Its future stochastic increments have zero conditional mean; the second branch's mean contribution cancels between treatment and control. Multiplication by $k$ gives the manuscript's $\Delta_H$. Equal rates set $a-b=0$; the present-only conditional forecast remains $kP/2$.

The empirical comparison is in the [evidence guide, study 2](supplement.pdf#nameddest=study-02). These are assumptions of the [specified circuit study](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/programmes/foundations/measurement-and-response/records/thermal-rc-response.md), not general properties of coarse voltage records.

## Supplementary Note 4. Joint errors and spectral information {#note-04}

For real or complex error vectors,

$$
\|e_h-e_l\|^2=\|e_h\|^2+\|e_l\|^2-2\operatorname{Re}\langle e_h,e_l\rangle.
$$

Decreasing both norms does not control the change in their joint term. Likewise, for real scalar errors, $\mathbb E[(e_1+e_2)^2]$ contains $2\mathbb E[e_1e_2]$. That cross moment equals covariance only after centring, or when the product of the means vanishes.

For $K=\operatorname{diag}(1,2)$, $b_\pm=(1,\pm1)^\mathsf T/\sqrt2$ and $c=b_+$, both input spectral measures assign mass $1/2$ to each eigenvalue. For $z\notin\{1,2\}$, direct diagonal inversion gives

$$
c^\mathsf T(zI-K)^{-1}b_\pm
=\frac12\left(\frac1{z-1}\pm\frac1{z-2}\right).
$$

The separate scalar measures therefore do not determine the cross response. With $V=[c,b]$, the off-diagonal entry of $V^\dagger dE_KV$ retains the needed signed information. This uses established matrix spectral measures; see [Damanik, Pushnitski and Simon (2008)](https://arxiv.org/abs/0711.2703v2).

## Supplementary Note 5. Corrected residual estimate {#note-05 .guide-page}

For a finite-dimensional self-adjoint $K$ and nonreal $z$, let $B=zI-K$, $r_p=b-Bx$ and $r_d=c-B^\dagger y$. For arbitrary trial vectors $x,y$, set $\eta=c^\dagger x+y^\dagger r_p$. Then

$$
c^\dagger B^{-1}b-\eta
=(c^\dagger-y^\dagger B)B^{-1}r_p
=r_d^\dagger B^{-1}r_p.
$$

In Euclidean norms, self-adjointness gives $\|B^{-1}\|\leq1/|\operatorname{Im}z|$. Cauchy–Schwarz and the operator-norm inequality give

$$
|c^\dagger B^{-1}b-\eta|
\leq\frac{\|r_d\|\|r_p\|}{|\operatorname{Im}z|}.
$$

Positive definiteness is unnecessary. A nonnormal operator needs a separately justified inverse-norm bound. The result does not assert that the bound is tight enough for a downstream decision. See the [EL implementation contract](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/docs/development/joint-response-calculus.md) and the wider goal-oriented tradition of [Becker and Rannacher (2001)](https://doi.org/10.1017/S0962492901000010).

## Supplementary Note 6. Restrained-mean transport {#note-06}

Let $\rho_s(x)\propto\exp[-\beta H_s(x)]$, with $H_s(x)=V(x)+k(q(x)-s)^2/2$. The coordinate measure, $V,q,k,\beta$ are independent of $s$. Assume finite required moments and valid differentiation under the integral. Since $\partial_sH_s=-k(q-s)$,

$$
\partial_s\langle q\rangle_s
=-\beta\operatorname{Cov}_s(q,\partial_sH_s)
=\beta k\operatorname{Var}_s(q).
$$

Subtracting this identity for two ensembles with common $\beta,k$ and integrating gives

$$
\Delta\mu(s)=\Delta\mu(s_0)+\beta k\int_{s_0}^{s}\Delta v(u)\,du.
$$

The mean difference at one centre remains required. Finite-grid evaluation needs numerical integration and input-error control; canonical sampling and physical-model adequacy remain separate requirements. The [EL method contract](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/docs/development/joint-response-calculus.md) states these limits.

## Supplementary Note 7. Finite-word timing and order {#note-07}

Let $ab$ mean $a$ in the early slot followed by $b$ in the late slot; use the same preparation and final receiver horizon for each matched control. The [finite-word implementation](https://github.com/gseneque/empirical_lawhood/blob/ef165bb1e735d393ecde6ed892c7304bbc414714/src/empirical_lawhood/methods/response_algebra.py) computes

$$
I_{\mathrm{raw}}=Y_{ab}-Y_{ba},\qquad
I_{\mathrm{timing}}=Y_{a,e}+Y_{b,l}-Y_{b,e}-Y_{a,l},
$$

and $I_{\mathrm{adjusted}}=I_{\mathrm{raw}}-I_{\mathrm{timing}}$. Under additive superposition of the matched single-pulse responses, the raw and timing contrasts coincide. Otherwise their difference is a finite protocol-specific contrast; subtracting the controls does not turn it into an intrinsic generator commutator.

From $(x,y)=(0,0)$, take $U_a(x,y)=(x+1,y)$, $U_b(x,y)=(x,y+x)$ and receiver $y$. Each action alone gives zero receiver response; $a$ followed by $b$ gives one, while the reverse order gives zero. This exact illustrative calculation explains why individually resolved receiver effects are not a general prerequisite for detecting order dependence.
