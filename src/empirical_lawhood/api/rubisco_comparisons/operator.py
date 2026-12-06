# SPDX-License-Identifier: MPL-2.0
"""Prepare, author, operate and authenticate the stages of the published comparison."""

from datetime import datetime, timezone
from hashlib import md5
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile

from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.extension import (
    ArchiveIdentity,
    NS,
    PROTOCOL,
    STAGES,
    Selection,
)
from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.workspace import (
    selected_workspace,
    command,
    digest,
    encode,
    file_digest,
    guard,
    meter,
    put,
    read,
    save,
    sign,
    space,
    verified,
)
from empirical_lawhood.storage.source_policy import is_release_excluded_path
from empirical_lawhood.api.investigations import (
    create_investigation_service,
    create_local_workspace,
    prepare_investigation,
)
from empirical_lawhood.design.experiment_inputs import (
    ExperimentInputBinding,
    ExperimentInputSelection,
)


def _source_manifest():
    workspace = selected_workspace()
    from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_archives import (
        YOUNG,
        pinned,
    )

    path = workspace.root / "source-manifest.json"
    if path.exists():
        return verified(path)
    original = workspace.root / "original"
    zen = "https://zenodo.org/api/records/"
    epmc = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
    git = "https://raw.githubusercontent.com/ute-hoffmann/CbbMLargeLibrary/8b40abcc5ec4d9b31130bcd956f8711f765e323d/"
    sources = {
        "young.zip": (
            zen
            + "19546367/files/jamesyoung93/Rubisco_Protein_Language_Model_Active_Learning-Version3.zip/content",
            "92ce749692703e8560776f28d18de7fe5aa42694",
            "LICENSE_DATA, LICENSE and third-party notices inside archive",
        ),
        "mcdonald-author.zip": (
            zen + "21269162/files/julielmcdonald/RubiscoMLDE-v1.0.zip/content",
            "13ee492b65417feabbac7cea1d5ca450ecc6871d",
            "MIT release; verified retained deposition copy",
        ),
        "gall-core.fa": (
            "https://www.ncbi.nlm.nih.gov/protein/OGS68397.1",
            "OGS68397.1",
            "NCBI public sequence",
        ),
        "gall-insert.fa": (
            git + "PacBio_code/ref_cbbM_onlyInsert.fa",
            "a16beeeeff59b7e6c9239d6ba8f692264c505b0e",
            "pinned author Git blob",
        ),
        "gall-plasmid.gb": (
            git + "RubisCO_LargeLib_plasmid.gb",
            "190e4347310bc8ae8edc76cc2cc5f3a20c0cdb8f",
            "pinned author Git blob",
        ),
        "gall-tree.json": (
            "https://api.github.com/repos/ute-hoffmann/CbbMLargeLibrary/git/trees/8b40abcc5ec4d9b31130bcd956f8711f765e323d?recursive=1",
            "8b40abcc5ec4d9b31130bcd956f8711f765e323d",
            "retained planning copy",
        ),
        "GWS1B-S3.xlsx": (
            "https://pmc-oa-opendata.s3.amazonaws.com/PMC12260525.1/pnas.2505083122.sd03.xlsx",
            "PMC12260525.1",
            "journal supplement",
        ),
        "GWS1B.xml": (
            "https://pmc-oa-opendata.s3.amazonaws.com/PMC12260525.1/PMC12260525.1.xml",
            "PMC12260525",
            "article terms in original XML",
        ),
    }
    for pmc in ("PMC13644767", "PMC13544237"):
        sources[pmc + ".xml"] = (
            epmc + pmc + "/fullTextXML",
            pmc,
            "article licence in XML",
        )
        sources[pmc + "-supplements.zip"] = (
            epmc + pmc + "/supplementaryFiles",
            pmc,
            "journal supplement; terms in article XML",
        )
    sources["PMC13644767-sealed.xml"] = (
        epmc + "PMC13644767/fullTextXML",
        "pinned earlier source reader",
        "public exact-byte fixture; retained Oct 2026",
    )
    for name, record in (
        ("young", 19546367),
        ("tobacco", 21269162),
        ("gall", 20282746),
    ):
        sources[name + "-zen.json"] = (
            zen + str(record),
            str(record),
            "Zenodo public metadata; retained planning copy",
        )
    origins = {}
    for name, (url, revision, terms) in sources.items():
        f = original / name
        origins[name] = {
            "sha256": file_digest(f),
            "bytes": f.stat().st_size,
            "url": url,
            "revision": revision,
            "terms": terms,
            "local_acquisition_utc": datetime.fromtimestamp(
                f.stat().st_mtime, timezone.utc
            ).isoformat(),
        }
        if name.endswith("zip"):
            with ZipFile(f) as archive:
                origins[name]["members"] = {
                    n: {"bytes": len(v), "sha256": digest(v)}
                    for n in archive.namelist()
                    if not n.endswith("/")
                    for v in [archive.read(n)]
                }
                for n in archive.namelist():
                    if n.endswith("zip") and "supplements" in name:
                        with ZipFile(io.BytesIO(archive.read(n))) as inner:
                            origins[name]["members"][n]["members"] = {
                                k: {"bytes": len(v), "sha256": digest(v)}
                                for k in inner.namelist()
                                for v in [inner.read(k)]
                            }
    pinned((original / "young.zip").read_bytes(), YOUNG)
    pinned(
        (original / "GWS1B-S3.xlsx").read_bytes(),
        "1fbb073dbcc50e96d40677e0d38a817944a3cc1d859fdd38d9dc8c6c8f5e3f98",
    )
    for archive, metadata in (
        ("young.zip", "young-zen.json"),
        ("mcdonald-author.zip", "tobacco-zen.json"),
    ):
        if (
            "md5:" + md5((original / archive).read_bytes()).hexdigest()
            != read(original / metadata)["files"][0]["checksum"]
        ):
            raise PermissionError("Zenodo archive checksum differs")
    save(
        path,
        {
            "originals": origins,
            "dirty_source_allowed": True,
            "actor_exposure": "Public retrospective; planning and prior kinetic controls exposed.",
        },
    )
    sign(path)
    return verified(path)


