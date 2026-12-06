# SPDX-License-Identifier: MPL-2.0
"""Candidate-neutral budgeted policy views. No archive metadata or unpurchased outcomes."""

from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
import hashlib
import itertools
from time import monotonic, process_time

import numpy as np

from empirical_lawhood.domains.materials.superconductivity.search_conditions import ACTIONS, AUXILIARY, GATE, passes

ARMS = (
    "one-level",
    "recursive",
    "script",
    "field",
    "lookahead",
    "mf-ens",
    "random",
    "maximin",
    "greedy",
    "ucb",
    "epsilon-tail",
    "rebuild",
)
CAP = (20, 10)


def sig(x):
    return hashlib.sha256(str(x).encode()).hexdigest()


class Predictor:
    """Equal-weight nearest development campaigns; Beta(1,1) smoothing per response."""

    def __init__(self, training):
        self.training = training

    def rates(self, visible, exclude):
        group = []
        for campaign in sorted({v["group"] for v in self.training} - {exclude}):
            rows = [v for v in self.training if v["group"] == campaign]
            group.append(
                (np.stack([v["x"] for v in rows]), np.stack([v["y"] for v in rows]))
            )
        rates = {}
        for uid, x in visible.items():
            near = []
            for mat, labels in group:
                d = np.square(mat - x).sum(axis=1)
                nearest = np.argsort(d, kind="stable")[:3]
                near.append((float(d[nearest[0]]), labels[nearest].mean(axis=0)))
            y = [v for _, v in sorted(near, key=lambda pair: pair[0])[:7]]
            rates[uid] = (
                (np.sum(y, axis=0) + 1) / (len(y) + 2) if y else np.full(4, 0.5)
            )
        return rates


@dataclass
class Budget:
    acquire: object
    auxiliary: int = 20
    terminal: int = 10
    ledger: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    def ask(self, uid, action, *, rebuild=False):
        if action not in ACTIONS:
            raise ValueError("A request must declare a priced action")
        if action in self.evidence.get(uid, {}) and not rebuild:
            self.ledger.append(
                dict(
                    id=uid,
                    action=action,
                    cache=True,
                    value=self.evidence[uid][action],
                    aux=0,
                    terminal=0,
                )
            )
            return self.evidence[uid][action]
        aux = int(action in AUXILIARY)
        if self.auxiliary < aux or self.terminal < 1 - aux:
            raise ValueError("Search budget exceeded")
        self.auxiliary -= aux
        self.terminal -= 1 - aux
        if uid not in self.evidence:
            self.ledger.append(
                dict(
                    id=uid,
                    action=action,
                    cache=False,
                    value="invalid candidate",
                    aux=aux,
                    terminal=1 - aux,
                )
            )
            return None
        value = self.acquire(uid, action)
        self.evidence[uid][action] = value
        self.ledger.append(
            dict(
                id=uid,
                action=action,
                cache=False,
                value=value,
                aux=aux,
                terminal=1 - aux,
            )
        )
        return value


def permutations_score(prob, aux, terminal):
    # Success of every remaining prerequisite is needed for a complete answer.
    best = None
    for order in itertools.permutations(ACTIONS):
        survival = 1.0
        work = 0.0
        for action in order:
            work += survival / (
                max(1, aux) if action in AUXILIARY else max(1, terminal)
            )
            survival *= prob[ACTIONS.index(action)]
        candidate = (survival / work, order)
        if best is None or round(candidate[0], 12) > round(best[0], 12):
            best = candidate
    return best


def ordinary_plan(p, aux, terminal):
    # Independent ordinary expression of the same six possible short-circuit panels.
    prices = {k: 1 / max(1, aux if k in AUXILIARY else terminal) for k in ACTIONS}
    choices = []
    for i, j, k in itertools.permutations(range(3)):
        cost = (
            prices[ACTIONS[i]]
            + p[i] * prices[ACTIONS[j]]
            + p[i] * p[j] * prices[ACTIONS[k]]
        )
        choices.append(
            (p[i] * p[j] * p[k] / cost, (ACTIONS[i], ACTIONS[j], ACTIONS[k]))
        )
    return max(choices, key=lambda r: round(r[0], 12))


def two_candidate_value(probs, aux, terminal):
    """Two-project finite-horizon search. Each legal acquisition can fail, end or continue a project."""

    @lru_cache(None)
    def v(states, a, t):
        moves = []
        for i, mask in enumerate(states):
            if mask == 7:
                continue
            for j, k in enumerate(ACTIONS):
                bit = 1 << j
                ca = int(k in AUXILIARY)
                ct = 1 - ca
                if mask & bit or a < ca or t < ct:
                    continue
                ok = list(states)
                ok[i] = mask | bit
                bad = list(states)
                bad[i] = 7
                p = probs[i][j]
                gain = p * (int(ok[i] == 7) + v(tuple(ok), a - ca, t - ct)) + (
                    1 - p
                ) * v(tuple(bad), a - ca, t - ct)
                moves.append(gain)
        return max(moves, default=0.0)

    return v((0,) * len(probs), aux, terminal)


