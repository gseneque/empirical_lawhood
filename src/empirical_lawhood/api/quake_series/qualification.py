# SPDX-License-Identifier: MPL-2.0
"""Indexed exposed qualification allocations, kept apart from held jobs."""

from empirical_lawhood.adapters.quake.continued_design import qualification


def assigned(study, seed, assignment):
    if study == "continued":
        return qualification(seed, **assignment)
    raise ValueError("unknown qualification")
