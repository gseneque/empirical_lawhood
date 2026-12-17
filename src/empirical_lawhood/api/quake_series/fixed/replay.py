# SPDX-License-Identifier: MPL-2.0
"""Reconstruct original observations, including the parent on the same cold copy."""

from pathlib import Path

from empirical_lawhood.adapters.quake import exchange_controls
from empirical_lawhood.adapters.quake import relay_readout as relay
from empirical_lawhood.adapters.quake.exchange_readout import read_world
from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.api.quake_series import retention

from .design import LABEL, identity, require, validate


def reconstruct(path, parent, tags):
    cfg = read(path / "allocation.json")
    jobs = cfg["jobs"]
    require(
        tags == [j["tag"] for j in jobs[: len(tags)]], "noncontiguous closed worlds"
    )
    if cfg["study"] == "exchange":
        if len(tags) == len(jobs):
            return dict(exchange_controls.acquisition(path), **LABEL)
        return dict(
            **LABEL, rows=[r for j in jobs[: len(tags)] for r in read_world(path, j)]
        )
    q = cfg["qualification"]
    # Recreate the jobs with the available sealed parent. Do not mutate the signed config.
    require(
        relay.design(cfg["seed"], **dict(q, parent=str(parent))) == jobs,
        "swapped or changed parent",
    )
    frozen = [relay.history(parent, f"h{h}con")["people"] for h in (0, 1)]
    rows = []
    model = {}
    error = None
    for j in jobs[: len(tags)]:
        require(j["tag"] == "practice" or model, "test without an instrument")
        batch = relay.world(path, j, model, frozen, relay.seal(q["seals"]))
        rows.extend(batch)
        if j["tag"] == "practice":
            try:
                model = relay.method.fit([r["observations"] for r in batch])
            except ValueError as exc:
                error = str(exc)
    ids = [key for r in rows for key in r["ids"]]
    require(len(set(ids)) == len(ids), "duplicate question")
    return dict(**LABEL, rows=rows, model=model, fit_failure=error)


def manifest(path, tags):
    names = retention.snapshot(path, tags)
    for f in path.iterdir():
        if f.is_file() and (
            f.name
            in (
                "start.json",
                "finish.json",
                "recovery.json",
                "fit-failure.json",
                "current.json",
                "server-ended.json",
            )
            or f.suffix in (".gate", ".log", ".owner")
        ):
            names[f.name] = digest(f)
    if (path / "recovery.json").exists():
        for part in read(path / "recovery.json")["partial"]:
            names.update(part["files"])
    return names


def restore(path, info):
    require(path.resolve() == path, "redirected copy")
    marker = path / ("receipt-" + info["manifest"] + ".json")
    require(digest(marker) == info["receipt"], "wrong archive marker")
    m = read(marker)
    require(
        identity(m) == info["manifest"]
        and all(
            (path / f).resolve() == path / f
            and (path / f).resolve().is_relative_to(path)
            and digest(path / f) == h
            for f, h in m.items()
        ),
        "recovery bytes differ",
    )
    require(m == manifest(path, info["closed"]), "incomplete copy")
    return m


def from_copy(b, u, study, info, index):
    require(
        info["label"] == LABEL
        and info["founder"] == u["founder"]
        and info["study"] == study,
        "foreign evidence",
    )
    folder = Path(b["targets"][index]["path"]) / "series" / u["founder"]
    path = folder / study
    restore(path, info)
    parent = folder / "exchange"
    validate(path, b, u, study, parent)
    outcome = reconstruct(path, parent, info["closed"])
    require(info["readout"] == identity(outcome), "cold reconstruction changed")
    return outcome
