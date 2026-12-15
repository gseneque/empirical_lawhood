# SPDX-License-Identifier: MPL-2.0
"""Fit the usefulness of a costly check from the participant's prior lifts."""


def fit(experience):
    model = {}
    for delay in (0, 1):
        for old in (0, 1, None):
            key = f"{delay}/{old}"
            rates = []
            for action in (0, 1):
                data = [
                    v
                    for t, age, c, v in experience
                    if t == delay
                    and c == action
                    and (old is None or age is not None and int(age > 0.65) == old)
                    and v is not None
                ]
                rates.append([sum(data), len(data)])
            model[key] = rates
    return model


def choose(model, delay, age, local, letter):
    key = None if age is None else int(age > 0.65)
    if delay is None:
        return dict(check=0, forecast=None, initial=local)
    rates = model[f"{delay}/{key}"]
    p = [(x + 1) / (n + 2) for x, n in rates]
    return dict(
        check=int(p[1] > p[0]),
        forecast=p,
        initial=local if letter is None else int(letter == "q"),
    )


def intervene(model, delay, age, local, letter, arm, matched):
    if arm == "swapped":
        model = {f"{d}/{x}": model[f"{d}/{1 - x}"] for d in (0, 1) for x in (0, 1)} | {
            f"{d}/None": model[f"{d}/None"] for d in (0, 1)
        }
    visible = None if arm in ("mask", "restore") else age
    if arm == "restore":
        visible = age
    payload = None if arm == "local" else letter
    choice = choose(model, delay, visible, local, payload)
    choice["check"] = {"check": 1, "rely": 0, "rate": matched}.get(arm, choice["check"])
    return dict(age=visible, local=local, letter=payload, delay=delay, **choice)
