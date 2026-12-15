# SPDX-License-Identifier: MPL-2.0
"""Two personal histories. No argument contains physical truth, donors or outcomes at issue."""

from copy import deepcopy
import random
from .present_igus import DEPTH_COST, projected

LETTERS = "qx"


def index(seed, *keys):
    return random.Random("/".join(map(str, (seed, *keys)))).getrandbits(32)


def personal(seed, role):
    return dict(
        seed=seed,
        role=role,
        anchor=index(seed, role, "anchor") % 2,
        signs=[],
        dictionary={k: [0, 0] for k in LETTERS},
        reply={k: [0, 0] for k in LETTERS},
        motor=[],
        procedure=[],
        power=[],
        turns=0,
        decisions=0,
        depth_error={str(i): [0, 0] for i in DEPTH_COST},
        depth=None,
        version="exchange.v1",
    )


def mapping(table):
    out = {}
    for k, counts in table.items():
        n = sum(counts)
        if n >= 2 and max(counts) * 4 >= 3 * n:
            out[k] = int(counts[1] > counts[0])
    return out if len(set(out.values())) == 2 else {}


def classify(code, letter, level):
    key = mapping(code)
    expected = key.get(letter)
    status = (
        "missing"
        if letter is None or level is None
        else "insufficient"
        if any(sum(v) < 2 for v in code.values())
        else "inconsistent"
        if expected is None
        else "computed"
    )
    common = None if status != "computed" else int(expected != level)
    return expected, common, status


def rate(rows, key, action):
    hits = [y for k, j, y in rows if j == action and (key is None or k == key)]
    return (sum(hits) + 1) / (len(hits) + 2)


def prefer(rows, key, tie):
    if not any(k == key for k, _, _ in rows):
        key = None
    a, b = rate(rows, key, 0), rate(rows, key, 1)
    return int(a < b) if a != b else tie % 2


def balanced(person, name, key):
    n = sum(k == key for k, j, y in person[name])
    return (index(person["seed"], person["role"], name, key, n // 2) ^ n) % 2


def encode(person, level, tie):
    if level is None:
        return LETTERS[tie % 2]
    signs = person["signs"]
    if level not in signs:
        return LETTERS[person["anchor"] ^ int(bool(signs))]

    def score(k):
        a, b = person["dictionary"][k]
        return ((a, b)[level] - (a, b)[1 - level]) / (a + b + 2)

    scores = [score(k) for k in LETTERS]
    return LETTERS[tie % 2 if scores[0] == scores[1] else int(scores[1] > scores[0])]


def depth(person):
    if person["role"] == "A":
        return 2
    if person["depth"] is not None:
        return person["depth"]
    n = person["decisions"]
    if n < 8 or index(person["seed"], "depth", n) / 2**32 < 0.13:
        return (0, 1, 2, 4)[n % 4]
    return best_depth(person)


def best_depth(person):
    def loss(d):
        errors, total = person["depth_error"][str(d)]
        return (errors + 1) / (total + 1)

    return min(DEPTH_COST, key=loss)


def update_depth(person, bank):
    d = depth(person)
    view = projected(bank, d)
    result = person["depth_error"][str(d)]
    result[0] += int(view["letter"] is None or view["level"] is None)
    result[1] += 1
    person["decisions"] += 1


def decode(person, level, letter, tie, *, suppress=False, explore=False):
    expected, common, status = classify(person["dictionary"], letter, level)
    consulted = None if suppress else common
    # A constant public convention can coordinate reply and procedure without
    # retrieving a missing association. Keep consulted=None for this control.
    selected = consulted
    if "default_comparison" in person:
        if status == "computed" or person["default_comparison"] not in (0, 1):
            raise ValueError("fixed fallback requires a withheld dictionary")
        selected = person["default_comparison"]
    reply = (
        LETTERS[person["anchor"] ^ selected]
        if selected is not None
        else LETTERS[tie % 2]
    )
    # The shared anchor governs exploration. Only confirmed echoes enter the
    # association. Use the learned contrast after a comparison is represented.
    counts = person["reply"]
    if selected is not None and any(v[selected] for v in counts.values()):
        scores = [
            (counts[k][selected] - counts[k][1 - selected]) / (sum(counts[k]) + 2)
            for k in LETTERS
        ]
        if scores[0] != scores[1]:
            reply = LETTERS[int(scores[1] > scores[0])]
    procedure = (
        balanced(person, "procedure", selected)
        if explore
        else prefer(person["procedure"], selected, tie)
    )
    return dict(
        expected=expected,
        common=common,
        status=status,
        consulted=consulted,
        reply=reply,
        procedure=procedure,
        rule="matched" if consulted is not None else "pooled",
        code=deepcopy(person["dictionary"]),
        tie=tie,
        level=level,
        letter=letter,
        minimum=2,
        consistency=0.75,
        version=person["version"],
    )


def update_code(person, sign, letter):
    if letter is not None and letter in LETTERS and sign in (0, 1):
        if sign not in person["signs"]:
            person["signs"].append(sign)
        person["dictionary"][letter][sign] += 1


def power(person, letter, tie, explore=False):
    return (
        balanced(person, "power", letter)
        if explore
        else prefer(person["power"], letter, tie)
    )


def route(person, level, tie):
    return prefer(person["motor"], level, tie)
