# SPDX-License-Identifier: MPL-2.0
"""Admissible phonon, temperature and phase conditions for archive searches."""
from decimal import Decimal, InvalidOperation
import re

import numpy as np

ACTIONS = ("phase", "phonon", "fine")
AUXILIARY = {"phase", "phonon"}
GATE = Decimal("5")


def sampled_stability(path):
    if not path.exists():
        return "missing-path"
    lines = path.read_text().splitlines()
    header = re.fullmatch(r"\s*&plot\s+nbnd=\s*(\d+),\s*nks=\s*(\d+)\s*/\s*", lines[0])
    if not header:
        return "invalid-path"
    nband, nq = map(int, header.groups())
    values = np.fromstring(" ".join(lines[1:]), sep=" ")
    if (
        len(values) != nq * (3 + nband)
        or not np.isfinite(values).all()
        or not nq
        or not nband
    ):
        return "invalid-path"
    q, nu = np.split(values.reshape(nq, -1), [3], axis=1)
    gamma = np.max(np.abs(q), axis=1) < 1.0e-8
    if not np.any(gamma):
        return "missing-gamma"
    if (
        np.any(nu[~gamma] < 0)
        or np.any(np.sum(nu[gamma] < 0, axis=1) > 3)
        or np.any(nu[gamma] <= -35)
    ):
        return "unstable-on-path"
    return "passes-path"


def fine_temperature(path):
    if not path.is_file():
        return None
    entries = []
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split()
        if len(parts) == 2 and Decimal(parts[0]) == Decimal("0.100"):
            try:
                value = Decimal(parts[1])
            except InvalidOperation:
                value = None
            entries.append(
                value
                if value is not None and value.is_finite() and value >= 0
                else None
            )
    return str(entries[0]) if len(entries) == 1 and entries[0] is not None else None


def passes(action, value):
    if action == "phase":
        return value == "matched"
    if action == "phonon":
        return value == "passes-path"
    return value is not None


def ready(proof, mask=False):
    matched = proof.get("phase") == "matched" or (
        not mask and proof.get("repair", {}).get("status") == "matched"
    )
    if (
        matched
        and proof.get("phonon") == "passes-path"
        and proof.get("fine") is not None
    ):
        return Decimal(proof["fine"]) > 5
    return None
