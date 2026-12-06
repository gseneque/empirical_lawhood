# SPDX-License-Identifier: CC-BY-4.0
"""Source coordinates, immutable tables and material identities shared by the five analyses."""
import csv
import hashlib
import io
import json
import re
import subprocess
from collections import Counter
from fractions import Fraction
from functools import reduce
from math import gcd, lcm
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"Conflicting output at {path}. Select a fresh run.")
        return
    with path.open("xb") as output:
        output.write(payload)


def write_json(path, obj):
    save(path, (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2)+"\n").encode())


def write_table(path, rows):
    if not rows:
        raise ValueError(f"Empty scientific table {path.name}")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=tuple(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    save(path, output.getvalue().encode())


def pdf_text(path, page=None):
    selection = ["-f",str(page),"-l",str(page)] if page else []
    return subprocess.check_output(["pdftotext", "-layout", *selection, str(path), "-"]).decode()


def composition(formula):
    """Reduce element ratios, including nested parenthesised formulas, without rounding stoichiometry."""
    tokens = re.findall(r"[A-Z][a-z]?|\d+(?:\.\d+)?|[()]", formula)
    if "".join(tokens) != formula:
        raise ValueError(f"Unsupported material formula {formula!r}")
    stack = [Counter()]
    i = 0
    while i < len(tokens):
        token = tokens[i]
        i += 1
        if token == "(":
            stack.append(Counter())
            continue
        if token == ")":
            if len(stack) == 1:
                raise ValueError(formula)
            group = stack.pop()
        elif token[0].isupper():
            group = {token: Fraction(1)}
        else:
            raise ValueError(formula)
        factor = Fraction(1)
        if i < len(tokens) and tokens[i][0].isdigit():
            factor = Fraction(tokens[i])
            i += 1
        for element, amount in group.items():
            stack[-1][element] += amount * factor
    # The 3DSC release includes explicit zero-occupancy sites at alloy endpoints.
    # Retain the original formula in the source table, and omit those sites from the physical ratio.
    if len(stack) != 1:
        raise ValueError(formula)
    stack[0] = +stack[0]
    if not stack[0]:
        raise ValueError(formula)
    denom = lcm(*(v.denominator for v in stack[0].values()))
    amounts = {el: int(v*denom) for el,v in stack[0].items()}
    factor = reduce(gcd, amounts.values())
    return tuple(sorted((el,n//factor) for el,n in amounts.items()))


def formula_key(formula):
    return "".join(el+(str(n) if n!=1 else "") for el,n in composition(formula))


def case(key, unit, locator, metric, units, threshold, before, after):
    """CSV bridge for the EL reader. Empty endpoints denote a genuinely unobserved value."""
    def limits(value):
        return value if isinstance(value,tuple) else (value,value)
    a,b = limits(before)
    c,d = limits(after)
    return dict(assignment=key,independent_unit=unit,locator=locator,metric=metric,unit=units,
                strict_threshold=threshold,baseline_low=a,baseline_high=b,return_low=c,return_high=d)
