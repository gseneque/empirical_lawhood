# SPDX-License-Identifier: MPL-2.0
"""Registered E16 allocation. Only the investigator can access the registry."""

import hashlib
import json
import random
import sqlite3
from copy import copy
from contextlib import contextmanager
from fractions import Fraction

from .practice_custody import packed

LIMITS = dict(
    primary_roots=384,
    primary=256,
    arbitrary_roots=192,
    arbitrary=128,
    split=32,
    benchmark=32,
    source=128,
    material=32,
    stock=32,
    enriched=16,
    exchange=16,
)
BUDGET = dict(
    founders=160,
    screen=160,
    overlap=96,
    successors=256,
    discovery=128,
    holdout=128,
    newcomer=192,
    second_newcomer=192,
    memory=256,
    material=192,
    stock=384,
    baseline=96,
    diagnostic=512,
    pulse=16,
)


def seed(key, *parts):
    return int.from_bytes(
        hashlib.sha256(packed([str(key), *parts])).digest()[:8], "big"
    )


def opposite(x):
    return {"q": "x", "x": "q"}[x]


def replay(actor, obs, *, remove=(), repair=None):
    twin = copy(actor)
    if remove:
        twin.rows = [
            {**r, "probe": None} if r["id"] in remove else r for r in actor.rows
        ]
    if repair is not None:
        twin.repairs = [r for r in actor.repairs if r["test"] != repair]
    return twin._choose(obs)


def request_key(d):
    return (
        d["act"],
        d["question"]["dose"]
        if d["mode"] == "release"
        else 0
        if d["act"] in ("x", "q")
        else 160,
    )


def signature(q):
    return (q["act"], q["gate"], packed(q["expr"]).decode()) if q else None


def ancestry(actor, obs, d, founder, outcomes):
    origin = outcomes.get(d.get("probe_origin"))
    if (
        d["mode"] != "report"
        or not d.get("witnesses")
        or d.get("repair")
        or not origin
        or not origin["ok"]
        or not origin.get("motion")
        or d.get("probe") != [origin["act"], *origin["motion"]]
    ):
        return None
    eligible = [
        r for r in actor.rows if r.get("probe") and r["mode"] in ("report", "inscribe")
    ]
    old = {r["id"] for r in eligible if r["id"] in founder}
    masked = replay(actor, obs, remove=old)["act"]
    other = [r["id"] for r in eligible if r["id"] not in old]
    rng = random.Random(seed(actor.seed, d["id"], "placebo"))
    placebo = (
        replay(actor, obs, remove=set(rng.sample(other, len(old))))["act"]
        if len(other) >= len(old)
        else None
    )
    return dict(
        intended=d["act"],
        masked=masked,
        without_probe=d["without_probe"],
        changed=masked != d["act"] and d["without_probe"] != d["act"],
        invariant=masked == d["act"],
        origin=origin["id"],
        movement=origin["motion"],
        source=[origin["act"], origin["motion"][1], origin["motion"][2]],
        founder_witnesses=[i for i in d["witnesses"] if i in old],
        masked_ids=sorted(old),
        placebo=placebo,
    )


def preference(actor, gate=1):
    counts = []
    for op in ("u0", "u1"):
        rows = [r for r in actor.rows if r["ok"] and r["act"] == op]
        if len(rows) < 2:
            return None
        counts.append(Fraction(1 + sum(r["gate"] == gate for r in rows), 2 + len(rows)))
    return None if counts[0] == counts[1] else int(counts[1] > counts[0])


def display(strokes, rng, shifted):
    rows = strokes[-16:]
    if not rows:
        return None
    phase = rng.randrange(len(rows))
    k = rng.randrange(1, len(rows)) if len(rows) > 1 else 0
    pairs = [
        (r[0], rows[(i + (k if shifted else 0)) % len(rows)][1])
        for i, r in enumerate(rows)
    ]
    return f"{len(rows)} {phase}\n" + "".join(f"{a} {b}\n" for a, b in pairs)


