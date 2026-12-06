# SPDX-License-Identifier: MPL-2.0
"""A bounded participant in a physical comparison. Inputs are ordinary local records."""

from collections import Counter, defaultdict, deque
import math
import random

ORGANIZATIONS = ("reference", "split", "behind", "no-schema", "adaptive")
LOCOMOTION = ("forward", "back", "step-left", "step-right", "jump")
ACTIONS = LOCOMOTION + (
    "check",
    "brace",
    "power",
    "left",
    "right",
    "x",
    "q",
    "u0",
    "u1",
)
MOTORS = ("u0", "u1")
LETTERS = ("x", "q")
HORIZON = 0.24
DOSE = 96
DEPTHS = {"reference": 1, "split": 2, "behind": 0, "no-schema": 4}
DEPTH_COST = {0: 1, 1: 1, 2: 2, 4: 4}


def key(*values):
    return "/".join("_" if v is None else str(v) for v in values)


def projected(bank, depth):
    """The samples are oldest first. No interpolation across an absent receipt."""
    newest = bank[-1]
    aged = bank[-3] if len(bank) >= 3 else {}
    primary = aged if depth == 0 else newest
    other = aged if depth in (2, 4) else {}
    return dict(
        level=primary.get("level"),
        earlier=other.get("level"),
        letter=primary.get("letter"),
        mark=primary.get("mark"),
        raised=primary.get("raised"),
        seq=primary.get("seq"),
        earlier_seq=other.get("seq"),
        age=primary.get("mark_age"),
        history=[s.get("level") for s in bank] if depth == 4 else [],
    )


def predictors(v):
    return (
        ((key("comparison", v["common"]),) if v.get("common") else ())
        + ((key("direct-bank", *v["history"]),) if v.get("history") else ())
        + (
            key("full", v["level"], v["earlier"], v["letter"]),
            key("pair", v["level"], v["letter"]),
            key("history", v["level"], v["earlier"]),
            key("level", v["level"]),
            key("mark", v["letter"]),
            "all",
        )
    )


def forecast(table, v):
    for k in predictors(v):
        counts = table.get(k, (0, 0))
        if sum(counts) >= 3:
            return (counts[1] + 1) / (2 + sum(counts)), k
    return 0.5, None


def table_from(rows):
    table = defaultdict(lambda: [0, 0])
    for v, bit in rows:
        if bit in (0, 1):
            for k in predictors(v):
                table[k][bit] += 1
    return table


