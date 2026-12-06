# SPDX-License-Identifier: MPL-2.0
"""First-discovery accounting for assigned assay slots on their real batch clock."""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Attempt:
    enzyme: str
    attempt: str
    batch: str
    rate: Decimal | None
    below_half: bool = False

    def __post_init__(self):
        if not all((self.enzyme,self.attempt,self.batch)) or (self.rate is not None
                and (not self.rate.is_finite() or self.rate<0 or self.below_half)):
            raise ValueError("Invalid assay attempt or contradictory outcome")


def budgeted_batches(batches,threshold):
    if threshold<Decimal("0.5"):
        raise ValueError("Threshold-only evidence cannot resolve this cutoff")
    seen=set()
    rows=[]
    charged=0
    first=None
    prior_open=False
    for batch in batches:
        if not batch or len({a.batch for a in batch})!=1:
            raise ValueError("Supply complete nonempty batches")
        for a in batch:
            if (a.batch,a.attempt) in seen:
                raise ValueError("A single assay slot was charged twice")
            seen.add((a.batch,a.attempt))
        charged+=len(batch)
        hits=[a.enzyme for a in batch if a.rate is not None and a.rate>threshold]
        unknown=sum(a.rate is None and not a.below_half for a in batch)
        if hits and first is None:
            first=charged
        rows.append(dict(batch=batch[0].batch,assigned_slots=len(batch),cumulative_slots=charged,
            numeric=sum(a.rate is not None for a in batch),threshold_only=sum(a.below_half for a in batch),
            unresolved=unknown,verified_hits=len(hits),hit_ids="|".join(hits),first_observed_hit_cost=first,
            possible_earlier_unobserved_hit=prior_open,terminal="observed hit" if first is not None else
            ("right-censored observed search; unmeasured assignments" if unknown or prior_open else "no hit in complete measured batch")))
        prior_open=prior_open or bool(unknown)
    return rows
