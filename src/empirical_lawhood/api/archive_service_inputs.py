# SPDX-License-Identifier: MPL-2.0
"""Portable selection, contribution inputs and bounded archive receiver operations."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shutil


def digest(data):
    return sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def write(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)


def selected(root, path):
    source = (root / path).resolve()
    source.relative_to(root.resolve())
    return source


def read_rows(root, spec):
    raw = selected(root, spec["table"]).read_bytes()
    if digest(raw) != spec["sha256"]:
        raise ValueError("selected archive table differs from the declared SHA-256")
    return list(csv.DictReader(StringIO(raw.decode("utf-8"), newline="")))


def prepare(config, domain, inputs):
    spec = config[domain]
    rows = read_rows(inputs, spec)
    if domain == "rubisco":
        from empirical_lawhood.domains.rubisco.donor_service import prepare as project
        payload = project(rows, spec)
    elif domain == "superconductivity":
        from empirical_lawhood.domains.materials.superconductivity.transition_service import prepare as project
        payload = project(rows, selected(inputs, spec["objects"]), spec)
    else:
        raise ValueError("unknown study")
    return {"domain": domain, "configuration_sha256": digest(encode(config)), "source_sha256": spec["sha256"],
            "description": spec["description"], "receiver": spec["receiver"], "units": spec["units"],
            "payload": payload}


def admit(raw, expected_hash, config, domain, receiver, use):
    if digest(raw) != expected_hash:
        raise ValueError("retained description differs from the committed parent")
    spec = config[domain]
    packet = json.loads(raw)
    expected = {"domain": domain, "configuration_sha256": digest(encode(config)), "source_sha256": spec["sha256"],
                "description": spec["description"], "receiver": receiver, "units": spec["units"]}
    if (receiver != spec["receiver"] or use not in spec["uses"]
            or any(packet[k] != v for k, v in expected.items())):
        raise ValueError("incompatible receiver, source, units, preparation or use")
    return packet["payload"]


def operate(request):
    config, domain = request["configuration"], request["domain"]
    spec, op = config[domain], request["operation"]
    if op == "deliver":
        raw = Path(request["parent"]).read_bytes()
        payload = admit(raw, request["parent_sha256"], config, domain, spec["receiver"], request["use"])
        try:
            admit(raw, request["parent_sha256"], config, domain, request["negative_receiver"], request["use"])
        except ValueError as err:
            negative = str(err)
        else:
            raise ValueError("incompatible physical receiver accepted the computational description")
        if domain == "rubisco":
            from empirical_lawhood.domains.rubisco.donor_service import deliver
            answer = deliver(payload, spec, request["use"])
        else:
            from empirical_lawhood.domains.materials.superconductivity.transition_service import deliver
            answer = deliver(payload, request["use"])
        return {"answer": answer, "refused_receiver": request["negative_receiver"], "reason": negative,
                "parent_sha256": request["parent_sha256"]}
    inputs = Path(request["inputs"])
    if op == "prepare":
        return prepare(config, domain, inputs)
    if op == "frontier" and domain == "rubisco":
        from empirical_lawhood.domains.rubisco.donor_service import choices, frontier
        rows = frontier(prepare(config, domain, inputs)["payload"], spec)
        return {"regimes": rows, "joint_minima": choices(rows)}
    if op == "target" and domain == "rubisco":
        from empirical_lawhood.domains.rubisco.donor_service import targeted
        return targeted(prepare(config, domain, inputs)["payload"], spec)
    if op == "policy" and domain == "superconductivity":
        from empirical_lawhood.domains.materials.superconductivity.transition_service import evaluate_policy
        return evaluate_policy(read_rows(inputs, spec), selected(inputs, spec["objects"]), spec, request["policy"])
    raise ValueError("unknown archive service operation")


def pack_inputs(config, source, dest, *, reviewer=False):
    """Reconstruct original logical paths from either the archive or the extracted reviewer evidence."""
    reviewer_paths = {
        "rubisco": ("brine/form-ordering.csv", None),
        "superconductivity": ("materials/bercx/temperature-endpoints.csv", "materials/bercx/objects"),
    }
    files = {}
    for domain in ("rubisco", "superconductivity"):
        spec = config[domain]
        table, objects = reviewer_paths[domain] if reviewer else (spec["table"], spec.get("objects"))
        rows = read_rows(source, {**spec, "table": table})
        files[spec["table"]] = table, spec["sha256"]
        if objects is not None:
            for row in rows:
                key = row["eigenvalue_source"]
                if key:
                    if len(key) != 64 or any(v not in "0123456789abcdef" for v in key):
                        raise ValueError("invalid selected AiiDA key")
                    files[str(Path(spec["objects"]) / key)] = str(Path(objects) / key), key
    dest.mkdir(parents=True, exist_ok=False)
    try:
        for name, (locator, expected) in sorted(files.items()):
            original = selected(source, locator)
            target = selected(dest, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, target)
            if digest(target.read_bytes()) != expected:
                raise ValueError("input changed during export: " + name)
        write(dest / "files.json", encode({key: spec[1] for key, spec in files.items()}))
    except BaseException:
        shutil.rmtree(dest)
        raise
    return len(files)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Execute a sealed archive receiver request.")
    parser.add_argument("request", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write(args.output, encode(operate(json.loads(args.request.read_bytes()))))
