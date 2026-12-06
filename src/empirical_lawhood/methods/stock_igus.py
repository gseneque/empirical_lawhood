# SPDX-License-Identifier: MPL-2.0
"""A finite inquirer using only its own successive ordinary samples.

All distances are in the participant's received coordinate system. An object
key denotes a received track with a particular appearance and place.
"""

from collections import defaultdict, deque
import math
import random
from statistics import median

MOTORS = (
    "forward",
    "left",
    "right",
    "veer-left",
    "veer-right",
    "jump",
    "back",
    "still",
    "contact",
)
WORDS = ("x", "q")


def steer(pos, yaw, site):
    dx, dy = site[0] - pos[0], site[1] - pos[1]
    if math.hypot(dx, dy) < 28:
        return "still"
    angle = (math.degrees(math.atan2(dy, dx)) - yaw + 180) % 360 - 180
    if abs(angle) <= 14:
        return "forward"
    return "veer-left" if angle > 0 else "veer-right"


class Inquirer:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.questions = deque(maxlen=48)
        self.preparations = deque(maxlen=96)
        self.cycles = defaultdict(lambda: deque(maxlen=8))
        self.after_words = {w: deque(maxlen=24) for w in WORDS}
        self.sent_words = deque(maxlen=40)
        self.resets = {}
        self.prev = self.gate = self.last_choice = self.last_read = None
        self.last_utterance = -100.0
        self.heading_run = 0
        self.held = "forward"

    def boundary(self):
        self.prev = self.gate = self.last_choice = self.last_read = None
        self.resets.clear()
        self.heading_run = 0

    def finish(self, c, end, receipt, covered):
        """Close the registered body receiver at its original horizon."""
        start = c["sample"]
        dz = end["pos"][2] - start["pos"][2]
        sign = int(dz >= 4) - int(dz <= -4)
        stat = end["armor"] - start["armor"]
        consequence = (2 if stat > 0 else -2) if stat else sign
        dose = receipt.get("server_applied_ms", 0)
        usable = bool(covered and dose > 0 and receipt.get("control_values_received"))
        observed = None
        if usable:
            observed = int(end["yaw"] // 30) % 12
            if self.gate and c["reason"] != "test" and c["act"] in MOTORS:
                q = dict(
                    id=c["id"],
                    gate=self.gate["sign"],
                    motor=c["act"],
                    dose=dose,
                    sector=observed,
                    site=self.gate["site"],
                    source=self.gate["id"],
                )
                self.questions.append(q)
            self.gate = None
            if consequence:
                self.gate = dict(sign=consequence, site=start["pos"], id=c["id"])
                self.preparations.append(dict(**self.gate, motor=c["act"]))
        else:
            self.gate = None
        q = c.get("question")
        exact = bool(usable and q and c["reason"] == "test" and dose == q["dose"])
        return dict(
            covered=bool(covered),
            usable=usable,
            dz=dz,
            sign=sign,
            sector=observed,
            dose=dose,
            change=consequence,
            exact=exact,
            occurrence=observed == q["sector"] if exact else None,
        )

    def observe(self, s):
        """Require adjacent local views of the same place before naming a change."""
        prev, self.prev = self.prev, s
        if (
            not prev
            or not s["complete"]
            or not prev["complete"]
            or not 0 < s["t"] - prev["t"] <= 1.55
            or math.dist(s["pos"], prev["pos"]) > 96
        ):
            self.last_read = None
            return []
        changes = []
        for present in (False, True):
            a, b = (s, prev) if present else (prev, s)
            for k in sorted(a["objects"].keys() - b["objects"].keys()):
                site = a["objects"][k]
                if max(math.dist(site, view["pos"]) for view in (s, prev)) > 160:
                    continue
                rivals = [
                    p[0]
                    for view in (prev, s)
                    for p in view["peers"]
                    if math.dist(p[1:4], site) <= 80
                ]
                e = dict(
                    key=k,
                    site=site,
                    present=present,
                    t=s["t"],
                    sv=s["sv"],
                    seq=s["seq"],
                    prior_seq=prev["seq"],
                    prior_sv=prev["sv"],
                    ns=s["ns"],
                    prior_ns=prev["ns"],
                    other=sorted(set(rivals)),
                    self_near=math.dist(s["pos"], site) <= 56,
                    stat=s["armor"] - prev["armor"],
                )
                changes.append(e)
                if not present:
                    prior = self.resets.get(k)
                    own = (
                        e
                        if e["self_near"] and e["stat"] > 0
                        else (prior or {}).get("own")
                    )
                    self.resets[k] = dict(current=e, own=own)
                elif k in self.resets:
                    record = self.resets[k]["current"]
                    delay = s["t"] - record["t"]
                    if 1 < delay <= 120 and record["seq"] != next(
                        (x["off"] for x in reversed(self.cycles[k])), None
                    ):
                        self.cycles[k].append(
                            dict(off=record["seq"], on=s["seq"], lag=delay)
                        )
                if len(changes) >= 12:
                    break
        if changes:
            self.last_read = changes[-1]
        return changes

    def choose(self, ident, s, marks, allow_words):
        changes = self.observe(s)
        # Explore sustained movement and vary it following an actually blocked stroke.
        prev = self.last_choice
        blocked = (
            prev
            and prev["act"] in MOTORS[:6]
            and math.dist(prev["sample"]["pos"], s["pos"]) < 6
        )
        if self.heading_run <= 0 or blocked:
            self.held = self.rng.choice(
                ("veer-left", "veer-right", "jump", "back", "left", "right")
                if blocked
                else (
                    "forward",
                    "forward",
                    "forward",
                    "veer-left",
                    "veer-right",
                    "jump",
                    "left",
                    "right",
                    "contact",
                )
            )
            self.heading_run = self.rng.randint(2, 7)
        self.heading_run -= 1
        base = self.held
        if self.gate:
            qs = [q for q in self.questions if q["gate"] == self.gate["sign"]]
        else:
            qs = []
        focus = self.rng.randrange(8)
        q = None
        prep = None
        act = base
        reason = "explore"
        if qs and focus < 7:
            q = self.rng.choice(qs[-12:])
            act, reason = q["motor"], "test"
        elif self.questions and self.preparations and focus in (0, 1, 2):
            q = self.rng.choice(list(self.questions)[-12:])
            preps = [p for p in self.preparations if p["sign"] == q["gate"]]
            if preps:
                prep = self.rng.choice(preps[-6:])
                act = steer(s["pos"], s["yaw"], prep["site"])
                act = prep["motor"] if act == "still" else act
                reason = "prepare"
        plain = act
        forecast = None
        for k, rs in reversed(list(self.resets.items())):
            bank = list(self.cycles[k])
            if len(bank) < 2 or k in s["objects"]:
                continue
            since = rs["current"]
            lag = median(e["lag"] for e in bank)
            distance = math.dist(since["site"], s["pos"])
            if distance < 72 or distance > 1200:
                continue
            travel = min(10, max(1, distance / 170))
            due = since["t"] + lag
            if not due - travel - 0.8 <= s["t"] <= due + 2:
                continue
            timed = steer(s["pos"], s["yaw"], since["site"])
            own = rs["own"]
            own_due = own["t"] + lag if own else None
            last_only = (
                timed
                if own_due is not None
                and own_due - travel - 0.8 <= s["t"] <= own_due + 2
                else plain
            )
            forecast = dict(
                key=k,
                site=since["site"],
                off=since,
                cycles=bank,
                delay=lag,
                due=due,
                without_reset=last_only,
                without_clock=plain,
                own=own,
            )
            act, reason = timed, "revisit"
            break
        without_letter = act
        word = marks[-1] if marks else None
        choices = {}
        for w in WORDS:
            bank = self.after_words[w]
            if bank:
                site = bank[-1]["site"]
                choices[w] = dict(act=steer(s["pos"], s["yaw"], site), source=bank[-1])
        if word and word["letter"] in choices:
            act = choices[word["letter"]]["act"]
            reason = "follow-report"
        # Associate a report with a subsequently received local change, across decisions.
        if self.last_choice and self.last_choice.get("word") and changes:
            self.after_words[self.last_choice["word"]["letter"]].append(changes[-1])
        report = None
        if (
            allow_words
            and s["t"] - self.last_utterance >= 2
            and (changes or focus == 7)
        ):
            e = changes[-1] if changes else None
            random_word = self.rng.choice(WORDS)
            history = next(
                (
                    r
                    for r in reversed(self.sent_words)
                    if e and r["present"] == e["present"] and r["key"] == e["key"]
                ),
                None,
            )
            issued = history["letter"] if history else random_word
            report = dict(read=e, history=history, without_read=random_word)
            if e:
                self.sent_words.append(
                    dict(
                        letter=issued, key=e["key"], present=e["present"], seq=e["seq"]
                    )
                )
            act, reason = issued, "report"
            self.last_utterance = s["t"]
        row = dict(
            id=ident,
            act=act,
            reason=reason,
            dose=q["dose"] if q and reason == "test" else 200,
            question=q,
            available_questions={str(v["gate"]): v["id"] for v in self.questions},
            preparation=prep,
            gate=self.gate,
            base=base,
            without_history=base,
            without_letter=without_letter,
            word=word,
            alternatives=choices,
            forecast=forecast,
            changes=changes,
            report=report,
            sample=s,
        )
        self.last_choice = row
        return row
