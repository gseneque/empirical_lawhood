# SPDX-License-Identifier: MPL-2.0
"""Read-only conversion of a closed loose Quake encounter, including incidental original files."""

from datetime import datetime
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import shutil
import stat
import struct
import tarfile

from empirical_lawhood.science.records.serialization import validate_relative_locator
from . import rolling_blocks as blocks
from .rolling_export import fresh_output, publication_files
from .reel_demo import frames


def tree_digest(root):
    checksum = sha256()
    for p in sorted(root.rglob("*")):
        info = p.lstat()
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            raise ValueError(
                "closed Quake archive expects regular files and directories"
            )
        name = p.relative_to(root).as_posix().encode()
        file = p.is_file()
        checksum.update(
            struct.pack("<I", len(name))
            + name
            + struct.pack(
                "<HBQ",
                stat.S_IMODE(info.st_mode),
                not file,
                info.st_size if file else 0,
            )
        )
        checksum.update(
            bytes.fromhex(blocks.file_hash(p)) if file else sha256(b"").digest()
        )
    return checksum.hexdigest()


def movie_ends(demo):
    """Partition on native message boundaries. These cuts carry no actor clock interpretation."""
    ends = []
    stop = 0
    with demo.open("rb") as f:
        for pos, ms, _, _ in frames(f):
            if ms >= stop + 300000 or pos - (ends[-1] if ends else 0) > blocks.DEMO_LIMIT - 65536:
                ends.append(pos)
                stop = ms
        pos = f.tell()
    return ends + [pos]


def pack_closed(store, work, demo, destination):
    work, demo = Path(work), Path(demo)
    primary = store.path("manifest.json").parent
    profile_prefix = primary.parent.relative_to(work)
    if not demo.is_file() or demo.is_symlink() or demo.is_relative_to(work):
        raise ValueError(
            "select the original, separate native MVD for the loose encounter"
        )
    with (
        (primary / "owner.lock").open("rb") as lock,
        fresh_output(destination, work) as dest,
    ):
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        hint, _ = store.cursor()
        if (
            store.read(f"epochs/{hint['epoch']:08}/closure.json")["checkpoint"]
            != hint["checkpoint"]
        ):
            raise ValueError("loose encounter lacks its original closing checkpoint")
        original = tree_digest(work)
        demo_hash = blocks.file_hash(demo)
        starts = datetime.fromisoformat(
            store.read("epochs/00000001/epoch.json")["started_at_utc"].replace(
                "Z", "+00:00"
            )
        ).timestamp()
        rows = sorted(
            (
                side.with_name(side.name[: -len(".manifest.json")]).stat().st_mtime_ns,
                side,
            )
            for side in primary.rglob("*.manifest.json")
        )
        cuts = movie_ends(demo)
        spec = demo.stat()
        consumed = set()
        blocks_dir = dest / "blocks"
        blocks_dir.mkdir()
        idx = 0
        source_size = 0
        i = 0
        while idx < len(rows) or i < len(cuts):
            hot = blocks_dir / f"{i + 1:08}.hot"
            with hot.open("xb") as f:
                f.write(blocks.JOURNAL)
                while (
                    idx < len(rows)
                    and rows[idx][0] / 1e9 < starts + 300 * (i + 1)
                    and f.tell() < blocks.HOT_LIMIT
                ):
                    _, sidepath = rows[idx]
                    p = sidepath.with_name(sidepath.name[: -len(".manifest.json")])
                    raw, side = p.read_bytes(), sidepath.read_bytes()
                    manifest = json.loads(side)["value"]
                    relative = p.relative_to(primary).as_posix()
                    marker = manifest["commit_marker_relative_path"]
                    validate_relative_locator(marker)
                    if not Path(marker).is_relative_to(
                        Path(store.relative_root) / ".publication-batches"
                    ):
                        raise ValueError("loose Quake publication marker outside scope")
                    mark = (primary.parent / marker).read_bytes()
                    if (
                        blocks.digest(raw)
                        != manifest["logical"]["value"]["content_sha256"]
                        or blocks.digest(mark) != manifest["commit_marker_sha256"]
                    ):
                        raise ValueError("loose Quake publication digest differs")
                    row = (relative, raw, side, mark)
                    names = []
                    for name, data in publication_files(
                        row, store.relative_root, primary.parent
                    ):
                        candidate = primary.parent / name
                        if (
                            not candidate.is_file()
                            or candidate.stat().st_mode & 0o7777 != 0o600
                            or candidate.read_bytes() != data
                        ):
                            break
                        names.append(profile_prefix / name)
                    else:
                        if consumed.intersection(names):
                            raise ValueError("overlapping Quake publication files")
                        f.write(blocks.frame(row))
                        consumed.update(names)
                    idx += 1
            start = cuts[min(i - 1, len(cuts) - 1)] if i else 0
            end = cuts[min(i, len(cuts) - 1)]
            cut = {
                "scope": store.relative_root,
                "identity": [spec.st_dev, spec.st_ino],
                "start": start,
                "end": end,
            }
            hot.with_suffix(".cut").write_bytes(blocks.document(cut))
            # The historical demo can live on a different volume than this export.
            source_size += hot.stat().st_size
            temp = hot.with_suffix(".qxz")
            data = blocks.read_demo(demo, cut)
            blocks.write_pack(temp, hot, cut, data)
            with temp.open("rb") as f:
                check, reproduced, _ = blocks.decode(f, lambda row: None)
            if check != blocks.file_hash(hot) or data != reproduced:
                raise ValueError(
                    "closed export differs from original Quake journal or demo"
                )
            hot.unlink()
            hot.with_suffix(".cut").unlink()
            i += 1
        extras = dest / "other-files.tar.xz"
        with tarfile.open(extras, "w:xz", preset=6, format=tarfile.PAX_FORMAT) as tar:
            for p in sorted(work.rglob("*")):
                name = p.relative_to(work)
                if name not in consumed:
                    tar.add(p, arcname=str(name), recursive=False)
        native_text = demo.with_suffix(".txt")
        companion = None
        if native_text.is_file():
            companion = blocks.file_hash(native_text)
            shutil.copy2(native_text, dest / "demo-companion")
        if original != tree_digest(work) or demo_hash != blocks.file_hash(demo):
            raise ValueError("closed Quake sources changed while packing")
        meta = {
            "schema": "el.quake.closed-xz6.v1",
            "tree_sha256": original,
            "demo": demo.name,
            "demo_sha256": demo_hash,
            "companion_sha256": companion,
            "scope": store.relative_root,
            "original_artifacts": str(primary.parent),
            "artifact_prefix": str(profile_prefix),
            "auxiliary_sha256": blocks.file_hash(extras),
            "block_sha256": [
                blocks.file_hash(p) for p in sorted(blocks_dir.glob("*.qxz"))
            ],
        }
        blocks.immutable(dest / "archive.json", blocks.document(meta))
    return {
        "archive": str(destination),
        "tree_sha256": original,
        "blocks": i,
        "journal_bytes": source_size,
    }


