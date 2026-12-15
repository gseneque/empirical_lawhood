# SPDX-License-Identifier: MPL-2.0
"""Indexed exposed qualification allocations, kept apart from held jobs."""

from empirical_lawhood.adapters.quake.continued_design import qualification


def assigned(study, seed, assignment):
    if study == "continued":
        return qualification(seed, **assignment)
    if study == "exchange":
        if assignment == {"purpose": "relay-acquisition"}:
            from empirical_lawhood.adapters.quake.exchange_design import lineage

            return [j for j in lineage(seed) if not j["tag"].startswith("held")]
        from empirical_lawhood.adapters.quake.exchange_controls import control_jobs

        return control_jobs(seed, **assignment)
    raise ValueError("unknown qualification")
