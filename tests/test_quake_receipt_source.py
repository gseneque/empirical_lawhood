# SPDX-License-Identifier: MPL-2.0
"""An on-receipt forecast, its original risk set and arbitrary local sighting names."""

from copy import deepcopy

import pytest

from empirical_lawhood.methods import receipt_forecasts as forecasts
from empirical_lawhood.methods.receipt_igus import ReceiptIGUS
from empirical_lawhood.methods.reidentification_igus import ReidentificationIGUS
from tests.test_quake_gallery import Gallery
from tests.test_online_igus import scene


class World(Gallery):
    def __init__(self):
        super().__init__()
        self.actor = ReceiptIGUS()
        self.actor.evidence_recorder = self.log.append
        self.channels, self.values, self.tip, self.slot = (
            ["x", "y", "z"],
            [0, 0, 0],
            10,
            7,
        )
        for _ in range(5):
            self.observe()
        self.actor._declare_controls(self.context["controls"])
        self.actor.profile = self.context["contact_profile"]

    def observe(self, interval=0.08, *, body_only=False):
        record = scene([[self.slot, self.tip, 0, 0]], self.seq + 1)
        record["position_relation"] = {
            "body_channels": self.channels,
            "columns": [1, 2, 3],
        }
        self.frame(interval, records=[] if body_only else [record])

    def seed(self, number):
        a = self.actor
        a._start_seed(str(number), "x")
        a.receipt(
            {
                "request_id": str(number),
                "status": "applied",
                "terminal": True,
                "command_dispatched": True,
            }
        )
        for i in range(41):
            if i == 15:
                self.tip += 2
            if i == 23:
                self.values[2] += 5
            self.observe(body_only=i in (12, 14))
        return a.transfer["suppliers"][0]


def window():
    w = World()
    w.seed(1)
    w.slot = 9
    for _ in range(5):
        w.observe()
    s = w.seed(2)
    w.slot = 11
    for _ in range(5):
        w.observe()
    a = w.actor
    a._issue_clock = None
    (c,), _ = a._candidates()
    assert forecasts.pattern(s["w_term"]) == ("objects", 0, "increases")
    a._open("x", c["gate"], c, "diagnostic")
    a.transfer["window"]["confirmed"] = True
    return w, s


@pytest.mark.parametrize(
    "same_frame,own_motion,expected",
    [(False, False, "cue"), (True, False, "no-prior-cue"), (False, True, "own-motion")],
)
def test_future_forecast_across_birth_and_after_one_second(
    same_frame, own_motion, expected
):
    w, s = window()
    for i in range(40):
        if i == 15:
            w.tip += 4
            if own_motion:
                w.values[0] += 1
        if i == (15 if same_frame else 23):
            w.values[2] += 5
        w.observe()
    actual = [e for e in w.log if e["kind"] == "public-mark-transfer-receipt-assessed"][
        -1
    ]
    a = actual["assessment"]
    assert a["status"] == expected and a["body"] is True
    cues = [p for p in a["points"] if p["present"]]
    assert bool(cues) == (expected == "cue")
    if cues:
        assert float(cues[0]["elapsed"]) > 1 and ".11." in cues[0]["track"]
        assert cues[0]["cutoff"] < actual["gate"]["hit"]["seq"]
    assert ReceiptIGUS(w.actor.state).state == w.actor.state


def test_lost_track_is_unknown_and_quiet_control_is_prospective():
    w, s = window()
    for _ in range(20):
        w.observe()
    w.slot = 12
    for _ in range(22):
        w.observe()
    a = s["receipt_history"][-1]
    assert a["source"] is None and a["body"] is False
    assert (
        len(a["points"]) == 1
        and a["points"][0]["trigger"] == "matched-time"
        and not a["points"][0]["present"]
    )


def test_ordinary_preview_matches_full_historical_copy_without_mutating_actor():
    w, _ = window()
    a = w.actor
    a._decision_context = w.context
    before = deepcopy(a.state)
    assert a._ordinary() == ReidentificationIGUS._ordinary(a)
    assert a.state == before


