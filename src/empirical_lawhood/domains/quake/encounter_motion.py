# SPDX-License-Identifier: MPL-2.0
"""Investigator forecasts on the ordinary client's represented motion clock."""

from collections import Counter
import math
from statistics import mean

from empirical_lawhood.methods.online_graining import TimedHistory
from empirical_lawhood.methods.online_receivers import MAX_BLIND_SECONDS

HORIZON = 0.25
LAST_ENDPOINT = 0.275
GRAVITY = 800.0
CELL = 64.0
EMBARGO = 0.30


class MotionWindows:
    def __init__(self):
        self.history = TimedHistory()
        self.stops = {}
        self.region = self.life = self.previous = self.origin = None
        self.rows = []

    def interrupt(self, reason, *, forget_map=True):
        if self.origin:
            self.rows.append({**self.origin, "status": reason})
        self.origin = self.life = self.previous = None
        self.history.rows.clear()
        if forget_map:
            self.stops.clear()

    def observe(self, e, state):
        region = (
            state.get("world_instance"),
            state.get("world_generation"),
            state.get("bridge_instance"),
            state.get("connection_generation"),
            e.get("continuity_generation"),
        )
        life = (*region, state.get("body_generation"))
        if self.region != region or (self.life is not None and self.life != life):
            self.interrupt(
                "body, connection or continuity change",
                forget_map=self.region != region,
            )
        self.region = region
        t = state.get("represented_client_prediction_time")
        pos, velocity = state.get("position"), state.get("velocity")
        if (
            e.get("infrastructure_exposure") is not False
            or (state.get("health") or 0) <= 0
        ):
            self.interrupt("assistance, death or unavailable health", forget_map=False)
            return
        if (
            None in life
            or not pos
            or not velocity
            or t is None
            or len(pos) != 3
            or len(velocity) != 3
            or any(v is None or not math.isfinite(v) for v in (*pos, velocity[2], t))
        ):
            self.interrupt("missing measurement")
            return
        if self.previous and not 0 <= t - self.previous[0] <= MAX_BLIND_SECONDS:
            self.interrupt("clock or observation gap")
        self.life = life
        seq, vz, z = e["sequence"], velocity[2], pos[2]
        cell = (math.floor(pos[0] / CELL), math.floor(pos[1] / CELL))
        if self.previous and self.previous[1] < 0 and vz == 0:
            self.stops[cell] = (seq, z)
        self.previous = (t, vz)
        obs = {
            "sequence": seq,
            "source_time": t,
            "clock_id": region,
            "context_id": life,
            "payload_sha256": e["payload_sha256"],
            "values": [vz],
        }
        self.history.append(obs)
        if self.origin is None:
            if vz <= -100:
                witness = self.history.witness(obs, HORIZON)
                stop = self.stops.get(cell)
                self.origin = {
                    "start": seq,
                    "t": t,
                    "z": z,
                    "vz": vz,
                    "body": life[-1],
                    "cell": cell,
                    "past": None,
                    "local_stop": stop,
                }
                if witness:
                    point = witness["observation"]
                    self.origin["past"] = (
                        point["sequence"],
                        witness["following"]["sequence"],
                        float(witness["actual_seconds"]),
                        point["values"][0],
                    )
            return
        origin = self.origin
        dt = t - origin["t"]
        if dt < HORIZON:
            return
        if dt > LAST_ENDPOINT:
            self.interrupt("late endpoint", forget_map=False)
            return
        velocity_z = origin["vz"] * dt
        gravity = velocity_z - 0.5 * GRAVITY * dt**2
        pred = {"persistence": 0.0, "velocity": velocity_z, "gravity": gravity}
        if origin["past"]:
            _, _, lag, earlier = origin["past"]
            pred["earlier_velocity"] = (
                velocity_z + 0.5 * (origin["vz"] - earlier) / lag * dt**2
            )
        stop = origin["local_stop"]
        available = "no earlier stop in cell"
        if stop:
            available = "remembered stop above origin"
            if stop[1] <= origin["z"]:
                available = "admitted"
                pred["stopping_height"] = max(gravity, stop[1] - origin["z"])
        self.rows.append(
            {
                **origin,
                "status": "scored",
                "end": seq,
                "elapsed": dt,
                "end_vz": vz,
                "observed": z - origin["z"],
                "predictions": pred,
                "stop_support": available,
            }
        )
        self.origin = None


def scores(rows):
    if not rows:
        return {"count": 0, "mean_absolute_quake_units": None}
    common = set.intersection(*(set(r["predictions"]) for r in rows))
    return {
        "count": len(rows),
        "mean_absolute_quake_units": {
            k: mean(abs(r["predictions"][k] - r["observed"]) for r in rows)
            for k in sorted(common)
        },
    }


def paired(rows, key, baseline):
    common = [r for r in rows if key in r["predictions"]]
    gains = [
        abs(r["predictions"][baseline] - r["observed"])
        - abs(r["predictions"][key] - r["observed"])
        for r in common
    ]
    return {
        **scores(common),
        "assigned_complete": len(rows),
        "without_witness": len(rows) - len(common),
        "baseline": baseline,
        "closer": sum(g > 0 for g in gains),
        "equal": gains.count(0),
        "worse": sum(g < 0 for g in gains),
        "mean_absolute_error_reduction": mean(gains) if gains else None,
    }


def motion_summary(rows):
    complete = [r for r in rows if r["status"] == "scored"]
    late = [r for r in complete if r["forward_evaluation"]]
    return {
        "assigned": len(rows),
        "dispositions": dict(Counter(r["status"] for r in rows)),
        "complete": scores(complete),
        "endpoint_zero": scores([r for r in complete if r["end_vz"] == 0]),
        "endpoint_nonzero": scores([r for r in complete if r["end_vz"] != 0]),
        "earlier_velocity": paired(complete, "earlier_velocity", "velocity"),
        "stop_support": dict(Counter(r["stop_support"] for r in complete)),
        "stopping_height": paired(complete, "stopping_height", "gravity"),
        "forward_stopping_height": paired(late, "stopping_height", "gravity"),
    }
