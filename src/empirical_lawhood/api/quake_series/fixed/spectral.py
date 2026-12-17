# SPDX-License-Identifier: MPL-2.0
"""Frozen external diagnostic. Bits describe the fitted probe at a chosen scale."""

from collections import Counter
from hashlib import sha256

import numpy as np

from .design import LABEL, identity, require

SEEDS = range(53, 70)
H = 32
SPECS = {
    "exchange": (["level", "letter", "expected", "common"], 2, ["lift", "yaw_access"]),
    "prefix": (
        ["level", "letter", "expected", "common", "check"],
        2,
        ["first", "load"],
    ),
    "drive": (["tie_parity", "supplied_class"], 1, ["later", "load"]),
    "access": (["selected_effort", "observed_class"], 1, ["Y2"]),
}


def fit(x, y, test, n, seed):
    x, y, test = [np.asarray(a, dtype=np.float64) for a in (x, y, test)]
    require(
        x.ndim == y.ndim == test.ndim == 2
        and 0 < len(x) == len(y)
        and 0 < n <= x.shape[1] == test.shape[1],
        "incompatible views",
    )
    require(
        np.isin(y, [0, 1]).all() and np.isfinite(x).all() and np.isfinite(test).all(),
        "incomplete view",
    )
    rng = np.random.Generator(np.random.PCG64(seed))
    w0 = rng.standard_normal((x.shape[1], H)) / np.sqrt(x.shape[1])
    bias = rng.standard_normal(H)

    def encode(a):
        z = a[:, :n] @ w0[:n] + bias
        return np.where(z >= 0, z, np.expm1(np.minimum(z, 0.0)))

    tr = encode(x)
    mu = tr.mean(0)
    sd = tr.std(0)
    scale = np.where(sd > 1e-10, sd, 1.0) * np.sqrt(H)
    z = (tr - mu) / scale
    v = (encode(test) - mu) / scale
    u, s, r = np.linalg.svd(z, full_matrices=False)
    center = y.mean(0)
    w = ((r.T * (s / (1 + s * s))) @ u.T) @ (y - center)
    sigma = np.linalg.svd(w, compute_uv=False)
    p = np.clip(v @ w + center, 0, 1)
    other = np.linalg.solve(z.T @ z + np.eye(H), z.T @ (y - center))
    require(
        np.allclose(w, other, atol=1e-10, rtol=0)
        and np.allclose(p, np.clip(v @ other + center, 0, 1), atol=1e-10, rtol=0),
        "direct ridge check",
    )
    bits = {}
    for eta in (0.25, 1, 4):
        bits[str(eta)] = float(np.log2(1 + eta * sigma**2).sum() / 2)
        sign, det = np.linalg.slogdet(np.eye(y.shape[1]) + eta * (other.T @ other))
        require(
            sign == 1 and abs(bits[str(eta)] - det / (2 * np.log(2))) < 1e-10,
            "determinant check",
        )
    model = dict(
        seed=seed,
        width=H,
        active=n,
        matrix=w0.tolist(),
        bias=bias.tolist(),
        means=mu.tolist(),
        norm=scale.tolist(),
        intercept=center.tolist(),
        weights=w.tolist(),
        weight_sha256=sha256(w.astype("<f8").tobytes()).hexdigest(),
        singular=sigma.tolist(),
        eta=bits,
        bits=bits["1"],
    )
    return model, p


def code(x):
    require(x in (0, 1, None), "not a binary feature")
    return 0 if x is None else 2 * int(x) - 1


def membership(task, r):
    train = r["batch"] == 1
    stage = r["study"]
    a = r.get("arm")
    if task == "exchange":
        return stage == "exchange" or (not train and a != "practice")
    if stage != "relay":
        return False
    if task == "prefix":
        return a == "S"
    if not train:
        return a != "practice"
    return a == ("practice" if task == "access" else "S")


def sample(task, r):
    fields = (
        "batch",
        "founder",
        "side",
        "block",
        "key",
        "study",
        "arm",
        "phase",
        "tag",
        "slot",
        "ids",
        "body",
        "loss",
    )
    out = {k: r.get(k) for k in fields}
    out.update(x=None, y=None, reason=r.get("missing"))
    if "missing" in r:
        return out
    d = r["decision"]
    if task in ("prefix", "exchange"):
        letter = d["letter"]
        bits = [
            d["level"],
            None if letter is None else "qx".index(letter),
            d["expected"],
            d["common"],
        ]
        y = [int(r["lift"]), r["y"]]
        if task == "prefix":
            bits.append(r["check"])
            y = [r["first"], r["second"]]
        # No-contact rows retain their empty route stamp. The original choice
        # and issue times are checked directly against events before this fit.
        route = r["route_ns"]
        if route is None:
            require(
                not r["contact"]
                and not r["lift"]
                and not r["powered"]
                and r["reset_ns"] < r["comparison_ns"] < r["power_ns"],
                "unverified route loss",
            )
        else:
            require(r["comparison_ns"] < route, "late comparison")
        if r["study"] == "relay":
            require(
                max(r["comparison_ns"], r["power_ns"] if route is None else route)
                < r["probe"].get("commit", r["consult_ns"]),
                "future prefix",
            )
    elif task == "drive":
        bits = [d["tie"] % 2, r["supplied"]]
        y = [r["later"], r["second"]]
    elif task == "access":
        bits = [{2: 0, 4: 1}[r["choice"]["drive"]], r["class1"]]
        y = [r["Y2"]]
    else:
        raise ValueError("unknown fit")
    if task in ("drive", "access"):
        require(
            r["opened"]
            < r["consult_ns"]
            < r["drive"].get("commit", r["consult_ns"] + 1),
            "late selection",
        )
        if not r["model_available"]:
            out["reason"] = "unavailable instrument"
    if None in y:
        out["reason"] = "unknown joint outcome"
    out.update(
        x=list(map(code, bits)),
        y=y,
        absent=[k for k, x in zip(SPECS[task][0], bits, strict=True) if x is None],
    )
    if r.get("arm") in ("S′", "M′"):
        out["relation"] = "preserved" if r["first"] == r["later"] else "switched"
    return out