class Participant:
    def __init__(self, organization, seed, retained=None):
        if organization not in ORGANIZATIONS:
            raise ValueError(organization)
        self.organization = organization
        self.rng = random.Random(seed)
        self.turn = 0
        self.bank = deque(maxlen=8)
        self.experience = deque(maxlen=96)
        self.archive = deque(maxlen=96)
        self.schema = defaultdict(lambda: [0, 0])
        self.effects = defaultdict(lambda: [0, 0])
        self.reports = Counter()
        self.asks = Counter()
        self.code = {letter: [0, 0] for letter in LETTERS}
        self.comparisons = deque(maxlen=96)
        self.last_compared = None
        self.motor = {}
        self.question = None
        self.serial = 0
        self.past = None
        self.depth_error = {d: [0.0, 0] for d in DEPTH_COST}
        self.depth = 1
        self.tried = Counter()
        self.closed = []
        self.failure = self.correction = None
        if retained:
            self.schema.update({k: list(v) for k, v in retained["schema"].items()})
            self.effects.update({k: list(v) for k, v in retained["effects"].items()})
            self.archive.extend(retained.get("archive", []))
            self.experience.extend((v, b) for v, b in retained["experience"])
            self.reports.update(retained["reports"])
            self.asks.update(retained["asks"])
            self.code.update({k: list(v) for k, v in retained["code"].items()})
            self.comparisons.extend(retained["comparisons"])
            self.motor.update(retained["motor"])
            self.serial = retained["serial"]
            self.question = retained["question"]
            self.depth_error.update(
                {int(k): list(v) for k, v in retained["depth_error"].items()}
            )
            self.tried.update(retained["tried"])

    def export(self):
        return dict(
            code=self.code,
            comparisons=list(self.comparisons),
            schema=dict(self.schema),
            effects=dict(self.effects),
            archive=list(self.archive),
            experience=list(self.experience),
            reports=dict(self.reports),
            asks=dict(self.asks),
            motor=self.motor,
            question=self.question,
            serial=self.serial,
            depth_error=self.depth_error,
            tried=dict(self.tried),
        )

    def boundary(self):
        self.failure = self.correction = None
        self.bank.clear()
        self.past = None

    def observe_motor(self, row):
        if not row["covered"]:
            return
        act = row["action"]
        if (
            row["purpose"] == "test"
            and self.question
            and row["question"] == self.question["id"]
        ):
            self.closed.append(dict(question=row["question"], observed=row["outcome"]))
            self.question = None
        self.motor[act] = dict(
            action=act,
            outcome=row["outcome"],
            dose=row["dose"],
            raised=row["raised"],
            id=row["id"],
            frontier=row["end_seq"],
        )
        if self.question is None and row["raised"] is False:
            self.serial += 1
            self.question = dict(
                id=f"{row['id']}/Q{self.serial}",
                origin=row["id"],
                origin_frontier=row["end_seq"],
                action=act,
                prediction=row["outcome"],
                origin_dose=row["dose"],
                dose_range=[max(1, row["dose"] - 16), min(DOSE, row["dose"] + 16)],
                horizon=HORIZON,
                receiver="signed-yaw-change",
                entry="raised",
            )

    def choose_depth(self, tie):
        if self.organization != "adaptive":
            return DEPTHS[self.organization]
        # Occasional assigned-free exploration; the rest uses prospective losses.
        if self.turn <= 8 or tie < 0.13:
            return tuple(DEPTH_COST)[self.turn % 4]
        return min(
            DEPTH_COST,
            key=lambda d: (self.depth_error[d][0] + 1) / (self.depth_error[d][1] + 1),
        )

    def compare(self, v):
        mapping = {}
        for letter, counts in self.code.items():
            total = sum(counts)
            if total >= 2 and max(counts) / total >= 0.75:
                mapping[letter] = int(counts[1] > counts[0])
        expected = mapping.get(v["letter"]) if len(set(mapping.values())) == 2 else None
        common = (
            None
            if expected is None or v["level"] is None
            else ("match" if expected == v["level"] else "mismatch")
        )
        return {
            **v,
            "expected": expected,
            "common": common,
            "code_support": {k: list(a) for k, a in self.code.items()},
        }

    def action(self, v, tie, order):
        v = self.compare(v)
        q = self.question
        if q and v["raised"] is True:
            return q["action"], "test"
        if not self.motor and tie < 0.55:
            return next(a for a in order if a in MOTORS), "explore"
        if tie < 0.24 and v["level"] is not None:
            # Earlier actually emitted distinctions may support a contrastive code.
            # Orientation and precedence are determined by this body's own records.
            def support(a):
                context = key(v["level"], v["letter"])
                other = key(1 - v["level"], v["letter"])
                return (self.reports[key(context, a)] + 1) / (
                    2 + self.reports[key(context, a)] + self.reports[key(other, a)]
                ) + (self.asks[key(v["level"], v["letter"], a)] + 1) / (
                    2 + self.reports[key(context, a)]
                )

            a = max((a for a in order if a in LETTERS), key=support)
            return a, "compare" if v["letter"] else "report"
        if tie < 0.40 or not self.tried:
            return min(order, key=lambda a: self.tried[a]), "explore"

        # Compare preparations by the frequency with which they supplied bodily entry
        # on previous like occasions. Partial pooling keeps novel settings explorable.
        def value(a):
            for k in predictors(v):
                n, hits = self.effects.get(key(k, a), (0, 0))
                if n >= 2:
                    return (hits + 1) / (n + 2) + 0.08 / math.sqrt(n + 1)
            return 0.5 + 0.08 / math.sqrt(self.tried[a] + 1)

        return max(order, key=value), "prepare" if q else "explore"

    def select(self, view, tie, order, memory):
        """The identical chooser serves the live decision and its fixed-prefix alternatives."""
        v = self.compare(view)
        probability, basis = forecast(memory, v)
        act, purpose = self.action(v, tie, order)
        diagnostic = None
        if (
            self.failure
            and v["level"] in (0, 1)
            and basis
            and abs(probability - 0.5) > 0.12
        ):
            recent = v["level"]
            expected = int(probability >= 0.5)
            if (
                recent != expected
                and self.turn > self.failure["turn"] + 1
                and tie < 0.48
            ):
                diagnostic = dict(
                    failure=dict(self.failure), recent=recent, schema=expected
                )
                act, purpose = "check", "discriminate"
        correction = None
        uncorrected = act
        if (
            act in LETTERS
            and self.correction
            and self.turn - self.correction["at"] <= 12
        ):
            repaired = {**v, "level": self.correction["measured"]}
            act, purpose = self.action(repaired, tie, order)
            if act in LETTERS:
                correction = dict(self.correction)
        return act, purpose, diagnostic, correction, uncorrected

    def step(self, sample, missed):
        """Commit before ordinary actuator access. Alternate choices use identical ties."""
        self.turn += 1
        bit = sample["level"]
        if self.past:
            old = self.past
            self.archive.append(
                (
                    old["view"],
                    old["action"],
                    bit,
                    sample["raised"],
                    sample["mark"],
                    sample.get("applied", False),
                )
            )
            if bit in (0, 1):
                self.experience.append((old["view"], bit))
                if self.organization != "no-schema":
                    for k in predictors(old["view"]):
                        self.schema[k][bit] += 1
                errs = self.depth_error[old["depth"]]
                errs[0] += (old["forecast"] - bit) ** 2 + 0.10 * missed
                errs[1] += 1
            if sample.get("applied") and sample["raised"] is not None:
                for k in predictors(old["view"]):
                    e = self.effects[key(k, old["action"])]
                    e[0] += 1
                    e[1] += int(sample["raised"] is True)
            if (
                old["action"] in LETTERS
                and sample.get("applied")
                and sample["mark"]
                and sample["mark"] != old["view"]["mark"]
            ):
                self.asks[
                    key(old["view"]["level"], old["view"]["letter"], old["action"])
                ] += 1
            if (
                sample.get("applied")
                and old["action"] in LETTERS
                and old["view"]["level"] is not None
            ):
                self.reports[
                    key(key(old["view"]["level"], old["view"]["letter"]), old["action"])
                ] += 1
            if bit in (0, 1):
                diagnostic = old.get("diagnostic")
                if (
                    diagnostic
                    and sample.get("applied")
                    and old["action"] == "check"
                    and diagnostic["recent"] != diagnostic["schema"]
                ):
                    self.correction = dict(
                        check=old["turn"],
                        failure=diagnostic["failure"],
                        preferred="recent" if bit == diagnostic["recent"] else "schema",
                        measured=bit,
                        frontier=sample["seq"],
                        at=self.turn,
                    )
                    self.failure = None
                elif (old["forecast"] <= 0.25 or old["forecast"] >= 0.75) and int(
                    old["forecast"] > 0.5
                ) != bit:
                    self.failure = dict(
                        turn=old["turn"],
                        forecast=old["forecast"],
                        observed=bit,
                        mark=old["view"]["mark"],
                        seq=sample["seq"],
                    )
        self.bank.append(dict(sample))
        tie = self.rng.random()
        depth = self.choose_depth(self.rng.random())
        bank = list(self.bank)
        if self.organization == "no-schema":
            self.code = {letter: [0, 0] for letter in LETTERS}
            for _, letter, level in self.comparisons:
                self.code[letter][level] += 1
        v = self.compare(projected(bank, depth))
        memory = self.schema
        if self.organization == "no-schema":
            # Reconstruct chooser statistics from the retained episode registers.
            self.effects.clear()
            self.reports.clear()
            self.asks.clear()
            self.tried.clear()
            memory = table_from(
                (v, bit) for v, act, bit, raised, mark, applied in self.archive
            )
            for prev, act, _, raised, mark, applied in self.archive:
                self.tried[act] += 1
                if not applied:
                    continue
                if raised is not None:
                    for k in predictors(prev):
                        counts = self.effects[key(k, act)]
                        counts[0] += 1
                        counts[1] += int(raised)
                if act in LETTERS and prev["level"] is not None:
                    self.reports[key(key(prev["level"], prev["letter"]), act)] += 1
                    if mark and mark != prev["mark"]:
                        self.asks[key(prev["level"], prev["letter"], act)] += 1
        probability, basis = forecast(memory, v)
        order = list(ACTIONS)
        self.rng.shuffle(order)
        act, purpose, diagnostic, correction, uncorrected = self.select(
            v, tie, order, memory
        )
        alternatives = {}
        for name, changes in (
            ("local", {"level": None}),
            ("peer", {"letter": None, "mark": None}),
            ("aged", {"earlier": None, "history": []}),
            (
                "other-level",
                {"level": 1 - v["level"] if v["level"] in (0, 1) else None},
            ),
            ("other-letter", {"letter": {"q": "x", "x": "q"}.get(v["letter"])}),
        ):
            alternatives[name] = self.select({**v, **changes}, tie, order, memory)[0]
        direct = len(bank) if depth == 4 else (1 + int(depth == 2 and len(bank) >= 3))
        if self.organization == "no-schema":
            direct += len(self.archive)
        if depth == 0 and len(bank) < 3:
            direct = 0
        result = dict(
            action=act,
            purpose=purpose,
            view=v,
            depth=depth,
            forecast=probability,
            basis=basis,
            diagnostic=diagnostic,
            correction=correction,
            uncorrected=uncorrected,
            newest_only=forecast(memory, self.compare(projected(bank, 1)))[0],
            without_peer_forecast=forecast(
                memory, self.compare({**v, "letter": None, "mark": None})
            )[0],
            without_aged=forecast(memory, {**v, "earlier": None, "history": []})[0],
            alternatives=alternatives,
            turn=self.turn,
            question=dict(self.question) if self.question else None,
            direct_reads=direct,
            updater_frontier=sample["seq"],
            tie=tie,
            candidates=order,
            tested=bool(self.motor),
            missed=missed,
        )
        if v["mark"] and v["mark"] != self.last_compared and v["level"] in (0, 1):
            if not any(row[0] == v["mark"] for row in self.comparisons):
                self.comparisons.append((v["mark"], v["letter"], v["level"]))
                self.code[v["letter"]][v["level"]] += 1
            self.last_compared = v["mark"]
        self.past = result
        self.tried[act] += 1
        self.depth = depth
        return result