def snapshot():
    """Publish committed source bytes for this retrospective operator."""
    workspace = selected_workspace()
    revision = command("git", "-C", str(workspace.project), "rev-parse", "HEAD")
    if command("git", "-C", str(workspace.project), "status", "--porcelain", "--untracked-files=normal"):
        raise PermissionError("Choose a clean implementation checkout for the source snapshot")
    source = workspace.root / "source"
    source.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=source) as work:
        archive = Path(work) / "source.tar.gz"
        subprocess.run(
            ["git", "archive", "--format=tar.gz", "--output", str(archive), revision],
            cwd=workspace.project, check=True,
        )
        hashes = {}
        with tarfile.open(archive) as members:
            for item in members:
                if is_release_excluded_path(item.name):
                    raise PermissionError("Source revision contains a private working path")
                if item.isdir():
                    continue
                if not item.isfile():
                    raise ValueError("Source snapshot requires regular Git files")
                hashes[item.name] = digest(members.extractfile(item).read())
        identity = digest(encode(hashes))
        folder = source / identity
        folder.mkdir(exist_ok=True)
        save(folder / "files.json", hashes)
        try:
            os.link(archive, folder / "source.tar.gz")
        except FileExistsError:
            with tarfile.open(folder / "source.tar.gz") as existing:
                existing_hashes = {
                    item.name: digest(existing.extractfile(item).read())
                    for item in existing if item.isfile()
                }
            if existing_hashes != hashes:
                raise PermissionError("Retained source archive differs from its file identities")
    return identity


