# SPDX-License-Identifier: MPL-2.0
"""Export the exact companion sources and frozen v1 research sources for a reviewer."""
import argparse
import gzip
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from empirical_lawhood.storage.atomic_files import rename_noreplace

from empirical_lawhood.api.archive_service_inputs import digest, encode, write
from empirical_lawhood.api.archive_portfolio_v1 import PUBLIC, load, source_members
from empirical_lawhood.api.archive_services import PROJECT, SOURCES


def archive(path, files):
    with path.open("xb") as out, gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w") as tar:
            for name, raw in sorted(files.items()):
                item = tarfile.TarInfo(name)
                item.size, item.mode = len(raw), 0o644
                tar.addfile(item, BytesIO(raw))


def native_selection(native, lock):
    locator = subprocess.check_output(["git", "rev-parse", "--git-path", "archive-crank-selection.json"], cwd=native, text=True).strip()
    selected = load(native / locator)
    if selected["files"] != lock["files"] or selected["base"] != lock["historical_base"]:
        raise ValueError("selected native files or base differ from the committed original selection")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=native, text=True).strip()
    if head != selected["commit"]:
        raise ValueError("selected native checkout differs from the recorded commit")
    if head != selected["base"]:
        parents = subprocess.check_output(["git", "show", "-s", "--format=%P", head], cwd=native, text=True).split()
        if parents != [selected["base"]]:
            raise ValueError("expected the recorded single native registration commit")
        changed = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z",
                                           selected["base"], head], cwd=native).decode().split("\0")
        for name in filter(None, changed):
            if name not in lock["files"]:
                raise ValueError("native registration includes an unselected path")
            raw = subprocess.check_output(["git", "show", head + ":" + name], cwd=native)
            if digest(raw) != lock["files"][name]:
                raise ValueError("native registration differs from its original bytes")
    return head


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--native-project", type=Path, help="Optionally export the authenticated original Git registration.")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    lock = load(PUBLIC / "source-lock.json")
    old = source_members(lock)
    native = args.native_project.resolve(strict=True) if args.native_project else None
    head = native_selection(native, lock) if native else None
    files = ["src/empirical_lawhood/" + s for s in SOURCES] + [
        "configs/archive-service/december-2026.json", "tests/test_archive_services.py",
        "src/empirical_lawhood/api/archive_services.py", "tools/evidence/archive_sources.py",
        "programmes/foundations/reusable-service/workflows/archive-service/guide.md"]
    companion = {name: (PROJECT / name).read_bytes() for name in files}
    destination = args.output.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        out = Path(temporary) / "export"
        out.mkdir()
        archive(out / "companion.tar.gz", companion)
        archive(out / "v1-research-source.tar.gz", old)
        if head and head != lock["historical_base"]:
            subprocess.run(["git", "bundle", "create", str(out / "native.bundle"), "HEAD", "^" + lock["historical_base"]],
                           cwd=native, check=True)
            refs = subprocess.check_output(["git", "bundle", "list-heads", str(out / "native.bundle")], text=True)
            if refs.splitlines() != [head + " HEAD"]:
                raise ValueError("Native registration changed during export")
        write(out / "source-manifest.json", encode({"required_base_commit": lock["historical_base"], "native_head": head,
              "frozen_selection": lock["files"], "companion": {k: digest(v) for k, v in companion.items()},
              "exports": {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir())}}))
        rename_noreplace(out, destination)
