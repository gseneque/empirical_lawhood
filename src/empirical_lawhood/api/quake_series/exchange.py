# SPDX-License-Identifier: MPL-2.0
"""Verification of an exposed E19c clock or full lineage."""

from empirical_lawhood.adapters.quake.exchange_readout import summary


def verify_lineage(root):
    from empirical_lawhood.adapters.quake.practice_custody import read, atomic

    if read(root / "allocation.json").get("qualification"):
        from empirical_lawhood.adapters.quake.exchange_controls import assess

        if (
            read(root / "allocation.json")["qualification"].get("purpose")
            == "relay-acquisition"
        ):
            from empirical_lawhood.adapters.quake.exchange_controls import acquisition

            result = acquisition(root)
        else:
            result = assess(root)
        atomic(root / "summary.json", result)
        return result
    result = summary(root)
    n = result["total"]["n"]
    if n not in (8, 304):
        raise ValueError("partial calibration or lineage")
    return result
