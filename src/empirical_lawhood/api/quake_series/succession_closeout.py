# SPDX-License-Identifier: MPL-2.0
"""Join the independent native evidence to the registered E16 endpoint."""

import json
import math
import os
import sqlite3
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import source_checkout
from empirical_lawhood.adapters.quake.practice_custody import (
    atomic,
    copy_verified,
    digest,
    read,
)
from empirical_lawhood.adapters.quake.succession_custody import restore
from empirical_lawhood.adapters.quake.succession_records import (
    carriage,
    journals,
    native_moves,
    opened,
    physics,
)


def source_evidence(d, science, events, ticks):
    choices = {r["decision"]["id"]: r for r in events if r["kind"] == "choice"}
    users = {
        r["route"]["choice"].rsplit(".", 1)[0]: r["userid"]
        for r in events
        if r["kind"] == "dispatch-intent"
    }
    if not science["chains"]:
        return []
    motions = native_moves(d)
    out = []
    for chain in science["chains"]:
        c = choices[chain["preparation"]]
        x = c["decision"]
        req = c["request"]
        uid = users.get(x["id"].rsplit(".", 1)[0])
        times = motions.get(
            (
                req["world_instance"],
                uid,
                req["body_generation"],
                req["request_sequence"],
            ),
            [],
        )
        source = None
        if times and x["act"] in ("u0", "u1"):
            contacts = [
                v
                for v in ticks
                if min(times) - 0.045 <= v["time"] <= max(times) + 0.08
                and v["choice"] >= 0
            ]
            if len(contacts) == 1 and contacts[0]["choice"] == int(x["act"][1]):
                probe = next(
                    (
                        v
                        for v in reversed(ticks[: contacts[0]["frame"]])
                        if v["probe"] >= 0
                    ),
                    None,
                )
                if probe:
                    source = carriage(ticks, probe, times)
                    source["probe_frame"] = probe["frame"]
        out.append(
            dict(
                preparation=x["id"],
                release=chain["release"],
                native_source=source,
                disposition="verified carriage"
                if source and source["verified"]
                else "other or unresolved physical supplier",
                ordinary_endpoint=chain["receiver"],
            )
        )
    return out


