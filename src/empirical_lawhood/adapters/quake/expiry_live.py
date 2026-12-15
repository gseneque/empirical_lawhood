# SPDX-License-Identifier: MPL-2.0
"""B receives a public delay and may pay for a fresh observation before relying."""

import time
from .inquiry_live import Session
from .exchange_live import history, bank_view, fresh, sender, seal
from .present_live import plain
from empirical_lawhood.methods.expiry_igus import fit, intervene


def trial(s, row, model):
    a, b = s.players.values()
    inbox = {k: {} for k in "AB"}

    def ingest(role, m, ns):
        for x in m.get("public_marks", []):
            sender_id = x["sender"][-1]
            if x["sender"] not in ("EL-A", "EL-B"):
                continue
            pos = x["offset"]
            letter = chr(bytes.fromhex(m["packet_hex"])[pos])
            if letter not in "qx":
                raise ValueError("foreign payload")
            inbox[role][sender_id] = letter
            s.event(
                "receipt",
                role=role,
                source=sender_id,
                letter=letter,
                seq=m["sequence"],
                offset=pos,
                arrival=ns,
            )

    for role, p in s.players.items():
        p.on_mark = lambda m, ns, r=role: ingest(r, m, ns)
        p.reset_question()
        p.window.reset()
    plain(
        s.dir / "slot21",
        " ".join(
            map(
                str,
                (s.slot, row["a"], row["z"], row["delay"], row["old"], row["brief"]),
            )
        )
        + "\n",
    )
    origin = time.monotonic() + 2

    def wait(t):
        s.wait(origin + t)

    wait(-1.7)
    b.explore()
    wait(-1.08)
    b.explore()
    wait(-0.3)
    rest = b.window.state["position"][2]
    if abs(rest - 24) > 1:
        raise ValueError("station did not reset")
    # The personal record retains only the most recent visible change.
    last = None
    at = None
    for k in range(1, 22):
        wait(0.055 * k)
        scene = bank_view(b)
        value = fresh(scene)
        if value is not None:
            if last is not None and last != value:
                at = scene["ct"]
            last = value
        s.event("sample", scene=scene, value=value)
    sign = fresh(bank_view(a))
    if sign is not None:
        sender(s, "A", "q" if sign else "x", "intact", None, dict(scene=bank_view(a)))
    wait(1.58)

    def announced(k):
        return {"q": 1, "x": 0}.get(inbox[k].get("B"))

    delay = announced("B")
    age = b.window.state["client_time"] - at if at is not None else None
    choice = intervene(
        model, delay, age, last, inbox["B"].get("A"), row["arm"], row["matched"]
    )
    s.event(
        "risk",
        choice=choice,
        model=seal(model),
        sample=b.window.state["sequence"],
        body=b.body,
    )
    use_b = 2.80 if delay else 2.08
    use_a = 2.80 if announced("A") else 2.08
    # Dispatches use each receiver's announcement. Missing announcements remain observable.
    schedule = [
        (use_a - 0.32, "power"),
        (use_b - 0.18, "check"),
        (use_b + 0.11, "sample"),
        (use_b + (0.36 if choice["check"] else 0), "route"),
    ]
    new = None
    action = None
    for when, name in sorted(schedule):
        wait(when)
        if name == "power" and announced("A") is not None:
            a.send("power", impulse=182)
        if name == "check" and choice["check"]:
            b.send("check", impulse=180)
        if name == "sample" and choice["check"]:
            scene = bank_view(b)
            new = fresh(scene)
            s.event("checked", scene=scene, level=new)
        if name == "route":
            action = new if new is not None else choice["initial"]
            if action is not None:
                b.send("route", impulse=183 + action, detail=dict(choice=action))
    wait(use_b + 0.65)
    b.release()
    wait(use_b + 0.88)
    b.release()
    wait(use_b + 1.0)
    m = b.window.state
    reached = int(m["position"][2] - rest >= 8)
    s.event("height", seq=m["sequence"], rest=rest, reached=reached)
    wait(4.56)
    return [delay, age, choice["check"], reached]


def record(d, socket_dir, spec, cfg):
    tag = spec["tag"]
    model = (
        fit(history(d.parents[1], "experience")["experience"])
        if tag.startswith("test")
        else fit([])
    )
    s = Session(d, socket_dir, tag, "AB", spec["tie"], cfg["floor"])
    measurements = []
    try:
        s.start()
        for i, row in enumerate(spec["slots"], 1):
            s.slot = i
            measurements.append(trial(s, row, model))
        return dict(experience=measurements, model=model)
    finally:
        s.close()