def groups(rows):
    result = {"all": []}
    for k, x in enumerate(rows):
        group = x["arm"] or "exchange/" + x["phase"]
        labels = [group]
        if x["study"] == "exchange":
            labels.append("exchange")
        if "relation" in x:
            labels.append(group + "/" + x["relation"])
        for label in ["all", *labels]:
            result.setdefault(label, []).append(k)
    return result


def summary(seq, loss, ids, low, high):
    # Empty rows have no loss. Bounds always retain their place in the assigned group.
    full = {}
    for i in ids:
        full.setdefault(seq[i]["founder"], []).append(i)
    values = {}
    bound = []
    n = 0
    for f, indices in full.items():
        a = loss[indices]
        ok = np.all(np.isfinite(a), axis=1)
        if ok.any():
            values[f] = a[ok].mean(0).tolist()
        n += int(ok.sum())
        bound.append([np.where(ok[:, None], a, side).mean(0) for side in (low, high)])
    return dict(
        n=n,
        assigned=len(ids),
        founders=len(values),
        missing_founders=sorted(set(full) - set(values)),
        paired=values,
        mean=np.mean(list(values.values()), 0).tolist() if values else None,
        bounds=np.mean(bound, 0).tolist() if bound else None,
    )


def counts(rows, targets):
    groups = {}
    for field in (
        "batch",
        "side",
        "block",
        "founder",
        "study",
        "arm",
        "reason",
        "loss",
    ):
        groups[field] = dict(Counter(str(x[field]) for x in rows))
    groups.update(
        {
            key: dict(
                Counter(
                    str(x["y"][j]) if x["y"] is not None else "missing" for x in rows
                )
            )
            for j, key in enumerate(targets)
        }
    )
    return groups


def run(task, records):
    names, split, targets = SPECS[task]
    cases = [sample(task, r) for r in records if membership(task, r)]
    all_train = [r for r in cases if r["batch"] == 1]
    test = [r for r in cases if r["batch"] == 2]
    train = [r for r in all_train if r["reason"] is None]
    ix = [i for i, r in enumerate(test) if r["reason"] is None]
    require(
        len({r["key"] for r in cases}) == len(cases)
        and not {r["founder"] for r in all_train}.intersection(
            r["founder"] for r in test
        ),
        "reused row or founder",
    )
    require(
        (len(all_train), len(test))
        == dict(
            exchange=(1408, 2368), prefix=(64, 64), drive=(64, 960), access=(128, 960)
        )[task],
        "missing assignment",
    )
    result = dict(
        label=LABEL,
        features=names,
        targets=targets,
        reduced=split,
        train=all_train,
        test=test,
        counts=[counts(s, targets) for s in (all_train, test)],
        draws=[],
        excluded=[r["key"] for r in cases if r["reason"]],
        missing_training_founders=sorted(
            {r["founder"] for r in all_train} - {r["founder"] for r in train}
        ),
    )
    subs = groups(test)
    if not train:
        empty = np.full((len(test), len(targets)), np.nan)
        return dict(
            result,
            unavailable="no complete training row",
            loss=summary(test, empty, range(len(test)), 0, 1),
            gain=summary(test, empty, range(len(test)), -1, 1),
        )
    x = np.array([r["x"] for r in train])
    y = np.array([r["y"] for r in train], float)
    tx = np.array([test[i]["x"] for i in ix]).reshape(len(ix), len(names))
    ty = np.array([test[i]["y"] for i in ix], float).reshape(len(ix), len(targets))
    result.update(
        training_digest=identity(train),
        training_rate=y.mean(0).tolist(),
        constant=(np.ptp(y, axis=0) == 0).tolist(),
        half_prior=0.25,
    )
    result["evaluated"] = ix

    def expand(v):
        full = np.full((len(test), len(targets)), np.nan)
        full[ix] = v
        return full

    base = expand((ty - y.mean(0)) ** 2)
    result["prior"] = {g: summary(test, base, v, 0, 1) for g, v in subs.items()}
    support = {}
    for key, n in [("reduced", split), ("full", len(names))]:
        patterns = set(map(tuple, x[:, :n]))
        support[key] = [i for i in ix if tuple(test[i]["x"][:n]) in patterns]
    result["exact_support"] = support
    for seed in SEEDS:
        item = dict(seed=seed)
        val = {}
        for key, n in [("reduced", split), ("full", len(names))]:
            model, pred = fit(x, y, tx, n, seed)
            loss = (pred - ty) ** 2
            val[key] = expand(loss)
            item[key] = dict(
                model=model,
                model_digest=identity(model),
                predictions=pred.tolist(),
                loss=loss.tolist(),
            )
        val["gain"] = val["reduced"] - val["full"]
        results = {}
        for g, indices in subs.items():
            results[g] = {}
            for key, v in val.items():
                L = -1 if key == "gain" else 0
                allowed = set(support["full" if key == "gain" else key])
                stats = summary(test, v, indices, L, 1)
                stats["supported"] = summary(
                    test, v, [i for i in indices if i in allowed], L, 1
                )
                results[g][key] = stats
        item["groups"] = results
        result["draws"].append(item)
    return result
