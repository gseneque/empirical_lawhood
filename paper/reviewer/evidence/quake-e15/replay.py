# SPDX-License-Identifier: MPL-2.0
"""Replay successor C using the E15 release and the recorded L05 history."""

import gzip
import hashlib
import json
from copy import deepcopy
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "source"))
from empirical_lawhood.methods.practice_igus import PracticeIGUS


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Digest mismatch for {path.name}")
    return data


def substitute(observation):
    if observation["print_seq"] == 4120 and observation["letter"] == "x":
        return {**observation, "letter": "q"}
    return observation


def request(choice):
    return choice["act"], choice["question"]["dose"] if choice["mode"] == "release" else 0


def main():
    series = json.loads(checked(HERE / "series-seal.json", "fe71629db627661cfba4fe5d2981076a34439faa13fbc76e525b4a57f6f233f8"))
    world = json.loads(checked(HERE / "world-seal.json", series["seals"]["L05-parent"]))
    binding = json.loads(checked(HERE / "release-binding.json", series["release_sha256"]))
    for source in (HERE / "source").rglob("*.py"):
        suffix = "/src/" + source.relative_to(HERE / "source").as_posix()
        expected, = {v for k, v in binding["files"].items() if k.endswith(suffix)}
        checked(source, expected)
    actor = alternative = None
    witnesses = {}
    for chunk in sorted(HERE.glob("events.*.gz")):
        data = checked(chunk, world["files"][chunk.name]["sha256"])
        for line in gzip.decompress(data).splitlines():
            row = json.loads(line)
            kind = row["kind"]
            if kind == "entry":
                # An arriving neighbour clears the outstanding wait and recent mark.
                for participant in (actor, alternative):
                    if participant is not None:
                        participant.waiting = participant.recent_mark = None
                if row["person"] == "C":
                    initial = row["initial"]
                    actor = PracticeIGUS(initial["seed"], initial)
                    alternative = deepcopy(actor)
            if row.get("person") != "C" or actor is None:
                continue
            if kind == "choice":
                n = row["n"]
                observation = row["obs"]
                if n == 225:
                    omit = deepcopy(actor)
                    omitted = [r for r in omit.repairs if r["test"] == test_id]
                    assert len(omitted) == 1
                    omit.repairs.remove(omitted[0])
                    witnesses["without_C34_at_C225"] = omit.choose(observation)["act"]
                actual = actor.choose(observation)
                assert actual == row["decision"]
                if alternative is not None:
                    changed = alternative.choose(substitute(observation))
                    if n == 34:
                        test_id = actual["id"]
                        witnesses["C34"] = [actual["mode"], changed["mode"], actual["act"], changed["act"]]
                    if request(changed) != request(actual):
                        witnesses["first_motor_divergence"] = n
                        alternative = None
                if n == 225:
                    assert actual["repair"] == test_id
                    witnesses["C225"] = actual["act"]
            if kind == "outcome" and row.get("result") is not None:
                receipt = row["receipt"]
                ms = receipt.get("server_applied_ms", 0)
                ok = receipt.get("ordinary_command_dispatched", False) if actual["act"] in ("x", "q") else ms > 0
                exposure = {"ok": ok, "ms": ms}
                observed = actor.finish(row["obs"], exposure)
                assert observed == {k: v for k, v in row["result"].items() if k not in ("applied", "end_server")}
                if alternative is not None:
                    alternative.finish(substitute(row["obs"]), exposure)
                if n in (34, 225):
                    witnesses[f"observed_gate_C{n}"] = observed["gate"]
                if n == 226:
                    witnesses["C226"] = [observed["dose"], observed["dose_match"], observed["receiver"]]
                    assert witnesses == {
                        "C34": ["contrast", "prepare", "u0", "u0"], "observed_gate_C34": 0,
                        "first_motor_divergence": 40, "C225": "u5", "without_C34_at_C225": "u0",
                        "observed_gate_C225": 1, "C226": [130, True, False],
                    }
                    print(json.dumps(witnesses, indent=2))
                    return
    raise ValueError("Missing C226 outcome")


if __name__ == "__main__":
    main()

