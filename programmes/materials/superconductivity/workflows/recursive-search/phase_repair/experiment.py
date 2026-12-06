# SPDX-License-Identifier: MPL-2.0
"""Development-selected supplement allowing a paid crystallographic change of setting."""

import argparse
import bz2
from collections import Counter, defaultdict
from empirical_lawhood.domains.materials.superconductivity.search_conditions import ACTIONS, passes, ready
from functools import lru_cache
import itertools
import json
from pathlib import Path
import re
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from census import geometry
from field_source import Archive
from native import measure, wave
from sources import RUN, digest, guard, read_table, record, save, table
from study import FIELD, ROSTER, contrast, frozen

DEST = RUN / "phase-repair"


@lru_cache(maxsize=1500)
def alignment(phase, batch):
    # A coordinate change is legal only after the original cell, occupancy, species and
    # completion tests passed. The caller enforces the specific sites-mismatch branch.
    folder = RUN / "evaluator" / ("members-a" if batch == "a" else "members") / phase
    _, els, xyz, C = geometry(folder / "geo_opt.cif")
    inp = (folder / "scf_fine.in").read_text()
    start = re.search(r"(?im)^\s*ATOMIC_POSITIONS\s+[({]?crystal[)}]?\s*\n", inp).end()
    atoms = [line.split()[:4] for line in inp[start:].splitlines()[: len(els)]]
    other = np.asarray([line[1:] for line in atoms], float)
    species = np.asarray([line[0] for line in atoms])
    log = bz2.decompress((folder / "scf_fine.out.bz2").read_bytes()).decode()
    axes = re.findall(r"a\([123]\)\s*=\s*\(\s*([-\d. ]+?)\s*\)", log)
    alat = (
        float(re.search(r"lattice parameter \(alat\)\s*=\s*([\d.]+)", log)[1])
        * 0.529177210903
    )
    Q = alat * np.array([row.split() for row in axes[:3]], float)
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            P = np.eye(3, dtype=int)[list(perm)] * np.array(signs)[:, None]
            basis = P @ C
            if np.linalg.det(Q) * np.linalg.det(basis) <= 0:
                continue
            if not np.allclose(Q @ Q.T, basis @ basis.T, rtol=0.0002, atol=0.003):
                continue
            coords = other @ P
            for j in np.flatnonzero(species == els[0]):
                shift = xyz[0] - coords[j]
                d = xyz[:, None, :] - (coords + shift)[None, :, :]
                # Exhaustive assignment in this metric. A small accepted distance is a direct witness.
                dist = np.linalg.norm((d - np.rint(d)) @ C, axis=2)
                dist[np.asarray(els)[:, None] != species[None, :]] = 1e8
                a, b = linear_sum_assignment(dist)
                residual = float(max(dist[a, b]))
                if residual < 0.005:
                    return dict(
                        status="matched",
                        basis=P.tolist(),
                        origin=shift.tolist(),
                        max_distance_A=residual,
                        assignment=b.tolist(),
                    )
    return dict(status="unresolved-setting")


class Reader:
    def __init__(self, arc):
        self.arc = arc

    def ask(self, uid, k):
        if k != "repair":
            return self.arc.observe(uid, k)
        row = self.arc.rows[uid]
        status = self.arc.observe(uid, "phase")
        if status == "matched":
            return dict(
                status="matched",
                basis=np.eye(3, dtype=int).tolist(),
                origin=[0, 0, 0],
                max_distance_A=None,
            )
        if status != "sites-mismatch":
            return dict(status=status)
        return alignment(row["phase"], row["batch"])


class Log:
    def __init__(self, ledger, reader):
        self.rows = list(ledger)
        self.a = 20 - sum(q["aux"] for q in ledger)
        self.t = 10 - sum(q["terminal"] for q in ledger)
        self.proof = defaultdict(dict)
        self.reader = reader
        for step in ledger:
            self.proof[step["id"]][step["action"]] = step["value"]

    def buy(self, uid, k):
        if k in self.proof[uid]:
            return self.proof[uid][k]
        a = int(k != "fine")
        t = 1 - a
        if self.a < a or self.t < t:
            return None
        self.a -= a
        self.t -= t
        v = self.reader.ask(uid, k)
        self.proof[uid][k] = v
        self.rows.append(
            dict(id=uid, action=k, value=v, aux=a, terminal=t, cache=False)
        )
        return v


def next_needed(log, u):
    proof = log.proof[u]
    if proof.get("phase") != "sites-mismatch" or "repair" in proof:
        return None
    if "phonon" in proof and not passes("phonon", proof["phonon"]):
        return None
    if "fine" in proof and proof["fine"] is None:
        return None
    return 1 + int("phonon" not in proof), int("fine" not in proof)


