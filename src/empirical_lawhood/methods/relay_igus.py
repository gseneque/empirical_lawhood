# SPDX-License-Identifier: MPL-2.0
"""Estimate dose responses from local displacements. No assignment or truth input."""

from statistics import median


def centers(values):
    z = sorted(v for v in values if v is not None)
    if len(z) < 4:
        raise ValueError("too few paired calibration readings")
    at = max(range(1, len(z)), key=lambda k: z[k] - z[k - 1])
    if min(at, len(z) - at) < 2 or z[at] - z[at - 1] <= 1:
        raise ValueError("unresolved response bands")
    return [median(z[:at]), median(z[at:])]


def classify(z, bands):
    if z is None or not bands:
        return None
    matches = [i for i, center in enumerate(bands) if abs(center - z) <= 0.5]
    return matches[0] if len(matches) == 1 else None


def fit(observations):
    first = centers(o["first"] for o in observations)
    second = centers(o["second"] for o in observations)
    drive = []
    for k in (0, 1):
        row = []
        for pulse in (2, 4):
            y = [
                o["height"]
                for o in observations
                if o["drive"] == pulse
                and o["height"] is not None
                and classify(o["first"], first) == k
            ]
            if len(y) < 2:
                raise ValueError("insufficient drive observations")
            row.append(median(y))
        drive.append(row)
    return dict(first=first, second=second, drive=drive)


def posterior(z, bands):
    k = classify(z, bands)
    return dict(mode=k, probability=0.5 if k is None else (0.05, 0.95)[k])


def consult(value, model, tie):
    # This call has no access to the old observation, participant caches or trial arm.
    prob = posterior(value, model["first"])["probability"]
    weights = (1 - prob, prob)
    heights = [
        sum(w * row[i] for w, row in zip(weights, model["drive"], strict=True))
        for i in (0, 1)
    ]
    chance = [
        sum(
            w
            for w, row in zip(weights, model["drive"], strict=True)
            if 7 <= row[i] <= 9
        )
        for i in (0, 1)
    ]
    choice = tie % 2 if chance[0] == chance[1] else int(chance[1] > chance[0])
    return dict(
        record=value, forecast=heights, docking=chance, tie=tie, drive=(2, 4)[choice]
    )


def retention(value, model, arm):
    """Successive contents of the single answer field, ending at consultation."""
    if arm in ("M", "M′"):
        return [value, None]
    if arm == "R":
        return [value, None, value]
    if arm == "F":
        k = classify(value, model["first"])
        return [value, None if k is None else model["first"][1 - k]]
    if arm in ("S", "S′"):
        return [value, value]
    return [value]


def intervention(value, model, arm):
    return retention(value, model, arm)[-1]
