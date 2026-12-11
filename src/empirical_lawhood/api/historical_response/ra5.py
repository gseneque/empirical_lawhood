# SPDX-License-Identifier: MPL-2.0
"""Acquire RA5 word ledgers, freeze the development chart, then reveal held endpoints."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import numpy as np

from empirical_lawhood.adapters.simulators.ra5 import experiment as ra
from empirical_lawhood.adapters.simulators.ra5.protocol import build_gym_torax_protocol
from empirical_lawhood.design.response_algebra import ResponseAlgebraProtocolSpec
from empirical_lawhood.methods import response_algebra as method
from empirical_lawhood.methods import response_algebra_protocol as protocol
from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.decoding import decode_canonical_record
from .preparations import ra5_spec
from .runner import typed_episode


def _spec(design):
    cells = tuple(
        decode_canonical_record(c, ra.GymToraxParameterCell) for c in design["cells"]
    )
    return replace(ra5_spec(), cells=cells)


def _episodes(products, spec, split, *, read_only=False):
    phase = "development" if split is ra.DataSplit.CALIBRATION else "evaluation"
    access = (
        OutcomeAccess.DEVELOPMENT_VISIBLE
        if phase == "development"
        else OutcomeAccess.EVALUATION_SEALED
    )
    episodes, census = [], []
    tasks = ra.gym_torax_response_algebra_tasks(spec, split)
    for cell, view, word in tasks:
        name = f"{phase}/{cell.cell_id}/{view.view_id}/{word.family_word_id}"
        row = {"cell": cell.cell_id, "view": view.view_id, "word": word.family_word_id}
        if products.exists(name + ".failure.json"):
            census.append({**row, **products.read(name + ".failure")})
            continue
        if read_only and not products.exists(name + ".json"):
            raise ValueError("missing episode in frozen development census")

        def acquire():
            try:
                return ra.execute_gym_torax_word_episode(
                    spec=spec, cell=cell, view=view, schedule=word
                )
            except (ValueError, RuntimeError, FloatingPointError) as error:
                raise ra.GymToraxAdapterError(str(error)) from error

        try:
            episode = typed_episode(
                products, name + ".json", ra.GymToraxWordEpisode, acquire, access
            )
        except ra.GymToraxAdapterError as error:
            failure = {"status": "UNEVALUABLE", "reason": str(error)}
            products.publish(name + ".failure", failure, access=access)
            census.append({**row, **failure})
            continue
        if (
            episode.physical_preparation_id,
            episode.split,
            episode.cell,
            episode.numerical_view,
            episode.schedule,
        ) != (
            cell.cell_id,
            split,
            ObjectIdentity.from_record(cell.cell_id, cell),
            ObjectIdentity.from_record(view.view_id, view),
            ObjectIdentity.from_record(word.schedule_id, word),
        ):
            raise ValueError("RA5 episode identity differs from the assignment")
        valid = not episode.terminated_early and all(
            s.simulation_error == 0 and s.simulation_status == "completed"
            for s in episode.snapshots
        )
        census.append(
            {
                **row,
                "status": "COMPLETE" if valid else "UNEVALUABLE",
                "episode_sha256": episode.fingerprint(),
            }
        )
        if valid:
            episodes.append(episode)
    return tuple(episodes), census


def _operators(inputs, config):
    return {
        a + "-" + b: v.tolist()
        for (a, b), v in method.temporal_development_operators(
            inputs, config, config.primary_state_view_id
        ).items()
    }


def develop(products, design):
    spec = _spec(design)
    source = ra.gym_torax_source_contract_sha256()
    episodes, census = _episodes(products, spec, ra.DataSplit.CALIBRATION)
    result = {"census": census, "qualified": False, "native_source_sha256": source}
    if len(episodes) != len(census):
        return result
    audit = ra.audit_gym_torax_p0_delivery(
        episodes=episodes, source_contract_sha256=source
    )
    numerical = ra.qualify_gym_torax_numerics(spec=spec, episodes=episodes)
    result.update(delivery=audit.to_document(), numerical=numerical.to_document())
    if not audit.passed or not numerical.qualified:
        return result
    config = ra.build_gym_torax_method_config(numerical)
    chart = build_gym_torax_protocol(spec=spec, method_config=config)
    calibration = ra.gym_torax_method_input(
        spec=spec, episodes=episodes, evaluator_reveal_attestation_id="development.ra5"
    )
    frozen = protocol.freeze_response_algebra_development(
        freeze_id="freeze.ra5",
        protocol=chart,
        method_input=calibration,
        config=config,
        implementation_sha256=sha256(Path(method.__file__).read_bytes()).hexdigest(),
    )
    # Commit the per-word evaluation allocation and maps before generating any held receiver.
    return {
        **result,
        "qualified": True,
        "protocol": chart.to_document(),
        "method": frozen.to_document(),
        "operators": _operators(calibration, config),
        "commitments": [
            [c.cell_id, v.view_id, w.schedule_id]
            for c, v, w in ra.gym_torax_response_algebra_tasks(
                spec, ra.DataSplit.HELD_OUT
            )
        ],
    }


def _held_endpoints(transitions, config, operators, assigned):
    matrices = {k: np.asarray(v) for k, v in operators.items()}
    composed = matrices["t1-t2"] @ matrices["t0-t1"]
    rows = {
        cell: {"cell": cell, "status": "UNEVALUABLE", "observed": None}
        for cell in assigned
    }
    measured = [
        t
        for t in transitions
        if (
            t.split,
            t.numerical_view_id,
            t.state_view_id,
            t.start_anchor_id,
            t.end_anchor_id,
        )
        == (
            ra.DataSplit.HELD_OUT,
            config.primary_numerical_view_id,
            config.primary_state_view_id,
            "t0",
            "t2",
        )
    ]
    if not measured:
        return list(rows.values())
    starts = np.array(
        [[float(v.value) for v in t.start_state.values] for t in measured]
    )
    direct = method._apply_homogeneous(matrices["t0-t2"], starts)
    two_step = method._apply_homogeneous(composed, starts)
    short = method._apply_homogeneous(matrices["t0-t1"], starts)
    for i, t in enumerate(measured):
        row = rows[t.independent_unit_id]
        if row["observed"] is not None:
            raise ValueError("duplicate RA5 held identity-word endpoint")
        row.update(
            status="OBSERVED",
            observed=[float(v.value) for v in t.end_state.values],
            direct=direct[i].tolist(),
            composed=two_step[i].tolist(),
            wrong_horizon=short[i].tolist(),
        )
    return list(rows.values())


def evaluate(products, design, freeze):
    spec = _spec(design)
    chart = decode_canonical_record(freeze["protocol"], ResponseAlgebraProtocolSpec)
    frozen = decode_canonical_record(
        freeze["method"], protocol.ResponseAlgebraDevelopmentFreeze
    )
    if ra.gym_torax_source_contract_sha256() != freeze["native_source_sha256"]:
        raise ValueError("RA5 native source differs from the development freeze")
    expected = [
        [c.cell_id, v.view_id, w.schedule_id]
        for c, v, w in ra.gym_torax_response_algebra_tasks(spec, ra.DataSplit.HELD_OUT)
    ]
    if expected != freeze["commitments"]:
        raise ValueError("RA5 evaluation commitments changed")
    development, old_census = _episodes(
        products, spec, ra.DataSplit.CALIBRATION, read_only=True
    )
    if old_census != freeze["census"]:
        raise ValueError("RA5 development episodes differ from freeze")
    episodes, census = _episodes(products, spec, ra.DataSplit.HELD_OUT)
    audit = None
    if len(episodes) == len(census):
        audit = ra.audit_gym_torax_p0_delivery(
            episodes=episodes, source_contract_sha256=freeze["native_source_sha256"]
        )
    complete = audit is not None and audit.passed
    # Identity words contain no action letters and still supply an observed endpoint
    # when another word cannot support its requested-to-realized normalization.
    selected = episodes
    if not complete:
        identity = next(
            w.schedule_id for w in spec.schedules if w.family_word_id == "identity"
        )
        selected = tuple(e for e in episodes if e.schedule.object_id == identity)
    combined = ra.gym_torax_method_input(
        spec=spec,
        episodes=development + selected,
        evaluator_reveal_attestation_id="reveal.ra5",
    )
    config = frozen.method_config
    result = {
        "census": census,
        "status": "UNEVALUABLE",
        "held_endpoints": _held_endpoints(
            combined.affine_transitions,
            config,
            freeze["operators"],
            dict.fromkeys(c for c, _, _ in expected),
        ),
    }
    if audit is not None:
        result["held_delivery"] = audit.to_document()
    if not complete:
        return result
    if _operators(combined, config) != freeze["operators"]:
        raise ValueError("RA5 development maps changed")
    value = protocol.evaluate_frozen_response_algebra(
        protocol=chart, method_input=combined, freeze=frozen
    )
    falsifiers = ra.evaluate_gym_torax_falsifiers(
        method_input=combined, config=config, primary_result=value.method_result
    )
    metrics = {v.value_id: v.value for v in value.method_result.metrics}
    criteria = {}
    for name, key, bound in (
        (
            "closure",
            "temporal.affine-closure-rmse",
            config.maximum_affine_closure_error,
        ),
        (
            "stationarity",
            "temporal.stationarity-frobenius",
            config.maximum_stationarity_error,
        ),
    ):
        observed = metrics[key]
        criteria[name] = {
            "value": str(observed),
            "threshold": str(bound),
            "passed": observed <= bound,
        }
    return {
        **result,
        "status": "EVALUATED",
        "criteria": criteria,
        "evaluation": value.to_document(),
        "falsifiers": falsifiers.to_document(),
        "word_contrasts": [
            v.to_document()
            for v in method.response_algebra_unit_contrasts(combined, config)
        ],
    }
