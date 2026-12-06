# SPDX-License-Identifier: CC-BY-4.0
"""Source-locked reductions, explicit scientific outcomes and method provenance."""
import csv
import hashlib
import io
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from empirical_lawhood.domains.rubisco.archive_investigations.specificity import joint, mixed_product_specificity
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_model import solve_four_state
from empirical_lawhood.methods.doob_response.assessment import contrast_decision, least_cost_policy, preparation_loss
from empirical_lawhood.methods.doob_response.jump import jump_bracket
from empirical_lawhood.methods.marked_process.consequences import empirical_residual


METHODS = {
    "joint": joint, "four_state": solve_four_state, "doob": jump_bracket,
    "marked": empirical_residual, "equivalence": contrast_decision,
    "cost": least_cost_policy, "projection": preparation_loss, "mixed_products": mixed_product_specificity,
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encoded(value):
    def numeric(x):
        if isinstance(x, np.generic):
            return x.item()
        raise TypeError(type(x).__name__)
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       default=numeric, separators=(",", ":")) + "\n").encode()


def fingerprint(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def number(value):
    if value in ("", "NA", "NaN", None):
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Nonfinite source value {value}")
    return result


def above(low, high, cutoff=0, *, inclusive=False):
    if low is not None and (low >= cutoff if inclusive else low > cutoff):
        return True
    if high is not None and (high < cutoff if inclusive else high <= cutoff):
        return False
    return None


@dataclass
class Context:
    spec: dict
    paths: dict
    root: Path
    scratch: Path
    parents: dict
    calls: set

    @property
    def p(self):
        return self.spec["parameters"]

    def file(self, key):
        if key not in self.spec["inputs"]:
            raise ValueError(f"Undeclared input {key} for {self.spec['id']}")
        return self.paths[key]

    def rows(self, key):
        return table(self.file(key))

    def call(self, method, *args, **kwargs):
        if method not in self.spec["methods"]:
            raise ValueError(f"Undeclared scientific method {method}")
        value = METHODS[method](*args, **kwargs)
        self.calls.add(method)
        return value


def case(key, unit, locator, before, after, **details):
    """Truth values mean the exact predicate named in this row, with None for insufficient evidence."""
    if not key or not unit or not locator:
        raise ValueError("Every scientific decision requires its assignment, independent unit and source locator")
    for value in (before, after):
        if value is not None and not isinstance(value, (bool, np.bool_)):
            raise TypeError("A case needs a Boolean verdict or an explicit missing value")
    return dict(assignment=str(key), unit=str(unit), locator=str(locator),
                before=None if before is None else bool(before),
                after=None if after is None else bool(after), **details)


def csv_output(rows):
    names = list(dict.fromkeys(name for row in rows for name in row))
    stream = io.StringIO(newline="")
    w = csv.DictWriter(stream, fieldnames=names, lineterminator="\n")
    w.writeheader()
    for row in rows:
        w.writerow({k: encoded(v).decode().strip() if isinstance(v, (dict, list, tuple)) else v
                    for k, v in row.items()})
    return stream.getvalue().encode()
