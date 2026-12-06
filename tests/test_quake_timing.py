# SPDX-License-Identifier: MPL-2.0
"""Allocation, receipt boundaries and temporal access regressions for E17."""

from collections import Counter

from empirical_lawhood.adapters.quake.timing_design import PARAMS, schedules
from empirical_lawhood.adapters.quake.timing_live import Marks
from empirical_lawhood.adapters.quake.timing_readout import review
from empirical_lawhood.methods.temporal_igus import Observer, Sample


def rows(spec):
    return [
        list(map(int, line.split())) for line in spec["instrument"].splitlines()[1:]
    ]


def test_concealed_schedule_and_review_balance():
    for seed in (16, 17, 18):
        specs = schedules(seed)
        assert len(specs) == 128
        groups = {
            s["group"]: [x for x in specs if x["group"] == s["group"]] for s in specs
        }
        pairs = [ss for key, ss in groups.items() if key.startswith("P")]
        quads = [ss for key, ss in groups.items() if key.startswith("Q")]
        assert len({ss[0]["tie"] for ss in (*pairs, *quads)}) == 48
        assert Counter(ss[0]["delay"] for ss in pairs[:8]) == {"early": 4, "late": 4}
        assert Counter(ss[0]["delay"] for ss in pairs) == {"early": 16, "late": 16}
        for a, b in pairs:
            ra, rb = rows(a), rows(b)
            assert a["tie"] == b["tie"] and a["history"] != b["history"]
            assert ra[-2:] == rb[-2:] and ra[-2][3] == PARAMS["middle"]
            assert all(
                x[:3] + x[4:] == y[:3] + y[4:] and abs(x[3] - y[3]) == 500
                for x, y in zip(ra[:11], rb)
            )
        assert Counter(ss[0]["rule"] for ss in quads[:4]) == {"current": 2, "joint": 2}
        counts = Counter()
        for ss in quads:
            assert (
                len({s["actor"] for s in ss}) == 4
                and len({s["instrument"] for s in ss}) == 1
            )
            spec = ss[0]
            offered = rows(spec)
            assert set(Counter(tuple(r[4:6]) for r in offered[:-1]).values()) == {3}
            a, b = offered[-1][4:6]
            late = (b if spec["rule"] == "current" else int(a == b)) ^ spec["polarity"]
            assert late == int(spec["delay"] == "late")
            counts[(spec["rule"], a, b, late)] += 1
        assert len(counts) == 16 and set(counts.values()) == {1}


def sample(i, marks):
    return Sample(i, i * 50, i, list(marks), 0, None, None)


def test_direct_and_schema_inputs_and_no_future():
    times = []
    for a, b in [(0, 0), (0, 1), (1, 0), (1, 1)] * 3:
        start = len(times)
        for i in range(25):
            kind = (
                ("offer", 0)
                if i == 0
                else ("advance", a)
                if i == 1
                else ("cue", b)
                if i == 4
                else None
            )
            if i == (24 if a == b else 14):
                kind = ("value", 0)
            times.append(sample(start + i, [(*kind, (start + i) * 50)] if kind else []))
    start = len(times)
    times.extend(
        sample(start + i, [(kind, val, (start + i) * 50)] if kind else [])
        for i, (kind, val) in enumerate(
            [("offer", 1), ("advance", 1), (None, 0), (None, 0), ("cue", 1)]
        )
    )
    ss = Observer("SS", 7)
    times[start + 1].last_act = {"act": "activate", "at": times[start].t}
    ref = Observer("reference", 7)
    ns = Observer("NS", 7)
    ab = Observer("AB", 7)
    for t in times:
        for o in (ss, ref, ns, ab):
            o.feed(t)
    choice, info = ss.decision()
    assert info["advance"] == 1 and choice == ns.decision()[0]
    assert choice["wait"] == 1000
    assert ss.decision("older")[0] == ref.decision()[0] != choice
    assert ss.decision("erase_intervals")[0]["act"] == "pass"
    assert ab.decision()[1]["ages"] == [150] and ab.decision()[1]["cue_bit"] == 1
    assert ns.schema is None
    assert ref.decision()[1]["advance"] is None
    assert ss.decision("fixed")[0] != choice


def test_ordinary_word_can_span_packets():
    decoder = Marks()

    def packet(seq, sender, char):
        return dict(
            sequence=seq,
            client_time=seq,
            packet_hex=char.encode().hex(),
            public_marks=[dict(sender=sender, offset=0)],
        )

    assert not decoder.feed(packet(8, "EL-B", "q"))
    assert not decoder.feed(packet(9, "EL-A", "q"))
    assert not decoder.feed(packet(10, "EL-A", "q"))
    assert decoder.feed(packet(11, "EL-A", "x")) == [
        ("value", 0, 11000, [(8, 0), (9, 0), (10, 0), (11, 0)])
    ]


def test_missing_worlds_stay_in_the_denominators():
    specs = schedules(1)
    result = review(specs, {}, PARAMS)
    assert (result["assigned_pairs"], result["assigned_quartets"]) == (32, 16)
    assert result["shift"]["unscorable"] == 32
    assert result["capture"]["early"]["outcomes"] == {"unknown": 16}
    assert result["organization"]["bounds"] == [-2, 2]
    assert result["organization"]["permutation_p"] is None