def test_source_advantage_requires_overlap_tenures_and_a_control_and_changes_choice():
    rows = []
    for i, op in enumerate(("x", "q", "quiet") * 5):
        cue = op == "x"
        rows.append(
            {
                "issue": i,
                "operation": op,
                "confirmed": True,
                "mode": "diagnostic",
                "body": cue,
                "source": cue,
                "points": [
                    {
                        "band": 2,
                        "state": "cue" if cue else "open",
                        "present": cue,
                        "track": str(i) if cue else None,
                        "scene": "3/4" if cue else "1/4",
                        "time": "1/2",
                        "direct": "1/2",
                    }
                ],
            }
        )
    direct = {"route": "direct", "support": {"x": 2, "q": 2, "quiet": 2}, "choice": "q"}
    assert forecasts.choice(rows, direct, "cue")["choice"] == "x"
    assert not forecasts.review(rows[:7])["reviewable"]
    separated = deepcopy(rows)
    for r in separated:
        r["points"][0]["band"] = int(r["source"])
    assert not forecasts.review(separated)["reviewable"]


def test_native_onset_uses_first_body_departure_after_choice():
    from empirical_lawhood.api.quake_receipt_readout import onset

    class Ticks:
        def __init__(self, heights):
            self.data = [
                {
                    "tick": i,
                    "time": i * 0.02,
                    "arrival": 1 + i * 0.02,
                    "A": {"body": 3, "player": 1, "position": [0, 0, z]},
                }
                for i, z in enumerate(heights, 1)
            ]

        def interval(self, lo, hi):
            return self.data

    row = {
        "role": "A",
        "native": 0.02,
        "physical_g": {
            "native_pair": [5, 6, 1, 2, 1.12],
            "term": {"source": "s2", "test": "increases"},
        },
        "authored": {"clock": 1_030_000_000, "selected": {"start": [{"value": "0"}]}},
    }
    route = {
        "body_carried": True,
        "floor_ticks": [3, 6],
        "floor_times": [0.06, 0.12],
        "own_entity": 1,
        "own_body": 3,
    }
    assert onset(Ticks([0, 0, 0, 1, 2, 3]), row, route)["ticks"] == [3, 4]
    assert onset(Ticks([0, 1, 0, 1, 2, 3]), row, route) is None


def test_free_choice_changes_when_only_the_receipt_model_is_removed():
    from empirical_lawhood.methods import transfer_design as design
    from tests.test_quake_gallery import attempt

    w, s = window()
    for _ in range(106):
        w.observe()
    s["attempts"] = [
        {**attempt(i, op, op == "q" or i == 0, False), "mode": "diagnostic"}
        for i, op in enumerate(("x", "q", "quiet") * 2)
    ]
    s["receipt_history"] = []
    for i, op in enumerate(("x", "q", "quiet") * 4):
        present = op == "x"
        s["receipt_history"].append(
            {
                "issue": i,
                "operation": op,
                "confirmed": True,
                "mode": "diagnostic",
                "body": present,
                "source": present,
                "points": [
                    {
                        "band": 2,
                        "state": "cue" if present else "open",
                        "present": present,
                        "track": str(i) if present else None,
                        "scene": "3/4" if present else "1/4",
                        "time": "1/2",
                        "direct": "1/2",
                    }
                ],
            }
        )
    a = w.actor
    leaf = w.candidate()
    leaf.update(gate=s["gate"], independent=True)
    key = design.consumer_key(leaf)
    a.reidentification["consumers"] = [{"key": key, "leaf": leaf}]
    a.reidentification["locked"] = {"supplier": s["id"], "consumer": key}

    def choose(ablation):
        actor = ReceiptIGUS(a.state)
        actor.intervention = ablation
        offers = []
        actor.offer_port = lambda o, _: offers.append(o)
        proposal = actor.propose(w.context)
        return offers[0]["free"], proposal

    factual, proposal = choose(None)
    assert factual == "x" and proposal["command"]["argument"] == "x"
    assert choose(("source", s["id"]))[0] == "q"
    assert choose(("supplier", s["id"]))[0] is None
    assert choose(("binding", key))[0] is None
