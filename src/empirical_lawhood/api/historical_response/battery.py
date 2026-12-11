# SPDX-License-Identifier: MPL-2.0
"""The v8 battery order comparison, with original qualification and reserve entry."""

from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json

from empirical_lawhood.adapters.simulators import pybamm_v8 as b
from empirical_lawhood.science.evidence.evidence import EvidenceCeiling, OutcomeAccess
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.decoding import decode_canonical_record
from .runner import typed_episode
from .storage import json_bytes


def config_for(design, stage, selected=None):
    def decode(key, kind):
        return tuple(decode_canonical_record(v, kind) for v in design[key])

    cells = tuple(
        sorted(
            (c for c in decode("cells", b.Py8Cell) if c.stage is stage),
            key=lambda c: c.cell_id,
        )
    )
    held = stage is b.Py8Stage.EVALUATION
    return b.Py8StageConfig(
        config_id=f"config.py8.{stage.value.lower()}",
        design=ObjectIdentity(
            "design.py8",
            "empirical-lawhood/studies/pybamm-chart",
            "1.0.0",
            sha256(json_bytes(design)).hexdigest(),
        ),
        stage=stage,
        cells=cells,
        primary_cell_ids=tuple(c.cell_id for c in cells if not c.reserve),
        reserve_cell_ids=tuple(c.cell_id for c in cells if c.reserve),
        hold_calibration_cell_ids=(),
        views=decode("views", b.Py8NumericalView),
        words=decode("words", b.Py8ActionWord),
        selected_word_id=selected,
        outcome_access=OutcomeAccess.EVALUATION_SEALED
        if held
        else OutcomeAccess.DEVELOPMENT_VISIBLE,
        maximum_evidence_ceiling=EvidenceCeiling.ADMISSION
        if held
        else EvidenceCeiling.NON_PROMOTABLE,
    )


def _cell(products, config, cell, *, read_only=False):
    episodes = []
    for view in config.views:
        for word in config.words:
            path = f"{config.stage.value.lower()}/{cell}/{view.view_id}/{word.word_id}.json"
            if read_only and not products.exists(path):
                raise ValueError("missing episode from sealed PyBaMM acquisition")

            def acquire():
                return b.acquire_episode(
                    config=config,
                    cell_id=cell,
                    view_id=view.view_id,
                    word_id=word.word_id,
                )

            episode = typed_episode(
                products, path, b.Py8CapturedEpisode, acquire, config.outcome_access
            )
            if episode.config != ObjectIdentity.from_record(
                config.config_id, config
            ) or (
                episode.cell.object_id,
                episode.word.object_id,
                episode.view.object_id,
            ) != (cell, word.word_id, view.view_id):
                raise ValueError("PyBaMM episode identity differs from the assignment")
            episodes.append(episode)
    return episodes


def _census(episodes):
    return [
        {
            "cell": e.cell.object_id,
            "view": e.view.object_id,
            "word": e.word.object_id,
            "sha256": e.fingerprint(),
            "disposition": e.disposition.value,
            "reasons": e.reason_codes,
        }
        for e in episodes
    ]


