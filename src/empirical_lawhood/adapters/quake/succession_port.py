# SPDX-License-Identifier: MPL-2.0
"""Typed E16 ordinary observations. Cross-room calibration uses received positions."""

from copy import deepcopy
import hashlib

from .practice_port import OrdinaryWindow

PORT = dict(
    motion=["anonymous track", "Quake axis", "signed displacement >=4 Quake units"],
    objects=["anonymous track", "axis", "8 Quake unit bin"],
    gate=["own vertical displacement", "4 Quake units"],
    receivers={
        "s6": "degrees, periodic",
        "s7": "degrees, periodic",
        "s14": "ordinary numeric",
        "s18": "ordinary category",
    },
    operations="seven E15 native motor vectors or ordinary public x/q",
    dose="integrated native milliseconds",
    horizon="next ordinary decision window",
)


class ScopedWindow(OrdinaryWindow):
    def __init__(self, role, salt):
        super().__init__(role)
        self.salt = salt
        self.keys = {}
        self.ties = {}

    def handle(self, key):
        key = str(key)
        if key not in self.keys:
            self.keys[key] = (
                "t" + hashlib.sha256(f"{self.salt}/{key}".encode()).hexdigest()[:16]
            )
            for axis in range(3):
                self.ties[f"{self.keys[key]}.{axis}"] = f"{key}.{axis}"
        return self.keys[key]

    def view(self, identity):
        obs = super().view(identity)
        obs["objects"] = {
            self.handle(k.split(".")[0]) + "." + k.split(".")[1]: v
            for k, v in obs["objects"].items()
        }
        if obs["motion"]:
            k, *tail = obs["motion"]
            obs["motion"] = [self.handle(k), *tail]
        return obs

    def scene_book(self):
        return {self.handle(k): v for k, v in self.scene.items()}


def calibration(old, new):
    # A quiescent, uniquely co-located visible point in two copies of the same room.
    # Only match exact positions. Coincident, moved and missing objects stay unbound.
    def index(book):
        result = {}
        for k, v in book.items():
            result.setdefault(tuple(v), []).append(k)
        return result

    a, b = index(old), index(new)
    return {
        v[0]: b[pos][0]
        for pos, v in a.items()
        if len(v) == 1 and len(b.get(pos, [])) == 1
    }


def translate_memory(memory, mapping):
    def key(k):
        src, dot, axis = k.partition(".")
        return mapping.get(src, src) + dot + axis

    m = deepcopy(memory)
    for r in m["rows"]:
        r["objects"] = {key(k): v for k, v in r["objects"].items()}
        if r["motion"]:
            r["motion"][0] = key(r["motion"][0])
        if r["probe"] and len(r["probe"]) > 1:
            r["probe"][1] = key(r["probe"][1])
    for r in m["repairs"]:
        r["feature"] = key(r["feature"])
    return m