class Registry:
    def __init__(self, path, cfg, *, read_only=False):
        self.cfg = cfg
        if read_only:
            from empirical_lawhood.adapters.quake.practice_custody import sealed_database
            self.db = sealed_database(path)
            return
        self.db = sqlite3.connect(path, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma synchronous=FULL")
        self.db.executescript("""
          create table if not exists jobs(tag text primary key, root text, kind text, spec text, state text default 'queued', summary text);
          create table if not exists draws(panel text, root text, stratum text, ord integer, arm text, info text, primary key(panel,root));
          create table if not exists claims(panel text, root text, primary key(panel,root));
          create table if not exists eligible(root text primary key, cell text, detail text);
        """)

    @contextmanager
    def transaction(self):
        if self.db.in_transaction:
            yield
            return
        self.db.execute("begin immediate")
        try:
            yield
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()

    def rows(self, sql, *args):
        return list(self.db.execute(sql, args))

    def draw(self, panel, root, strata, arms, info):
        st = packed(strata).decode()
        with self.transaction():
            old = self.rows("select * from draws where panel=? and root=?", panel, root)
            if old:
                return old[0]["arm"]
            n = self.rows(
                "select count(*) as n from draws where panel=? and stratum=?", panel, st
            )[0]["n"]
            group = n // len(arms)
            deck = list(arms)
            random.Random(seed(self.cfg["seed"], panel, st, group)).shuffle(deck)
            arm = deck[n % len(deck)]
            self.db.execute(
                "insert into draws values(?,?,?,?,?,?)",
                (panel, root, st, n, arm, packed(info).decode()),
            )
            return arm

    def claim(self, panel, root):
        with self.transaction():
            existing = self.rows(
                "select * from claims where panel=? and root=?", panel, root
            )
            if existing:
                return False
            if (
                len(self.rows("select root from claims where panel=?", panel))
                >= self.cfg["limits"][panel]
            ):
                return False
            self.db.execute("insert into claims values(?,?)", (panel, root))
            return True

    def enroll(self, root, cohort, candidate, age, side):
        cell = packed([candidate["intended"], candidate["source"], age // 32]).decode()
        if (
            cohort == "primary"
            and not candidate["changed"]
            or cohort == "arbitrary"
            and not candidate["invariant"]
        ):
            return None
        if cohort == "arbitrary":
            target = len(self.rows("select root from eligible where cell=?", cell))
            used = len(
                self.rows(
                    "select root from draws where panel='arbitrary' and json_extract(info,'$.cell')=?",
                    cell,
                )
            )
            if used >= target:
                return None
        if (
            len(self.rows("select root from draws where panel=?", cohort))
            >= self.cfg["limits"][cohort]
        ):
            return None
        info = {**candidate, "cell": cell, "age": age, "side": side}
        with self.transaction():
            if cohort == "primary":
                self.db.execute(
                    "insert or ignore into eligible values(?,?,?)",
                    (root, cell, packed(info).decode()),
                )
            return self.draw(
                cohort,
                root,
                [candidate["intended"], side],
                ["intact", "substituted"],
                info,
            )

    def job(self, spec):
        with self.transaction():
            self.db.execute(
                "insert or ignore into jobs(tag,root,kind,spec) values(?,?,?,?)",
                (spec["tag"], spec["root"], spec["kind"], packed(spec).decode()),
            )

    def next_job(self):
        pending = self.rows(
            "select * from jobs where state='queued' order by rowid limit 1"
        )
        if pending:
            return json.loads(pending[0]["spec"])
        caps = self.cfg["limits"]
        for cohort, letter in (("primary", "P"), ("arbitrary", "A")):
            n = len(
                self.rows(
                    "select root from jobs where kind='parent' and root like ?",
                    letter + "%",
                )
            )
            if (
                n >= caps[cohort + "_roots"]
                or len(self.rows("select root from draws where panel=?", cohort))
                >= caps[cohort]
            ):
                continue
            root = f"{letter}{n + 1:03}"
            rng = random.Random(seed(self.cfg["seed"], root))
            spec = dict(
                root=root,
                tag=root + "-parent",
                kind="parent",
                cohort=cohort,
                number=n + 1,
                actor_seed=rng.getrandbits(62),
                allocation_seed=rng.getrandbits(62),
                side=rng.randrange(2),
                initial=dict(
                    active=rng.randrange(2),
                    seed=rng.getrandbits(32),
                    contacts=0,
                    threshold=4,
                    age=0,
                    pin0=0,
                    pin1=0,
                ),
            )
            self.job(spec)
            return spec
        return None