def continuation(log, script):
    if script:
        for u in sorted(log.proof):
            need = next_needed(log, u)
            if need is None or need[0] > log.a or need[1] > log.t:
                continue
            res = log.buy(u, "repair")
            if res["status"] == "matched" and log.buy(u, "phonon") == "passes-path":
                log.buy(u, "fine")
        return
    for u in sorted(log.proof):
        costs = next_needed(log, u)
        if costs is None:
            continue
        a, t = costs
        if log.a < a or log.t < t:
            continue
        if log.buy(u, "repair")["status"] != "matched":
            continue
        if not passes("phonon", log.buy(u, "phonon")):
            continue
        log.buy(u, "fine")


def campaign(arm, units, base, reader):
    if arm in ("fixed-repair", "field-repair"):
        log = Log([], reader)
        for u in sorted(units):
            if log.a < (3 if arm == "fixed-repair" else 2) or not log.t:
                break
            phase = log.buy(u, "phase")
            if arm == "fixed-repair":
                log.buy(u, "repair")
                log.buy(u, "phonon")
                log.buy(u, "fine")
                continue
            if phase != "matched":
                if (
                    phase != "sites-mismatch"
                    or log.a < 2
                    or log.buy(u, "repair")["status"] != "matched"
                ):
                    continue
            if log.buy(u, "phonon") == "passes-path":
                log.buy(u, "fine")
    else:
        log = Log(base[arm]["ledger"], reader)
        if arm != "one-level":
            continuation(log, arm == "script")
    return log.rows


ARMS = (
    "one-level",
    "fixed-repair",
    "recursive",
    "script",
    "field-repair",
    "field",
    "lookahead",
    "mf-ens",
    "maximin",
    "random",
    "greedy",
    "ucb",
    "epsilon-tail",
)


def replay(split, original):
    rows = read_table(ROSTER)
    arc = Archive(rows, split)
    reader = Reader(arc)
    campaigns = {}
    for g, policies in sorted(original.items()):
        units = [u for u, r in arc.rows.items() if r["group"] == g]
        output = {arm: campaign(arm, units, policies, reader) for arm in ARMS}
        if output["script"] != output["recursive"]:
            raise ValueError("Paid repair parity differs")
        campaigns[g] = output
    return campaigns


def scores(split, campaigns):
    rows = read_table(ROSTER)
    arc = Archive(rows, split)
    reader = Reader(arc)
    truth = {}
    for u in arc.rows:
        proof = {k: arc.observe(u, k) for k in ACTIONS}
        if proof["phase"] == "sites-mismatch":
            proof["repair"] = reader.ask(u, "repair")
        truth[u] = ready(proof)
    out = []
    by = []
    for group, policies in sorted(campaigns.items()):
        for arm, ledger in policies.items():
            log = Log(ledger, reader)
            for name in (arm, "repair-masked") if arm == "recursive" else [arm]:
                counts = Counter()
                for u, r in arc.rows.items():
                    if r["group"] != group:
                        continue
                    proof = log.proof[u]
                    decision = ready(proof, name == "repair-masked")
                    counts.update(
                        assigned=1,
                        issued=int(decision is not None),
                        correct=int(decision is not None and decision == truth[u]),
                        yes=int(decision is True and truth[u] is True),
                        no=int(decision is False and truth[u] is False),
                        false_admit=int(decision is True and truth[u] is False),
                        wrong_no=int(decision is False and truth[u] is True),
                        unverified=int(decision is not None and truth[u] is None),
                        missing=int(truth[u] is None),
                        abstained=int(decision is None),
                    )
                    out.append(
                        dict(
                            group=group,
                            phase=r["phase"],
                            id=u,
                            formula=r["formula"],
                            arm=name,
                            split=split,
                            before_repair=ready(proof, True),
                            after=decision,
                            reference=truth[u],
                            requested="repair" in proof,
                            witness=json.dumps(proof.get("repair"), sort_keys=True),
                            fine_K=proof.get("fine"),
                            aux=sum(x["aux"] for x in ledger if x["id"] == u),
                            terminal=sum(x["terminal"] for x in ledger if x["id"] == u),
                        )
                    )
                by.append(
                    dict(
                        group=group,
                        arm=name,
                        **counts,
                        aux=20 - log.a,
                        terminal=10 - log.t,
                    )
                )
    return out, by


