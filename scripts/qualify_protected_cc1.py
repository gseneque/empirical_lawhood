# SPDX-License-Identifier: MPL-2.0
"""Exercise the authority ports with disposable test keys. Never runs protected data."""

import argparse
import json
from pathlib import Path
import subprocess
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from empirical_lawhood.api.cc1_protected import (
    Provider,
    ROLES,
    SCOPE,
    canonical,
    persist,
)

BASE = Path("programmes/foundations/emergent-structure/workflows/matrix-cc1-response")


def run(folder, study, start):
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    folder.mkdir(mode=0o700)
    root = folder / "private"
    root.mkdir(mode=0o700)
    definition = json.loads((BASE / (study + "-smoke.json")).read_bytes())
    definition["first_root"] = start
    secrets = {k: Ed25519PrivateKey.generate() for k in ROLES}
    public = {k: v.public_key().public_bytes_raw().hex() for k, v in secrets.items()}
    persist(folder / "fixture-public.json", public)

    def grant(key):
        return json.loads((folder / (key + ".json")).read_bytes())

    worker = Provider(
        root,
        definition,
        source,
        [],
        public,
        grant,
        secrets["custodian"].sign,
        qualification=True,
    )

    def allow(action, parent):
        permit = dict(
            scope=SCOPE + action,
            start=int(time.time()) - 1,
            until=int(time.time()) + 7200,
            binding=dict(worker.binding(), parent=parent),
        )
        roles = ROLES if action == "reveal" else ROLES[:2]
        signatures = {k: secrets[k].sign(canonical(permit)).hex() for k in roles}
        persist(folder / (action + ".json"), dict(permit=permit, signatures=signatures))

    allow("issue", None)
    worker.freeze()
    pin = worker.validate_issue()
    allow("execute", pin)
    from empirical_lawhood.api.cc1_protected import ORDER

    for phase in ORDER:
        if phase == "assess":
            allow("reveal", pin)
        for op in worker.ops:
            if op.phase == phase:
                print(phase, op.first, flush=True)
                worker.perform(op)
    report = worker.adjudicate()
    persist(folder / "qualification.json", report)
    print(report["scope"], report["census"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("study", choices=("a", "bc"))
    parser.add_argument("first", type=int)
    args = parser.parse_args()
    run(args.destination, args.study, args.first)
