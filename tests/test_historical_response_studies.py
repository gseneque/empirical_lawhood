# SPDX-License-Identifier: MPL-2.0
"""Distinguish source units, numerical views, readiness gates and exposed outcomes."""

from decimal import Decimal
from types import SimpleNamespace

import numpy as np
import pytest

from empirical_lawhood.api.historical_response import battery, rf7, x5
from empirical_lawhood.api.historical_response.preparations import check_disjoint
from empirical_lawhood.api.historical_response.runner import operate
from empirical_lawhood.methods.retained_response_conditions import building_setpoints


def test_public_inputs_recompute_measured_channels_and_signed_error_census(monkeypatch):
    from empirical_lawhood.api.historical_response import retained, sci01

    def archive_unavailable(*args):
        pytest.fail("public reduction tried to read the original author archive")

    monkeypatch.setattr(retained, "historical_bytes", archive_unavailable)
    assert retained.reduce_observations("p3a11")["bundles"] == 24
    assert len(retained.reduce_observations("p3a10")["rows"]) == 34
    result = sci01.reduce_observations()
    assert (result["assigned_groups"], result["usable_groups"]) == (16, 4)
    assert (result["assigned_pairs"], result["usable_pairs"], len(result["rows"])) == (64, 16, 1024)
    assert all(len(row["original_numerical_gates"]) == 4 for row in result["rows"])


def test_selected_public_bundle_checks_scientific_bytes(tmp_path, monkeypatch):
    from zipfile import ZipFile
    from empirical_lawhood.api.historical_response import operands, preparations

    archive = tmp_path / "selected.zip"
    with ZipFile(archive, "w") as writer:
        writer.writestr(preparations.PY8[0], b"changed design")
    monkeypatch.setenv("EL_HISTORICAL_RESPONSE_OPERANDS", str(archive))
    with pytest.raises(ValueError, match="changed released study input"):
        operands.operand_bytes(*preparations.PY8)


def test_building_separates_zero_measured_channel_from_receiver_change():
    rows = [
        dict(
            bundle_id="b",
            phase="receiver",
            step_index=i,
            action_delta_k=delta,
            requested_setpoint_k=293 + delta,
            realized_heating_setpoint_k=293,
            comfort_distance_k=i * (delta == 1),
        )
        for delta in (0, -1, 1)
        for i in (0, 1)
    ]
    result = building_setpoints(rows)
    assert result["bundles"] == 1 and result["nested_actions"] == 2
    assert result["actions_above_0p01_k"] == result["bundles_above_0p01_k"] == 1
    assert all(r["measured_to_requested_ratio"] == 0 for r in result["rows"])
    with pytest.raises(ValueError, match="incomplete"):
        building_setpoints(rows[:-1])


def test_disjointness_uses_the_effective_rng_and_physical_vectors():
    # A new master can collide with the historical evaluation via its development draws.
    with pytest.raises(ValueError, match="overlap"):
        rf7.design(rf7.MASTER + 100001, "disjoint")
    assert len(set(rf7.design(4, "disjoint")["physical_seeds"]["evaluation"])) == 8
    for exposed, issued in (
        ([(0.4, 292)], [(0.4, 292)]),
        ([], [(0.4, 292), (0.4, 292)]),
    ):
        with pytest.raises(ValueError, match="physical"):
            check_disjoint(issued, exposed)


def test_x5_early_and_late_singles_constrain_superposition():
    def row(port, label, value):
        return {"port": port, "label": label, "response": [value] * 24, "valid": True}

    rows = [
        row("ip-nbi", "order-ip-nbi", 3),
        row("ip-nbi", "order-nbi-ip", 4),
        *[row("ip-nbi", "sim-" + d, 0) for d in ("mm", "mp", "pm", "pp")],
        row("Ip", "single-early", 1),
        row("Ip", "single-late", 2),
        row("NBI", "single-early", 2),
        row("NBI", "single-late", 2),
    ]
    outcomes = x5.comparisons(rows, [1.5] * 24)
    assert outcomes[0]["order_difference_norm"] == pytest.approx(1)
    assert (
        not outcomes[0]["order_above_floor"]
        and outcomes[0]["convolution_residual_norm"] == 0
    )
    assert not outcomes[0]["singles_above_floor"]["ip-early"]
    assert [o["status"] for o in outcomes[1:]] == ["UNEVALUABLE"] * 2
    rows[2]["valid"] = False
    missing_factorial = x5.comparisons(rows, [0.0] * 24)[0]
    assert missing_factorial["status"] == "EVALUATED"
    assert missing_factorial["interaction_status"] == "UNEVALUABLE"
    rows[2]["valid"] = True
    rows[-1]["valid"] = False
    missing_single = x5.comparisons(rows, [0.0] * 24)[0]
    assert missing_single["status"] == "UNEVALUABLE"
    assert missing_single["interaction_status"] == "EVALUATED"
    assert missing_single["order_difference_norm"] == pytest.approx(1)


