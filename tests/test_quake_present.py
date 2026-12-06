# SPDX-License-Identifier: MPL-2.0

from collections import Counter
from empirical_lawhood.adapters.quake.present_design import schedules, PARAMS
from empirical_lawhood.adapters.quake.present_readout import (
    joins,
    contrast,
    review,
    semantic,
)
from empirical_lawhood.methods.present_igus import Participant, projected


def sample(i, level=0, letter=None):
    return dict(
        seq=i,
        level=level,
        letter=letter,
        mark=str(i) if letter else None,
        mark_age=0 if letter else None,
        raised=False,
    )


def test_allocations():
    specs = schedules(31, "production")
    assert len(specs) == 175
    assert len({s["tag"] for s in specs}) == 175
    founders = [s for s in specs if s["arm"] == "founders"]
    assert len({tuple(s["organizations"]) for s in founders}) == 25
    assert all(len(set(tuple(x) for x in s["epoch_list"])) == 8 for s in founders)
    assert not any(s["fixture"] for s in specs)
    assert set(Counter(s["group"] for s in specs).values()) == {7}
    assert all(
        s["parent"] in {p["tag"] for p in specs[:i]}
        for i, s in enumerate(specs)
        if s["parent"]
    )
    assert review(specs, {}, PARAMS)["opportunities_only"]["worlds"] == {
        "unissued": 175
    }


def test_direct_access_and_adoption():
    bank = [sample(1, 0), sample(2, 1), sample(3, 1)]
    assert projected(bank, 0)["seq"] == 1
    assert projected(bank, 2)["earlier_seq"] == 1
    assert projected(bank, 1)["earlier_seq"] is None
    assert projected(bank, 4)["history"] == [0, 1, 1]
    a = Participant("adaptive", 123)
    for i in range(92):
        d = a.step(sample(i, (i // 2) % 2), i % 3)
    assert sum(v[1] for v in a.depth_error.values()) == 91
    assert d["turn"] == 92 and d["direct_reads"] > 0
    assert Participant("adaptive", 17, a.export()).question == a.question


def test_code_is_personal_and_prior():
    a = Participant("reference", 3)
    for i, bit in enumerate([0, 1] * 5):
        d = a.step(sample(i, bit, "q" if bit else "x"), 0)
        if i < 3:
            assert d["view"]["expected"] is None
    conflict = a.step(sample(12, 0, "q"), 0)
    assert (
        conflict["view"]["expected"] == 1 and conflict["view"]["common"] == "mismatch"
    )
    assert a.compare({**conflict["view"], "letter": None})["common"] is None


def test_no_ambiguous_archive_credit():
    t = 10000000
    raw = dict(
        routes=[
            dict(
                id="send",
                role="A",
                source=1,
                body=1,
                request=2,
                target=2,
                target_body=1,
                wire="q",
                intended="q",
                ns=t,
            )
        ],
        echoes=[],
        received=[dict(id="peer", role="B", ns=t + 10, byte="q", scope=["w", 1, 1])],
        tape=[dict(source="prior")],
    )
    rows = [dict(event="public-history", role=1, ns=t + 2, value=ord("q"), link=1)]
    out, inherited = joins(raw, rows, [])
    assert out[0]["peer"] is None and inherited == {}
    assert not semantic([], [], [])[0]


def test_conditional_negative_needs_independent_units():
    assert contrast({}, 0.15, 8)["decision"] == "insufficient opportunity"
    assert contrast({"a": 0}, 0.15, 8)["interval"] is None
    assert contrast(dict.fromkeys(range(8), 0), 0.15, 8)["decision"].startswith(
        "meaningful"
    )


def test_older_question_needs_covered_origin():
    a = Participant("reference", 3)
    row = dict(
        action="u0",
        purpose="explore",
        outcome=-1,
        raised=False,
        id="original",
        end_seq=8,
        dose=83,
    )
    a.observe_motor(dict(row, covered=False))
    assert a.question is None
    a.observe_motor(dict(row, covered=True))
    assert a.question["origin"] == "original" and a.question["dose_range"] == [67, 96]


def test_hartle_code_must_generalize_to_new_four_cell_occasions():
    rows = [
        dict(event="expose", role=0, link=42),
        dict(event="expose", role=1, link=43),
    ]
    choices = []
    delivered = []
    for i in range(24):
        a, b = ((0, 0), (0, 1), (1, 0), (1, 1))[i % 4]
        source = f"a{i}"
        reply = f"b{i}"
        peer = f"read{i}"
        t = (i + 1) * 10000
        letter = "q" if a else "x"
        returned = "q" if a == b else "x"
        for role, sign, act, ident, mark, entity in (
            ("A", a, letter, source, None, 42),
            ("B", b, returned, reply, peer, 43),
        ):
            choices.append(
                dict(
                    id=ident,
                    role=role,
                    action=act,
                    commit_ns=t + (role == "B") * 25,
                    sample=dict(seq=i, entity=entity),
                    view=dict(seq=i, mark=mark, level=sign),
                    alternatives=dict(local="other", peer="other"),
                )
            )
        delivered.append(
            dict(
                id=source,
                peer=dict(id=peer, ns=t + 12, own=dict(level=b, entity=43)),
                echo={"id": "echo"},
                native=True,
                arm="live",
                available=True,
                intended=letter,
                wire=letter,
            )
        )
        delivered.append(
            dict(
                id=reply,
                peer=dict(id=f"back{i}", ns=t + 40),
                echo={"id": "echo"},
                native=True,
                arm="live",
                available=True,
                intended=returned,
                wire=returned,
            )
        )
    _, models = semantic(rows, choices, delivered)
    model = next(m for m in models if m["role"] == "B")
    assert model["source_fit"] and model["reply_fit"]
    assert {x["cell"] for x in model["held"] if x["qualified"]} == {
        "00",
        "01",
        "10",
        "11",
    }
    assert all(x["correct"] for x in model["held"])
    assert any(not x["rivals"]["own"] for x in model["held"])
    # A sender which repeats one byte cannot qualify as a report of both signs.
    for x in delivered[::2]:
        x["intended"] = x["wire"] = "q"
    _, models = semantic(rows, choices, delivered)
    assert not any(x["qualified"] for m in models for x in m["held"])


def test_all_organizations_through_actual_outcome_interface():
    from empirical_lawhood.methods.present_igus import ORGANIZATIONS

    for name in ORGANIZATIONS:
        a = Participant(name, 91)
        for i in range(32):
            d = a.step(
                dict(sample(i, i % 2, "q" if i % 3 else "x"), applied=i % 3 != 0), i % 4
            )
        assert d["view"]["seq"] is not None
        if name == "no-schema":
            assert d["direct_reads"] >= len(a.archive)
        restored = Participant(name, 47, a.export())
        assert restored.step(sample(99), 0)["updater_frontier"] == 99


def test_fixed_prefix_comparison_retains_independent_diagnostic():
    from empirical_lawhood.methods.present_igus import ACTIONS

    a = Participant("split", 0)
    a.turn = 12
    a.failure = dict(turn=3)
    v = projected([sample(4, 0, "x")], 1)
    # The schema forecasts 1, the local instrument displays 0. The read is
    # selected to discriminate. Removing an unrelated byte must keep that read.
    memory = {"all": [0, 8]}
    for view in (v, {**v, "letter": None, "mark": None}):
        act, purpose, diagnostic, _, _ = a.select(view, 0.2, list(ACTIONS), memory)
        assert (act, purpose) == ("check", "discriminate") and diagnostic["schema"] == 1
