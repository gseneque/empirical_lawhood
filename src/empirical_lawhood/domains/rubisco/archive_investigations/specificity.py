# SPDX-License-Identifier: MPL-2.0
"""Paired turnover and specificity decisions, including one-sided calibration bounds."""
from dataclasses import dataclass
from decimal import Decimal

D = Decimal


@dataclass(frozen=True)
class Interval:
    low: Decimal
    high: Decimal | None

    def __post_init__(self):
        if not self.low.is_finite() or self.low < 0 or (self.high is not None and (
                not self.high.is_finite() or self.high < self.low)):
            raise ValueError("Invalid nonnegative scientific interval")


def ratio(changed, parent):
    if changed is None or parent is None or parent.high == 0:
        return None
    lower = D(0) if parent.high is None else changed.low / parent.high
    if changed.high == 0:
        return Interval(lower, D(0))
    upper = None if parent.low == 0 or changed.high is None else changed.high / parent.low
    return Interval(lower, upper)


def joint(turnover, specificity):
    """An interval rectangle is an outer bound. A missing coordinate cannot support advancement."""
    if (turnover is not None and turnover.high is not None and turnover.high <= 1) or (
            specificity is not None and specificity.high is not None and specificity.high < 1):
        return "FAIL"
    if turnover is not None and specificity is not None and turnover.low > 1 and specificity.low >= 1:
        return "ADVANCE"
    return "UNRESOLVED"


def mixed_product_specificity(pga, pgly, co2, oxygen, duration, sites, *, calibrated=True):
    """Each product interval is on blank-corrected integrated product; its flux shares time and sites."""
    if min(co2, oxygen, duration, sites) <= 0:
        raise ValueError("Both dissolved gases, elapsed time and active sites must be positive")
    if not calibrated or pga is None or pgly is None or pgly.high is None or not pgly.high:
        return None
    # (PGA/PGly - 1)/2 is monotone in each channel. Shared time/site denominators cancel.
    lower = max(D(0), pga.low/pgly.high - 1) * oxygen/(2*co2)
    upper = None if pgly.low == 0 or pga.high is None else (pga.high/pgly.low-1)*oxygen/(2*co2)
    if upper is not None and upper < 0:
        raise ValueError("Product bounds imply negative carboxylation")
    return Interval(lower, upper)
