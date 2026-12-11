# SPDX-License-Identifier: MPL-2.0
"""RF7 development fit, prospective freeze and paired graph evaluation."""

from hashlib import sha256
from io import BytesIO

import numpy as np

from empirical_lawhood.domains.reference_worlds.analysis import (
    response_transport_gluing as gluing,
)
from empirical_lawhood.domains.reference_worlds.topological_response import WorldSplit
from empirical_lawhood.science.evidence.evidence import OutcomeAccess

MASTER = 20260720
CORPUS_SCHEMA = "empirical-lawhood/studies/rf7-corpus"
ACTIONS_SCHEMA = "empirical-lawhood/studies/rf7-actions"


def allocation(master):
    if type(master) is not int or master < 0:
        raise ValueError("RF7 requires a nonnegative integer master seed")
    return {
        "development": list(range(master + 71, master + 79)),
        "evaluation": list(range(master + 100072, master + 100080)),
    }


def design(seed, mode):
    assigned = allocation(seed)
    physical = set(assigned["development"] + assigned["evaluation"])
    historical = allocation(MASTER)
    if mode == "disjoint" and physical.intersection(
        historical["development"] + historical["evaluation"]
    ):
        raise ValueError("RF7 effective physical seeds overlap the historical panel")
    if mode == "historical" and seed != MASTER:
        raise ValueError(
            "the RF7 exposed reference requires its historical master seed"
        )
    return {
        "master": seed,
        "physical_seeds": assigned,
        "bootstrap_seed": seed + 72,
        "bootstrap_resamples": 500,
        "confidence_level": 0.95,
        "donor_revision": "05c82a1afe61dea3e9b5bdfdbacee22d1095a5d0",
    }


def _publish_array(products, name, array, schema, access):
    stream = BytesIO()
    np.save(stream, array, allow_pickle=False)
    return products.publish_bytes(
        name, stream.getvalue(), schema, access=access, array=True
    )


def _array(products, name, digest):
    data = products.bytes(name)
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"RF7 changed frozen array {name}")
    return np.load(BytesIO(data), allow_pickle=False)


def develop(products, design):
    corpus = gluing.generate_transport_corpus(
        split=WorldSplit.DEVELOPMENT,
        independent_unit_count=8,
        seed=design["master"] + 70,
    )
    actions = gluing.response_transport_actions()
    access = OutcomeAccess.DEVELOPMENT_VISIBLE
    acquired = _publish_array(
        products, "development/corpus.npy", corpus, CORPUS_SCHEMA, access
    )
    controls = _publish_array(
        products, "development/actions.npy", actions, ACTIONS_SCHEMA, access
    )
    method = gluing.assess_transport_development(corpus, actions)
    fitted = products.publish("development/method", method)
    return {
        "method_sha256": fitted,
        "development_sha256": acquired,
        "actions_sha256": controls,
        "evaluation_outcomes_read": False,
        "qualified": True,
    }


def evaluate(products, design, freeze):
    corpus = gluing.generate_transport_corpus(
        split=WorldSplit.EVALUATION,
        independent_unit_count=8,
        seed=design["master"] + 71,
    )
    acquired = _publish_array(
        products,
        "evaluation/corpus.npy",
        corpus,
        CORPUS_SCHEMA,
        OutcomeAccess.EVALUATION_SEALED,
    )
    held = _array(products, "evaluation/corpus.npy", acquired)
    actions = _array(products, "development/actions.npy", freeze["actions_sha256"])
    development = _array(
        products, "development/corpus.npy", freeze["development_sha256"]
    )
    if (
        len(
            {
                v.tobytes()
                for v in np.concatenate((development[0, :, 0, 0], held[0, :, 0, 0]))
            }
        )
        != 16
    ):
        raise ValueError("RF7 repeated a physical initial condition")
    if (
        sha256(products.bytes("development/method.json")).hexdigest()
        != freeze["method_sha256"]
    ):
        raise ValueError("RF7 development fit changed after freeze")
    result = gluing.analyse_transport_evaluation(
        corpus=held,
        actions=actions,
        frozen_method=products.read("development/method"),
        bootstrap_resamples=design["bootstrap_resamples"],
        confidence_level=design["confidence_level"],
        seed=design["bootstrap_seed"],
    )
    return {
        **result,
        "evaluation_sha256": acquired,
        "physical_seeds": design["physical_seeds"],
    }
