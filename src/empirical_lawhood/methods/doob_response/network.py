# SPDX-License-Identifier: MPL-2.0
"""Continuous-time acquisition and observed-history assessment on a known finite network.

The exposed numerical receiver here is an observed mark count. Full-state paths
belong to acquisition. The fit sees the marked prefix, its observed compensator
and the centered development outcome. The reference kernel is used at assessment.
"""

from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np
from scipy.integrate import solve_ivp
from scipy.linalg import expm
from scipy.special import roots_legendre

from .estimation import CausalDesign, TrainingOutcome, fit_history_consequences
from .enclosures import marked_enclosure
from .jump import tilted_mgf
from .operands import RewardPanel


FEATURES = ("intercept", "clock", "dwell", "last1", "last2", "last3", "last4", "trace")
VIEWS = {
    "state": (0, 1),
    "state-dwell": (0, 1, 2),
    "last-2": (0, 1, 3, 4),
    "last-4": (0, 1, 3, 4, 5, 6),
    "recursive": (0, 1, 7),
}


@dataclass
class MarkedNetwork:
    law: object
    hidden_mark: str
    target: str
    namespace: int

    def __post_init__(self):
        if len(self.law.rates) != 1:
            raise ValueError(
                "this study needs a constant finite network between authored boundaries"
            )
        self.marks = tuple(
            dict.fromkeys(e.mark for e in self.law.edges if e.mark != self.hidden_mark)
        )
        if self.target not in self.marks:
            raise ValueError("target must be an observable count")
        n = len(self.law.states)
        self.horizon = self.law.clock.boundaries[-1]
        self.operators = np.zeros((len(self.marks), n, n))
        source, target = self.law.endpoints
        for j, edge in enumerate(self.law.edges):
            if edge.mark != self.hidden_mark:
                self.operators[self.marks.index(edge.mark), source[j], target[j]] += (
                    self.law.rates[0, j]
                )
        self.killed = self.law.generator(0) - self.operators.sum(axis=0)
        self.flux = self.operators[self.marks.index(self.target)].sum(axis=-1)
        for j, mark in enumerate(self.marks):
            # The edge identity determines the pre-event visible state for these networks.
            origins = {e.source.split(".")[0] for e in self.law.edges if e.mark == mark}
            if len(origins) != 1:
                raise ValueError(
                    "state-only receiver needs an explicit visible source for each mark"
                )
        self.activity = self.operators.sum(axis=-1)
        reachable = set(np.flatnonzero(self.law.preparation > 0))
        while True:
            next_states = reachable | {
                j
                for i, j, k in zip(source, target, self.law.rates[0], strict=True)
                if i in reachable and k > 0
            }
            if reachable == next_states:
                break
            reachable = next_states
        self.structural_activity = np.any(
            self.activity[:, sorted(reachable)] > 0, axis=1
        )
        self.legendre = {}

    @cached_property
    def _reward(self):
        q = self.law.generator(0)
        # Independent method from the block exponential of the shared backward solver.
        result = solve_ivp(
            lambda _, g: q @ g + self.flux,
            (0.0, self.horizon),
            np.zeros(len(q)),
            method="DOP853",
            dense_output=True,
            rtol=2e-12,
            atol=2e-14,
        )
        if not result.success:
            raise ArithmeticError("transient count reference failed")
        return result.sol

    def remaining(self, t):
        return self._reward(self.horizon - t)

    def hidden_intervention(self, step, *, matched=False):
        """Use equal block perturbations for the strong-lumpability control."""
        selected = np.array(
            [
                e.mark == self.target and (matched or e.source.endswith(".0"))
                for e in self.law.edges
            ]
        )
        count_law = replace(self.law, rewards=RewardPanel((self.target,), ("event",)),
                            residence=np.zeros((1,len(self.law.states),1)),
                            increments=np.array([[[float(e.mark==self.target)] for e in self.law.edges]]),
                            terminal=np.zeros((len(self.law.states),1)))
        certified = marked_enclosure(count_law, selected[None,:,None],1e-10)
        gram = certified.gram
        tilt = np.array([1e-9j])
        rows = []
        for h in (step, step / 2):
            means = [
                tilted_mgf(
                    replace(
                        count_law, rates=count_law.rates * np.exp(sign * h * selected)
                    ),
                    tilt,
                ).imag
                / 1e-9
                for sign in (-1, 1)
            ]
            rows.append(
                {"step": h, "central_difference": (means[1] - means[0]) / (2 * h)}
            )
        return {
            "direction": "both environment target log-rates"
            if matched
            else "hidden-0 target log-rate",
            "backward_overlap": float(gram[0, -1]),
            "full_score_cost": float(gram[-1, -1]),
            "numerical_enclosure": certified.blocks(1),
            "quadrature_error": None,
            "physical_perturbations": rows,
        }

    @cached_property
    def _modes(self):
        values, basis = np.linalg.eig(self.killed)
        if np.linalg.cond(basis) < 1e7:
            return values, basis, np.linalg.inv(basis)
        return None

    def silent(self, belief, durations):
        durations = np.atleast_1d(durations)
        if self._modes is None:
            rows = np.stack([belief @ expm(self.killed * t) for t in durations])
        else:
            rates, basis, inverse = self._modes
            rows = np.real_if_close(
                ((belief @ basis) * np.exp(durations[:, None] * rates)) @ inverse
            )
        if (
            np.iscomplexobj(rows)
            or np.min(rows) < -1e-11
            or np.any(rows.sum(axis=1) <= 0)
        ):
            raise ArithmeticError("unsupported or vanishing silent-history likelihood")
        rows = np.maximum(rows, 0.0)
        return rows / rows.sum(axis=1, keepdims=True)

    def simulate(self, root, cap):
        rng = np.random.Generator(
            np.random.Philox(np.random.SeedSequence([self.namespace, int(root)]))
        )
        source, target = self.law.endpoints
        state = int(rng.choice(len(self.law.states), p=self.law.preparation))
        initial, t, times, marks = state, 0.0, [], []
        transitions = 0
        while True:
            ids = np.flatnonzero((source == state) & (self.law.rates[0] > 0))
            if not len(ids):
                break
            rates = self.law.rates[0, ids]
            t += rng.exponential(1 / rates.sum())
            if t >= self.horizon:
                break
            if transitions == cap:
                return initial, times, marks, transitions, False
            e = int(rng.choice(ids, p=rates / rates.sum()))
            transitions += 1
            state = int(target[e])
            mark = self.law.edges[e].mark
            if mark != self.hidden_mark:
                times.append(t)
                marks.append(self.marks.index(mark))
        return initial, times, marks, transitions, True

    def observable_path(
        self, times, marks, *, belief, quadrature, estimates=None, epsilon=0.02
    ):
        """Integrate between each pair of observed events and across the final silent interval."""
        if (
            len(times) != len(marks)
            or any(a >= b for a, b in zip(times, times[1:]))
            or any(not 0 < t < self.horizon for t in times)
            or any(m not in range(len(self.marks)) for m in marks)
        ):
            raise ValueError("invalid marked record")
        if quadrature not in self.legendre:
            self.legendre[quadrature] = roots_legendre(quadrature)
        qx, qw = self.legendre[quadrature]
        b = np.array(belief)
        m = len(self.marks)
        features = np.zeros((m, len(FEATURES)))
        withheld_score = np.zeros(2)
        log_weights = np.zeros(
            (2, 2)
        )  # direction (shared, history-signed), negative/positive tilt
        residual = signed = np.zeros(0)
        if estimates is not None:
            residual, signed = np.zeros(len(estimates)), np.zeros((len(estimates), 2))
        oracle_response, info = np.zeros(2), np.zeros(2)
        strata = np.zeros(2)
        counts, exposure = np.zeros(m), np.zeros(m)
        start, recent, trace, energy = 0.0, np.zeros(4), 0.0, 0.0
        for end, mark in (*zip(times, marks), (self.horizon, None)):
            dt = end - start
            elapsed = dt * (1 + qx) / 2
            t = start + elapsed
            bq = self.silent(b, elapsed)
            activity = bq @ self.activity.T
            weights = (qw * dt / 2)[:, None] * activity
            present = np.any(self.activity[:, np.flatnonzero(b > 1e-12)] > 0, axis=1)
            exposure += dt * present
            g = self.remaining(t).T
            post = np.einsum("qi,mij->qmj", bq, self.operators)
            after = np.einsum("qmj,qj->qm", post, g)
            u = (
                (np.arange(m) == self.marks.index(self.target))
                + np.divide(
                    after, activity, out=np.zeros_like(after), where=activity > 0
                )
                - np.sum(bq * g, axis=1)[:, None]
            )

            def basis(when):
                delta = when - start
                return np.column_stack(
                    (
                        np.ones(len(when)),
                        when / self.horizon,
                        delta / self.horizon,
                        np.broadcast_to(recent, (len(when), 4)),
                        trace * np.exp(-delta),
                    )
                )

            psi = basis(t)
            features -= weights.T @ psi
            directions = np.array([1.0, 1.0 if recent[0] >= 0 else -1.0])
            cumulative = weights.sum()
            strata[int(recent[0]<0)] += cumulative
            withheld_score -= cumulative * directions
            log_weights -= cumulative * np.expm1(
                epsilon * np.outer(directions, [-1.0, 1.0])
            )
            oracle_response += (weights * u).sum() * directions
            info += cumulative * directions**2
            energy += float((weights * u * u).sum())
            if estimates is not None:
                for j, (view, beta) in enumerate(estimates.items()):
                    predicted = psi[:, VIEWS[view]] @ beta.T
                    error = u - predicted
                    residual[j] += (weights * error**2).sum()
                    signed[j] += (weights * error).sum() * directions
            b = self.silent(b, dt)[0]
            if mark is not None:
                features[mark] += basis(np.array([end]))[0]
                withheld_score += directions
                log_weights += epsilon * np.outer(directions, [-1.0, 1.0])
                b = b @ self.operators[mark]
                normal = b.sum()
                if normal <= 0:
                    raise ValueError("observed mark has zero likelihood")
                b /= normal
                counts[mark] += 1
                recent = np.roll(recent, 1)
                recent[0] = 1.0 if mark == self.marks.index(self.target) else -1.0
                trace = trace * np.exp(-dt) + recent[0]
            start = end
        return dict(
            features=features,
            counts=counts,
            exposure=exposure,
            score=withheld_score,
            weights=np.exp(log_weights),
            response=oracle_response,
            info=info,
            score_strata=strata,
            energy=energy,
            residual=residual,
            signed=signed,
        )


def fit_network(features, target, roots, marks, ridge, horizon):
    roots = tuple(map(int, roots))
    fits = {}
    for view, selected in VIEWS.items():
        names = tuple(f"{m}.{FEATURES[i]}" for m in marks for i in selected)
        x = features[:, :, selected].reshape(len(roots), -1)
        design = CausalDesign(
            roots,
            names,
            x,
            (horizon,) * len(names),
            horizon,
            ("receiver-observation",) * len(names),
        )
        outcome = TrainingOutcome(roots, target[:, None], "development", "nominal")
        fit = fit_history_consequences(design, outcome, roots, names, ridge=ridge)
        fits[view] = {
            "rank": fit.rank,
            "names": list(names),
            "coefficients": fit.coefficients.reshape(len(marks), -1).tolist(),
        }
    return fits
