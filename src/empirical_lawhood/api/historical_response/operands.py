# SPDX-License-Identifier: MPL-2.0
"""Read one checksum-bound scientific input from the distributed study bundle."""

from hashlib import sha256
from importlib.resources import files
import os
from pathlib import Path
from zipfile import ZipFile


def operand_bytes(path, digest):
    selected = os.environ.get("EL_HISTORICAL_RESPONSE_OPERANDS")
    bundle = (
        Path(selected) if selected else
        files("empirical_lawhood.package_data").joinpath("historical_response", "operands.zip")
    )
    with bundle.open("rb") as source, ZipFile(source) as archive:
        info = archive.getinfo(path)
        if info.file_size > 2 * 1024**2 or archive.namelist().count(path) != 1:
            raise ValueError(f"invalid released study input {path}")
        data = archive.read(info)
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"changed released study input {path}")
    return data
