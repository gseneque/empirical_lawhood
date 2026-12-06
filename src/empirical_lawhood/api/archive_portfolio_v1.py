# SPDX-License-Identifier: MPL-2.0
"""Run the published v1 numerical reductions and their original three-operation EL panels."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext

from empirical_lawhood.api.study_requests import study_source_checkout

PROJECT = study_source_checkout()
PUBLIC = PROJECT / "programmes/foundations/reusable-service/workflows/archive-service/v1"
LEGACY = Path("docs/plans/problems-to-solve")
DOMAINS = ("rubisco", "superconductivity")


def load(path):
    return json.loads(path.read_bytes())


def source_members(lock):
    """Read the recorded producer dependencies and public scientific files by their original identities."""
    expected = lock["files"]
    dependencies = {name for name in expected if not Path(name).is_relative_to(LEGACY)}
    members = {}
    with ZipFile(PUBLIC / "dependencies.zip") as archive:
        if sorted(archive.namelist()) != sorted(dependencies):
            raise ValueError("historical dependency archive differs from its locked member list")
        for name, fingerprint in expected.items():
            logical = Path(name)
            if logical.is_absolute() or ".." in logical.parts or logical.as_posix() != name:
                raise ValueError("unexpected v1 logical path: " + name)
            if name in dependencies:
                raw = archive.read(name)
            else:
                path = PUBLIC / logical.relative_to(LEGACY)
                if path.resolve() != path:
                    raise ValueError("unexpected v1 source link: " + name)
                raw = path.read_bytes()
            if sha256(raw).hexdigest() != fingerprint:
                raise ValueError("v1 source differs from its original digest: " + name)
            members[name] = raw
    return members


def v1_sources(historical_root=None):
    """Authenticate all originals before materialising a fresh historical layout."""
    lock = load(PUBLIC / "source-lock.json")
    members = source_members(lock)
    if historical_root is not None:
        historical_root = Path(historical_root).absolute()
        if historical_root.is_relative_to(PROJECT) or historical_root.resolve() != historical_root:
            raise ValueError("Select a new external directory for historical producer inputs")
        historical_root.mkdir(parents=True, exist_ok=False)
        for name, raw in members.items():
            target = historical_root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(raw)
    return lock["scientific_returns"]


def producer():
    sys.path.insert(0, str(PUBLIC / "scripts"))
    return importlib.import_module("run_archive_crank")


def serial_writer(workspace):
    """The outer scheduler owns parallelism; each native panel has one verification worker."""
    context = ApplicationContext(context_id="investigation.archive-panel", label="Archive panel",
        python_executable=Path(sys.executable).absolute(), project_root=PROJECT,
        operator_profile=workspace / "operator-storage.json", artifact_root_contract=None,
        maximum_parallel_tasks=1)
    return application_storage(context)[2]


def panel_task(task):
    mode, domain, spec, rows, sources, expected, workspace, revision = task
    crank = producer()
    part = expected["part"]
    sources = tuple((identity, fingerprint) for identity, fingerprint in sources)
    pair, draft, records, assessment = crank.panels(domain, spec, rows, sources, part)
    computed = [pair[0].fingerprint(), pair[1].fingerprint(), assessment.fingerprint()]
    if computed != [expected[k] for k in ("historical", "returned", "assessment")]:
        raise ValueError("native panel identities differ before operation")
    workspace = Path(workspace)
    out = workspace / "artifacts/v1" / domain / spec["id"] / f"part-{part}"
    writer = serial_writer(workspace)
    result = crank.native_wave(mode, out, PROJECT, writer, pair, draft, records, assessment)
    binding = load(out / "wave/implementation.json")["value"]
    if binding["observed_git_head"] != revision or binding["observed_checkout_clean"] is not True:
        raise ValueError("wave is not bound to the selected clean producing commit")
    return result


def isolated_panel(task):
    """Ordinary process pipes also work on hosts with a full POSIX shared-memory mount."""
    child = subprocess.run([sys.executable, "-m", __name__], cwd=PROJECT,
                           input=json.dumps(task, allow_nan=False), text=True,
                           stdout=subprocess.PIPE, check=True)
    return json.loads(child.stdout)


def execute(mode, inputs, label, workspace, revision, workers):
    expected = v1_sources()
    crank = producer()
    complete = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for domain in DOMAINS:
            _, _, turns = crank.load_config(domain)
            root = inputs / (domain + "-portfolio/crank") / label
            if set(expected[domain]) != set(turns):
                raise ValueError("v1 return roster changed")
            completed = {}
            for step in crank.schedule(list(turns), turns, True):
                base = root / step
                manifest = load(base / "manifest.json")
                identity = expected[domain][step]
                for name, fingerprint in identity["products"].items():
                    if crank.digest(base / name) != fingerprint:
                        raise ValueError(f"{domain}/{step}/{name} differs from the original science")
                binding = manifest["binding"]
                spec = binding["spec"]
                rows = load(base / "decisions.json")
                scientific_id = crank.fingerprint(dict(binding=binding, decisions=crank.fingerprint(rows),
                                                        invoked=manifest["invoked"]))
                if (spec != turns[step] or manifest["products"] != identity["products"]
                        or manifest["comparison_sha256"] != scientific_id or scientific_id != identity["comparison_sha256"]):
                    raise ValueError("v1 frozen comparison mismatch")
                sources = [("frozen-comparison", crank.fingerprint(binding)), ("reduction-evidence", crank.fingerprint(rows)),
                           (binding["parent_run"], binding["parent_assessment"])]
                for parent in crank.dependencies(spec, True):
                    parents = completed[parent]
                    if crank.fingerprint([p["result_sha256"] for p in parents]) != binding["upstream_assessments"][parent]:
                        raise ValueError("upstream authentic return differs from the issued scientific operand")
                    if binding["returns"][parent] != expected[domain][parent]["comparison_sha256"]:
                        raise ValueError("upstream comparison identity differs")
                    sources.append((parent, binding["returns"][parent]))
                panels = load(base / "panels.json")
                chunks = [rows[i:i+crank.SHARD] for i in range(0, len(rows), crank.SHARD)]
                jobs = [(mode, domain, spec, chunk, sources, panel, str(workspace), revision)
                        for chunk, panel in zip(chunks, panels, strict=True)]
                returned = []
                for receipt in pool.map(isolated_panel, jobs):
                    returned.append(receipt)
                    if len(jobs) > 5 and len(returned) % 5 == 0:
                        print(f"{mode} {step} {len(returned)}/{len(jobs)}", flush=True)
                completed[step] = returned
                print(f"{mode} {step} {len(rows)} assignments, {len(jobs)} authenticated panels", flush=True)
            complete[domain] = completed
    return complete


if __name__ == "__main__":
    print(json.dumps(panel_task(json.load(sys.stdin)), allow_nan=False))
