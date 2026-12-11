# SPDX-License-Identifier: MPL-2.0
"""Build the declared reviewer selection with stable ordering, permissions and dates."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
REVIEWER = Path("paper/reviewer")
SOURCE_MANIFEST = "evidence/source-manifest.json"
REQUIRED = {"README.md", "NOTICES.md", "verify.py", SOURCE_MANIFEST}
OCTOBER_ARTICLE = "paper/editions/v0.60-deposit/Empirical_Lawhood_Manuscript_v0.60.pdf"


def selected_file(root, name):
    key = PurePosixPath(name)
    path = root / key
    excluded = {"..", "paper-drafts", "paper-igus", "PROREVIEW", "handoff", "notes", "1.0.0-LOCAL-CHECKLIST.md"}
    if (not key.parts or key.is_absolute() or excluded.intersection(key.parts) or "\\" in name
            or str(key) != name or path.resolve() != path or not path.is_file()):
        raise ValueError(f"Invalid reviewer input {name}")
    return path


def reviewer_files(directory, spec):
    """Authenticate original records and select the additional files used for review."""
    if set(spec) != {"reviewer_files", "repository_files"}:
        raise ValueError("Unexpected reviewer selection")
    extra = spec["reviewer_files"]
    if len(extra) != len(set(extra)) or not REQUIRED.issubset(extra):
        raise ValueError("Incomplete or duplicate reviewer files")
    for name in extra:
        if name not in REQUIRED and not name.startswith(("evidence/", "tables/")):
            raise ValueError(f"Unselected reviewer file {name}")
        selected_file(directory, name)
    names = {"selection.json", *extra}
    originals = json.loads(selected_file(directory, SOURCE_MANIFEST).read_bytes())
    for name, expected in originals.items():
        key = "evidence/" + name
        raw = selected_file(directory, key).read_bytes()
        if key in names or len(raw) != expected["bytes"] or hashlib.sha256(raw).hexdigest() != expected["sha256"]:
            raise ValueError(f"Reviewer evidence binding differs: {name}")
        names.add(key)
    return names


def selection(root=ROOT):
    directory = root / REVIEWER
    spec = json.loads(selected_file(directory, "selection.json").read_bytes())
    paths = [(REVIEWER / name).as_posix() for name in reviewer_files(directory, spec)]
    for name in spec["repository_files"]:
        key = PurePosixPath(name)
        if (not key.parts or key.parts[0] not in {"LICENSE", "LICENSES", "configs", "docs", "paper", "programmes", "src"}
                or key.parts[0] == "paper" and name not in {OCTOBER_ARTICLE, "paper/v1.0.0/reproduce.md"}
                or key.parts[:2] in {("docs", "plans"), ("docs", "blog")}):
            raise ValueError(f"Unselected repository file {name}")
        paths.append(name)
    if len(set(paths)) != len(paths):
        raise ValueError("Duplicate reviewer selection")
    for key in sorted(paths):
        yield key, selected_file(root, key)


def write_packet(destination):
    destination = destination.absolute()
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        generated = Path(work) / "reviewer.zip"
        contents = {key: path.read_bytes() for key, path in selection()}
        contents["START-HERE.txt"] = (
            "Read paper/reviewer/README.md. From the extracted archive root run\n"
            "sha256sum -c SHA256SUMS\npython paper/reviewer/verify.py\n"
        ).encode()
        checksums = [hashlib.sha256(raw).hexdigest() + "  " + key + "\n"
                     for key, raw in sorted(contents.items())]
        contents["SHA256SUMS"] = "".join(checksums).encode()
        with zipfile.ZipFile(generated, "x") as archive:
            for key, raw in sorted(contents.items()):
                info = zipfile.ZipInfo(str(PurePosixPath(key)), date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        os.link(generated, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path, help="Fresh archive path in an existing directory")
    action.add_argument("--check", action="store_true", help="Verify the selection and original evidence hashes")
    args = parser.parse_args()
    if args.check:
        print(f"Verified {len(list(selection()))} reviewer files.")
    else:
        write_packet(args.output)
