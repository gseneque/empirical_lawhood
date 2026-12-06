# SPDX-License-Identifier: MPL-2.0
"""Verify the original EL mount. Preserve and authenticate publisher bytes before use."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
from pathlib import Path
import sys
import subprocess
import tempfile

PROJECT = Path(__file__).resolve().parents[5]
from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext


def selected_path(variable):
    value = os.environ.get(variable)
    if not value or not Path(value).is_absolute():
        raise ValueError(f"Set {variable} to an absolute path.")
    return Path(value)


PROFILE = selected_path("EL_SC44_OPERATOR_PROFILE")
CONTEXT = ApplicationContext(context_id="materials.recursive-search", label="Recursive materials search",
    python_executable=Path(sys.executable), project_root=PROJECT, operator_profile=PROFILE)
_, _profile, _ = application_storage(CONTEXT)
STORE = Path(_profile.external_root_locator)
ARTIFACTS = STORE / _profile.artifact_namespace
PORTFOLIO = ARTIFACTS / "superconductivity-portfolio"
RUN_NAME = os.environ.get("EL_SC44_RUN", "20261203-v1")
if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", RUN_NAME) is None:
    raise ValueError("Invalid research run name")
RUN = ARTIFACTS / "superconductivity-recursive-search" / RUN_NAME
SOURCE = PORTFOLIO / "sources/20261201"
SCREEN = PORTFOLIO / "screening/20261201-archive-02"
AUDIT = PORTFOLIO / "eigenvalue-audit/20261201"
OBJECTS = AUDIT / "sources/20261201/aiida-EPW/objects"
CONFIG = "configs/standard_discovery_control_benchmark/superconductor_first_discovery"
FROZEN = "06762e113b0b06e75f99ae11b4da1eb55be9521e"
BEE = "2de00ed48a0288dd12c3fd7534a54a74fbd61e47"
MATERIALS = "https://archive.materialscloud.org/api/records/3kbt5-r3n56/files"
NIMS = {
    "220808_MDR_OAndM.txt": "871b1990-c5b5-4905-a4f0-8afb55e5d789",
    "220808organic_MDR_Organic.txt": "d3ec0c3b-5a64-44e9-8bf0-295865f18bfb",
    "220808_supercon-mdr-schema.json": "8042a84f-fb56-448e-aba3-ce299ab98cc3",
    "220808_supercon-mdr-schema.yml": "a937a66f-b7a2-4ce8-99f5-f5d9102f639e",
}


def digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def guard(*, for_write=True):
    _, profile, plane = application_storage(CONTEXT, for_write=for_write)
    if profile != _profile:
        raise ValueError("The selected materials storage profile changed during the operation")
    if RUN.resolve() != RUN or PORTFOLIO.resolve() != PORTFOLIO:
        raise ValueError("Materials storage crosses a symbolic link")
    if for_write and RUN.name == "20261203-v1":
        raise ValueError("Select a fresh EL_SC44_RUN for production writes.")
    return plane


def revision():
    return subprocess.check_output(["git", "-C", str(PROJECT), "rev-parse", "HEAD"], text=True).strip()


def historical_source():
    return selected_path("EL_SC44_HISTORICAL_SOURCE")


def save(path, payload):
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"Conflicting run record {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as out:
        out.write(payload)
        out.flush()
        os.link(out.name, path)


def record(path, value):
    save(
        path,
        (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(),
    )


def table(path, rows):
    rows = list(rows)
    out = io.StringIO(newline="")
    w = csv.DictWriter(
        out,
        fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
        lineterminator="\n",
    )
    w.writeheader()
    w.writerows(rows)
    save(path, out.getvalue().encode())


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def git_bytes(name):
    return subprocess.check_output(
        ["git", "-C", str(historical_source()), "show", FROZEN + ":" + name]
    )


def fetch(url, path, checksum=None, algorithm="sha256", size=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # Keep an incomplete transfer distinct from an admitted source.
        part = path.with_suffix(path.suffix + ".part")
        subprocess.run(
            [
                "curl",
                "--fail",
                "--location",
                "--silent",
                "--show-error",
                "--retry",
                "3",
                "--connect-timeout",
                "30",
                "--speed-time",
                "90",
                "--speed-limit",
                "512",
                "--continue-at",
                "-",
                "--output",
                str(part),
                url,
            ],
            check=True,
        )
        if (size and part.stat().st_size != size) or (
            checksum and digest(part, algorithm) != checksum
        ):
            raise ValueError(f"Publisher lock failed for {path.name}")
        os.link(part, path)
        part.unlink()
    if (size and path.stat().st_size != size) or (
        checksum and digest(path, algorithm) != checksum
    ):
        raise ValueError(f"Retained bytes differ for {path.name}")
    return {"url": url, "bytes": path.stat().st_size, "sha256": digest(path)}


def acquire(part):
    guard()
    folder = RUN / "sources"
    entries = {}
    if part == "nims":
        manifest = json.loads(git_bytes(CONFIG + "/source_manifest.json"))["value"]
        for obj in manifest["objects"]:
            row = obj["value"]
            name = row["relative_locator"]
            entries[name] = fetch(
                "https://mdr.nims.go.jp/filesets/" + NIMS[name] + "/download",
                folder / part / name,
                row["sha256"],
                size=row["size_bytes"],
            )
    elif part in ("cerqueira", "cerqueira-a"):
        inv = folder / "cerqueira/files.json"
        if not inv.exists():
            fetch(MATERIALS, inv)
        metadata = json.loads(inv.read_bytes())["entries"]
        small = min(
            (x for x in metadata if x["key"].endswith(".tar.bz2")),
            key=lambda x: x["size"],
        )
        for row in metadata:
            if row["key"] not in (
                ("batch-a.tar.bz2",)
                if part == "cerqueira-a"
                else ("README.txt", "files_description.md", small["key"])
            ):
                continue
            name = row["key"]
            entries[name] = fetch(
                row["links"]["content"],
                folder / part / name,
                row["checksum"].removeprefix("md5:"),
                "md5",
                row["size"],
            )
        entries["inventory_sha256"] = digest(inv)
    elif part == "bee-ids":
        upstream = "https://huggingface.co/datasets/paprakash/BEE-NET_data/resolve/c7a00f1993e003cd9088fa2a0391d765069a6b21/database.json"
        entries["database.json"] = fetch(
            upstream,
            folder / part / "database.json",
            "75449897134ddf9a5bd7de498fcf0f0387379eccdba17e0fe9d314ca907f944f",
            size=449282758,
        )
    else:
        base = "https://raw.githubusercontent.com/henniggroup/BEE-NET/" + BEE + "/"
        for name in ("README.md", "indices/idx_test_full_cpd_id.txt"):
            entries[name] = fetch(base + name, folder / part / name)
    record(folder / (part + "-lock.json"), entries)
    print(part, len(entries), "source identities verified", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", choices=["cerqueira", "cerqueira-a", "nims", "bee", "bee-ids"]
    )
    acquire(parser.parse_args().source)
