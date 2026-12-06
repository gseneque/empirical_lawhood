# SPDX-License-Identifier: MPL-2.0
"""Fit on development, freeze, purchase evidence, commit native decisions, then score."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import json
import platform
from time import monotonic, process_time

import numpy as np
from scipy.stats import beta

from field_source import Archive
from empirical_lawhood.domains.materials.superconductivity.search_conditions import ACTIONS, GATE, passes
from native import measure, wave
from features import features
from empirical_lawhood.domains.materials.superconductivity.search_policies import ARMS, Predictor, run_group
from sources import RUN, revision, digest, guard, read_table, record, save, table

FIELD = RUN / "field"
HERE = Path(__file__).resolve().parent
ROSTER = RUN / "census/cerqueira-qa.csv"
CHALLENGERS = (
    "field",
    "lookahead",
    "mf-ens",
    "maximin",
    "random",
    "greedy",
    "ucb",
    "epsilon-tail",
)


def identity():
    from importlib.metadata import version
    import sys

    sys.path.insert(0, str(RUN / "runtime/bo-site"))

    return dict(
        source={
            p.name: digest(p)
            for p in sorted(HERE.iterdir())
            if p.suffix in (".py", ".md")
            and p.name
            not in ("results.py", "historical.py", "structures.py", "bercx.py")
        },
        scientific_protocol=digest(HERE / "protocol.md"),
        roster=digest(ROSTER),
        availability=digest(RUN / "census/receiver-availability.csv"),
        inputs={
            p.name: digest(p) for p in sorted((RUN / "sources").glob("*-lock.json"))
        },
        member_locks={
            p.name: digest(p) for p in sorted((RUN / "census").glob("*members*.csv"))
        },
        rc3=revision(),
        python=platform.python_version(),
        versions={
            n: version(n) for n in ("numpy", "scipy", "spglib", "gemmi", "torch")
        },
    )


def train(rows):
    a = Archive(rows, "development")
    trainset = []
    for u, r in a.rows.items():
        obs = [a.observe(u, k) for k in ACTIONS]
        label = [int(passes(k, v)) for k, v in zip(ACTIONS, obs, strict=True)]
        positive = all(label) and Decimal(obs[-1]) > GATE
        trainset.append(
            dict(
                id=u,
                group=r["group"],
                x=features(r["formula"], r["sites"]).tolist(),
                y=label + [int(positive)],
                kelvin=obs[-1] if all(label) else None,
            )
        )
    return trainset


def verdict(proof, *, masked=False):
    if masked or not all(k in proof and passes(k, proof[k]) for k in ACTIONS):
        return None
    return Decimal(proof["fine"]) > GATE


def decisions(result):
    evidence = defaultdict(dict)
    for a in result["ledger"]:
        evidence[a["id"]][a["action"]] = a["value"]
    return {
        u: verdict(v, masked=u in result["unreturned"]) for u, v in evidence.items()
    }, evidence


def acquire(rows, split, training, graph):
    model = Predictor(training)
    archive = Archive(rows, split)
    by = defaultdict(list)
    for r in archive.rows.values():
        by[r["group"]].append(r)
    campaigns = {}
    for group, units in sorted(by.items()):
        x = {r["id"]: features(r["formula"], r["sites"]) for r in units}
        rates = model.rates(x, group)
        for uid in x:
            p = graph[uid]
            rates[uid] = np.r_[
                (rates[uid][:3] + np.asarray(p[:3])) / 2, rates[uid][3], p[3], p[4]
            ]
        res = {k: run_group(k, x, rates, archive.observe) for k in ARMS}
        for key in ("ledger", "unreturned", "nominations"):
            if res["recursive"][key] != res["script"][key]:
                raise ValueError(f"Ordinary script differs on {group} {key}")
        campaigns[group] = res
    return campaigns


def cell(r, truth, call, nom):
    return dict(
        id=r["id"],
        phase=r["phase"],
        group=r["group"],
        split=r["split"],
        batch=r["batch"],
        formula=r["formula"],
        initial="unresolved",
        after=call,
        reference=truth,
        nominated=nom,
        downstream_reference=None,
        downstream_verified_hits=0,
    )


def policy_scores(rows, split, runs):
    a = Archive(rows, split)
    ref = {u: a.reference(u) for u in a.rows}
    rows_out = []
    totals = []
    for group, policies in runs.items():
        units = [r for r in a.rows.values() if r["group"] == group]
        for arm, res in policies.items():
            calls, evidence = decisions(res)
            for variant in [arm, "masked"] if arm == "recursive" else [arm]:
                counts = Counter()
                for r in units:
                    uid = r["id"]
                    yes = calls.get(uid)
                    last = None
                    if variant == "masked":
                        last = next(
                            (
                                step["action"]
                                for step in reversed(res["ledger"])
                                if step["id"] == uid
                                and step["action"] in ("phase", "phonon")
                            ),
                            None,
                        )
                        retained = {k: v for k, v in evidence[uid].items() if k != last}
                        yes = verdict(retained)
                    truth = ref[uid]
                    nom = uid in res["nominations"] and yes is True
                    counts.update(
                        assigned=1,
                        issued=int(yes is not None),
                        correct=int(yes is not None and yes == truth),
                        verified_yes=int(yes is True and truth is True),
                        verified_no=int(yes is False and truth is False),
                        false_admit=int(yes is True and truth is False),
                        wrong_no=int(yes is False and truth is True),
                        abstained=int(yes is None),
                        missing=int(truth is None),
                        issued_unknown=int(yes is not None and truth is None),
                        known_yes=int(truth is True),
                        known_no=int(truth is False),
                        nominations=int(nom),
                    )
                    rows_out.append(
                        dict(
                            policy=variant,
                            masked_observation=last,
                            **cell(r, truth, yes, nom),
                            phase_check=evidence[uid].get("phase", "unbought"),
                            stability=evidence[uid].get("phonon", "unbought"),
                            fine_read="fine" in evidence[uid],
                            fine_K=evidence[uid].get("fine"),
                            terminal_reads=sum(
                                q["terminal"] for q in res["ledger"] if q["id"] == uid
                            ),
                            auxiliary_reads=sum(
                                q["aux"] for q in res["ledger"] if q["id"] == uid
                            ),
                            reason=(
                                "valid gate"
                                if yes is not None
                                else "child masked"
                                if variant == "masked" and calls.get(uid) is not None
                                else "return budget exhausted"
                                if uid in res["unreturned"]
                                else next(
                                    (
                                        str(evidence[uid][k])
                                        if evidence[uid][k] is not None
                                        else "missing numeric fine return"
                                        for k in ACTIONS
                                        if k in evidence[uid]
                                        and not passes(k, evidence[uid][k])
                                    ),
                                    "incomplete or unpurchased panel",
                                )
                            ),
                        )
                    )
                totals.append(
                    dict(
                        group=group,
                        policy=variant,
                        **counts,
                        aux=res["aux"],
                        terminal=res["terminal"],
                        cpu_s=res["cpu_s"],
                        wall_s=res["wall_s"],
                    )
                )
    return rows_out, totals


def bygroup(scores, arm, key):
    return np.asarray(
        [
            int(r[key])
            for r in sorted(scores, key=lambda x: x["group"])
            if r["policy"] == arm
        ]
    )


def contrast(values):
    v = np.asarray(values, float)
    n = len(v)
    rng = np.random.default_rng(4405)
    b = v[rng.integers(n, size=(10000, n))].mean(axis=1)
    leave = (v.sum() - v) / (n - 1) if n > 1 else v
    return dict(
        n=n,
        mean=float(v.mean()),
        simultaneous_lower=float(np.quantile(b, 0.025)),
        interval95=np.quantile(b, [0.025, 0.975]).tolist(),
        leave_one_out=[float(leave.min()), float(leave.max())],
    )


def bound(issued, unknown, wrong):
    verified = issued - unknown
    return dict(
        verification=verified / issued if issued else None,
        selective_error=wrong / verified if verified else None,
        extreme_error=[wrong / issued, (wrong + unknown) / issued]
        if issued
        else [None, None],
    )


def freeze():
    if (FIELD / "freeze.json").exists():
        frozen()
        return
    rows = read_table(ROSTER)
    start = monotonic()
    cpu = process_time()
    for p in HERE.iterdir():
        if p.suffix in (".py", ".md"):
            save(FIELD / "implementation" / p.name, p.read_bytes())
    save(
        FIELD / "implementation/original-plan.md",
        (HERE / "protocol.md").read_bytes(),
    )
    training = train(rows)
    record(FIELD / "training.json", training)
    from composition_model import fit_predictions
    from empirical_lawhood.methods.multifidelity_batch import binary_control

    graph = fit_predictions(rows, training)
    record(FIELD / "graph-predictions.json", graph)
    scores = {}
    for split in ("development", "calibration"):
        runs = acquire(rows, split, training, graph)
        detail, total = policy_scores(rows, split, runs)
        table(FIELD / (split + "-decisions.csv"), detail)
        table(FIELD / (split + "-campaigns.csv"), total)
        scores[split] = total
    best = min(
        CHALLENGERS,
        key=lambda arm: (
            -bygroup(scores["development"], arm, "correct").sum(),
            bygroup(scores["development"], arm, "aux").sum()
            + bygroup(scores["development"], arm, "terminal").sum(),
            arm,
        ),
    )
    n = len({r["group"] for r in rows if r["split"] == "evaluation"})
    precision = {}
    for arm in ("one-level", best):
        v = bygroup(scores["development"], "recursive", "correct") - bygroup(
            scores["development"], arm, "correct"
        )
        precision[arm] = dict(
            development_groups=len(v),
            held_groups=n,
            mean=float(v.mean()),
            projected_se=float(v.std(ddof=1) / np.sqrt(n)),
        )
    record(
        FIELD / "freeze.json",
        dict(
            binding=identity(),
            training=digest(FIELD / "training.json"),
            graph=digest(FIELD / "graph-predictions.json"),
            binary_control=binary_control(),
            challenger=best,
            development=digest(FIELD / "development-campaigns.csv"),
            calibration=digest(FIELD / "calibration-campaigns.csv"),
            precision=precision,
            terminal=10,
            auxiliary=20,
            gate="strictly greater than 5 K",
            proposed_margin=1,
            maximum_finite_roster_wrong=0,
            allowed_campaign_error=0.05,
            confidence=0.95,
            clock="archive replay; nominations precede score",
            fit_and_selection_cpu_s=process_time() - cpu,
            fit_and_selection_wall_s=monotonic() - start,
        ),
    )
    print("frozen", best, precision, flush=True)


def frozen():
    freeze = json.loads((FIELD / "freeze.json").read_bytes())
    if (
        freeze["binding"] != identity()
        or freeze["training"] != digest(FIELD / "training.json")
        or freeze["graph"] != digest(FIELD / "graph-predictions.json")
    ):
        raise ValueError("Frozen implementation, inputs or training changed")
    return freeze


def commit():
    frozen()
    if (FIELD / "evaluation-commitments.json").exists():
        return
    rows = read_table(ROSTER)
    training = json.loads((FIELD / "training.json").read_bytes())
    runs = acquire(
        rows,
        "evaluation",
        training,
        json.loads((FIELD / "graph-predictions.json").read_bytes()),
    )
    record(FIELD / "evaluation-commitments.json", runs)
    print("committed", len(runs), "evaluation campaigns", flush=True)


def native_parent():
    frozen()
    rows = [r for r in read_table(ROSTER) if r["split"] == "evaluation"]
    runs = json.loads((FIELD / "evaluation-commitments.json").read_bytes())
    sources = [
        ("frozen.protocol", digest(FIELD / "freeze.json")),
        ("committed.actions", digest(FIELD / "evaluation-commitments.json")),
    ]
    before = []
    after = []
    panels = {}
    for arm in ("recursive", "one-level"):
        for group, policies in runs.items():
            _, evidence = decisions(policies[arm])
            for row in rows:
                if row["group"] != group:
                    continue
                uid = row["id"]
                key = arm + "." + uid
                v = evidence.get(uid, {})
                panels[key] = (row, v)
                for action in ("phase", "phonon"):
                    n = int(passes(action, v[action])) if action in v else None
                    args = (
                        key + "." + action,
                        uid,
                        row["phase"] + "/" + action,
                        "archived " + action + " admissible",
                        "truth indicator",
                        0.5,
                    )
                    before.append(measure(*args, (None, None)))
                    after.append(measure(*args, (n, n)))
    child, binding = wave("cerqueira-suppliers", before, after, sources)
    before = []
    after = []
    for key, (row, v) in panels.items():
        ok = all(child[key + "." + a] == "SATISFIED" for a in ("phase", "phonon"))
        returned = v.get("fine") if ok else None
        args = (
            key,
            row["id"],
            row["phase"] + "/Eliashberg.dat; mu*=0.100",
            "phase-qualified isotropic transition",
            "K",
            5,
        )
        before.append(measure(*args, (None, None)))
        after.append(measure(*args, (returned, returned)))
    parent, receipt = wave("cerqueira-parent", before, after, [binding, *sources])
    compare = {True: "SATISFIED", False: "FALSIFIED", None: "UNEVALUABLE"}
    for k, (r, v) in panels.items():
        if parent[k] != compare[verdict(v)]:
            raise ValueError("Received native parent differs from acquired evidence")
    record(
        FIELD / "native-parent.json",
        dict(supplier=binding, parent=receipt, decisions=parent),
    )


def score():
    fr = frozen()
    rows = read_table(ROSTER)
    runs = json.loads((FIELD / "evaluation-commitments.json").read_bytes())
    native = json.loads((FIELD / "native-parent.json").read_bytes())
    detail, total = policy_scores(rows, "evaluation", runs)
    for r in detail:
        if r["policy"] in ("one-level", "recursive"):
            expected = native["decisions"][r["policy"] + "." + r["id"]]
            if {None: "UNEVALUABLE", True: "SATISFIED", False: "FALSIFIED"}[
                r["after"]
            ] != expected:
                raise ValueError("Score differs from authenticated parent")
    table(FIELD / "evaluation-decisions.csv", detail)
    table(FIELD / "evaluation-campaigns.csv", total)
    counts = {}
    for name in (*ARMS, "masked"):
        c = {
            k: sum(r[k] for r in total if r["policy"] == name)
            for k in total[0]
            if k not in ("group", "policy")
        }
        n = sum(r["issued"] > r["issued_unknown"] for r in total if r["policy"] == name)
        e = sum(
            r["false_admit"] + r["wrong_no"] > 0 for r in total if r["policy"] == name
        )
        upper = float(beta.ppf(0.95, 1 + e, n - e)) if n > e else 1.0
        counts[name] = dict(
            **c,
            coverage=c["issued"] / c["assigned"],
            **bound(c["issued"], c["issued_unknown"], c["false_admit"] + c["wrong_no"]),
            answer_bearing_groups=n,
            wrong_campaign_upper=upper,
            qualified_general_error=upper <= 0.05,
        )
    contrasts = {
        name: contrast(
            bygroup(total, "recursive", "correct") - bygroup(total, name, "correct")
        )
        for name in ("one-level", fr["challenger"], "script", "masked", "rebuild")
    }
    record(
        FIELD / "report.json",
        dict(
            arms=counts,
            contrasts=contrasts,
            challenger=fr["challenger"],
            primary="correct yes and no",
            downstream="no anisotropic source in the Cerqueira release",
        ),
    )
    print({n: (x["correct"], x["issued"]) for n, x in counts.items()})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["freeze", "commit", "native", "score"])
    opt = p.parse_args()
    guard()
    {"freeze": freeze, "commit": commit, "native": native_parent, "score": score}[
        opt.stage
    ]()