def protocol():
    workspace = selected_workspace()
    path = workspace.root / "protocol.json"
    if not path.exists():
        save(
            path,
            {
                # Commitment recorded in the signed original protocol.
                "plan_sha256": "d4f3334ec62ef429ed59bb0f2f10d56acd6ca36552fd56fdf704e2a4124d83b3",
                "search": {
                    "seed_range": list(range(100000, 100010)),
                    "batch": 48,
                    "initial": 200,
                    "maximum": 1400,
                    "selectors": "Same deposited hard-feasibility UCB at beta 1.0. Both local descriptions fit a bootstrap ensemble of five on revealed rows.",
                    "ordinary_local": "shared source/destination residue, pair and mutation-count effects",
                    "alternative": "same features plus additive site and exact substitution indicators",
                    "development": "Initial 200. Deterministic three folds choose ridge penalty 0.1, 1 or 10 by standardized label MAE; exact ties use the larger penalty.",
                    "fixed_histories": "At every ordinary local history seal both alternatives before inspecting either batch. Diagnostic labels never train the campaign.",
                    "primary": "deposited ten-replicate UCB at 680; full five archived curves, first actual batch to 10% top-5%, censoring at stop",
                    "weights": "Both local descriptions use unit weights; no barcode or whole-pool error weights at issue.",
                    "novelty": "PCA novelty stop observed in archive; alternative ends at 95% DMS position coverage or 1400 reveals.",
                    "embedding": "Published curves. Full ESM2 matrix absent from deposit; optional regeneration not selected; historical compute unknown.",
                },
                "kinetics": {
                    "endpoints": [
                        "carboxylation turnover per active site in s^-1",
                        "CO2/O2 specificity mol/mol",
                    ],
                    "rosters": "Nine tobacco alleles in six sites; joint C6/Ad1 holdout on CbbM_base. All assignments retained.",
                    "supplier": "S1 4RUB ESM-IF1 likelihood and land-plant conservation predict published Fig 3C log10 enrichment.",
                    "receiver": "Separate ridge regressions of log mutant/parent kinetic ratio on enrichment. The same frozen coefficients receive measured and forecast inputs.",
                    "direct": "Same two S1 fields and site splits, two direct kinetic ridge models. All routes receive identical historical opportunities.",
                    "cutoffs": "Parent-only all focal labels hidden. Leave-site-out release only other kinetic sites and other screened sites; measured route also gets the held screen.",
                    "tuning": "All transforms fit on training only; inner held-site natural-log MAE; equal site weights; penalties 0.1, 1, 10; exact ties toward larger.",
                    "uncertainty": "Endpoint SD and measurement counts from source; separate inner leave-site-out maximum residual range for each route; no preparation pairing or calibrated population coverage.",
                    "fallback": "Missing measured enrichment or unsupported Form II transfer uses the immediate parent.",
                    "quality": "At equal coverage, site-averaged absolute log error must not increase for either endpoint.",
                },
                "exposures": [
                    "All sources public; authors, models and historic EL analyses used published data.",
                    "Plan included all 20 initial counts verified, published search results, tobacco T391I and earlier site/control losses, Gallionella C6, Ad1 and common-parent means.",
                    "Source inspection included selected alleles, Fig 4 means and site-level enrichment. These are software-withheld retrospective outcomes.",
                ],
                "cost": "One local CPU thread per scientific fit; new GPU and physical budgets USD 0; report CPU, elapsed, storage, simulated readings and unknown historical spend separately.",
            },
        )
        sign(path)
    return verified(path)


def selection(stage, *, original=False):
    workspace = selected_workspace()
    protocol_path = workspace.root / "protocol.json"
    checkpoint = workspace.root / "service/recovery-checkpoint.json"
    if stage == "recovery" and checkpoint.exists() and not original:
        protocol_path = checkpoint
    return Selection(
        stage,
        file_digest(workspace.root / "source-manifest.json"),
        file_digest(workspace.root / "repair/report.json"),
        file_digest(protocol_path),
        file_digest(workspace.root / "keys/issuer.pub"),
    )


def service():
    workspace = selected_workspace()
    return create_investigation_service(
        project_root=workspace.project, operator_profile=workspace.root / "service/operator-storage.json"
    )


def preparation(stage, svc):
    workspace = selected_workspace()
    select = selection(stage)
    d = workspace.root / "service" / "inputs" / stage
    if select.phase == "recovery" and select.protocol_digest != file_digest(
        workspace.root / "protocol.json"
    ):
        d = d / select.protocol_digest
    source = ArchiveIdentity(
        select.source_manifest,
        select.repair_report,
        select.protocol_digest,
        select.issuer_sha256,
    )
    binding = ExperimentInputBinding(
        "source", source.identity, "originals.json", len(source.canonical_bytes())
    )
    roles = ExperimentInputSelection(
        "inputs." + select.specification_id, PROTOCOL, (binding,)
    )
    for name, raw in (
        ("specification.json", select.canonical_bytes()),
        ("sources.json", roles.canonical_bytes()),
        ("originals.json", source.canonical_bytes()),
    ):
        put(d / name, raw)
    prep = prepare_investigation(
        svc,
        specification_path=d / "specification.json",
        source_selection_path=d / "sources.json",
        environment_id=NS,
    )
    if not prep.executable:
        raise ValueError(str(prep.dependencies))
    return prep


