# SPDX-License-Identifier: MPL-2.0
"""Scientific gates for succession, equivocal evidence and causal decision replays."""

from pathlib import Path
import random
import tempfile
import unittest

from empirical_lawhood.adapters.quake.practice_custody import Journal, Backup
from empirical_lawhood.adapters.quake.practice_port import Yoke
from empirical_lawhood.adapters.quake.practice_world import (
    arrangement,
    convention,
    reply_tape,
    schedule,
)
from empirical_lawhood.methods.practice_igus import PracticeIGUS


def observation(n=1, **overrides):
    return {
        "id": f"h111.{n}",
        "t": float(n),
        "end": n * 10,
        "gate": 0,
        "values": {"s7": 45.0, "s6": 0.0, "s14": 25.0, "s18": 14.0},
        "letter": "x",
        "print_seq": 190,
        "objects": {"77.1": 5},
        "motion": None,
        "covered": True,
        **overrides,
    }


def past(i, a, gate, mark="x", pin=5):
    return {
        "id": f"origin{i}",
        "act": a,
        "gate": gate,
        "mark": mark,
        "objects": {"77.1": pin},
        "probe": None,
        "mode": "survey",
        "motion": None,
        "peer": False,
        "ok": True,
        "dose": 100,
        "origin": None,
        "end": i,
    }


def question(name="one"):
    return {
        "id": name,
        "gate": 1,
        "act": "u2",
        "expr": {"source": "s14", "kind": "numeric", "test": "recurs", "value": 25.0},
        "dose": 100,
        "origin": "original-contact",
    }