def ordinary_group(visible, rates, acquire):
    """Plain conditional script with its own loop and identical priced endpoints."""
    start, cpu = monotonic(), process_time()
    book = Budget(acquire, evidence={u: {} for u in visible})
    remaining = set(visible)
    nominees = []
    while remaining and book.auxiliary >= 2 and book.terminal > 0:
        candidates = []
        for uid in remaining:
            gain, sequence = ordinary_plan(rates[uid], book.auxiliary, book.terminal)
            candidates.append((-round(gain, 12), uid, sequence))
        _, uid, sequence = min(candidates)
        remaining.remove(uid)
        for query in sequence:
            if not passes(query, book.ask(uid, query)):
                break
        else:
            if Decimal(book.evidence[uid]["fine"]) > GATE:
                nominees.append(uid)
    return dict(
        ledger=book.ledger,
        nominations=nominees,
        unreturned=[],
        aux=20 - book.auxiliary,
        terminal=10 - book.terminal,
        wall_s=monotonic() - start,
        cpu_s=process_time() - cpu,
    )


def run_group(arm, visible, rates, acquire):
    if arm == "script":
        return ordinary_group(visible, rates, acquire)
    start = monotonic()
    cpu = process_time()
    wallet = Budget(acquire, evidence={u: {} for u in visible})
    todo = set(visible)
    used = []
    rechecks = set()
    nominations = []
    if arm == "mf-ens":
        from empirical_lawhood.domains.materials.superconductivity.search_continuation import select_action

        while choice := select_action(
            wallet.evidence, rates, wallet.auxiliary, wallet.terminal
        ):
            wallet.ask(*choice)
        for uid, proof in wallet.evidence.items():
            if (
                all(k in proof and passes(k, proof[k]) for k in ACTIONS)
                and Decimal(proof["fine"]) > GATE
            ):
                nominations.append(uid)
        todo.clear()
    while todo and wallet.auxiliary >= 2 and wallet.terminal:
        plans = {}
        for u in sorted(todo):
            p = rates[u]
            plans[u] = permutations_score(p, wallet.auxiliary, wallet.terminal)
        ranked = sorted(todo, key=lambda u: (-round(plans[u][0], 12), u))
        uid = ranked[0]
        order = plans[uid][1]
        if arm in ("field", "greedy", "ucb", "epsilon-tail", "random", "maximin"):
            order = ("phase", "phonon", "fine")
            if arm == "field":
                uid = min(todo)
            elif arm == "random" or (arm == "epsilon-tail" and len(used) % 5 == 4):
                uid = min(todo, key=lambda u: sig(("uniform", u)))
            elif arm == "maximin":
                ref = (
                    np.stack([visible[u] for u in used])
                    if used
                    else np.mean(list(visible.values()), axis=0, keepdims=True)
                )
                uid = min(
                    todo,
                    key=lambda u: (-np.min(((ref - visible[u]) ** 2).sum(axis=1)), u),
                )
            else:
                uid = min(
                    todo,
                    key=lambda u: (
                        -float(
                            rates[u][4] + (1.5 * rates[u][5] if arm == "ucb" else 0)
                        ),
                        u,
                    ),
                )
        if arm == "lookahead":
            # Optimize the first project and acquisition against a second viable project. The
            # optional second project starts after this first project completes or fails.
            # Scarce budgets and failed branches propagate to the second project's legal actions.
            candidates = []
            for u in ranked:
                other = next((w for w in ranked if w != u), None)
                q = tuple(
                    tuple(rates[other][:3]) for _ in range(int(other is not None))
                )
                for panel in itertools.permutations(ACTIONS):
                    a, t = wallet.auxiliary, wallet.terminal
                    survival = 1.0
                    value = 0.0
                    for k in panel:
                        a -= int(k in AUXILIARY)
                        t -= int(k == "fine")
                        p = rates[u][ACTIONS.index(k)]
                        value += (
                            survival
                            * (1 - p)
                            * two_candidate_value_cached(q, min(2, a), min(1, t))
                        )
                        survival *= p
                    value += survival * (
                        1 + two_candidate_value_cached(q, min(2, a), min(1, t))
                    )
                    candidates.append(
                        (-round(value, 12), -round(plans[u][0], 12), u, panel)
                    )
            _, _, uid, order = min(candidates)
        todo.remove(uid)
        used.append(uid)
        # A fixed panel commits all three observations at once. Adaptive policies stop on failure.
        for k in order:
            value = wallet.ask(uid, k)
            if arm != "one-level" and not passes(k, value):
                break
        result = wallet.evidence[uid]
        if all(k in result and passes(k, result[k]) for k in ACTIONS):
            if arm == "rebuild":
                if wallet.auxiliary < 2:
                    rechecks.add(uid)
                    continue
                for k in ("phase", "phonon"):
                    wallet.ask(uid, k, rebuild=True)
            if Decimal(result["fine"]) > GATE:
                nominations.append(uid)
    return dict(
        ledger=wallet.ledger,
        nominations=nominations,
        unreturned=sorted(rechecks),
        aux=CAP[0] - wallet.auxiliary,
        terminal=CAP[1] - wallet.terminal,
        wall_s=monotonic() - start,
        cpu_s=process_time() - cpu,
    )


two_candidate_value_cached = lru_cache(maxsize=32768)(two_candidate_value)