def material_evidence(d, spec, science, events, ticks):
    traces = science["material"]["traces"]
    if not traces:
        return []
    refs = restore(spec["ref"]) if spec.get("ref") else {}
    originals = refs.get("writers", [])
    times = [r["time"] for r in ticks]
    choices = {r["decision"]["id"]: r for r in events if r["kind"] == "choice"}
    closes = {r["choice"]: r for r in events if r["kind"] == "outcome"}
    slots = defaultdict(int)
    stations = {}
    for r in events:
        if r["kind"] == "entry":
            slots[r["role"]] += 1
            stations[r["person"]] = r["role"] + str(slots[r["role"]])
    handles = {
        r["person"]: {v: int(k) for k, v in r["handles"].items()}
        for r in events
        if r["kind"] == "typed-scene"
    }
    needed = defaultdict(dict)
    for tr in traces:
        c = choices[tr["choice"]]
        needed[stations[c["person"]]][c["state_seq"]] = None
    for station, targets in needed.items():
        last = None
        for p in sorted(d.glob("raw-" + station + ".*.chunk.zst")):
            with opened(p) as f:
                for l in f:
                    ns, data = l.split(b" ", 1)
                    if b'"client_state"' not in data:
                        continue
                    m = json.loads(data)
                    scene = m.get("ordinary_scene") or {}
                    if scene.get("entities_complete"):
                        last = (int(ns), m)
                    if m["sequence"] in targets:
                        targets[m["sequence"]] = last
    # A ratchet at its end stop records an attempted stroke without acquiring a new author.
    writes = [[], []]
    last = [spec["initial"]["pin0"], spec["initial"]["pin1"]]
    with opened(d / "material.tsv.zst") as f:
        for line in f:
            frame, t, ns, role, sign, p, q, _, _ = line.split()
            j = int(role)
            pos = (int(p), int(q))
            if last[j] != pos[j]:
                when = float(t)
                candidates = [
                    i
                    for i, c in choices.items()
                    if c["role"] == "AB"[j]
                    and c["decision"]["act"] in ("u2", "u3")
                    and (o := (closes.get(i) or {}).get("result"))
                    and o["ok"]
                    and o.get("applied") is not None
                    and o["applied"] - 0.045 <= when <= o["end_server"]
                ]
                unique = candidates[0] if len(candidates) == 1 else None
                writer = choices[unique] if unique else {}
                action = writer.get("decision", {})
                changed = writer.get("without_specific_test")
                writes[j].append(
                    dict(
                        time=when,
                        frame=int(frame),
                        person=writer.get("person"),
                        choice=unique,
                        possibilities=candidates,
                        correction=action.get("repair")
                        if changed and changed[0] != action.get("act")
                        else None,
                    )
                )
            last = list(pos)
    out = []
    for tr in traces:
        c = choices[tr["choice"]]
        person = c["person"]
        evidence = {
            "choice": tr["choice"],
            "medium": tr["medium"],
            "status": "ordinary or native read unresolved",
        }
        out.append(evidence)
        sample = needed[stations[person]][c["state_seq"]]
        if not sample:
            continue
        ns, m = sample
        key, axis = tr["coordinate"].rsplit(".", 1)
        eid = handles.get(person, {}).get(key)
        ent = next((v for v in m["ordinary_scene"]["entities"] if v[0] == eid), None)
        t = m["server_time"]
        i = bisect_right(times, t) - 1
        if (
            i < 0
            or ent is None
            or ns > c["commit_ns"]
            or math.floor(ent[1 + int(axis)] / 8)
            != c["obs"]["objects"].get(tr["coordinate"])
        ):
            continue
        tick = ticks[i]
        lane = spec["side"] ^ int(c["role"] == "B")
        typ = "d" if tr["medium"] == "display" else "p"
        j = next((n for n in range(2) if tick[f"{typ}{lane}{n}"] == eid), None)
        if j is None or t - tick["time"] > 0.20:
            continue
        value = tick[("shown" if typ == "d" else "pin") + str(j)]
        if abs(ent[2] - (-42 + 84 * j + 8 * value)) > 0.2:
            continue
        current = [w for w in writes[j] if w["time"] <= t] if typ == "p" else []
        writer = current[-1] if current else None
        if not writer and originals:
            if typ == "p":
                writer = (
                    originals[-1][1 - j if spec.get("swapped") else j]
                    if spec["kind"] == "static"
                    else None
                )
            elif 0 <= tick["display_index"] < len(originals):
                idx = (
                    tick["display_index"] + (spec.get("display_shift", 0) if j else 0)
                ) % len(originals)
                writer = originals[idx][j]
        evidence.update(
            status="ordinary coordinate verified",
            native_frame=tick["frame"],
            packet=m["sequence"],
            socket_ns=ns,
            commit_ns=c["commit_ns"],
            last_effective_writer=writer,
            detent=value,
            inherited_writer=bool(writer and not current),
            before_personal_feedback=tr["before_personal_feedback"],
            completed=tr["completed"],
            question=tr["question"],
        )
    return out