def unpack_closed(source, destination):
    source = Path(source).resolve(strict=True)
    meta = json.loads((source / "archive.json").read_bytes())
    if (
        meta["schema"] != "el.quake.closed-xz6.v1"
        or Path(meta["demo"]).name != meta["demo"]
    ):
        raise ValueError("invalid closed Quake transport")
    scope, prefix = meta["scope"], meta["artifact_prefix"]
    validate_relative_locator(scope)
    validate_relative_locator(prefix)
    with fresh_output(destination, source) as dest:
        root = dest / "encounter"
        root.mkdir()
        modes = []

        def accept(row):
            for name, body in publication_files(
                row, scope, Path(meta["original_artifacts"])
            ):
                validate_relative_locator(name)
                p = root / prefix / name
                p.parent.mkdir(parents=True, exist_ok=True)
                with p.open("xb") as f:
                    f.write(body)
                p.chmod(0o600)

        demos = dest / "demos"
        demos.mkdir()
        with (demos / meta["demo"]).open("xb") as f:
            for i, expected in enumerate(meta["block_sha256"], 1):
                p = source / "blocks" / f"{i:08}.qxz"
                if blocks.file_hash(p) != expected:
                    raise ValueError("closed Quake block digest differs")
                with p.open("rb") as inp:
                    _, data, head = blocks.decode(inp, accept)
                if head["cut"]["start"] != f.tell() or head["cut"]["scope"] != scope:
                    raise ValueError("closed Quake demo continuity differs")
                f.write(data)
        extras = source / "other-files.tar.xz"
        if blocks.file_hash(extras) != meta["auxiliary_sha256"]:
            raise ValueError("closed auxiliary Quake archive differs")
        with tarfile.open(extras, "r:xz") as tar:
            for member in tar:
                validate_relative_locator(member.name)
                p = root / member.name
                if member.isdir():
                    p.mkdir(parents=True, exist_ok=True)
                    modes.append((p, member.mode))
                elif member.isfile() and member.size >= 0:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(member) as inp, p.open("xb") as out:
                        shutil.copyfileobj(inp, out)
                    p.chmod(member.mode & 0o777)
                else:
                    raise ValueError("unsupported closed Quake member type")
        for p, mode in reversed(modes):
            p.chmod(mode & 0o777)
        if meta["companion_sha256"]:
            if blocks.file_hash(source / "demo-companion") != meta["companion_sha256"]:
                raise ValueError("Quake companion changed")
            shutil.copyfile(
                source / "demo-companion", (demos / meta["demo"]).with_suffix(".txt")
            )
        if (
            tree_digest(root) != meta["tree_sha256"]
            or blocks.file_hash(demos / meta["demo"]) != meta["demo_sha256"]
        ):
            raise ValueError("closed Quake restoration differs from original catalogue")
    return {
        "restore": str(destination),
        "tree_sha256": meta["tree_sha256"],
        "demo_sha256": meta["demo_sha256"],
    }
