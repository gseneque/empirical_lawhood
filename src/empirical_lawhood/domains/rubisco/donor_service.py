# SPDX-License-Identifier: MPL-2.0
"""Experiment choice among paired historical substitutions on the Arctic gas grid."""
from itertools import product
from math import isfinite
from decimal import Decimal

from empirical_lawhood.methods.finite_observation import discriminate


def prepare(rows, spec):
    grid = {}
    published = {}
    for row in rows:
        is_control = row["substitution"] == "published" and row["donor"] == spec["published_control"]
        if row["substitution"] != spec["substitution"] and not is_control:
            continue
        point = tuple(int(row[k]) for k in ("temperature_c", "co2_uM", "oxygen_uM"))
        key = (row["model"], point)
        donor = row["donor"]
        rates = [row["form_II"], row["form_IAc"]]
        if is_control:
            if key in published or not all(isfinite(float(v)) for v in rates):
                raise ValueError("duplicate or invalid published control")
            published[key] = rates
            continue
        if donor in grid.setdefault(key, {}) or not all(isfinite(float(v)) for v in rates):
            raise ValueError("duplicate or invalid paired donor rates")
        grid[key][donor] = rates
    roster = sorted(next(iter(grid.values())))
    points = {p for _, p in grid}
    if (len(roster) != spec["roster"] or len(points) != spec["conditions"]
            or set(grid) != set(product(spec["channels"], points)) or set(published) != set(grid)
            or any(sorted(v) != roster for v in grid.values())):
        raise ValueError("incomplete paired archive census")
    return {"subjects": roster, "grid": [
        {"channel": mode, "condition": point, "rates": grid[mode, point], "published_rates": published[mode, point]}
        for mode, point in sorted(grid)]}


def outcomes(rates, error):
    """Closed marginal rectangles; a tie requires an attainable nonnegative equality."""
    ii, ia = (Decimal(str(value)) for value in rates)
    error = Decimal(str(error))
    a, b, c, d = ii - error, ii + error, ia - error, ia + error
    labels = set()
    if a < 0 and c < 0:
        labels.add("both negative")
    if b >= 0 and b > c:
        labels.add("II")
    if d >= 0 and d > a:
        labels.add("IAc")
    if max(a, c, 0) <= min(b, d):
        labels.add("tie")
    return labels


def design(description, *, channel, temperatures, oxygen, error, read_work, setup_work, target=None):
    subjects = description["subjects"]
    targets = None
    direct = None
    if target is not None:
        source, = (r for r in description["grid"] if r["channel"] == "canonical-net" and list(r["condition"]) == target)
        targets = [next(iter(outcomes(source["rates"][s], 0))) for s in subjects]
        direct = all(outcomes(source["rates"][s], error) == {v} for s, v in zip(subjects, targets, strict=True))
    actions = []
    for row in description["grid"]:
        t, co2, o2 = row["condition"]
        if row["channel"] == channel and t in temperatures and o2 <= oxygen and [t, co2, o2] != target:
            name = f"T{t}-C{co2}-O{o2}"
            actions.append((name, t, tuple(outcomes(row["rates"][s], error) for s in subjects)))
    if not actions:
        raise ValueError("requested gas preparation is absent")
    result = discriminate(subjects, actions, read_work=read_work, setup_work=setup_work, targets=targets)
    # Replay every attainable branch for each true donor, independently of the
    # optimizer's belief states. A wrong leaf invalidates the certificate.
    if result["adaptive"] is not None:
        table = {name: returns for name, _, returns in actions}
        for i, donor in enumerate(subjects):
            work = [result["adaptive"]["tree"]]
            while work:
                node = work.pop()
                if "observe" in node:
                    name = node["observe"]
                    work.extend(node["on"][v] for v in table[name][i])
                elif list(node.values()) != [donor if targets is None else targets[i]]:
                    raise ArithmeticError("observation tree returned the wrong receiver verdict")
        panel = result["fixed"]["panel"]
        for i in range(len(subjects)):
            for j in range(i):
                if (targets is None or targets[i] != targets[j]) and not any(table[n][i].isdisjoint(table[n][j]) for n in panel):
                    raise ArithmeticError("fixed panel does not separate the donor pair")
    return dict(channel=channel, temperatures_c=temperatures, oxygen_ceiling_uM=oxygen,
                error_per_rate=error, read_work=read_work, first_temperature_setup_work=setup_work,
                eligible_settings=len(actions), target=target, target_verdicts=targets,
                direct_target_read_guarantees_nominal_verdict=direct, **result)


def frontier(description, spec):
    menu = product(spec["channels"], spec["preparations_c"], spec["oxygen_ceilings_uM"],
                   spec["errors"], spec["first_temperature_setup_work"])
    return [design(description, channel=c, temperatures=t, oxygen=o, error=e,
                   read_work=spec["setting_work"], setup_work=s) for c, t, o, e, s in menu]


def choices(rows):
    """Optimize over feasible descriptions and preparations at a common error and price."""
    results = []
    for error, setup in sorted({(r["error_per_rate"], r["first_temperature_setup_work"]) for r in rows}):
        menu = []
        for r in rows:
            if (r["error_per_rate"], r["first_temperature_setup_work"]) != (error, setup):
                continue
            for policy in ("fixed", "adaptive"):
                if r[policy] is not None:
                    menu.append({"policy": policy, "signal": r["channel"], "allowed_temperatures": r["temperatures_c"],
                                 "oxygen_ceiling_uM": r["oxygen_ceiling_uM"], "work": r[policy]["worst_work"]})
        best = min((v["work"] for v in menu), default=None)
        results.append({"error": error, "setup_price": setup, "minimum": best,
                        "achievers": [entry for entry in menu if entry["work"] == best]})
    return results


def targeted(description, spec):
    control = spec["published_control"]
    expanded = {"subjects": [*description["subjects"], control],
                "grid": [dict(r, rates={**r["rates"], control: r["published_rates"]}) for r in description["grid"]]}
    results = []
    for label, models in (("six-paired-donors", description), ("six-plus-published", expanded)):
        for target, error in product(spec["target_conditions_c_co2_o2"], spec["errors"]):
            result = design(models, channel="canonical-net", temperatures=spec["use_preparation_c"],
                            oxygen=spec["use_oxygen_ceiling_uM"], error=error, read_work=spec["setting_work"],
                            setup_work=0, target=target)
            results.append(dict(result, roster=label, models=models["subjects"]))
    return results


def deliver(description, spec, error):
    return design(description, channel=spec["use_channel"], temperatures=spec["use_preparation_c"],
                  oxygen=spec["use_oxygen_ceiling_uM"], error=error, read_work=spec["setting_work"],
                  setup_work=spec["first_temperature_setup_work"][0])
