# SPDX-License-Identifier: MPL-2.0
"""Acquire one issued stage and authenticate the preceding freeze before held entry."""

from contextlib import contextmanager
import fcntl
from hashlib import sha256
from importlib import import_module

from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from empirical_lawhood.science.records.decoding import decode_canonical_bytes


@contextmanager
def _exclusive(products):
    root = products.plane.root.verify(for_write=True)
    # flock works on the existing directory inode, including after process death.
    import os

    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def typed_episode(products, path, kind, acquire, access):
    if products.exists(path):
        payload = products.bytes(path)
        return decode_canonical_bytes(payload, kind, maximum_bytes=None)
    episode = acquire()
    data = episode.canonical_bytes()
    products.publish_bytes(path, data, episode.SCHEMA, access=access)
    return episode


def operate(products, issue, operation, reserve_decisions=None):
    with _exclusive(products):
        retained = products.study in ("p3a10", "p3a11", "sci01")
        if retained:
            if operation != "reduce":
                raise ValueError("a retained analysis requires reduce")
            if products.study == "sci01":
                from .sci01 import run
            else:
                from .retained import run

            return run(products)
        if operation == "reduce" or (
            operation == "qualify" and products.study != "pybamm-v8"
        ):
            raise ValueError("operation does not belong to this native study")
        module = import_module(
            "empirical_lawhood.api.historical_response."
            + {"rf7": "rf7", "pybamm-v8": "battery", "ra5": "ra5", "x5": "x5"}[
                products.study
            ]
        )
        issue_digest = sha256(products.bytes("issue.json")).hexdigest()
        if operation == "acquire":
            if products.study != "pybamm-v8":
                raise ValueError(
                    "separate primary acquisition is available for the battery reserve review"
                )
            freeze = products.read("freeze")
            if not freeze["qualified"] or freeze["issue_sha256"] != issue_digest:
                raise ValueError("battery acquisition requires this issue's freeze")
            _, index = module.acquire_primary(products, issue["design"], freeze)
            return {
                "stage": "primary-acquisition",
                "episodes": len(index["census"]),
                "technical_failure_receipts": [
                    r
                    for r in index["census"]
                    if r["disposition"] == "TECHNICAL_OBSERVATION_FAILURE"
                ],
                "primary_index_sha256": sha256(
                    products.bytes("evaluation/primary-index.json")
                ).hexdigest(),
            }
        stage = {"qualify": "qualification", "develop": "freeze", "evaluate": "result"}[
            operation
        ]
        access = (
            OutcomeAccess.EVALUATION_REVEALED
            if operation == "evaluate"
            else OutcomeAccess.DEVELOPMENT_VISIBLE
        )
        if products.exists(stage + ".json"):
            saved = products.read(stage)
            if saved["issue_sha256"] != issue_digest:
                raise ValueError("completed stage belongs to another issue")
            return {
                "stage": stage,
                "sha256": sha256(products.bytes(stage + ".json")).hexdigest(),
            }
        design = issue["design"]
        parent = {}
        if operation == "qualify":
            result = module.qualify(products, design)
        elif operation == "develop":
            if products.study == "pybamm-v8":
                qualification = products.read("qualification")
                if (
                    not qualification["qualified"]
                    or qualification["issue_sha256"] != issue_digest
                ):
                    raise ValueError("battery qualification did not open development")
                parent["qualification_sha256"] = sha256(
                    products.bytes("qualification.json")
                ).hexdigest()
            result = module.develop(products, design)
        else:
            freeze = products.read("freeze")
            if freeze["issue_sha256"] != issue_digest or not freeze["qualified"]:
                raise ValueError(
                    "development did not qualify this issue for held acquisition"
                )
            parent["freeze_sha256"] = sha256(products.bytes("freeze.json")).hexdigest()
            if products.study == "pybamm-v8":
                result = module.evaluate(products, design, freeze, reserve_decisions)
            else:
                result = module.evaluate(products, design, freeze)
        digest = products.publish(
            stage, {**result, **parent, "issue_sha256": issue_digest}, access=access
        )
        return {"stage": stage, "sha256": digest, "qualified": result.get("qualified")}