def qualify(products, design):
    config = config_for(design, b.Py8Stage.QUALIFICATION)
    census, canaries = [], []
    eligible = True
    for cell in config.primary_cell_ids:
        episodes = _cell(products, config, cell)
        census.extend(_census(episodes))
        summaries, contrasts = b.summarize_contrasts(episodes)
        eligible &= (
            len(contrasts) == 26
            and len(summaries) == 28
            and all(
                s.complete
                and s.delivery_exact
                and s.receiver_valid
                and all(
                    v is not None
                    for v in (
                        s.target_capacity_mean_ah,
                        s.target_temperature_maximum_k,
                        s.target_voltage_minimum_v,
                        s.target_voltage_maximum_v,
                    )
                )
                for s in summaries
            )
        )
        if cell == config.primary_cell_ids[0]:
            for view in config.views:
                by_word = {
                    e.word.object_id: e
                    for e in episodes
                    if e.view.object_id == view.view_id
                }

                def acquire():
                    return b.acquire_restart_result(
                        evaluation_config=config,
                        evaluation_episode=by_word["word.py8.i-plus-one-600"],
                        donor_episode=by_word["word.py8.hold"],
                    )

                restart = typed_episode(
                    products,
                    f"qualification/canary/{view.view_id}.json",
                    b.Py8RestartResult,
                    acquire,
                    config.outcome_access,
                )
                eligible &= (
                    restart.exact_restart_complete
                    and restart.reduced_restart_complete
                    and restart.exact_maximum_operational_error is not None
                    and restart.exact_maximum_operational_error <= Decimal("1e-8")
                )
                canaries.append(
                    {
                        "view": view.view_id,
                        "sha256": restart.fingerprint(),
                        "reasons": restart.reason_codes,
                    }
                )
    return {
        "qualified": bool(eligible and len(census) == 112),
        "census": census,
        "restart_canaries": canaries,
    }


def develop(products, design):
    config = config_for(design, b.Py8Stage.DEVELOPMENT)
    census, rows = [], []
    for cell in config.primary_cell_ids:
        episodes = _cell(products, config, cell)
        census.extend(_census(episodes))
        _, contrasts = b.summarize_contrasts(episodes)
        rows.extend(contrasts)
    selected = b.adjudicate_development(config, rows)
    # The formal word panel opens even if no current-only word qualifies for a later controller.
    return {
        "qualified": True,
        "census": census,
        "decision": selected.to_document(),
        "selected_word": selected.selected_word_id,
        "held_config": config_for(
            design, b.Py8Stage.EVALUATION, selected.selected_word_id
        ).to_document(),
    }


def acquire_primary(products, design, freeze):
    config = config_for(design, b.Py8Stage.EVALUATION, freeze["selected_word"])
    if config.to_document() != freeze["held_config"]:
        raise ValueError("battery evaluation panel differs from the development freeze")
    if not products.exists("evaluation/primary-index.json"):
        census = []
        for cell in config.primary_cell_ids:
            census.extend(_census(_cell(products, config, cell)))
        products.publish(
            "evaluation/primary-index",
            {"census": census, "config_sha256": config.fingerprint()},
            access=OutcomeAccess.EVALUATION_SEALED,
        )
    index = products.read("evaluation/primary-index")
    if index["config_sha256"] != config.fingerprint():
        raise ValueError("battery primary acquisition belongs to another configuration")
    return config, index


def reserve_selection(config, index, reviewed):
    primary = config.primary_cell_ids
    selected = {}
    if len(reviewed) > len(config.reserve_cell_ids):
        raise ValueError("battery reserve ceiling exceeded")
    for request in reviewed:
        cell = request["primary"]
        reserve = request["reserve"]
        evidence = [r for r in index["census"] if r["cell"] == cell]
        technical = b.Py8EpisodeDisposition.TECHNICAL_OBSERVATION_FAILURE.value
        if (
            cell not in primary
            or reserve not in config.reserve_cell_ids
            or cell in selected
            or reserve in selected.values()
            or not any(r["disposition"] == technical for r in evidence)
            or any(
                r["disposition"]
                not in (technical, b.Py8EpisodeDisposition.COMPLETE.value)
                for r in evidence
            )
            or request["protected_outcome_used"] is not False
            or request["unrelated_to_state_or_action"] is not True
            or not isinstance(request["reason"], str)
            or not request["reason"].strip()
            or request["failed_episode_sha256"]
            not in {r["sha256"] for r in evidence if r["disposition"] == technical}
        ):
            raise ValueError(
                "reserve requires a receipt-bound, pre-reveal technical loss in the frozen primary panel"
            )
        selected[cell] = reserve
    return selected


