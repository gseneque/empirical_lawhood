# SPDX-License-Identifier: MPL-2.0
"""Operational-field projections for the historical workload, including failed attempts."""

import json
import re


def _text_meter(raw, expression):
    hits = re.findall(expression, raw.decode(), flags=re.IGNORECASE)
    if len(hits) != 1:
        raise ValueError("historical timing has no unique original field")
    return float(hits[0].replace(",", ""))


def _parent(raw):
    yield (
        "saved_minimization",
        "elapsed_seconds",
        _text_meter(raw, r"saved minimization summary spans ([\d.,]+) s"),
    )
    yield (
        "whole_command",
        "elapsed_seconds",
        _text_meter(raw, r"after ([\d.,]+) s\s*\(about 81 minutes"),
    )
    yield (
        "native_wall",
        "elapsed_seconds",
        _text_meter(raw, r"Native completion records ([\d.,]+) wall seconds"),
    )
    yield (
        "native_process",
        "cpu_seconds",
        _text_meter(raw, r"([\d.,]+) CPU seconds for construction"),
    )


def _m50(raw):
    yield "returned_native_calls", "attempt", 5
    yield (
        "native_call_subtotal",
        "elapsed_seconds",
        _text_meter(raw, r"known native E/G wall-time subtotal: ([\d.,]+) seconds"),
    )
    yield (
        "retirement_upper_estimate",
        "estimated_amount",
        _text_meter(raw, r"through that cutoff: USD ([\d.]+\d)"),
    )
    yield (
        "storage_extended_upper_estimate",
        "estimated_amount",
        _text_meter(raw, r"total upper estimate USD ([\d.]+\d)"),
    )


def _quote(raw):
    row = json.loads(raw)
    yield (
        "selected_historical_compute_usd_per_hour",
        "tariff",
        float(row["selected_compute_hourly_usd"]),
    )
    yield "quote_date", "billing_cutoff", row["recorded_at_utc"]


def _rub01(raw):
    row = json.loads(raw)["value"]
    kinds = {
        "CPU_SECONDS": "cpu_seconds",
        "ELAPSED_SECONDS": "elapsed_seconds",
        "RETAINED_BYTES": "storage_bytes",
        "GPU_SECONDS": "gpu_seconds",
        "MONEY_USD": "billed_amount",
    }
    for measurement in row["measurements"]:
        item = measurement["value"]
        field = kinds.get(item["quantity"])
        if field:
            amount = item["value"]
            yield (
                item["measurement_id"],
                field,
                float(amount["decimal"]) if amount is not None else None,
            )
    for item in row["work"]:
        v = item["value"]
        yield v["scope_id"], "completion", v["outcome"]


def _val1(raw):
    row = json.loads(raw)
    for k in (
        "provider_pod_USD",
        "provider_existing_volume_USD",
        "gross_period_USD",
        "pod_incremental_USD",
    ):
        amount = row[k]
        if k in ("provider_pod_USD", "provider_existing_volume_USD") and isinstance(amount, dict):
            amount = amount["totalAmount"]
        yield k, "billed_amount", float(amount)
    for k in (
        "direct_cold_primary_target",
        "original_keto_water_preparation_and_dynamics",
        "reciprocal_water_preparation_and_dynamics",
        "distant_charge_direct_audit",
    ):
        yield k, "gpu_seconds", float(row["exclusive_GPU_stage_wall_s"][k])
    for k, field in (
        ("fixed_host_signed_field_blocks", "attempt"),
        ("completed_field_audit_s", "gpu_seconds"),
        ("additional_CPU_screen_wall_s", "elapsed_seconds"),
        ("prospectively_omitted_references", "attempt"),
    ):
        yield k, field, row["matched_receiver_comparisons"][k]


def _reciprocal(raw):
    row = json.loads(raw)
    yield "new_jobs", "attempt", row["declared_new_gpu_assignments"]
    yield "request_time", "decision_time", row["utc"]
    yield "earlier_diagonal_complete", "completion", row["original_water_closed"]
    for key, pin in row["sources"].items():
        yield key, "receipt", pin


