# SPDX-License-Identifier: MPL-2.0
"""One register every 50 ms. Hidden inputs are removed before the first copy."""

from collections import Counter, deque
import random
import time
from .inquiry_live import Session
from .timing_live import Marks
from empirical_lawhood.methods.continued_igus import mask, timing, select, table


def record(d, socket_dir, spec, config):
    session = Session(d, socket_dir, spec["tag"], "A", spec["tie"], config["floor"])
    p = session.players["A"]
    arm = spec["arm"]
    words = Marks()
    current = []
    memory = deque(maxlen=4)
    intervals = []
    routes = []
    counts = Counter()
    offsets = {
        k: random.Random(f"{spec['tie']}/{k}").randrange(2) for k in (0, 1, None)
    }
    turn_tie = random.Random(f"{spec['tie']}/decision").getrandbits(32)
    held = False
    pending = None
    offer = {}

    def packet(m, ns):
        nonlocal held
        for kind, bit, t, packets in words.feed(m):
            if kind == "offer":
                held = bool(bit)
            value = mask(kind, bit, arm, held)
            current.append((kind, value, t, m["sequence"]))
            session.event(
                "mark", kind=kind, visible=value, ct=t, packets=packets, arrival=ns
            )

    p.on_mark = packet
    try:
        session.start()
        m = p.window.state
        tick = int(m["client_time"] * 20)
        origin = tick
        (d / "timing-start").touch(exist_ok=False)
        limit = time.monotonic() + 73
        with (d / "apparatus.tsv").open("rb") as tail:
            while time.monotonic() < limit:
                session.poll()
                # The recorder consumes only the terminal marker from the native audit stream.
                if any(b"\tend\t" in line for line in tail):
                    return dict(
                        slots=session.slot,
                        opened=bool(p.question),
                        released=p.released,
                        table=table(routes),
                    )
                m = p.window.state
                t = m["client_time"] * 1000
                if pending and t >= pending["ct"] * 1000 + 400:
                    age = t - pending["ct"] * 1000
                    receipt = p.terminal.get(pending["seq"], {})
                    hit = m["position"][2] - pending["z"] >= 8
                    valid = (
                        age <= 465
                        and receipt.get("server_received_impulse")
                        == pending["request"]["impulse"]
                    )
                    if valid and not held:
                        routes.append((offer.get("value"), offer["route"], hit))
                    session.event(
                        "height",
                        age=age,
                        valid=valid,
                        lift=hit,
                        seq=pending["seq"],
                        sample=m["sequence"],
                        z=m["position"][2],
                    )
                    pending = None
                if t < (tick + 1) * 50:
                    continue
                new = int(t // 50)
                gap = new > tick + 1
                tick = new
                marks = tuple(current)
                current.clear()
                memory.append((tick, marks))
                old = (
                    memory[0][1]
                    if len(memory) == 4 and memory[0][0] == tick - 3
                    else ()
                )
                session.event(
                    "register",
                    tick=tick,
                    ct=t,
                    frontier=m["sequence"],
                    marks=marks,
                    gap=gap,
                    older=old,
                    age=p.age,
                )
                if tick - origin in (5, 6, 21, 22) and p.opened < (
                    1 if tick - origin < 10 else 2
                ):
                    p.explore()
                for name, bit, at, seq in marks:
                    if name == "offer":
                        session.slot += 1
                        offer = dict(test=bool(bit), at=at)
                        if bit:
                            session.event(
                                "freeze",
                                pairs=routes,
                                ordinary=table(routes),
                                swapped=table(routes, True),
                                intervals=intervals,
                            )
                        p.send("activate", impulse=180)
                    elif name == "advance":
                        offer["advance"] = bit
                    elif name == "cue":
                        offer.update(cue=bit, when=at)
                        if offer["test"]:
                            earlier = next(
                                (
                                    v
                                    for k, v, x, _ in old
                                    if k == "advance" and x >= offer["at"]
                                ),
                                None,
                            )
                            wait = timing(
                                intervals,
                                earlier,
                                bit,
                                t - at,
                                arm,
                                config["latency"],
                                turn_tie,
                            )
                            alt = timing(
                                intervals,
                                None,
                                bit,
                                t - at,
                                arm,
                                config["latency"],
                                turn_tie,
                            )
                            p.send(
                                "read",
                                impulse=181 + wait // 20,
                                detail=dict(
                                    wait=wait,
                                    older=earlier,
                                    alternate=alt,
                                    age=t - at,
                                    tie=turn_tie,
                                ),
                            )
                    elif name == "value":
                        offer["value"] = bit
                        if not offer["test"] and "when" in offer:
                            intervals.append(
                                (offer.get("advance"), offer["cue"], at - offer["when"])
                            )
                if (
                    "when" in offer
                    and "route" not in offer
                    and t - offer["when"] >= 1350
                ):
                    bit = offer.get("value")
                    if offer["test"]:
                        route = select(routes, bit, arm, turn_tie)
                    else:
                        route = (offsets[bit] + counts[bit]) % 2
                        counts[bit] += 1
                    offer["route"] = route
                    pending = p.send(
                        "route",
                        impulse=252 + route,
                        detail=dict(
                            choice=route,
                            value=bit,
                            age=t - offer["when"],
                            tie=turn_tie,
                            blind=select(routes, None, arm, turn_tie),
                            swap=select(routes, bit, "reassigned", turn_tie),
                            invert=select(
                                routes,
                                1 - bit if bit is not None else None,
                                arm,
                                turn_tie,
                            ),
                        ),
                    )
                if offer.get("test") and "route" in offer:
                    p.release()
        raise TimeoutError("unsealed timing window")
    finally:
        session.close()