def order_results(groups, views):
    rows, means = [], {}
    for view in views:
        valid = defaultdict(list)
        for cell, contrasts in groups.items():
            by_word = {c.word_id: c for c in contrasts if c.view_id == view}
            first, second = (
                by_word[w] for w in ("word.py8.i-then-t", "word.py8.t-then-i")
            )
            row = {
                "cell": cell,
                "view": view,
                "delivery_exact": first.delivery_exact and second.delivery_exact,
                "non_target_gates_pass": first.non_target_gates_pass
                and second.non_target_gates_pass,
                "reason_codes": sorted(set(first.reason_codes + second.reason_codes)),
            }
            for key in ("capacity_effect_ah", "temperature_effect_k"):
                left, right = getattr(first, key), getattr(second, key)
                if left is not None and right is not None:
                    valid[key].append((left, right))
                    row[key] = str(left - right)
                else:
                    row[key] = None
            rows.append(row)
        means[view] = {}
        for key in ("capacity_effect_ah", "temperature_effect_k"):
            pairs = valid[key]
            # Historical descriptive analysis takes the two word means before subtraction.
            value = (
                (
                    sum(a for a, _ in pairs) / len(pairs)
                    - sum(b for _, b in pairs) / len(pairs)
                )
                if len(pairs) == len(groups)
                else None
            )
            means[view][key] = {
                "assigned": len(groups),
                "paired": len(pairs),
                "value": str(value) if value is not None else None,
            }
    return {"cell_order_contrasts": rows, "view_order_contrasts": means}


def evaluate(products, design, freeze, reserve_file=None):
    config, index = acquire_primary(products, design, freeze)
    index_sha = sha256(products.bytes("evaluation/primary-index.json")).hexdigest()
    path = "evaluation/reserve-selection"
    if products.exists(path + ".json"):
        decisions = products.read(path)
        if reserve_file and decisions != json.loads(reserve_file.read_bytes()):
            raise ValueError("reserve selection was already committed")
    else:
        if reserve_file is None and any(
            r["disposition"]
            == b.Py8EpisodeDisposition.TECHNICAL_OBSERVATION_FAILURE.value
            for r in index["census"]
        ):
            raise ValueError(
                "review sealed technical-loss receipts with acquire before committing reserve decisions"
            )
        decisions = (
            json.loads(reserve_file.read_bytes())
            if reserve_file
            else {"primary_index_sha256": index_sha, "replacements": []}
        )
    if decisions["primary_index_sha256"] != index_sha:
        raise ValueError(
            "reviewed technical losses refer to another sealed acquisition"
        )
    replacements = reserve_selection(config, index, decisions["replacements"])
    products.publish(path, decisions, access=OutcomeAccess.EVALUATION_SEALED)
    reserve_rows = []
    for cell in replacements.values():
        reserve_rows.extend(_census(_cell(products, config, cell)))
    all_rows = index["census"] + reserve_rows
    products.publish(
        "evaluation/acquisition-index",
        {"census": all_rows, "reserves": decisions},
        access=OutcomeAccess.EVALUATION_SEALED,
    )
    groups = {}
    for original in config.primary_cell_ids:
        cell = replacements.get(original, original)
        episodes = _cell(products, config, cell, read_only=True)
        expected = [r["sha256"] for r in all_rows if r["cell"] == cell]
        if [e.fingerprint() for e in episodes] != expected:
            raise ValueError("battery bundle differs from its sealed acquisition index")
        summaries, contrasts = b.summarize_contrasts(episodes)
        products.publish(
            f"revealed/{cell}/word-chart",
            {
                "summaries": [s.to_document() for s in summaries],
                "contrasts": [c.to_document() for c in contrasts],
            },
            access=OutcomeAccess.EVALUATION_REVEALED,
        )
        groups[cell] = contrasts
    return {
        **order_results(groups, b.PY8_VIEW_IDS),
        "census": all_rows,
        "reserve_decisions": decisions,
        "unused_reserves": sorted(
            set(config.reserve_cell_ids) - set(replacements.values())
        ),
        "window_seconds": "(300,600]",
        "primary_index_sha256": index_sha,
    }
