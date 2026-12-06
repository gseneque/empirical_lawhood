# SPDX-License-Identifier: MPL-2.0
"""Finite, observation-origin experiments with two available public literals.

This method has no world, role, phase, partner identity, native tick or filesystem
interface. The caller supplies only a new ordinary observation window and measured
disposition of the participant's own last contact. Decisions precede their effects.
"""

from collections import Counter
from copy import copy, deepcopy
from hashlib import sha256

from empirical_lawhood.methods.online_receivers import evaluate, scalar_expression
from empirical_lawhood.methods.receipt_forecasts import probability

MOTORS = tuple(f"u{i}" for i in range(7))
LETTERS = ("x", "q")
ACTS = MOTORS + LETTERS
SLOTS = (
    "survey",
    "represent",
    "prepare",
    "survey",
    "inscribe",
    "prepare",
    "contrast",
    "represent",
)
KINDS = {
    "s6": {"kind": "periodic", "period": 360},
    "s7": {"kind": "periodic", "period": 360},
    "s14": {"kind": "numeric"},
    "s18": {"kind": "categorical"},
}


def ranked(seed, key, options):
    return min(options, key=lambda a: sha256(f"{seed}/{key}/{a}".encode()).digest())


def direction(a, b):
    return 1 if b - a >= 4 else -1 if a - b >= 4 else 0


def estimate(rows, gate):
    return probability((r["gate"] == gate, 1) for r in rows)