def freeze():
    from study import acquire

    frozen()
    graph = json.loads((FIELD / "graph-predictions.json").read_bytes())
    training = json.loads((FIELD / "training.json").read_bytes())
    rows = read_table(ROSTER)
    totals = {}
    for split in ("development", "calibration"):
        base = acquire(rows, split, training, graph)
        replayed = replay(split, base)
        detail, counts = scores(split, replayed)
        totals[split] = counts
        table(DEST / (split + "-decisions.csv"), detail)
        table(DEST / (split + "-campaigns.csv"), counts)

    def key(n):
        d = [r for r in totals["development"] if r["arm"] == n]
        return (
            -sum(r["correct"] for r in d),
            sum(r["aux"] + r["terminal"] for r in d),
            n,
        )

    best = min(
        (
            n
            for n in ARMS
            if n not in ("one-level", "fixed-repair", "recursive", "script")
        ),
        key=key,
    )
    for name in ("experiment.py", "protocol.md"):
        save(
            DEST / "implementation" / name, (Path(__file__).parent / name).read_bytes()
        )
    record(
        DEST / "freeze.json",
        dict(
            base=digest(FIELD / "freeze.json"),
            challenger=best,
            protocol=digest(Path(__file__).with_name("protocol.md")),
            software=digest(Path(__file__)),
            primary="paid repair of previously unmatched sites; same gate, costs and risk",
            held_opened=False,
        ),
    )
    print("frozen repair challenger", best)


def held(stage):
    f = json.loads((DEST / "freeze.json").read_bytes())
    if (
        digest(Path(__file__)) != f["software"]
        or digest(Path(__file__).with_name("protocol.md")) != f["protocol"]
        or digest(FIELD / "freeze.json") != f["base"]
    ):
        raise ValueError("Repair freeze changed")
    frozen()
    if stage == "commit":
        base = json.loads((FIELD / "evaluation-commitments.json").read_bytes())
        c = replay("evaluation", base)
        record(DEST / "commitments.json", c)
        return
    c = json.loads((DEST / "commitments.json").read_bytes())
    units = [r for r in read_table(ROSTER) if r["split"] == "evaluation"]
    if stage == "native":
        old = []
        new = []
        proofs = {}
        for r in units:
            u = r["id"]
            ledger = c[r["group"]]["recursive"]
            proof = {s["action"]: s["value"] for s in ledger if s["id"] == u}
            proofs[u] = proof
            v = proof.get("repair", {}).get("status")
            t = 1 if v == "matched" else 0 if v else None
            args = (
                u,
                u,
                r["phase"] + "/geo_opt.cif",
                "admissible change of setting",
                "truth indicator",
                0.5,
            )
            old.append(measure(*args, (None, None)))
            new.append(measure(*args, (t, t)))
        ids = [
            ("frozen.repair", digest(DEST / "freeze.json")),
            ("paid.evidence", digest(DEST / "commitments.json")),
        ]
        child, binding = wave("repair-supplier", old, new, ids)
        old = []
        new = []
        for r in units:
            u = r["id"]
            proof = proofs[u]
            condition = (
                proof.get("phase") == "matched" or child[u] == "SATISFIED"
            ) and proof.get("phonon") == "passes-path"
            temp = proof.get("fine") if condition else None
            prior = proof.get("fine") if ready(proof, True) is not None else None
            args = (
                u,
                u,
                r["phase"] + "/Eliashberg.dat",
                "phase-qualified isotropic transition",
                "K",
                5,
            )
            old.append(measure(*args, (prior, prior)))
            new.append(measure(*args, (temp, temp)))
        decisions, parent = wave("repair-parent", old, new, [binding, *ids])
        record(
            DEST / "native-parent.json",
            dict(supplier=binding, parent=parent, decisions=decisions),
        )
        return
    native = json.loads((DEST / "native-parent.json").read_bytes())
    detail, total = scores("evaluation", c)
    for r in detail:
        if (
            r["arm"] == "recursive"
            and {True: "SATISFIED", False: "FALSIFIED", None: "UNEVALUABLE"}[r["after"]]
            != native["decisions"][r["id"]]
        ):
            raise ValueError(
                "Repaired parent differs from authenticated native decisions"
            )
    table(DEST / "decisions.csv", detail)
    table(DEST / "campaigns.csv", total)

    def arr(arm, k):
        return np.array([r[k] for r in total if r["arm"] == arm])

    record(
        DEST / "report.json",
        dict(
            arms={
                a: {
                    k: int(sum(arr(a, k)))
                    for k in total[0]
                    if k not in ("group", "arm")
                }
                for a in (*ARMS, "repair-masked")
            },
            contrasts={
                a: contrast(arr("recursive", "correct") - arr(a, "correct"))
                for a in ("one-level", "fixed-repair", "repair-masked", f["challenger"])
            },
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["freeze", "commit", "native", "score"])
    stage = p.parse_args().stage
    guard()
    if stage == "freeze":
        freeze()
    else:
        held(stage)
