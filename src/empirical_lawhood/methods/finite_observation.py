# SPDX-License-Identifier: MPL-2.0
"""Minimum worst-case work to discriminate a finite, set-valued observation law."""
from functools import cache
from itertools import combinations


def discriminate(subjects, actions, *, read_work=1, setup_work=0, targets=None):
    """Each action supplies (name, preparation, possible outcomes per subject).

    An adversary can choose any allowed outcome on each read. An action costs
    read_work plus setup_work on first use of its preparation along that path.
    Return exact fixed-panel and adaptive minima, with executable witnesses.
    """
    if not subjects or len(set(subjects)) != len(subjects) or read_work <= 0 or setup_work < 0:
        raise ValueError("invalid finite roster or work units")
    labels_for_subject = subjects if targets is None else targets
    if len(labels_for_subject) != len(subjects):
        raise ValueError("every subject needs a receiving decision")
    pairs = tuple((i, j) for i, j in combinations(range(len(subjects)), 2)
                  if labels_for_subject[i] != labels_for_subject[j])
    full_pairs = (1 << len(pairs)) - 1
    full_group = (1 << len(subjects)) - 1
    choices = []
    seen = set()
    preps = {}
    for name, prep, returns in actions:
        if len(returns) != len(subjects) or any(not row for row in returns):
            raise ValueError("every assigned subject needs at least one possible return")
        prep_bit = 1 << preps.setdefault(prep, len(preps))
        labels = sorted(set.union(*(set(o) for o in returns)))
        branches = tuple((label, sum(1 << i for i, o in enumerate(returns) if label in o)) for label in labels)
        key = (prep_bit, branches)
        if key in seen:
            continue
        seen.add(key)
        separates = sum(1 << k for k, (i, j) in enumerate(pairs) if returns[i].isdisjoint(returns[j]))
        choices.append((name, prep_bit, branches, separates))

    # For a fixed panel, union is sufficient for all separated pairs. Keep the
    # cheapest witness per exact (covered pairs, paid preparations) state.
    panels = {(0, 0): (0, ())}
    for name, prep, _, separates in choices:
        if not separates:
            continue
        for (mask, paid), (work, witness) in list(panels.items()):
            nxt = mask | separates, paid | prep
            value = work + read_work + (0 if paid & prep else setup_work), (*witness, name)
            if nxt not in panels or value < panels[nxt]:
                panels[nxt] = value
    fixed = min((v for (m, _), v in panels.items() if m == full_pairs), default=None)

    @cache
    def search(group, paid):
        needed = {v for i, v in enumerate(labels_for_subject) if group & (1 << i)}
        if len(needed) == 1:
            return 0, {"subject" if targets is None else "verdict": needed.pop()}
        best = None
        for name, prep, branches, _ in choices:
            children = [(label, group & mask) for label, mask in branches if group & mask]
            if any(child == group for _, child in children):
                continue
            costs, tree = [], {}
            for label, child in children:
                found = search(child, paid | prep)
                if found is None:
                    break
                cost, tree[label] = found
                costs.append(cost)
            else:
                cost = read_work + (0 if paid & prep else setup_work) + max(costs)
                if best is None or cost < best[0]:
                    best = cost, {"observe": name, "on": tree}
        return best

    adaptive = search(full_group, 0)
    if (fixed is None) != (adaptive is None):
        raise ArithmeticError("fixed and adaptive full identifiability disagree")
    return {"fixed": None if fixed is None else {"worst_work": fixed[0], "panel": fixed[1]},
            "adaptive": None if adaptive is None else {"worst_work": adaptive[0], "tree": adaptive[1]},
            "indistinguishable_pairs": [[subjects[i], subjects[j]] for k, (i, j) in enumerate(pairs)
                                        if not any(c[3] & (1 << k) for c in choices)]}
