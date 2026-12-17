# SPDX-License-Identifier: MPL-2.0
"""Independent joins across client samples, action receipts and host integrations."""

from collections import defaultdict
import csv
import gzip
import json
from .practice_custody import digest, read
from .inquiry_live import signed


def verify(root, tag):
    d = root / "originals" / tag
    if (
        digest(d / "manifest.json")
        != read(root / "worlds" / tag / "sealed.json")["sha"]
    ):
        raise ValueError("world seal changed")
    for key, value in read(d / "manifest.json").items():
        if not (d / key).is_file() or digest(d / key) != value:
            raise ValueError("lost original " + key)
    return d


def logs(d, name):
    for p in sorted(d.glob(name + ".*.gz")):
        with gzip.open(p) as f:
            yield from f


def events(d):
    return [json.loads(line) for line in logs(d, "events")]


def native(d):
    with open(d / "apparatus.tsv") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def integration(d):
    joined = defaultdict(list)
    for line in (d / "clocks.txt").read_text().splitlines():
        world, user, _, body, seq, frame, t, ns, event, value = line.split()
        if event == "integrated":
            joined[world, int(user), int(body), int(seq)].append((int(ns), int(value)))
    return joined


def ordinary(d, role):
    states = {}
    terminal = {}
    prints = {}
    last = None
    for line in logs(d, "raw-" + role + "1"):
        at, b = line.split(b" ", 1)
        m = json.loads(b)
        n = m["sequence"]
        if last is not None and last + 1 != n:
            raise ValueError("missing ordinary packet")
        last = n
        if m.get("channel") == "client_state":
            states[n] = dict(
                ns=int(at),
                ct=m["client_time"],
                yaw=m["view_angles"][1],
                z=m["position"][2],
                body=m["body_generation"],
                world=m["world_instance"],
            )
        if m["type"] == "receipt" and m.get("terminal"):
            terminal[m["request_sequence"]] = m
        if m.get("channel") == "ordinary_server_packet":
            for mark in m.get("public_marks", []):
                offset = mark["offset"]
                byte = bytes.fromhex(m["packet_hex"])[offset : offset + 1].decode()
                prints[n, offset] = dict(
                    ns=int(at), letter=byte, sender=mark["sender"], ct=m["client_time"]
                )
    return states, terminal, prints


def turn(issue, ret, user, client, integrated):
    if not issue or not ret:
        return None
    seq = issue["seq"]
    states, acks, _ = client
    start = states.get(issue["origin"])
    end = states.get(ret["sample"])
    ack = acks.get(seq)
    world, conn, body = issue["body"]
    links = integrated.get((world, user, body, seq))
    if not (start and end and ack and links):
        return None
    dose = ack.get("server_applied_ms", 0)
    if not (
        seq == ret["seq"]
        and issue["body"] == ret["body"]
        and start["body"] == end["body"] == body == ack["body_generation"]
        and world == start["world"] == end["world"] == ack["world_instance"]
        and conn == ack["connection_generation"]
        and issue["request"]["request_sequence"] == seq
        and issue["request"]["duration_ms"] == 96
        and issue["operation"] in ("u0", "u1")
        and 0 < dose <= 96
        and links[-1][1] == dose
        and start["ns"] <= issue["commit"] <= links[0][0] <= links[-1][0] <= end["ns"]
        and 0.240 <= end["ct"] - start["ct"] <= 0.305
    ):
        return None
    return dict(
        dose=dose,
        answer=signed(end["yaw"] - start["yaw"]),
        start=start["z"],
        age=end["ct"] - start["ct"],
        origin=issue["origin"],
        sample=ret["sample"],
        integration=links[-1][0],
    )


def completion(original, replay, *, same, powered, rider, raised, timely):
    if not all((same, powered, rider, raised, timely)):
        return 0
    if original is None or replay is None:
        return None
    return int(abs(replay["dose"] - original["dose"]) <= 16)


def join_question(history, user, client, integrated, *, role, powered, rider, lift_ns):
    def pick(event, kind=None):
        return next(
            (
                r
                for r in history
                if r["event"] == event
                and r.get("role") == role
                and (kind is None or r["kind"] == kind)
            ),
            None,
        )

    opened = pick("opened")
    release = pick("issue", "release")
    q = opened["question"] if opened else None
    explore = next(
        (
            r
            for r in history
            if q
            and r["event"] == "issue"
            and r["role"] == role
            and r["origin"] == q["origin"]
        ),
        None,
    )
    source = next(
        (
            r
            for r in history
            if explore
            and r["event"] == "return"
            and r["role"] == role
            and r["seq"] == explore["seq"]
        ),
        None,
    )
    original = turn(explore, source, user, client, integrated)
    replay = turn(release, pick("return", "release"), user, client, integrated)
    same = bool(
        q
        and release
        and release["question"] == q
        and q["scope"] == release["body"]
        and q["operation"] == release["operation"]
        and (
            not original
            or (
                original["dose"] == q["dose"]
                and original["answer"] == q["prediction"]
                and original["start"] == q["rest"]
            )
        )
    )
    entry = bool(original and replay and replay["start"] >= original["start"] + 8)
    timely = bool(
        lift_ns and release and 0 < release["commit"] - lift_ns <= 1150_000_000
    )
    result = completion(
        original,
        replay,
        same=same,
        powered=powered,
        rider=rider,
        raised=entry,
        timely=timely,
    )
    if powered and rider and same and timely and (not original or not replay):
        result = None
    return dict(
        question=q,
        original=original,
        replay=replay,
        released=bool(release),
        same=same,
        powered=powered,
        rider=rider,
        raised=entry,
        timely=timely,
        y=result,
        exact=bool(result and original["dose"] == replay["dose"]),
    )
