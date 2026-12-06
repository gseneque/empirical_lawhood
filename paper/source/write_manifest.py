#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Write the selected local paper inventory. This is not a native-evidence check."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
BASE = Path(__file__).resolve().parents[1]


def public_files(base: Path):
    """List the public paper inputs without reading private editions or cache files."""
    for directory, folders, files in os.walk(base):
        parent = Path(directory)
        folders[:] = [name for name in folders if name != '__pycache__'
                      and not (parent == base and name == 'private')]
        for name in folders + files:
            if (parent / name).is_symlink():
                raise ValueError(f'Publication input is a symbolic link: {parent / name}')
        for name in files:
            path = parent / name
            if name != '.DS_Store' and path != base / 'bundle-manifest.json':
                yield path


def main() -> None:
    records = []
    for path in sorted(public_files(BASE)):
        data = path.read_bytes()
        records.append({'path':path.relative_to(BASE).as_posix(), 'bytes':len(data),
                        'sha256':hashlib.sha256(data).hexdigest()})
    result = {'editions':['0.60'],'date':'2026-12-06','hash_algorithm':'sha256',
              'scope':'October preprint, shared publication tooling and RC3 reviewer evidence. Original archive identities are recorded in source/source-preservation.json.',
              'files':records}
    (BASE/'bundle-manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'Wrote {len(records)} selected local file identities.')


if __name__ == '__main__':
    main()