def finish(root):
    cfg = read(root / "config.json")
    archive = Path(cfg["archive"])
    series = archive / "series-seal.json"
    binding = read(root / "complete.json")["seal"]
    if digest(series) != binding:
        raise ValueError("series seal changed before the independent read")
    if digest(archive / "registry.sqlite3") != read(series)["registry"]:
        raise ValueError("sealed registry changed")
    db = sqlite3.connect((archive / "registry.sqlite3").as_uri() + "?mode=ro", uri=True)
    target = archive / "evidence"
    target.mkdir(exist_ok=True)
    results = {}
    try:
        for tag, spec, state in db.execute(
            "select tag,spec,state from jobs order by rowid"
        ):
            if state != "sealed":
                results[tag] = {"status": state}
                continue
            d = archive / "worlds" / tag
            spec = json.loads(spec)
            science = read(d / "science.json")
            out = target / (tag + ".json")
            inputs = [
                digest(d / "seal.json"),
                digest(d / "science.json"),
                digest(Path(__file__)),
            ]
            if not out.exists() or read(out).get("inputs") != inputs:
                anchors = science["chains"] or science["material"]["traces"]
                events = list(journals(d)) if anchors else []
                ticks = physics(d) if anchors else []
                atomic(
                    out,
                    dict(
                        inputs=inputs,
                        root=spec["root"],
                        native_suppliers=source_evidence(d, science, events, ticks),
                        material_reads=material_evidence(
                            d, spec, science, events, ticks
                        ),
                    ),
                )
            results[tag] = {"status": state, "sha256": digest(out)}
    finally:
        db.close()
    result = {"series": binding, "reader": digest(Path(__file__)), "worlds": results}
    atomic(target / "seal.json", result)
    print(
        "Sealed native-source and last-writer evidence",
        target / "seal.json",
        flush=True,
    )


def attach(root):
    cfg = read(root / "config.json")
    if (root / "ticket.json").exists() or cfg["disposable"]:
        raise ValueError("post-reader attachment requires unused production")
    binding = Path(cfg["binding"])
    if digest(binding) != cfg["release_sha256"]:
        raise ValueError("The selected E16 release binding has changed.")
    release = binding.parent
    files = read(binding)["files"]
    packaged = release / "src/empirical_lawhood/api/quake_series/succession_closeout.py"
    legacy = release / "scripts/finish_quake_succession.py"
    source = packaged if str(packaged) in files else legacy
    if files.get(str(source)) != digest(source):
        raise ValueError("The E16 release does not authenticate its post-reader.")
    manifest = root / "post-reader.json"
    if manifest.exists():
        old = read(manifest)
        if digest(root / "launch") == old["launcher"] and digest(
            Path(old["reader"])
        ) == old["reader_sha256"] == digest(source):
            return
        raise ValueError("conflicting post-reader installation")
    prep = root.parent / "post-16"
    prep.mkdir(exist_ok=True)
    installed = prep / source.name
    h = copy_verified(source, installed)
    launch = root / "launch"
    saved = prep / "native-launch"
    copy_verified(launch, saved)
    saved.chmod(0o700)
    # The native launcher remains the frozen entry point for each role. The reader
    # runs only after a successfully sealed recorder, including on a later rerun.
    import shlex

    q = lambda path: shlex.quote(str(path))
    project = source_checkout()
    environment = Path(os.environ.get("UV_PROJECT_ENVIRONMENT", project / ".venv")).resolve()
    if source == legacy:
        program = ["python", str(installed), str(root)]
        import_path = os.pathsep.join(str(release / name) for name in ("src", "scripts"))
    else:
        program = ["python", "-P", str(installed), str(root)]
        import_path = str(release / "src")
    code = (
        "#!/bin/sh\nset -eu\numask 077\n"
        + f'if [ "$1" != recorder ]; then exec {q(saved)} "$@"; fi\n'
        + f'{q(saved)} "$@"\n'
        + f"test -f {q(root / 'complete.json')} || exit 0\n"
        + f"test \"$(sha256sum {q(installed)} | cut -d ' ' -f 1)\" = {h}\n"
        + "export PYTHONDONTWRITEBYTECODE=1 UV_OFFLINE=1 UV_NO_CACHE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1\n"
        + f"export PYTHONPATH={q(import_path)} UV_PROJECT_ENVIRONMENT={q(environment)}\n"
        + f"cd {q(project)}\nexec {shlex.join(['uv', 'run', '--no-sync', *program])}\n"
    )
    tmp = root / "launch.next"
    tmp.write_text(code)
    tmp.chmod(0o700)
    os.replace(tmp, launch)
    atomic(
        root / "post-reader.json",
        dict(
            reader=str(installed),
            reader_sha256=h,
            launcher=digest(launch),
            native_launcher=digest(saved),
        ),
    )


# The frozen post-reader runs this verified file after the recorder seals its archive.
if __name__ == "__main__":
    import sys

    finish(Path(sys.argv[1]))
