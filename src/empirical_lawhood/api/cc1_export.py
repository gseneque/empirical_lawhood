# SPDX-License-Identifier: MPL-2.0
"""Verify path companions, then rebuild CC1 observations from the original endpoints."""

import json
from hashlib import sha256
from pathlib import Path
import numpy as np
from empirical_lawhood.methods.path_likelihood import arrays
from empirical_lawhood.domains.matrix.cc1_response.dynamics import RECEIVERS, transform
from empirical_lawhood.domains.matrix.cc1_response import experiment as ex


def recompute(x):
    raw = x[..., 0, :, :, :] - x[..., 2, :, :, :]
    readings = np.einsum("...chij,kij->...chk", raw, RECEIVERS.conj()).real / 2
    return readings[..., 1, :, :] - readings[..., 0, :, :]


def check(a, b):
    if not np.array_equal(a, b):
        raise ValueError("independent CC1 reconstruction differs")


def export(workspace, report, output):
    out = Path(output)
    if out.is_symlink() or (out.exists() and any(out.iterdir())):
        raise ValueError("select an empty export directory")
    if report["scientific_completion"] != "COMPLETED" or report["study"] not in (
        "matrix-cc1-symmetry",
        "matrix-cc1-response",
    ):
        raise ValueError("requires a complete CC1 path record")
    base = workspace / "artifacts" / "runs" / report["run_id"] / "outputs"
    data = {}
    rows = []
    costs = {}
    for batch in report["batches"]:
        folder = base / batch["operation"]
        raw = (folder / "arrays.bin").read_bytes()
        if sha256(raw).hexdigest() != batch["array"]["value"]["sha256"]:
            raise ValueError("CC1 array hash mismatch")
        original = json.loads((folder / "product.json").read_bytes())["value"]
        result = json.loads(original["measurement_json"])
        v = arrays.decode(raw, result["array_manifest"])
        phase = batch["phase"]
        root = batch["first_root"]
        stats = costs.setdefault(
            phase,
            dict(
                cpu=0.0,
                intervals=0,
                bytes=0,
                largest=0,
                expanded=0,
                count=0,
                peak_rss_kib=0,
            ),
        )
        stats["cpu"] += batch["execution_seconds"]["cpu"]
        stats["intervals"] += batch["native_intervals"] or 0
        stats["bytes"] += len(raw)
        stats["largest"] = max(stats["largest"], len(raw))
        stats["expanded"] = max(stats["expanded"], sum(x.nbytes for x in v.values()))
        stats["count"] += 1
        stats["peak_rss_kib"] = max(
            stats["peak_rss_kib"], result.get("process_peak_rss_kib", 0)
        )
        if v["root"].tolist() != [root] or (phase, root) in data:
            raise ValueError("replaced CC1 roster")
        rows.append(
            dict(
                root=root,
                phase=phase,
                failure=batch["root_failures"],
                digest=sha256(raw).hexdigest(),
            )
        )
        if not len(v["evaluable_root"]):
            continue
        row = {
            k: a[0]
            for k, a in v.items()
            if k not in ("root", "evaluable_root", "split")
        }
        if "endpoint" in row:
            d = recompute(row["endpoint"])
            check(
                row["increments"],
                row["endpoint"][..., [0, 2], :, :, :]
                - row["endpoint"][..., 1:2, :, :, :],
            )
            if "reading" in row:
                check(row["reading"], d)
                states = row["saved"]
                check(row["endpoint"], states[..., 1, 0, 2, :, :])
                if abs(transform(states[:, 0]) - states[:, 2]).max() > 1e-12:
                    raise ValueError("independent covariance failure")
            elif phase == "shoot":
                check(
                    row["shooting"],
                    np.stack([d[0, :, 1:], abs(d[0, :, 1:])], axis=1).mean(0),
                )
            else:
                check(row["b"], d[..., 1:, :])
            if "c" in row:
                check(row["c"], recompute(row["c_endpoint"])[..., -1, :])
                check(
                    row["c_increments"],
                    row["c_endpoint"][..., [0, 2], :, :, :]
                    - row["c_endpoint"][..., 1:2, :, :, :],
                )
        data[phase, root] = {
            k: v
            for k, v in row.items()
            if k not in ex.EXCLUDE_REDUCTION and k != "saved"
        }
    if report["study"] == "matrix-cc1-response":
        settings = json.loads(
            (workspace / "artifacts/inputs/definition.json").read_text()
        )
        options = dict(settings["parameters"], first_root=settings["first_root"])
        model = report["development"]["measurement"]["model"]
        for (phase, root), a in data.items():
            if phase != "evaluate":
                continue
            observed = data["observe", root]
            p = data["predict", root]
            shot = data["shoot", root]
            check(p["issue_hash"], shot["issue_hash"])
            check(a["shot_hash"], shot["shot_hash"])
            for k, v in ex.predict(observed, model, options).items():
                check(p[k], v)
                check(a[k], v)
            check(a["shooting"], shot["shooting"])
            if abs(a["delivered"] - p["vectors"]).max() > 1e-12:
                raise ValueError("lost CC1 delivery")
    out.mkdir(parents=True, exist_ok=True)
    for stage in ("evaluate", "develop", "observe"):
        subset = sorted((r, v) for (phase, r), v in data.items() if phase == stage)
        if subset:
            joined = {k: np.stack([v[k] for _, v in subset]) for k in subset[0][1]}
            np.savez_compressed(
                out / (stage + ".npz"), root=np.array([r for r, _ in subset]), **joined
            )
    for name, v in (("report", report), ("census", rows), ("costs", costs)):
        (out / (name + ".json")).write_text(
            json.dumps(v, allow_nan=False, sort_keys=True) + "\n"
        )
    return costs