def authored(stage):
    workspace = selected_workspace()
    index = workspace.root / "service/historical-wave-locations.json"
    prior = verified(index) if index.exists() else {}
    later = workspace.root / "service/recovery-location.json"
    if stage == "recovery" and later.exists():
        prior[stage] = verified(later)
    head = (
        prior[stage]["producing_revision"]
        if stage in prior
        else command("git", "-C", str(workspace.project), "rev-parse", "HEAD")
    )
    return workspace.root / "service/artifacts" / head / stage


def freeze_recovery_checkpoint(directory):
    """Authenticate the actual refused wave and both already issued, as-yet-unrevealed batches."""
    workspace = selected_workspace()
    path = workspace.root / "service/recovery-checkpoint.json"
    if path.exists():
        return verified(path)
    directory = Path(directory).resolve(strict=True)
    if not directory.is_relative_to(workspace.root / "service/artifacts"):
        raise ValueError("the interrupted wave must belong to the selected service")
    public = service().read(
        directory=directory,
        allow_partial=True,
        expected_specification_bytes=selection(
            "recovery", original=True
        ).canonical_bytes(),
    )
    if public["status"] != "BLOCKED" or not any(
        "TaskScratchIdentityConflict" in r.get("actual", "")
        for r in public.get("failure_diagnostics", [])
    ):
        raise ValueError(
            "expected the actual terminal scratch refusal on the original recovery exercise"
        )
    boundary = workspace.root / "recovery-replay/DMS/residue/seed-0"
    stop = read(boundary / "interruption.json")
    for model, prefix in (("residue", "01"), ("substitution", "01-shadow")):
        issue = boundary / (prefix + "-issue.json")
        if (
            len(verified(issue)["choices"]) != 48
            or file_digest(issue) != stop["issue_sha256"][model]
            or (boundary / (prefix + "-reveal.json")).exists()
        ):
            raise PermissionError("recovery checkpoint must precede both reveals")
    predecessor = workspace.root / "source/producer"
    same_science = (
        "src/empirical_lawhood/domains/rubisco/mutant_comparisons/search.py",
        "src/empirical_lawhood/adapters/physical/rubisco_kinetics/mutant_study/search.py",
    )
    if any(
        file_digest(workspace.project / r) != file_digest(predecessor / r) for r in same_science
    ):
        raise PermissionError("recovery changes the frozen search calculation")
    save(
        path,
        {
            "protocol_sha256": file_digest(workspace.root / "protocol.json"),
            "predecessor_directory": directory.relative_to(workspace.root).as_posix(),
            "predecessor_packet": public["packet_sha256"],
            "predecessor_status": public["status"],
            "predecessor_revision": public["observed_producing_git_head"],
            "reason": public["failure_diagnostics"][0]["actual"],
            "all_first_batch_reveals_absent": True,
            "scientific_method": {r: file_digest(workspace.project / r) for r in same_science},
            "files": {
                p.relative_to(workspace.root).as_posix(): file_digest(p)
                for p in sorted(boundary.glob("*"))
                if p.is_file()
            },
        },
    )
    sign(path)
    return verified(path)