def _cells(raw):
    cells = json.loads(raw)["electronic"]["cells"]
    if len(cells) != 16:
        raise ValueError("historical execution changed its complete 16-job roster")
    for name, item in cells.items():
        for key in ("cold_s", "lower_s", "primary_s", "fallback_s"):
            value = item[key]
            yield (
                f"{name}/{key}",
                "gpu_seconds",
                None if value is None else float(value),
            )
        yield f"{name}/primary_converged", "completion", item["primary_converged"]


def _gasfree(raw):
    row = json.loads(raw)["accounting"]
    for key, field, factor in (
        ("native_calls", "attempt", 1),
        ("native_CPU_hours", "cpu_seconds", 3600),
        ("metered_preparation_CPU_s", "cpu_seconds", 1),
        ("metered_read_CPU_s", "cpu_seconds", 1),
        ("summed_apparent_native_storage_bytes", "storage_bytes", 1),
        ("new_remote_rental_USD", "billed_amount", 1),
        ("empty_launcher_attempts_before_native_entry", "attempt", 1),
    ):
        yield key, field, float(row[key]) * factor
    for code, count in row["native_wrapped_dispositions"].items():
        yield "wrapper_exit_" + code, "attempt", count


def _calibration(raw):
    row = json.loads(raw)
    meter = row["complete_native_call_costs"]["wall_seconds"]
    for k in ("known_count", "unknown_count"):
        yield k, "attempt", meter[k]
    yield "known_sum", "elapsed_seconds", float(meter["known_sum"])


def _cancelled(raw):
    row = json.loads(raw)
    yield "returned", "attempt", row["returned_force_wall_seconds"]["count"]
    yield (
        "returned_subtotal",
        "elapsed_seconds",
        row["returned_force_wall_seconds"]["sum"],
    )
    for ordinal in row["interrupted_evaluations"]:
        yield "interrupted_" + str(ordinal), "attempt", ordinal


def _water_manifest(raw):
    for line in raw.decode().splitlines():
        pin, key = line.split(maxsplit=1)
        if re.fullmatch(
            r"\./water-(?:crossed-)?results-01/V1-[^/]+/\d+/completed.json", key
        ):
            yield key, "receipt", pin


def _water(raw):
    row = json.loads(raw)
    yield "native_path_wall", "elapsed_seconds", row["wall_s"]
    yield "native_path_cpu", "cpu_seconds", row["cpu_s"]


COST_SELECTORS = {
    "cost.parent": _parent,
    "cost.m50": _m50,
    "cost.quote": _quote,
    "cost.rub01": _rub01,
    "cost.val1": _val1,
    "cost.reciprocal": _reciprocal,
    "cost.cells": _cells,
    "cost.gasfree": _gasfree,
    "cost.original-controls": _calibration,
    "cost.refinement-controls": _calibration,
    "cost.cancelled-m1": _cancelled,
    "cost.water-manifest": _water_manifest,
}
COST_SELECTORS.update(
    {
        f"cost.water.{stage}.v1-{host}-{material}.{seed}": _water
        for stage in ("original", "reciprocal")
        for host in ("wt", "i95m")
        for material in (("dry", "wet") if stage == "original" else ("wet",))
        for seed in (11031, 22063, 33091)
    }
)


