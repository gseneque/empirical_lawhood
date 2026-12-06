# SPDX-License-Identifier: MPL-2.0
"""Reconstruct the reviewer tables from the archived Rubisco and materials portfolio."""

import argparse
import csv
import hashlib
import json
from io import BytesIO
from pathlib import Path

import numpy as np

from empirical_lawhood.api.archive_portfolio import evidence
from empirical_lawhood.domains.materials.superconductivity import transition_service


RC3 = "b47c6820ef146a06d6f9f53719f999d50f06ddb7"


def checked_bytes(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Source digest differs for {path}")
    return raw


def write_rows(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fields, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def table(inputs, spec):
    data = checked_bytes(inputs / spec["table"], spec["sha256"])
    return list(csv.DictReader(data.decode("utf-8").splitlines()))


def rubisco(inputs, spec, returns, out):
    designs = json.loads((returns / "rubisco/form-order/output.json").read_bytes())
    target = [0, 5, 250]
    error = 0.001
    selected = [
        d for d in designs if d["target"] == target and d["error_per_rate"] == error
    ]
    (six,) = (d for d in selected if d["roster"] == "six-paired-donors")
    (seven,) = (d for d in selected if d["roster"] == "six-plus-published")
    (proxy_name,) = seven["fixed"]["panel"]
    proxy = [int(part[1:]) for part in proxy_name.split("-")]
    rows = [
        r
        for r in table(inputs, spec)
        if r["model"] == seven["channel"]
        and r["substitution"] in (spec["substitution"], "published")
        and [int(r[k]) for k in ("temperature_c", "co2_uM", "oxygen_uM")]
        in (target, proxy)
    ]
    for point in (target, proxy):
        by_model = {
            r["donor"]: r["ordering"]
            for r in rows
            if [int(r[k]) for k in ("temperature_c", "co2_uM", "oxygen_uM")] == point
        }
        if by_model != dict(
            zip(seven["models"], seven["target_verdicts"], strict=True)
        ):
            raise ValueError("Gas selection disagrees with certified form ordering")
    if len(rows) != 2 * len(seven["models"]):
        raise ValueError(
            "Expected exactly one rate pair per setting and parameterisation"
        )
    write_rows(out / "rubisco.csv", list(rows[0]), rows)
    return dict(
        table=spec["table"],
        table_sha256=spec["sha256"],
        units=spec["units"],
        target=target,
        proxy=proxy,
        error_per_rate=error,
        six_minimum=six["fixed"]["worst_work"],
        seven_minimum=seven["fixed"]["worst_work"],
        target_paired_sign_guaranteed=seven["direct_target_read_guarantees_nominal_verdict"],
        proxy_paired_sign_guaranteed=all(abs(float(r["difference_C_per_site_s"])) > 2 * error
                                        for r in rows if int(r["co2_uM"]) == proxy[1]),
        target_calibrated_II_guaranteed=(
            min(float(r["form_II"]) for r in rows if int(r["co2_uM"]) == target[1] and r["ordering"] == "II")
            - max(float(r["form_II"]) for r in rows if int(r["co2_uM"]) == target[1] and r["ordering"] == "IAc")
            > 2 * error
        ),
        calibration="frozen Harrison S3 and six paired donor substitutions",
    )


def screening(inputs, spec, returns, out):
    rows = table(inputs, spec)
    # Prefer a crossing between the gates so both answers can be seen on a single curve.
    candidates = sorted(
        (r for r in rows if r["crossing_Tc_K"] and 5 < float(r["crossing_Tc_K"]) < 10),
        key=lambda r: r["workchain_uuid"],
    )
    for example in candidates:
        key = example["eigenvalue_source"]
        curve = np.load(
            BytesIO(checked_bytes(inputs / spec["objects"] / key, key)),
            allow_pickle=False,
        )
        if {5, 10}.issubset(curve[:, 0]):
            break
    else:
        raise ValueError("No eligible curve")
    crossing = transition_service.crossing(curve)
    if crossing["kelvin"] != float(example["crossing_Tc_K"]):
        raise ValueError("Example crossing disagrees with original workchain index")
    write_rows(
        out / "gallium.csv",
        ["temperature_K", "eigenvalue"],
        (dict(temperature_K=float(t), eigenvalue=float(y)) for t, y in curve),
    )

    base = returns / "superconductivity"
    reference = json.loads((base / "full-curve/output.json").read_bytes())["decisions"]
    frontier = json.loads((base / "screen-frontier.json").read_bytes())
    scores = []
    for policy in spec["policies"]:
        record = json.loads((base / policy / "output.json").read_bytes())
        for gate in spec["uses"]:
            g = str(gate)
            counts = transition_service.score(record["decisions"][g], reference[g])
            work = {
                k: record[k]
                for k in (
                    "scalars_consulted",
                    "eigenvalues_consulted",
                    "curve_objects_opened",
                    "arrays_escalated",
                )
            }
            if any(frontier[g][policy][k] != v for k, v in (counts | work).items()):
                raise ValueError(
                    "Per-workchain scores differ from original screening frontier"
                )
            scores.append(dict(policy=policy, gate_K=gate, **counts, **work))
    write_rows(out / "screening.csv", list(scores[0]), scores)
    return dict(
        table=spec["table"],
        table_sha256=spec["sha256"],
        object_sha256=key,
        workchain_uuid=example["workchain_uuid"],
        material=example["material"],
        formula=example["formula"],
        crossing_K=crossing["kelvin"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portfolio", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = args.portfolio.resolve()
    if evidence(root, RC3) != json.loads((root / "result.json").read_bytes()):
        raise ValueError("Retained RC3 scientific return differs")
    inputs = Path(json.loads((root / "selection.json").read_bytes())["inputs"])
    study = root / "six-questions"
    config = json.loads((study / "selection.json").read_bytes())["configuration"]
    returns = study / "artifacts"
    args.out.mkdir(parents=True, exist_ok=True)
    selection = dict(
        portfolio_revision=RC3,
        portfolio_run=root.name,
        rubisco=rubisco(inputs, config["rubisco"], returns, args.out),
        screening=screening(inputs, config["superconductivity"], returns, args.out),
    )
    (args.out / "selection.json").write_text(
        json.dumps(selection, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
