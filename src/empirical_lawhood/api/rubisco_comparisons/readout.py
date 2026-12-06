# SPDX-License-Identifier: MPL-2.0
"""Read the public investigation in a new process and publish an authenticated report."""

import tarfile
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.workspace import (
    selected_workspace,
    digest,
    encode,
    file_digest,
    meter,
    put,
    read,
    save,
    sign,
    space,
    verified,
)
from .operator import STAGES, authored, selection, service


def verify_recovery():
    workspace = selected_workspace()
    directory = workspace.root / "recovery-replay/DMS/residue/seed-0"
    stop = read(directory / "interruption.json")
    if stop["reveals_at_interruption"] != 200 or not stop["unrevealed"]:
        raise ValueError("interruption occurred beyond the declared issue boundary")
    row = {}
    for model, prefix in (("residue", "01"), ("substitution", "01-shadow")):
        issue = directory / (prefix + "-issue.json")
        value = verified(issue)
        reveal = read(directory / (prefix + "-reveal.json"))
        pin = file_digest(issue)
        if (
            stop["issue_sha256"][model] != pin
            or reveal["issue_sha256"] != pin
            or value["choices"] != reveal["indices"]
        ):
            raise ValueError("recovery changed or repeated the held batch")
        row[model] = pin
    return {
        "at": 200,
        "new_campaign_reveals": 0,
        "validation_reveals": 48,
        "alternate_queries": 48,
        "original_issue_sha256": row,
    }


def authenticate():
    workspace = selected_workspace()
    svc = service()
    stage_records = {}
    for stage in STAGES:
        public = svc.read(
            directory=authored(stage),
            expected_specification_bytes=selection(stage).canonical_bytes(),
        )
        result = public.get("scientific_result") or {}
        if result.get("scientific_completion") != "COMPLETED":
            raise ValueError(
                f"incomplete public scientific read for {stage}: {public.get('status')}"
            )
        stage_records[stage] = {
            "packet_sha256": public["packet_sha256"],
            "scientific_result": result,
            "producing_revision": public["observed_producing_git_head"],
        }
    checkpoint = verified(workspace.root / "service/recovery-checkpoint.json")
    previous = svc.read(
        directory=workspace.root / checkpoint["predecessor_directory"],
        allow_partial=True,
        expected_specification_bytes=selection(
            "recovery", original=True
        ).canonical_bytes(),
    )
    if (previous["packet_sha256"], previous["status"]) != (
        checkpoint["predecessor_packet"],
        "BLOCKED",
    ):
        raise PermissionError("original interrupted execution disposition changed")
    repair = verified(workspace.root / "repair/report.json")
    for name, pin in repair["cases"].items():
        path = workspace.root / "repair" / name
        verified(path)
        if file_digest(path) != pin:
            raise PermissionError("changed numerical case")
    for name, pin in repair["inputs_sha256"].items():
        if file_digest(workspace.project / name) != pin:
            raise PermissionError("changed numerical producer")
    source_dirs = sorted(
        (workspace.root / "source").glob("*/environment.json"), key=lambda f: f.stat().st_mtime_ns
    )
    sources = {read(p)["git_head"]: p.parent for p in source_dirs}
    inventory = {}
    reporting_head = verified(workspace.root / "service/report-controller.json")[
        "controller_revision"
    ]
    for revision in sorted(
        {
            reporting_head,
            checkpoint["predecessor_revision"],
            *[x["producing_revision"] for x in stage_records.values()],
        }
    ):
        producing = sources[revision]
        listing = read(producing / "files.json")
        if digest(encode(listing)) != producing.name:
            raise PermissionError("source inventory digest differs")
        with tarfile.open(producing / "source.tar.gz", "r:gz") as archive:
            actual = {
                entry.name: digest(archive.extractfile(entry).read())
                for entry in archive
                if entry.isfile()
            }
        if any(actual.get(k) != v for k, v in listing.items() if k in actual) or len(
            actual
        ) != len(listing):
            raise PermissionError("source snapshot differs from full inventory")
        inventory[revision] = producing.name
    recovery = verify_recovery()
    for f in (workspace.root / "issues").rglob("*-issue.json"):
        issue = verified(f)
        ret = read(f.with_name(f.name.replace("-issue.json", "-reveal.json")))
        if (
            ret["issue_sha256"] != file_digest(f)
            or ret["indices"] != issue["choices"]
            or len(ret["labels"]) != len(issue["choices"])
        ):
            raise ValueError("unmatched issue/reveal")
    for f in (workspace.root / "issues/kinetics").glob("*.json"):
        verified(f)
    return {
        "public_stages": stage_records,
        "producing_source": sources[stage_records["search"]["producing_revision"]].name,
        "source_snapshots": inventory,
        "reporting_revision": reporting_head,
        "recovery": recovery,
        "issuer_pubkey_sha256": file_digest(workspace.root / "keys/issuer.pub"),
    }