def historical_work(selection, *, refusal_check_seconds=None):
    if refusal_check_seconds is not None and (
        not 0 <= refusal_check_seconds < float("inf")
    ):
        raise ValueError("refusal check needs its measured elapsed seconds")
    fields = {
        k: selection.cost_fields(k, select) for k, select in COST_SELECTORS.items()
    }
    metres = {
        k: {row["label"]: row["value"] for row in rows} for k, rows in fields.items()
    }
    price = metres["cost.quote"]["selected_historical_compute_usd_per_hour"]
    cells = metres["cost.cells"]

    def total(metric):
        values = [v for k, v in cells.items() if k.endswith("/" + metric)]
        if len(values) != 16 or any(v is None for v in values):
            raise ValueError("incomplete cost meter for the original assigned cells")
        return sum(values)

    direct = total("cold_s")
    sequence = total("lower_s") + total("primary_s") + total("fallback_s")
    field = metres["cost.val1"]
    minimization = metres["cost.parent"]["saved_minimization"]
    receipts = set(metres["cost.water-manifest"].values())
    paths = {
        k: r["native_path_wall"]
        for k, r in metres.items()
        if k.startswith("cost.water.")
    }
    if len(receipts) != 18 or receipts != {
        selection.entries[k]["sha256"] for k in paths
    }:
        raise ValueError("incomplete original water-job receipt census")
    original = [v for k, v in paths.items() if ".original." in k and "-wet." in k]
    controls = [
        metres["cost." + k] for k in ("original-controls", "refinement-controls")
    ]
    return {
        "operational_fields": fields,
        "purpose": "historical-work",
        "scientific_parity": None,
        "equal_reliability_gp_saving": None,
        "qualified_gp_deliveries": 0,
        "failed_parent": {
            "attempts": 1,
            "unentered_children": 4,
            "gross_minimization_seconds": minimization,
            "check_seconds": refusal_check_seconds,
            "net_seconds": None
            if refusal_check_seconds is None
            else minimization - refusal_check_seconds,
            "unentered_child_cost": None,
        },
        "m50": {
            "returned_mutant_calls": 5,
            "returned_wt_calls": 0,
            "gross_serial_usd_if_all_intercepted": metres["cost.m50"][
                "native_call_subtotal"
            ]
            * price
            / 3600,
            "price_usd_per_hour": price,
            "availability_of_prior_refusal": None,
            "realized_cash_saving": None,
        },
        "rub01": {
            "timed_calibration_calls": sum(v["known_count"] for v in controls),
            "unknown_call_times": sum(v["unknown_count"] for v in controls),
            "calibration_seconds": sum(v["known_sum"] for v in controls),
            "cancelled_stage": metres["cost.cancelled-m1"],
            "cancelled_whole_command": None,
        },
        "electronic_jobs": {
            "assigned": 16,
            "cold_seconds": direct,
            "sequence_with_fallback_seconds": sequence,
            "difference_seconds": sequence - direct,
            "serial_usd_equivalent": (sequence - direct) * price / 3600,
            "primary_failures": sum(
                not v for k, v in cells.items() if k.endswith("/primary_converged")
            ),
        },
        "field_audits": {
            "blocks": field["fixed_host_signed_field_blocks"],
            "gpu_seconds": field["completed_field_audit_s"],
            "extra_screen_elapsed_seconds": field["additional_CPU_screen_wall_s"],
            "omitted_references": field["prospectively_omitted_references"],
        },
        "reciprocal": {
            "new_assignments": metres["cost.reciprocal"]["new_jobs"],
            "reused_preexisting_paths": len(original),
            "earlier_diagonal_path_seconds": sum(original),
            "earlier_diagonal_serial_usd_equivalent": sum(original) * price / 3600,
            "all_18_path_wall_s": sum(paths.values()),
            "both_preparations_and_dynamics_s": field[
                "reciprocal_water_preparation_and_dynamics"
            ]
            + field["original_keto_water_preparation_and_dynamics"],
            "incremental_gpu_seconds": field[
                "reciprocal_water_preparation_and_dynamics"
            ],
            "serial_usd_equivalent": field["reciprocal_water_preparation_and_dynamics"]
            * price
            / 3600,
            "bill_difference": None,
            "same_available_diagonal_for_both_policies": True,
        },
        "billing_window": {
            "pod_usd": field["provider_pod_USD"],
            "existing_volume_usd": field["provider_existing_volume_USD"],
            "gross_usd": field["gross_period_USD"],
        },
    }