def test_x5_incomplete_floor_preserves_all_assignments_and_closes_held_entry(
    monkeypatch,
):
    def capture(_products, name, *_):
        if "dt-0.5/g7_numerical_nbi_ph" in name:
            return {"terminated_early": True, "samples": []}
        return {
            "terminated_early": False,
            "samples": [
                {
                    "time_s": t,
                    "gauge": [0.0] * 24,
                    "clipped": False,
                    "sim_error": 0,
                    "sim_status": "completed",
                }
                for t in range(12)
            ],
        }

    monkeypatch.setattr(x5, "_capture", capture)
    result = x5.develop(None, {})
    assert not result["qualified"]
    census = result["numerics"]["census"]
    assert len(census) == 6
    assert [r["internal_dt_s"] for r in census if r["status"] == "UNEVALUABLE"] == [0.5]
    assert set(result["numerics"]["paired_effects"]) == {"1.0", "0.25"}


def test_ra5_native_failures_remain_in_the_census_and_storage_errors_propagate(
    monkeypatch,
):
    from empirical_lawhood.api.historical_response import ra5

    task = (
        SimpleNamespace(cell_id="a"),
        SimpleNamespace(view_id="v"),
        SimpleNamespace(family_word_id="w"),
    )
    monkeypatch.setattr(ra5.ra, "gym_torax_response_algebra_tasks", lambda *_: [task])

    def failed(**_):
        raise ValueError("native numerical failure")

    monkeypatch.setattr(ra5.ra, "execute_gym_torax_word_episode", failed)

    class Products:
        def __init__(self):
            self.objects = {}

        def exists(self, name):
            return name.removesuffix(".json") in self.objects

        def publish(self, name, value, **_):
            self.objects[name] = value

        def read(self, name):
            return self.objects[name]

    p = Products()
    observed = ra5._episodes(p, None, ra5.ra.DataSplit.CALIBRATION)
    assert observed == (
        (),
        [
            {
                "cell": "a",
                "view": "v",
                "word": "w",
                "status": "UNEVALUABLE",
                "reason": "native numerical failure",
            }
        ],
    )
    assert (
        ra5._episodes(p, None, ra5.ra.DataSplit.CALIBRATION, read_only=True) == observed
    )

    def corrupt(*_):
        raise ValueError("damaged stored episode")

    monkeypatch.setattr(ra5, "typed_episode", corrupt)
    with pytest.raises(ValueError, match="damaged stored episode"):
        ra5._episodes(Products(), None, ra5.ra.DataSplit.CALIBRATION)


def test_ra5_direct_and_two_step_predictions_keep_offsets_and_missing_endpoints():
    from empirical_lawhood.api.historical_response import ra5

    def state(value):
        return SimpleNamespace(values=[SimpleNamespace(value=value)])

    config = SimpleNamespace(primary_numerical_view_id="n", primary_state_view_id="s")
    transition = SimpleNamespace(
        independent_unit_id="a",
        split=ra5.ra.DataSplit.HELD_OUT,
        numerical_view_id="n",
        state_view_id="s",
        start_anchor_id="t0",
        end_anchor_id="t2",
        start_state=state(2),
        end_state=state(12),
    )
    operators = {
        "t0-t1": [[2, 1], [0, 1]],
        "t1-t2": [[2, 3], [0, 1]],
        "t0-t2": [[4, 1], [0, 1]],
    }
    rows = ra5._held_endpoints([transition], config, operators, ["a", "b"])
    assert rows == [
        {
            "cell": "a",
            "status": "OBSERVED",
            "observed": [12],
            "composed": [13],
            "direct": [9],
            "wrong_horizon": [5],
        },
        {"cell": "b", "status": "UNEVALUABLE", "observed": None},
    ]