def verify_manifest(root):
    path = root / "reports/SHA256SUMS"
    public = Ed25519PublicKey.from_public_bytes((root / "keys/issuer.pub").read_bytes())
    for artifact in (
        path,
        root / "reports/scientific-readout.md",
        root / "reports/cost-ledger.json",
    ):
        public.verify(
            artifact.with_suffix(artifact.suffix + ".sig").read_bytes(),
            artifact.read_bytes(),
        )
    for line in path.read_text().splitlines():
        pin, name = line.split("  ", 1)
        candidate = root / name
        if (
            candidate.resolve() != candidate
            or not candidate.is_relative_to(root)
            or file_digest(candidate) != pin
        ):
            raise PermissionError("changed handover file " + name)
    return file_digest(path)


def cold_read(render):
    workspace = selected_workspace()
    reports = workspace.root / "reports"
    with meter("cold-authenticated-read"):
        receipt = authenticate()
    frozen = reports / "SHA256SUMS"
    if not frozen.exists():
        if render is None:
            raise ValueError("the operator must supply its report renderer")
        save(reports / "cold-science.json", receipt)
        sign(reports / "cold-science.json")
        ledger, analysis, prose = render(workspace.root, receipt)
        for name, data in (
            ("cost-ledger.json", ledger),
            ("paired-analysis.json", analysis),
        ):
            save(reports / name, data)
            sign(reports / name)
        put(reports / "scientific-readout.md", prose.encode())
        sign(reports / "scientific-readout.md")
        files = [
            workspace.root / "protocol.json",
            workspace.root / "source-manifest.json",
            workspace.root / "keys/issuer.pub",
            workspace.root / "repair/report.json",
            *(workspace.root / "original").glob("*"),
            *(workspace.root / "issues").rglob("*"),
            *(
                p
                for d in receipt["source_snapshots"].values()
                for p in (workspace.root / "source" / d).glob("*")
            ),
            *(workspace.root / "recovery-replay").rglob("*"),
            *(workspace.root / "service").glob("*.json*"),
            workspace.root / "service/owner-instruction.txt",
            *(workspace.root / "service/inputs").rglob("*"),
            *(workspace.root / "repair").glob("*.json*"),
            *(reports / "operations").glob("*"),
            *(reports / "meters").glob("*.json"),
            *(reports / "preparations").rglob("*.json"),
            *(reports / "validation").glob("*"),
            *[
                reports / name
                for name in (
                    "cold-science.json",
                    "scientific-readout.md",
                    "cost-ledger.json",
                    "paired-analysis.json",
                    "young-archived-curves.json",
                    "tobacco-decoded.json",
                    "gallionella-decoded.json",
                )
            ],
            *(
                reports / (stage + suffix)
                for stage in STAGES
                for suffix in (".json", "-evidence.json")
            ),
        ]
        files.extend(p for p in workspace.root.glob("*.sig") if p.is_file())
        files.extend(p for p in reports.glob("*.sig") if p.is_file())
        retained = sorted({p for p in files if p.is_file()})
        put(
            frozen,
            "".join(
                file_digest(p) + "  " + p.relative_to(workspace.root).as_posix() + "\n"
                for p in retained
            ).encode(),
        )
        sign(frozen)
    if verified(reports / "cold-science.json") != receipt:
        raise PermissionError("fresh read differs from the first cold read")
    pin = verify_manifest(workspace.root)
    observed = space()
    out = reports / "cold-verifications" / (str(time.time_ns()) + ".json")
    save(
        out,
        {
            "sha256sums": pin,
            "readout_sha256": file_digest(reports / "scientific-readout.md"),
            "space_after_verification": observed,
            "source": receipt["producing_source"],
        },
    )
    sign(out)
    return {
        "manifest": pin,
        "readout": file_digest(reports / "scientific-readout.md"),
        "space": observed,
    }