class TestPractice(unittest.TestCase):
    def test_allocations_and_irrelevant_shuffle(self):
        plan = schedule(710)
        self.assertEqual(
            sorted(e["challenge"] for e in plan),
            ["partner"] * 2 + ["physical"] * 2 + ["sham"] * 2,
        )
        self.assertEqual(len({e["actor_seed"] for e in plan}), 6)
        self.assertNotIn("partner", [e["challenge"] for e in plan[:2]])
        p = plan[0]["initial"]
        self.assertEqual(p, arrangement(p, "shuffled"))
        p = {**p, "pin0": 2, "pin1": -1}
        self.assertEqual(arrangement(arrangement(p, "shuffled"), "shuffled"), p)
        self.assertEqual(arrangement(p, "preserved"), p)

    def test_replies_keep_actual_marginals_times_and_unswappable_slots(self):
        rs = [
            {
                "period": k % 3,
                "letter": "x" if k < 4 else "q",
                "seq": k,
                "offset": k * 0.91,
            }
            for k in range(9)
        ]
        got = reply_tape(rs, 22)
        self.assertEqual([r["offset"] for r in got], [r["offset"] for r in rs])
        self.assertEqual(sorted(r["donor"]["seq"] for r in got), list(range(9)))
        self.assertTrue(all(r["other_period"] and r["different_occasion"] for r in got))
        self.assertFalse(reply_tape(rs[:1], 22)[0]["different_occasion"])
        self.assertEqual(reply_tape([], 3), [])

    def test_yoke_requires_previously_received_other_period_and_is_single_use(self):
        y = Yoke(random.Random(41))
        a = y.assign("x", 1, 10, live=True)
        self.assertIsNone(y.receive("q", 1.1, 1))
        self.assertEqual(y.receive("x", 1.1, 8)["n"], a["n"])
        y.block = [1]
        self.assertFalse(y.assign("q", 2, 10)["eligible"])
        y.block = [1]
        r = y.assign("q", 4, 11)
        self.assertEqual((r["letter"], r["donor"]["seq"]), ("x", 8))
        y.block = [1]
        self.assertFalse(y.assign("q", 6, 12)["eligible"])

    def test_real_conventions_require_evidence_and_recipient_use(self):
        rows = [
            {
                "measured": {"active": i % 2, "stroke": i},
                "arm": "live",
                "received": True,
                "choice": str(i),
                "original": ("x", "q")[i % 2],
                "learned": True,
                "used_by": "decision",
            }
            for i in range(8)
        ]
        self.assertEqual(convention(rows)["code"], ["x", "q"])
        self.assertEqual(
            convention(
                [{**r, "original": ("q", "x")[i % 2]} for i, r in enumerate(rows)]
            )["code"],
            ["q", "x"],
        )
        self.assertIsNone(convention([{**r, "learned": False} for r in rows]))
        self.assertIsNone(convention([{**r, "used_by": None} for r in rows]))
        self.assertIsNone(convention(rows[:3]))

    def test_question_acquisition_and_unknown_exposure(self):
        a = PracticeIGUS(10)
        v = observation(letter=None)
        for ok in (False, True):
            a.last = {
                "id": "a",
                "act": "u0",
                "entry": 1,
                "values": v["values"],
                "objects": {},
                "probe": None,
                "mark": None,
                "mode": "survey",
            }
            a.finish(v, {"ok": ok, "ms": 96})
            self.assertEqual(bool(a.questions), ok)
        self.assertEqual(a.questions[0]["dose"], 96)
        self.assertEqual(PracticeIGUS(10).rows, [])

    def test_literal_does_not_have_an_inherited_value(self):
        a = PracticeIGUS(0)
        a.recent_probe = {"key": ["u1", "88", 2, 1], "at": 1, "origin": "old"}
        one = a.choose(observation())
        self.assertEqual(one["mode"], "report")
        self.assertEqual(one["act"], one["without_binding"])
        b = PracticeIGUS(0)
        b.recent_probe = {"key": ["u1", "88", 2, -1], "at": 1, "origin": "old"}
        self.assertEqual(one["act"], b.choose(observation())["act"])

    def test_disagreement_requires_retained_mark_and_releases_a_named_inquiry(self):
        a = PracticeIGUS(1)  # turn one is a preparation opportunity
        q = question()
        a.questions = [q]
        a.rows = (
            [past(i, "u0", 1, "q") for i in range(10)]
            + [past(10 + i, "u0", 0, "x") for i in range(3)]
            + [past(15 + i, "u1", 1, "x") for i in range(3)]
            + [past(20 + i, "u1", 0, "q") for i in range(10)]
        )
        d = a.choose(observation())
        self.assertEqual((d["act"], d["direct"], d["without_mark"]), ("u1", "u0", "u0"))
        a.finish(observation(2, gate=1), {"ok": True, "ms": 145})
        release = a.choose(observation(2, gate=1))
        self.assertEqual(
            (release["mode"], release["act"], release["question"]["id"]),
            ("release", "u2", "one"),
        )
        r = a.finish(observation(3), {"ok": True, "ms": 91})
        self.assertTrue(r["receiver"])
        self.assertFalse(r["dose_match"])

    def test_discriminating_failure_then_repair_for_a_distinct_question(self):
        a = PracticeIGUS(5)  # turn one is contrast
        first = question()
        a.questions = [first]
        a.rows = [past(i, "u0", 1, "x", 5) for i in range(4)] + [
            past(10 + i, "u0", 0, "q", 8) for i in range(4)
        ]
        a.failure = {
            "id": "failed",
            "q": first,
            "act": "u0",
            "turn": 0,
            "prefix": [r["id"] for r in a.rows],
        }
        d = a.choose(observation())
        self.assertEqual((d["mode"], d["rivals"]), ("contrast", [False, True]))
        r = a.finish(observation(2), {"ok": True, "ms": 120})
        self.assertEqual(r["forecast_pass"], [True, False])
        a.questions = [question("different")]
        a.turn = 4  # next slot is prepare
        a.rows.extend(past(30 + i, "u1", 0, "x", 5) for i in range(4))
        next_choice = a.choose(observation(3))
        self.assertEqual(next_choice["repair"], d["id"])
        self.assertEqual(next_choice["question"]["id"], "different")
        self.assertNotEqual(next_choice["act"], next_choice["without_repair"])
        migrated = PracticeIGUS(999, a.memory())
        self.assertEqual(migrated.repairs, a.repairs)
        self.assertIsNone(migrated.recent_mark)
        self.assertIsNone(migrated.waiting)

    def test_closed_only_cold_copy_and_conflicting_archive(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            hot = p / "hot"
            hot.mkdir()
            cold = p / "cold"
            cold.mkdir()
            j = Journal(hot, "e")
            j.add(b"one")
            b = Backup(hot, cold, None)
            b.scan()
            self.assertEqual(list(cold.iterdir()), [])
            j.close()
            path = next(hot.glob("*.gz"))
            orig = path.read_bytes()
            (cold / path.name).write_bytes(b"conflict")
            with self.assertRaises(ValueError):
                b.scan()
            self.assertEqual(path.read_bytes(), orig)
            (cold / path.name).unlink()
            b.scan()
            self.assertFalse(path.exists())
            self.assertEqual((cold / path.name).read_bytes(), orig)


if __name__ == "__main__":
    unittest.main()
