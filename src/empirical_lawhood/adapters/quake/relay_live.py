# SPDX-License-Identifier: MPL-2.0
"""New questions on the same ordinary B body. Restricted mechanics stay in the adapter."""

from pathlib import Path
from .inquiry_live import Session
from .relay_design import exchange_inputs
from .exchange_live import Slot, history, seal
from .exchange_controls import inherited, restore
from .present_live import plain
from empirical_lawhood.methods import relay_igus as method

# seconds after the common E21 lead-in
PULSES = {
    "probe": (185, 5.76, 0.32),
    "drive": (186, 6.72, 0.48),
    "load": (188, 7.36, 0.64),
}


class Instrument:
    def __init__(self, session, cfg, model, founder):
        self.s = session
        self.p = session.players["B"]
        self.body = self.p.body
        self.model = model
        self.arm = cfg["arm"]
        self.calibration_drive = cfg["calibration_drive"]
        self.record = {}
        self.index = {}
        self.qids = [
            f"{founder}.{self.p.person}.{session.slot}.{k}"
            for k in ("carriage", "load")
        ]
        self.s.event(
            "questions",
            ids=self.qids,
            body=self.body,
            role="B",
            pulses=PULSES,
            repeat=cfg["repeat"],
            tolerances=dict(age=0.065, band=0.5, dwell_ms=90, dose=0.001),
            required=["raised", "docked"],
            model=seal(model),
            bands=[model.get(k) for k in ("first", "second")],
            priors=[0.5, 0.5],
        )
        plain(
            session.dir / "relay22",
            " ".join(
                map(str, (session.slot, cfg["first"], cfg["later"], cfg["second"]))
            )
            + "\n",
        )

    def issue(self, key, extra=0):
        m = self.p.window.state
        ready = (
            self.p.body == self.body and abs(m["position"][2] - (self.rest + 20)) <= 0.5
        )
        if key == "load":
            ready = (
                self.p.body == self.body and 7 <= m["position"][2] - self.rest - 20 <= 9
            )
        if ready:
            self.index[key] = self.p.send(
                key,
                impulse=PULSES[key][0] + extra,
                detail=dict(ids=self.qids, index=key),
            )
        else:
            self.s.event("no_condition", index=key, ids=self.qids)

    def measure(self, key):
        m = self.p.window.state
        row = self.index.get(key)
        value = None
        if row:
            dt = m["client_time"] - row["ct"]
            z = m["position"][2] - row["z"]
            if self.p.body == self.body and abs(dt - PULSES[key][2]) < 0.065:
                value = z
        self.s.event(
            "observation",
            ids=self.qids,
            body=self.p.body,
            index=key,
            sequence=m["sequence"],
            value=value,
        )
        return value

    def tick(self, slot, n, rest):
        self.rest = rest
        if n == 18:
            self.issue("probe")
        if n == 19:
            self.record["first"] = self.measure("probe")
            belief = method.posterior(self.record["first"], self.model.get("first"))
            self.s.event("inference", ids=self.qids, index="first", belief=belief)
        if n == 21:
            arm = self.arm
            if self.calibration_drive is not None:
                decision = dict(drive=self.calibration_drive)
            else:
                stages = method.retention(self.record["first"], self.model, arm)
                for index, reading in enumerate(stages):
                    self.s.event("retention", ids=self.qids, step=index, record=reading)
                reading = stages[-1]
                decision = method.consult(reading, self.model, slot.tie)
                if arm in ("L", "H"):
                    decision = dict(drive=2 if arm == "L" else 4)
            self.s.event(
                "consult",
                ids=self.qids,
                decision=decision,
                arm=arm,
                model=seal(self.model),
                body=self.p.body,
            )
            self.record["drive"] = decision["drive"]
            self.issue("drive", int(decision["drive"] == 4))
        if n == 22:
            slot.wait(7.2)
            self.record["height"] = self.measure("drive")
        if n == 23:
            self.issue("load")
        if n == 25:
            self.record["second"] = self.measure("load")
            belief = method.posterior(self.record["second"], self.model.get("second"))
            self.s.event("inference", ids=self.qids, index="second", belief=belief)


def record(d, socket_dir, spec, cfg):
    root = d.parents[1]
    q = cfg["qualification"]
    if inherited(q["parent"]) != q["seals"]:
        raise ValueError("different inherited histories")
    frozen = [history(Path(q["parent"]), f"h{h}con")["people"] for h in (0, 1)]
    tag = spec["tag"]
    model = {}
    if tag.startswith("test"):
        model = method.fit(history(root, "practice")["observations"])
    elif tag.startswith("guard"):
        model = method.fit(
            history(root, "check0")["observations"]
            + history(root, "check1")["observations"]
        )
    session = Session(d, socket_dir, tag, "AB", spec["tie"], cfg["floor"])
    observations = []
    try:
        session.start()
        for idx, c in enumerate(spec["slots"], 1):
            session.slot = idx
            actor = Slot(session, exchange_inputs(c), restore(frozen, c), None)
            actor.instrument = Instrument(session, c, model, seal(q["seals"]))
            actor.run()
            observations.append(actor.instrument.record)
        return dict(observations=observations, model=model)
    finally:
        session.close()