class PracticeIGUS:
    def __init__(self, seed, memory=None):
        self.seed = str(seed)
        self.rows = []
        self.questions = []
        self.last = None
        self.need = None
        self.waiting = None
        self.failure = None
        self.recent_probe = None
        self.recent_mark = None
        self.turn = 0
        self.releases = 0
        self.repairs = []
        if memory:
            # Import only this person's learned summaries; bodily/scene transients
            # and uncompleted decisions cannot cross a change of embodiment.
            for key in ("seed", "rows", "questions", "turn", "releases", "repairs"):
                setattr(self, key, deepcopy(memory[key]))

    def memory(self):
        return deepcopy(
            {
                k: getattr(self, k)
                for k in ("seed", "rows", "questions", "turn", "releases", "repairs")
            }
        )

    def finish(self, obs, exposure):
        """Close one prospective contact. Unknown exposure or gaps teach nothing."""
        if self.last is None:
            return None
        d = self.last
        self.last = None
        ok = bool(exposure.get("ok") and obs["covered"])
        measurement = obs["motion"] if ok and d["act"] in MOTORS else None
        if measurement:
            self.recent_probe = {
                "key": [d["act"], *measurement],
                "at": obs["t"],
                "origin": d["id"],
            }
        if obs["letter"]:
            self.recent_mark = {
                "value": obs["letter"],
                "at": obs["t"],
                "origin": obs["print_seq"],
            }
        row = {
            "id": d["id"],
            "act": d["act"],
            "gate": obs["gate"],
            "entry": d["entry"],
            "mark": d["mark"],
            "objects": d["objects"],
            "probe": d["probe"],
            "mode": d["mode"],
            "motion": measurement,
            "peer": bool(obs["letter"]),
            "ok": ok,
            "dose": exposure.get("ms"),
            "origin": d.get("probe_origin"),
            "end": obs["end"],
            "forecast_pass": None,
        }
        if ok:
            self.rows.append(row)
            self.rows = self.rows[-128:]
            if d["act"] in MOTORS and d["entry"] and row["dose"]:
                # Different bodily receivers give distinct, testable subsequent uses.
                coords = [k for k in KINDS if k in d["values"] and k in obs["values"]]
                if coords:
                    k = ranked(self.seed, d["id"], coords)
                    expr = scalar_expression(
                        k, KINDS[k], d["values"][k], obs["values"][k]
                    )
                    definition = (d["entry"], d["act"], expr)
                    if expr and not any(
                        (q["gate"], q["act"], q["expr"]) == definition
                        for q in self.questions
                    ):
                        self.questions.append(
                            {
                                "id": "q." + d["id"],
                                "gate": d["entry"],
                                "act": d["act"],
                                "expr": expr,
                                "dose": row["dose"],
                                "origin": d["id"],
                            }
                        )
                        self.questions = self.questions[-24:]
        q = d.get("question")
        if q and d["mode"] in ("prepare", "contrast"):
            if ok and obs["gate"] == q["gate"]:
                self.waiting = {"question": q, "supply": d["id"]}
            elif ok and d.get("expected"):
                self.failure = {
                    "id": d["id"],
                    "q": q,
                    "act": d["act"],
                    "turn": self.turn,
                    "prefix": [r["id"] for r in self.rows if r["id"] != d["id"]],
                }
        if d["mode"] == "release":
            k = q["expr"]["source"]
            row["receiver"] = (
                evaluate(q["expr"], d["values"].get(k), obs["values"].get(k))
                if ok
                else None
            )
            row["dose_match"] = bool(ok and row["dose"] == q["dose"])
            row["supplier"] = d["supplier"]
            self.releases += int(row["dose_match"] and row["receiver"] is not None)
        if d.get("rivals") and ok:
            row["forecast_pass"] = [
                bool((obs["gate"] == q["gate"]) == prediction)
                for prediction in d["rivals"]
            ]
            if d.get("rival_paths") and sum(row["forecast_pass"]) == 1:
                spec = d["rival_paths"]
                self.repairs.append(
                    {
                        **spec,
                        "test": d["id"],
                        "failed": d["failed"],
                        "gate": q["gate"],
                        "act": d["act"],
                        "question": q["id"],
                        "observed": row["gate"] == q["gate"],
                        "survivor": row["forecast_pass"].index(True),
                    }
                )
                self.repairs = self.repairs[-12:]
        return row

    def choose(self, obs):
        # Re-run the same selector on the same predecision state. No replay issues
        # an effect. Shallow copies share read-only learned rows and definitions.
        pre = copy(self)
        decision = self._choose(obs)
        for label in ("mark", "probe", "objects", "question", "binding", "repair"):
            trial = copy(pre)
            view = dict(obs)
            if label == "mark":
                trial.recent_mark = None
                view.update(letter=None, print_seq=None)
            elif label == "probe":
                trial.recent_probe = None
            elif label == "objects":
                view["objects"] = {}
            elif label == "binding":
                trial.rows = [
                    {**r, "probe": None} if r["mode"] in ("report", "inscribe") else r
                    for r in pre.rows
                ]
            elif label == "repair":
                trial.repairs = []
            else:
                trial.questions = []
                trial.need = trial.waiting = None
            replay = trial._choose(view)
            decision["without_" + label] = replay["act"]
            decision["mode_without_" + label] = replay["mode"]
        self.last = deepcopy(decision)
        return decision

    def _choose(self, obs):
        self.turn += 1
        i = self.turn
        # Identifiers cite original embodied records, including across an authorized migration.
        uid = obs["id"]
        rows = self.rows
        probe = (
            self.recent_probe
            if self.recent_probe and obs["t"] - self.recent_probe["at"] <= 4
            else None
        )
        mark = (
            self.recent_mark
            if self.recent_mark and obs["t"] - self.recent_mark["at"] <= 4
            else None
        )
        if obs["letter"]:
            mark = self.recent_mark = {
                "value": obs["letter"],
                "at": obs["t"],
                "origin": obs["print_seq"],
            }
        slot = SLOTS[(i + int(self.seed) % len(SLOTS)) % len(SLOTS)]
        q = None
        settled = [v for v in self.questions if v["gate"] != obs["gate"]]
        if settled:
            # Keep a named question long enough to try alternate preparations.
            if self.need not in settled or i % 19 == 0:
                self.need = settled[(i // 19) % len(settled)]
            q = self.need
        counts = Counter(r["act"] for r in rows)

        def survey(choices):
            n = min(counts[a] for a in choices)
            return ranked(self.seed, i, [a for a in choices if counts[a] == n])

        base = survey(MOTORS)
        d = {
            "id": uid,
            "entry": obs["gate"],
            "values": dict(obs["values"]),
            "objects": obs["objects"],
            "probe": probe["key"] if probe else None,
            "probe_origin": probe["origin"] if probe else None,
            "mark": mark["value"] if mark else None,
            "mark_origin": mark["origin"] if mark else None,
            "mode": "survey",
            "act": base,
            "slot": slot,
            "question": None,
            "without_mark": base,
            "without_probe": base,
            "without_objects": base,
            "without_question": base,
        }
        if (
            slot == "contrast"
            and self.failure
            and i - self.failure["turn"] <= 48
            and self.failure["q"] in settled
        ):
            q = self.failure["q"]
        if self.waiting:
            w = self.waiting
            self.waiting = None
            d.update(
                mode="release",
                act=w["question"]["act"],
                question=w["question"],
                supplier=w["supply"],
            )
        elif slot in ("represent", "inscribe") and probe:
            # The historical binding is formed by an actual issued contact followed
            # by a received continuation. No alphabet-to-measurement mapping is supplied.
            choices = (
                LETTERS
                if slot == "represent"
                else tuple(
                    sorted(
                        {r["act"] for r in rows if r["motion"] and r["act"] in MOTORS}
                    )
                )
            )
            if choices:
                key = probe["key"]
                correction = next(
                    (
                        r
                        for r in reversed(self.repairs)
                        if obs["objects"].get(r["feature"]) == r["bin"]
                    ),
                    None,
                )
                if correction:
                    key = [
                        "revision",
                        correction["feature"],
                        correction["bin"],
                        int(correction["observed"]),
                    ]
                    d.update(probe=key, repair=correction["test"])

                def report(key):
                    ties = survey(choices)
                    if key is None:
                        return ties, []
                    related = [
                        r
                        for r in rows
                        if r["probe"] == key
                        and r["act"] in choices
                        and r["mode"] in ("report", "inscribe")
                    ]
                    if related:
                        scores = {
                            a: probability(
                                (r["peer"], 1) for r in related if r["act"] == a
                            )
                            for a in choices
                        }
                        mx = max(scores.values())
                        pool = [a for a, v in scores.items() if v == mx]
                    else:
                        return ties, []
                    return ranked(self.seed, i, pool), [r["id"] for r in related]

                act, witnesses = report(key)
                d.update(
                    mode="report" if slot == "represent" else "inscribe",
                    act=act,
                    without_probe=report(None)[0],
                    witnesses=witnesses,
                )
        elif (
            slot in ("survey", "contrast")
            and mark
            and not (slot == "contrast" and q and self.failure)
        ):
            experiments = [
                r
                for r in rows
                if r["mark"] == mark["value"] and r["act"] in MOTORS and r["motion"]
            ]
            if experiments:
                origin = experiments[-1]
                d.update(
                    mode="record-test",
                    act=origin["act"],
                    receiver=origin["motion"],
                    witnesses=[origin["id"]],
                )
        elif slot == "represent":
            d.update(mode="public-sample", act=survey(LETTERS))
        elif slot in ("prepare", "contrast") and q:
            by = {a: [r for r in rows if r["act"] == a] for a in ACTS}
            options = {}
            for a, rs in by.items():
                matches = [r for r in rs if mark and r["mark"] == mark["value"]]
                varying = {
                    k
                    for k, v in obs["objects"].items()
                    if any(k in r["objects"] and r["objects"][k] != v for r in rs)
                }
                pins = [
                    r
                    for r in rs
                    if any(r["objects"].get(k) == obs["objects"][k] for k in varying)
                ]
                options[a] = (matches, pins)

            def predictions(use_mark, use_objects):
                results = {}
                for a, rs in by.items():
                    matches, pins = options[a]
                    selected = (
                        matches
                        if use_mark and len(matches) >= 2
                        else pins
                        if use_objects and len(pins) >= 2
                        else rs
                    )
                    results[a] = (
                        estimate(selected, q["gate"]),
                        [r["id"] for r in selected],
                    )
                return results

            def best(pred):
                eligible = [a for a, (_, ids) in pred.items() if len(ids) >= 2]
                if not eligible:
                    return base
                mx = max(pred[a][0] for a in eligible)
                return ranked(
                    self.seed, q["id"], [a for a in eligible if pred[a][0] == mx]
                )

            full = predictions(True, True)
            direct = predictions(False, False)
            bare = predictions(False, True)
            no_obj = predictions(True, False)
            act = best(full)
            d.update(
                act=act,
                mode="prepare",
                question=q,
                without_mark=best(bare),
                direct=best(direct),
                direct_contacts={
                    a: [str(direct[a][0]), len(direct[a][1])] for a in ("u0", "u1")
                },
                without_objects=best(no_obj),
                witnesses=full[act][1],
                expected=full[act][0] > 0.5,
                prediction=str(full[act][0]),
            )
            # A repair stays tied to the tested condition and operation. A distinct
            # question can recruit it only when that question needs the same entry.
            correction = next(
                (
                    r
                    for r in reversed(self.repairs)
                    if r["gate"] == q["gate"]
                    and obs["objects"].get(r["feature"]) == r["bin"]
                ),
                None,
            )
            if correction and slot == "prepare":
                motor = correction["act"]
                if correction["observed"]:
                    act = motor
                else:
                    alternatives = {a: v for a, v in full.items() if a != motor}
                    act = best(alternatives)
                d.update(
                    act=act,
                    repair=correction["test"],
                    expected=True,
                    prediction="retained covered contrast",
                    witnesses=[correction["test"]],
                )
            if slot == "contrast" and self.failure and i - self.failure["turn"] <= 48:
                before = set(self.failure["prefix"])
                proposals = []
                # A learned report and a separately visible material distinction
                # can both predict the entry. After failure, a changed common
                # relation and a changed reporting relation make different
                # predictions on the independent material channel.
                for a in MOTORS:
                    rs = [r for r in by[a] if r["id"] in before]
                    letters = [r for r in rs if mark and r["mark"] == mark["value"]]
                    if (
                        mark is None
                        or len(letters) < 2
                        or not any(r["mark"] and r["mark"] != mark["value"] for r in rs)
                    ):
                        continue
                    for k, v in obs["objects"].items():
                        local = [r for r in rs if r["objects"].get(k) == v]
                        other = [
                            r for r in rs if k in r["objects"] and r["objects"][k] != v
                        ]
                        if len(local) < 2 or len(other) < 2:
                            continue
                        local_p, other_p = (
                            estimate(local, q["gate"]),
                            estimate(other, q["gate"]),
                        )
                        letter_p = estimate(letters, q["gate"])
                        if (local_p - 0.5) * (other_p - 0.5) >= 0 or (local_p - 0.5) * (
                            letter_p - 0.5
                        ) <= 0:
                            continue
                        proposals.append(
                            (
                                a,
                                k,
                                v,
                                local_p,
                                [r["id"] for r in local],
                                [r["id"] for r in letters],
                            )
                        )
                if proposals:
                    # A typed port can rename body-local tracks. Preserve the original
                    # tie draw when the same ordinary coordinate gets an opaque handle.
                    aliases = getattr(self, "tie_coordinates", {})
                    if aliases:
                        canonical = {
                            str((p[0], aliases.get(p[1], p[1]), *p[2:])): p
                            for p in proposals
                        }
                        selected = ranked(self.seed, self.failure["id"], canonical)
                        a, k, v, prior, local, letters = canonical[selected]
                    else:
                        a, k, v, prior, local, letters = ranked(
                            self.seed, self.failure["id"], proposals
                        )
                    d.update(
                        mode="contrast",
                        act=a,
                        failed=self.failure["id"],
                        rivals=[prior < 0.5, prior > 0.5],
                        rival_paths={
                            "feature": k,
                            "bin": v,
                            "prior": str(prior),
                            "models": [
                                "common-response-reversed",
                                "public-report-reassigned",
                            ],
                        },
                        witness_direct=local,
                        witnesses=letters,
                        expected=prior > 0.5,
                        prediction=str(prior),
                    )
        self.last = deepcopy(d)
        return d
