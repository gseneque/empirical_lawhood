# SPDX-License-Identifier: MPL-2.0
"""Verification of an exposed E19c clock or full lineage."""

from empirical_lawhood.adapters.quake.exchange_readout import summary


def verify_lineage(root):
    result = summary(root)
    n = result["total"]["n"]
    if n not in (8, 304):
        raise ValueError("partial calibration or lineage")
    return result
