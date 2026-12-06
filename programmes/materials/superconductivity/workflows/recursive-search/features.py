# SPDX-License-Identifier: MPL-2.0
"""Declared composition and cell-size coordinates for the screening study."""
import math
import numpy as np

def features(formula, sites):
    import gemmi
    from census import composition

    v = np.zeros(119)
    counts = composition(formula)
    total = sum(n for _, n in counts)
    for e, n in counts:
        v[gemmi.Element(e).atomic_number] = n / total
    v[0] = math.log1p(int(sites)) / 5
    return v