def prepare():
    workspace = selected_workspace()
    import numpy, scipy, flint
    from threadpoolctl import threadpool_info

    repair = verified(workspace.root / "repair/report.json")
    if not repair["passed"]:
        raise ValueError("repair not admitted")
    for name, pin in repair["cases"].items():
        if file_digest(workspace.root / "repair" / name) != pin:
            raise PermissionError("repair case changed")
        verified(workspace.root / "repair" / name)
    _source_manifest()
    protocol()
    if not (workspace.root / "service").exists():
        create_local_workspace(
            workspace.root / "service", project_root=workspace.project, maximum_parallel_tasks=1
        )
    svc = service()
    for stage in STAGES:
        prep = preparation(stage, svc)
        details = svc.explain(prep)
        details = json.loads(json.dumps(details, default=str))
        save(
            workspace.root / "reports/preparations" / stage / (digest(encode(details)) + ".json"),
            details,
        )
    env = {
        "git_head": command("git", "rev-parse", "HEAD"),
        "snapshot": snapshot(),
        "lock_sha256": file_digest(workspace.project / "uv.lock"),
        "platform": platform.platform(),
        "hardware": command("lscpu"),
        "python": sys.version,
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
        "flint": flint.__version__,
        "thread_pools": threadpool_info(),
        "pythonhashseed": os.getenv("PYTHONHASHSEED"),
        "space": space(),
    }
    save(workspace.root / "source" / env["snapshot"] / "environment.json", env) if not (
        workspace.root / "source" / env["snapshot"] / "environment.json"
    ).exists() else None
    return {"prepared": list(STAGES), "snapshot": env["snapshot"]}


def author():
    svc = service()
    for stage in STAGES:
        d = authored(stage)
        if not d.exists():
            svc.author(preparation=preparation(stage, svc), output_dir=d)
    return {"authored": list(STAGES)}


def dispatch(stage, recover=False, exercise_interruption=False):
    workspace = selected_workspace()
    import time

    svc = service()
    phase = "recover" if recover else "run"
    if exercise_interruption:
        if recover or stage != "recovery":
            raise ValueError(
                "only the dedicated recovery exercise may interrupt its controller"
            )
        challenge = workspace.root / "service/recovery-challenge.json"
        save(
            challenge,
            {
                "controller_pid": os.getpid(),
                "process_start_tick": Path("/proc/self/stat").read_text().split()[21],
                "scope": "DMS seed-0 separate recovery validation; no new biological charges",
            },
        )
        sign(challenge)
    with meter("public-" + phase + "-" + stage):
        op = svc.recover if recover else svc.run
        result = op(directory=authored(stage), maximum_parallel_tasks=1)
        path = workspace.root / "reports/operations" / f"{stage}-{phase}-{time.time_ns()}.json"
        save(path, json.loads(json.dumps(result, default=str)))
    product = svc.read(
        directory=authored(stage),
        allow_partial=not (workspace.root / "reports" / (stage + "-evidence.json.sig")).exists(),
    )
    science = product.get("scientific_result") or {}
    if science.get("scientific_completion") != "COMPLETED":
        raise RuntimeError(
            f"{stage} {phase} awaits recovery. Public operation report {path}"
        )
    return {"phase": stage, "status": science["scientific_completion"]}


def perform(args):
    workspace = selected_workspace()
    guard(workspace.root)
    if args.checkpoint_from is not None:
        if args.operation != "prepare":
            raise ValueError("a retained checkpoint is selected during preparation")
        freeze_recovery_checkpoint(args.checkpoint_from)
    if args.original not in (None, workspace.root / "original") or args.repair_report not in (
        None,
        workspace.root / "repair/report.json",
    ):
        raise ValueError("choose this investigation's original inputs and repair report")
    if args.operation == "repair":
        from .repair import run_repair

        result = run_repair()
    elif args.operation == "prepare":
        result = prepare()
    elif args.operation == "author":
        result = author()
    elif args.operation == "run":
        if not args.stage:
            raise ValueError("run requires --stage")
        result = dispatch(args.stage, exercise_interruption=args.exercise_interruption)
    elif args.operation == "recover":
        result = [
            dispatch(stage, True) for stage in ([args.stage] if args.stage else STAGES)
        ]
    else:
        from .readout import cold_read
        from .report import render_readout

        result = cold_read(render_readout)
    print(json.dumps(result, sort_keys=True, default=str))

if __name__ == "__main__":
    from argparse import Namespace
    parameters = json.load(sys.stdin)
    for field in ("workspace", "original", "repair_report", "checkpoint_from"):
        if parameters.get(field) is not None:
            parameters[field] = Path(parameters[field])
    perform(Namespace(**parameters))