def test_battery_order_direction_and_incomplete_paired_receivers():
    def pair(view, word, capacity, temperature):
        return SimpleNamespace(
            view_id=view,
            word_id="word.py8." + word,
            capacity_effect_ah=capacity,
            temperature_effect_k=temperature,
            delivery_exact=True,
            non_target_gates_pass=True,
            reason_codes=(),
        )

    rows = [
        pair("coarse", "i-then-t", Decimal("0.5"), Decimal(".01")),
        pair("coarse", "t-then-i", Decimal("0.5"), Decimal(".03")),
    ]
    result = battery.order_results({"cell-a": rows, "cell-b": rows}, ("coarse",))
    assert (
        result["view_order_contrasts"]["coarse"]["temperature_effect_k"]["value"]
        == "-0.02"
    )
    rows[0].temperature_effect_k = None
    result = battery.order_results({"cell-a": rows}, ("coarse",))
    assert result["view_order_contrasts"]["coarse"]["temperature_effect_k"] == {
        "assigned": 1,
        "paired": 0,
        "value": None,
    }
    assert result["cell_order_contrasts"][0]["capacity_effect_ah"] == "0.0"


def test_reserve_requires_a_sealed_technical_loss_and_keeps_the_original_cell():
    cfg = SimpleNamespace(primary_cell_ids=("a",), reserve_cell_ids=("r",))
    request = dict(
        primary="a",
        reserve="r",
        failed_episode_sha256="d",
        reason="data capture device disconnected",
        unrelated_to_state_or_action=True,
        protected_outcome_used=False,
    )
    index = {
        "census": [
            {"cell": "a", "sha256": "d", "disposition": "TECHNICAL_OBSERVATION_FAILURE"}
        ]
    }
    assert battery.reserve_selection(cfg, index, [request]) == {"a": "r"}
    with pytest.raises(ValueError):
        battery.reserve_selection(
            cfg, index, [dict(request, protected_outcome_used=True)]
        )
    for failure in (
        "SIMULATOR_TERMINATED",
        "SCIENTIFIC_PARTIAL",
        "UNEVALUABLE_OPERAND",
    ):
        with pytest.raises(ValueError):
            battery.reserve_selection(
                cfg,
                {"census": [dict(index["census"][0], disposition=failure)]},
                [request],
            )


def test_held_generation_requires_a_qualified_freeze_of_this_issue(monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        "empirical_lawhood.api.historical_response.runner._exclusive",
        lambda _: nullcontext(),
    )

    class Exposed:
        study = "rf7"

        def exists(self, name):
            return False

        def bytes(self, name):
            return b"issue"

        def read(self, name):
            return {"qualified": True, "issue_sha256": "another-issue"}

    with pytest.raises(ValueError, match="qualify"):
        operate(Exposed(), {"design": {}}, "evaluate")


def test_rf7_bound_uses_the_same_held_graph_for_both_interface_descriptions():
    from io import BytesIO
    from hashlib import sha256
    from empirical_lawhood.api.historical_response.storage import json_bytes

    # Exercise the whole freeze and seal sequence in memory on the already exposed reference.
    class Products:
        def __init__(self):
            self.objects = {}

        def bytes(self, n):
            return self.objects[n]

        def read(self, n):
            import json

            return json.loads(self.bytes(n + ".json"))

        def publish(self, n, value, **_):
            return self.publish_bytes(n + ".json", json_bytes(value), None)

        def publish_bytes(self, n, v, *_, **kwargs):
            self.objects[n] = v
            return sha256(v).hexdigest()

    products = Products()
    design = rf7.design(rf7.MASTER, "historical")
    freeze = rf7.develop(products, design)
    assert "evaluation/corpus.npy" not in products.objects
    result = rf7.evaluate(products, design, freeze)
    measured, missing = result["local_section_overlap_records"]
    assert measured["bound_holds_all_units"] and not missing["bound_holds_all_units"]
    assert all(
        len(r["evaluation_maximum_by_preparation"]) == 8 for r in (measured, missing)
    )
    assert np.load(
        BytesIO(products.bytes("evaluation/corpus.npy")), allow_pickle=False
    ).shape == (4, 8, 5, 81, 8)
