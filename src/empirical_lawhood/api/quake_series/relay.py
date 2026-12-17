# SPDX-License-Identifier: MPL-2.0
"""Operator entry for the E22 two-question apparatus."""

from empirical_lawhood.adapters.quake.practice_custody import read
from empirical_lawhood.adapters.quake.relay_readout import summary
from empirical_lawhood.adapters.quake.relay_design import signs


def require_crossed(assignment, calibration, rehearsal=None):
    """Bind checks to actual recordings without editing either predecessor."""
    signs(assignment.get("prefix_block"), 0)
    seen = set(assignment["seals"].values())
    for path in (calibration, rehearsal):
        if path is None:
            continue
        q = read(path / "allocation.json")["qualification"]
        signs(q.get("prefix_block"), 0)
        if q.get("practice_access") != "scheduled" or seen.intersection(
            q["seals"].values()
        ):
            raise ValueError("wrong practice or reused founder")
        seen.update(q["seals"].values())
        result = summary(path, persist=False)
        if not result.get("model") or result != read(path / "summary.json"):
            raise ValueError("different predecessor readout")
        rows = [r for r in result["rows"] if r["arm"] != "practice"]
        if path == calibration:
            if (
                len(rows) != 8
                or any(r["arm"] != "S" for r in rows)
                or any(
                    {r[k] for r in rows if r["Y" + n] == 1} != {0, 1}
                    for n, k in (("1", "first"), ("2", "second"))
                )
            ):
                raise ValueError("incomplete challenge of both settings")
        else:
            from .contrasts import relay

            relay(rows)
