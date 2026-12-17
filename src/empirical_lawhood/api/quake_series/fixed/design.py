# SPDX-License-Identifier: MPL-2.0
"""Prospective local issue. No production grants or independent signatures."""

import hashlib
import itertools
import random
import time
from pathlib import Path

from empirical_lawhood.adapters.quake.exchange_design import lineage
from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.api.inquiry_guard import (
    canonical,
    identity,
    persist,
    require_signatures,
)

LABEL = dict(
    scope="AUTHOR_OPERATED_REPLICATION",
    production=False,
    independent_custody=False,
    non_promotable=True,
)
VERSION = "el.author.e19d.fixed.v1"
GIB = 1 << 30
BUDGET = dict(
    live=57600, originals=4 * GIB, local=8987222672, archive=8944269394, paid=0
)
STUDIES = ("exchange", "relay")
CELLS = list(itertools.product(range(2), range(4)))
FILES = ("issue", "launch", "close")


def require(ok, error):
    if not ok:
        raise ValueError(error)


def draw(master, role, index):
    return int(identity([VERSION, master, role, index])[:15], 16)


def roster(master, excluded, base_port):
    """Seeds from disjoint SHA-256 streams. The E21 side is the first design draw."""
    used = set(excluded)
    result = []
    pos = 0
    for batch in (1, 2):
        cells = CELLS.copy()
        random.Random(draw(master, "order", batch)).shuffle(cells)
        for side, block in cells:
            i = len(result)
            row = dict(
                index=i,
                batch=batch,
                founder=identity([VERSION, master, "founder", i])[:16],
                side=side,
                block=block,
                skipped=[],
                ports={},
            )
            for j, study in enumerate(STUDIES):
                while True:
                    seed = draw(master, study, pos)
                    pos += 1
                    if seed not in used and (
                        study != "exchange" or lineage(seed)[0]["side"] == side
                    ):
                        break
                    row["skipped"].append([study, seed])
                used.add(seed)
                row[study] = seed
                row["ports"][study] = base_port + 16 * i + 8 * j
            result.append(row)
    return result


def indices(seed):
    import numpy as np

    r = np.random.Generator(np.random.PCG64(seed))
    # Each pair of entries spans the same cell in the two batches, in canonical order.
    return (
        (r.integers(0, 2, (20000, 8, 2)) * 8 + np.arange(8)[None, :, None])
        .reshape(-1, 16)
        .astype("<i8")
    )


def summary_stream(master):
    seed = draw(master, "paired", 0)
    return dict(
        seed=seed,
        diagnostics=draw(master, "diagnostics", 0),
        indices=hashlib.sha256(indices(seed).tobytes()).hexdigest(),
        generator="PCG64",
        quantiles="linear",
    )


def verify_roster(b):
    require(
        b["label"] == LABEL and b["version"] == VERSION and b["budget"] == BUDGET,
        "wrong authority or budget",
    )
    require(
        identity(b["master"]) == b["stream_commitment"]
        and b["analysis"] == summary_stream(b["master"]),
        "stream altered",
    )
    require(
        b["units"] == roster(b["master"], b["excluded"], b["base_port"]),
        "roster changed",
    )
    units = b["units"]
    require(
        len({u["founder"] for u in units}) == 16
        and len({u[s] for u in units for s in STUDIES}) == 32,
        "reused unit",
    )
    require(1024 <= b["base_port"] < 65000, "unsafe port")
    for k in (1, 2):
        require(
            sorted((u["side"], u["block"]) for u in units if u["batch"] == k) == CELLS,
            "bad allocation",
        )


def roles(kind):
    require(kind in FILES, "unrecognised local signature")
    return ("authority", "operator") if kind == "issue" else ("operator",)


def sign(root, auth, name, value):
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    p = root / "ledger"
    require(read(auth / "profile.json") == read(p / "public.json"), "profile changed")
    now = int(time.time())
    # The signature is a local record. Bound the live authorization window separately.
    permit = dict(
        start=now, until=now + 7 * 86400, scope=VERSION + "." + name, binding=value
    )
    doc = dict(permit=permit, signatures={})
    for role in roles(name):
        key = load_pem_private_key((auth / (role + ".key")).read_bytes(), password=None)
        doc["signatures"][role] = key.sign(canonical(permit)).hex()
    verify_document(doc, name, read(p / "public.json"))
    persist(p / (name + ".json"), doc)


