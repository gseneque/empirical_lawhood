# SPDX-License-Identifier: MPL-2.0
"""Locate a demonstrated failed transfer condition separately from the next missing measurement."""
STAGES=("expression","assembly","activation","leaf","growth")


def stage_diagnosis(stages):
    if set(stages)!=set(STAGES) or any(v not in ("observed","limiting","absent","unknown","unchanged")
                                        for v in stages.values()):
        raise ValueError("Assign each biological stage using the source evidence")
    failed=next((k for k in STAGES if stages[k] in ("limiting","absent")),None)
    missing=next((k for k in STAGES if stages[k]=="unknown"),None)
    return failed,missing
