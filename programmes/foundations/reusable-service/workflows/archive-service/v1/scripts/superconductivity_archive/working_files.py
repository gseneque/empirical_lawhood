# SPDX-License-Identifier: CC-BY-4.0
"""Preserve the exact materials work orders, source locks and analysis code with the EL releases."""
import gzip
import hashlib
import io
import tarfile
from pathlib import Path

from .common import digest, save, write_json


def seal(root, supplement=None):
    scripts = Path(__file__).resolve().parents[1]
    portfolio = scripts.parent
    files = [portfolio / (name + ".md") for name in
             ("superconductivity", "superconductivity-impl", "superconductivity-archive-results", "superconductivity-outreach")]
    files.extend(scripts / name for name in ("run_superconductivity_archive.py", "replay_superconductivity.py"))
    files.extend(p for p in (scripts / "superconductivity_archive").iterdir() if p.suffix in (".json", ".md", ".py"))
    original_index = root / "replays" / "20261201-portfolio" / "run-index.json"
    if not original_index.is_file():
        raise ValueError("Authenticate and index the scientific runs before bundling their working files")
    folder = original_index.parent if supplement is None else supplement
    evidence = {}
    if supplement is not None:
        files.append(scripts / "audit_supercon_eigenvalues.py")
        child = root / "mesh-stopping/20261201-archive-01/same-grid/eigenvalue-check/cold-read.json"
        for name in ("audit.json", "extractor-verification.json", "temperature-endpoints.csv",
                     "unbracketed-temperature-returns.csv", "qualified-fixed-budget-families.csv"):
            evidence[name] = digest(supplement / name)
        evidence[str(child.relative_to(root))] = digest(child)
    members = {p.relative_to(portfolio).as_posix(): p.read_bytes() for p in sorted(files)}
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", filename="", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            for name, content in members.items():
                entry = tarfile.TarInfo(name)
                entry.size = len(content)
                entry.mode = 0o644
                archive.addfile(entry, io.BytesIO(content))
    path = folder / "working-files.tar.gz"
    save(path, buffer.getvalue())
    with tarfile.open(path, "r:gz") as archive:
        if archive.getnames() != list(members):
            raise ValueError("Working-file inventory changed")
        for name, original in members.items():
            if archive.extractfile(name).read() != original:
                raise ValueError(f"Changed working-file bytes: {name}")
    write_json(folder / "working-files.json", {
        "archive_sha256": digest(path), "run_index_sha256": digest(original_index),
        "members": {name: hashlib.sha256(content).hexdigest() for name, content in members.items()},
        **({"curve_verification": evidence} if evidence else {}),
    })
    print(f"Verified {len(members)} archived working documents, analysis files and locks", flush=True)