def verify_document(doc, kind, profile, *, historical=False):
    require(
        profile["independent_custody"] is False
        and profile["production_grant"] is False,
        "not a local author profile",
    )
    return require_signatures(
        doc,
        profile["roles"],
        roles(kind),
        VERSION + "." + kind,
        now=doc["permit"]["start"] if historical else None,
    )


def files(directory):
    return {
        str(f.relative_to(directory)): digest(f)
        for f in sorted(directory.rglob("*"))
        if f.is_file() and "__pycache__" not in f.parts
    }


def issue(root, *, historical=False, launched=True):
    p = root / "ledger"
    prof = read(p / "public.json")
    b = verify_document(read(p / "issue.json"), "issue", prof, historical=historical)
    verify_roster(b)
    require(
        b["root"] == str(root.resolve())
        and b["inputs"] == {k: digest(p / k) for k in b["inputs"]},
        "wrong study or changed inputs",
    )
    require(b["operator"] == files(Path(__file__).resolve().parent), "operator changed")
    if launched:
        launch = verify_document(
            read(p / "launch.json"), "launch", prof, historical=historical
        )
        require(
            launch
            == dict(
                label=LABEL,
                issue=identity(b),
                checks=digest(p / "preflight.json"),
                approved=True,
            ),
            "unverified launch",
        )
    return b


def stage_path(root, u, study):
    return root / "series" / u["founder"] / study


def schedule(u, study, parent=None):
    from empirical_lawhood.adapters.quake.exchange_controls import inherited

    if study == "exchange":
        return dict(purpose="relay-acquisition"), [
            j for j in lineage(u[study]) if not j["tag"].startswith("held")
        ]
    from empirical_lawhood.adapters.quake.relay_design import design

    q = dict(
        parent=str(parent),
        seals=inherited(parent),
        side=u["side"],
        prefix_block=u["block"],
        practice_access="scheduled",
    )
    return q, design(u[study], **q)


def allocation(b, u, study, parent=None):
    """The E22 schedule is a function of the roster and six E21 seals only."""
    root = Path(b["root"])
    if study == "relay" and parent is None:
        parent = stage_path(root, u, "exchange")
    q, jobs = schedule(u, study, parent)
    if study == "relay":
        require(
            len(q["seals"]) == 6
            and not set(q["seals"].values()).intersection(b["excluded_seals"]),
            "reused parent",
        )
        q["parent"] = str(stage_path(root, u, "exchange"))
    source = b["release"][study]
    binding = read(Path(source["path"]) / "binding.json")
    require(
        source["binding"] == digest(Path(source["path"]) / "binding.json")
        and binding["study"] == study,
        "unbound source",
    )
    require(
        len(jobs) == 6
        and all(j["side"] == u["side"] for j in jobs)
        and sum(len(j["slots"]) for j in jobs) == (176 if study == "exchange" else 136),
        "wrong jobs",
    )
    return dict(
        **LABEL,
        mode="author",
        study=study,
        qualification=q,
        jobs=jobs,
        seed=u[study],
        floor=4 * GIB,
        native=binding["native"],
        native_sha=binding["manifest"],
        head=binding["head"],
        port=u["ports"][study],
        prefix="follow",
        id=identity([u["founder"], study])[:8],
        founder=u["founder"],
        protocol=identity(b),
        source={
            k: v
            for k, v in binding["files"].items()
            if k.startswith("src/empirical_lawhood/") and k.endswith(".py")
        },
    )


def validate(root, b, u, study, parent=None):
    cfg = read(root / "allocation.json")
    require(
        cfg == allocation(b, u, study, parent),
        "assignment or inherited histories changed",
    )
    stage = read(root / "stage.json")
    require(
        stage["allocation"] == digest(root / "allocation.json")
        and stage["binding"] == b["release"][study]["binding"]
        and stage["release"] == b["release"][study]["path"]
        and stage["label"] == LABEL
        and stage["admission"] is None
        and stage["launcher"] == digest(root / "launch")
        and not (root / "admission.json").exists(),
        "foreign or modified stage",
    )
    return cfg
