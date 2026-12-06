# SPDX-License-Identifier: MPL-2.0
"""Reconstruct E19 receipt-time inputs and adjudicate their uninterrupted validity."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict, deque
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

from verify import AUDIT, MANIFEST, PRODUCTION, SERIES, checked, original, tsv

HERE = Path(__file__).resolve().parent
HORIZONS = (0, 160, 320, 640, 1280)
PROTOCOL = "2660591ab1809ecb49457e52fad2392629e3cc10d32f157da6ac0c7f03d210ce"
BANK_PROTOCOL = "9eee3e9eac7d7f752c734b34b4de1ae60cf6dcb46e2b06bd58a442805daa0827"
RECEIPTS_CONTENT = "bff01fadf13c25224689c5dda21f64e4eaf86f790591761bc487da0ed9844208"
SEQUENCE = re.compile(rb'"sequence":(\d+)')


def read_receipts(encoded):
    data = checked(gzip.decompress(encoded), RECEIPTS_CONTENT, "receipt records")
    return [json.loads(line) for line in data.splitlines()]


def inputs():
    checked((HERE / "freshness-protocol.md").read_bytes(), PROTOCOL, "specification")
    checked(
        (HERE / "freshness-bank.md").read_bytes(),
        BANK_PROTOCOL,
        "stored-bank comparison",
    )
    cfg = (PRODUCTION / "config.json").read_bytes()
    config = json.loads(cfg)
    archive = Path(config["archive"])
    done = json.loads((archive / "complete.json").read_bytes())
    assert (
        done == json.loads((PRODUCTION / "complete.json").read_bytes())
        and done["seal"] == SERIES
    )

    def sealed(name, digest):
        return json.loads(checked((archive / name).read_bytes(), digest, name))

    seal = sealed("series-seal.json", SERIES)
    checked(cfg, seal["config"], "configuration")
    binding_path = Path(config["binding"])
    binding = sealed("binding.json", seal["release"])
    checked(binding_path.read_bytes(), seal["release"], "local release")
    # The original versions of the Eye and Participant are part of the experimental apparatus.
    sys.dont_write_bytecode = True
    release_src = binding_path.parent / "src"
    sys.path.insert(0, str(release_src))
    from empirical_lawhood.adapters.quake import present_live
    from empirical_lawhood.methods import present_igus

    for module in (present_live, present_igus):
        path = Path(module.__file__).resolve()
        assert path.is_relative_to(release_src)
        checked(path.read_bytes(), binding["files"][str(path)], path)
    schedule = sealed("schedule.json", seal["schedule"])
    assert len(schedule) == done["worlds"] == 175
    manifest = checked((AUDIT / "sha256sums.txt").read_bytes(), MANIFEST, "audit")
    hashes = {n: h for h, n in (l.split() for l in manifest.decode().splitlines())}
    ledger = "receive-cells.tsv.gz"
    cells = list(
        tsv(
            gzip.decompress(
                checked((AUDIT / ledger).read_bytes(), hashes[ledger], ledger)
            )
        )
    )
    assert len(cells) == len({c["source"] for c in cells}) == 4391
    rooms = defaultdict(list)
    for cell in cells:
        if cell["raw_cell"]:
            rooms[cell["world"]].append(cell)
    galleries = [s for s in schedule if s["mode"] == "gallery"]
    assert len(galleries) == len(rooms) == 125
    return archive, seal, galleries, rooms, present_live.Eye, present_igus.Participant


def native_history(directory, seal):
    assessment = json.loads(original(directory, seal, "recorded.json"))
    n = sum(assessment["counts"].values())
    rows = list(tsv(original(directory, seal, "apparatus.tsv")))[:n]
    assert Counter(r["event"] for r in rows) == assessment["counts"]
    times = [int(r["ns"]) for r in rows]
    assert all(a < b for a, b in zip(times, times[1:]))
    start = next(i for i, r in enumerate(rows) if r["event"] == "epoch")
    switches = [times[i] for i, r in enumerate(rows) if r["event"] == "switch"]
    assert all(
        rows[i]["event"] == "switch"
        for i in range(start + 1, n)
        if rows[i]["setting"] != rows[i - 1]["setting"]
    )
    return rows, times, times[start], switches, assessment


def observer_state(actor, level, wire, prior, receipt):
    view = actor.compare({"level": level, "letter": wire})
    bank = []
    if prior:
        for sample in reversed(actor.bank):
            assert sample["seq"] < receipt["seq"] and sample["ct"] <= receipt["ct"]
            bit = (
                sample["level"]
                if sample["entity"] == receipt["own"]["entity"]
                else None
            )
            bank.append([sample["seq"], receipt["ct"] - sample["ct"], bit])
    return dict(
        bank=bank,
        code=view["code_support"],
        common=view["common"],
        expected=view["expected"],
        prior_forecast=prior["forecast"] if prior else None,
        prior_choice=prior["id"] if prior else None,
    )


def observations_at_print(history, client_time):
    # Timing belongs to the receiver. A missing earlier reading is never a reported low.
    rows = list(history)
    times = [t for t, _, _ in rows]
    levels = [bit for _, bit, _ in rows]
    assert times and times == sorted(times) and times[-1] <= client_time
    lags = []
    for h in HORIZONS[1:]:
        t = client_time - h / 1000
        i = bisect_right(times, t) - 1
        lags.append(levels[i] if i >= 0 and 0 <= t - times[i] <= 0.100 else None)
    changes = [
        t
        for (t0, old, _), (t, new, _) in zip(rows, rows[1:])
        if t >= client_time - 4.0 and old != new and t - t0 <= 0.100
    ]
    age = client_time - changes[-1] if changes else None
    interval = changes[-1] - changes[-2] if len(changes) >= 2 else None
    return dict(
        lag_levels=lags, observed_change_age_s=age, previous_interval_s=interval
    )


def ordinary_history(directory, seal, role, selected, Eye):
    by_sequence = defaultdict(list)
    for row in selected:
        by_sequence[row["print_seq"]].append(row)
    eye, scope, last_sequence = Eye(), None, 0
    history = defaultdict(deque)
    count = 0
    for name in sorted(seal["files"]):
        if not name.startswith(f"raw-{role}1."):
            continue
        for line in gzip.decompress(original(directory, seal, name)).splitlines():
            seq = int(SEQUENCE.search(line)[1])
            assert seq == last_sequence + 1
            last_sequence = seq
            if seq not in by_sequence and b'"channel":"client_state"' not in line:
                continue
            head, data = line.split(b" ", 1)
            m = json.loads(data)
            if seq in by_sequence:
                for row in by_sequence[seq]:
                    assert (
                        m["channel"] == "ordinary_server_packet"
                        and m["client_time"] == row["receipt_ct"]
                    )
                    assert (
                        scope == tuple(row["body"])
                        and eye.scene["seq"] == row["own_scene"]
                    )
                    assert (
                        eye.scene["entity"] == row["entity"]
                        and eye.scene["level"] == row["local"]
                    )
                    assert (
                        eye.scene["ct"] <= m["client_time"]
                        and int(head) == row["receipt_ns"]
                    )
                    packet = bytes.fromhex(m["packet_hex"])
                    assert hashlib.sha256(packet).hexdigest() == row.pop("packet")
                    assert (
                        packet[row["offset"] : row["offset"] + 1]
                        == row["wire"].encode()
                    )
                    past = history[row["entity"]]
                    assert past[-1][2] == row["own_scene"]
                    row["history"] = observations_at_print(past, m["client_time"])
                    count += 1
            if (
                m.get("channel") != "client_state"
                or not m.get("world_instance")
                or not m.get("body_generation")
            ):
                continue
            current = (
                m["world_instance"],
                m["connection_generation"],
                m["body_generation"],
            )
            if current != scope:
                eye.reset()
                history.clear()
                scope = current
            eye.feed(m)
            scene = eye.scene
            if scene and scene["seq"] == seq and scene["level"] in (0, 1):
                past = history[scene["entity"]]
                while past and past[0][0] < scene["ct"] - 4.101:
                    past.popleft()
                if past:
                    assert scene["ct"] >= past[-1][0]
                past.append((scene["ct"], scene["level"], seq))
    assert count == len(selected)


def contact_evidence(native, frame, action, role):
    if frame is None or action not in ("check", "brace"):
        return None
    matches = [
        i
        for i, r in enumerate(native)
        if int(r["frame"]) == frame
        and r["event"] == action
        and int(r["role"]) == int(role == "B")
    ]
    assert len(matches) == 1
    i = matches[0]
    control = native[i]
    effect = None
    for later in native[i + 1 :]:
        if action == "check":
            if later["frame"] != control["frame"]:
                break
            if later["event"] == "expose" and later["role"] == control["role"]:
                if later["value"] != control["value"]:
                    effect = int(later["ns"])
                break
        else:
            if (
                later["event"] == "brace"
                or int(later["ns"]) - int(control["ns"]) >= 1_330_000_000
            ):
                break
            if later["event"] == "protected" and later["role"] == control["role"]:
                effect = int(later["ns"])
                break
    return dict(ns=int(control["ns"]), effect_ns=effect)


def world_records(archive, series, spec, cells, Eye, Participant):
    tag = spec["tag"]
    directory = archive / "worlds" / tag
    seal = json.loads(
        checked((directory / "seal.json").read_bytes(), series["worlds"][tag], tag)
    )
    assert not seal["interrupted"]
    native, times, start, switches, assessment = native_history(directory, seal)
    cells_by_mark = {c["peer"]: c for c in cells}
    assert len(cells_by_mark) == len(cells)
    actors = {
        r: Participant(spec["organizations"][i], spec["tie"] + i)
        for i, r in enumerate("AB")
    }
    previous, samples, output = {}, {}, {}
    choices = 0
    for name in sorted(seal["files"]):
        if not name.startswith("events."):
            continue
        for line in gzip.decompress(original(directory, seal, name)).splitlines():
            event = json.loads(line)
            rec = event.get("record", {})
            kind = event["kind"]
            if kind == "motor-return":
                actors[rec["role"]].observe_motor(rec)
            elif kind == "choice":
                role = rec["role"]
                if role in previous and previous[role]["body"] != rec["body"]:
                    actors[role].boundary()
                reproduced = actors[role].step(rec["sample"], rec["missed"])
                assert all(
                    rec[k] == value
                    for k, value in reproduced.items()
                    if k != "elapsed_ns"
                ), rec["id"]
                choices += 1
                previous[role] = rec
                sample, view = rec["sample"], rec["view"]
                samples[role, sample["seq"]] = sample
                row = output.get(view["mark"])
                if row is None or row["first_choice"] is not None:
                    continue
                assert row["role"] == role and row["receipt_ns"] <= rec["commit_ns"]
                consulted = samples.get((role, view["seq"]), {})
                row["first_choice"] = dict(
                    id=rec["id"],
                    commit_ns=rec["commit_ns"],
                    body=rec["body"],
                    entity=consulted.get("entity"),
                    local=view["level"],
                    common=view["common"],
                    expected=view["expected"],
                    action=rec["action"],
                    purpose=rec["purpose"],
                    without_mark=rec["alternatives"]["peer"],
                    without_aged=rec["alternatives"]["aged"],
                    forecast_next_local_high=rec["forecast"],
                    diagnostic=bool(rec["diagnostic"]),
                    native_frame=assessment["physical"]["joined_controls"].get(
                        rec["id"]
                    ),
                )
                row["first_choice"]["contact"] = contact_evidence(
                    native, row["first_choice"]["native_frame"], rec["action"], role
                )
            elif kind == "print" and rec["id"] in cells_by_mark:
                cell = cells_by_mark[rec["id"]]
                sender, local = map(int, cell["raw_cell"])
                role, received, own = rec["role"], rec["ns"], rec["own"]
                assert (
                    cell["raw_cell"] == cell["cell"]
                    and int(cell["receipt_ns"]) == received
                )
                assert own["level"] == local and own["seq"] == int(cell["own_scene"])
                assert own["entity"] == int(cell["own_entity"]) and own["ns"] == int(
                    cell["own_scene_ns"]
                )
                assert cell["wire"] == rec["byte"] and start <= received < times[-1]
                prior = previous.get(role)
                assert prior is None or prior["commit_ns"] <= received
                active_prior = (
                    prior if prior and prior["body"] == rec["scope"] else None
                )
                issue = bisect_right(times, received) - 1
                edge = bisect_right(switches, received)
                next_switch = switches[edge] if edge < len(switches) else None
                initial = sender == local == int(native[issue]["setting"])
                target = []
                for h in HORIZONS:
                    end = received + h * 1_000_000
                    target.append(
                        int(initial and (next_switch is None or next_switch > end))
                        if end <= times[-1]
                        else None
                    )
                output[rec["id"]] = dict(
                    world=tag,
                    lineage=spec["group"],
                    role=role,
                    organization=actors[role].organization,
                    arm=cell["arm"],
                    source_epoch=int(cell["epoch"]),
                    transit=int(cell["transit"]),
                    receipt_epoch=int(native[issue]["epoch"]),
                    receipt_quick=spec["epoch_list"][int(native[issue]["epoch"]) - 1][
                        0
                    ],
                    source=cell["source"],
                    print=rec["id"],
                    body=rec["scope"],
                    entity=own["entity"],
                    own_scene=own["seq"],
                    print_seq=rec["seq"],
                    offset=rec["offset"],
                    packet=rec["packet"],
                    wire=rec["byte"],
                    local=local,
                    receipt_ct=rec["ct"],
                    receipt_ns=received,
                    sender=sender,
                    native_at_receipt=int(native[issue]["setting"]),
                    next_switch_ns=next_switch,
                    cutoff_ns=times[-1],
                    target=target,
                    first_choice=None,
                    state=observer_state(
                        actors[role], local, rec["byte"], active_prior, rec
                    ),
                )
    rows = list(output.values())
    assert len(rows) == len(cells) and len({r["source"] for r in rows}) == len(rows)
    for role in "AB":
        ordinary_history(
            directory, seal, role, [r for r in rows if r["role"] == role], Eye
        )
    return sorted(rows, key=lambda r: r["receipt_ns"]), choices, len(switches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    archive, series, specs, rooms, Eye, Participant = inputs()
    rows, choices, switches = [], 0, 0
    for i, spec in enumerate(specs, 1):
        block, n, s = world_records(
            archive, series, spec, rooms[spec["tag"]], Eye, Participant
        )
        rows.extend(block)
        choices += n
        switches += s
        if i % 25 == 0:
            print(f"{i}/125 galleries reconstructed", file=sys.stderr, flush=True)
    assert (len(rows), choices, switches) == (4347, 34693, 5199)
    assert sum(r["target"][0] for r in rows) == 2389
    assert sum(r["sender"] == r["local"] for r in rows) == 2979
    payload = b"".join(
        (json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n").encode()
        for r in rows
    )
    checked(payload, RECEIPTS_CONTENT, "reconstructed receipt records")
    args.output.write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
    print(
        f"{len(rows)} receipts, {choices} reproduced choices, {switches} native switches"
    )


if __name__ == "__main__":
    main()
