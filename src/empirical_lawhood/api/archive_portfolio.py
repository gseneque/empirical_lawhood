# SPDX-License-Identifier: MPL-2.0
"""Operate both archive programmes and their extension from the same clean RC3 source."""
from empirical_lawhood.api.study_requests import parse_study_selection

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from empirical_lawhood.api.archive_portfolio_extension import CONFIG, extension
from empirical_lawhood.api.archive_portfolio_v1 import DOMAINS, LEGACY, PROJECT, PUBLIC, execute, load, serial_writer, v1_sources
from empirical_lawhood.api.archive_service_inputs import encode, write
from empirical_lawhood.api.investigations import create_local_workspace
from empirical_lawhood.api.measured_process import observe
from empirical_lawhood.api.work_costs import read_work_cost_account

MODULE = "empirical_lawhood.api.archive_portfolio"


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def commit():
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=PROJECT):
        raise ValueError("the producing checkout must be clean")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=PROJECT, text=True).strip()


def service_returns(directory, expected_head):
    if load(directory / "selection.json")["native_commit"] != expected_head:
        raise ValueError("receiver source differs from the producing commit")
    results = {}
    for domain in DOMAINS:
        d = directory / "artifacts" / domain
        for path in sorted(d.glob("*/output.json")):
            results[path.relative_to(directory).as_posix()] = file_hash(path)
        for path in sorted(d.glob("use*.assessment.json")):
            value = load(path)
            results[path.relative_to(directory).as_posix()] = {k: value[k] for k in (
                "receiver", "assigned_fraction", "decidable_fraction", "parent_sha256", "result_sha256")}
        comparison = load(d / "comparison.json")
        read = load(d / "native-read/stdout.log")
        if (read["status"] != "SUCCEEDED" or read["scientific_result"]["scientific_completion"] != "COMPLETED"
                or read["scientific_result"]["result"] != comparison or comparison["value"]["unmatched_case_ids"]
                or not comparison["value"]["repeated_use_observed"]):
            raise ValueError("native equal-service comparison incomplete")
    if results != load(CONFIG / "receiver-return-lock.json"):
        raise ValueError("six-question numerical returns differ from the frozen independent replays")
    return len(results)


def evidence(workspace, revision):
    art = workspace / "artifacts"
    selection = load(workspace / "selection.json")
    if revision != selection["git_commit"]:
        raise ValueError("cold reader requires the producing commit")
    reports = [load(art / ("v1-" + mode + ".json")) for mode in ("execute", "verify")]
    if reports[0] != reports[1]:
        raise ValueError("native v1 cold-read receipts changed")
    native = {}
    for domain in DOMAINS:
        turns = reports[0][domain]
        panels = [p for turn in turns.values() for p in turn]
        if any(p["terminal"] != "AUTHENTICATED" or len(p["receipts"]) != 3 for p in panels):
            raise ValueError("missing v1 native operation")
        if len(set(p["run_id"] for p in panels)) != len(panels):
            raise ValueError("repeated v1 native panel")
        native[domain] = dict(turns=len(turns), panels=len(panels), receipts=3*len(panels))
    identity = {}
    for domain in DOMAINS:
        def projection(repeat):
            return {p.name: file_hash(p) for p in (art / f"extension-{domain}-{repeat}").iterdir() if p.is_file()}
        first = projection(1)
        if first != projection(2) or "result.json" not in first:
            raise ValueError("extension independent replay differs")
        identity[domain] = first
    accounts = {}
    writer = serial_writer(workspace)
    for directory in sorted((art / "costs").iterdir()):
        read_work_cost_account(directory=directory / "cost", artifact_writer=writer)
        meter = load(directory / "cost/evidence.0000.json")
        if meter["exit_code"] != 0:
            raise ValueError("failed stage in completion record")
        accounts[directory.name] = {k: meter[k] for k in ("cpu_seconds", "elapsed_seconds", "peak_rss_bytes")}
    return {"git_commit": revision, "v1": native, "six_question_scientific_returns":
            service_returns(workspace / "six-questions", revision), "extension_scientific_sha256": identity,
            "stage_measurements": accounts}


def credentials(workspace, inputs, workers):
    revision = commit()
    v1_sources()
    label = workspace.name
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", label) or not 1 <= workers <= 4:
        raise ValueError("use a unique run label of at most 80 characters and one to four native workers")
    if inputs.resolve() not in workspace.parents or workspace.parent == inputs:
        raise ValueError("select a fresh workspace in a study series under the authorised EL artifacts directory")
    for domain in DOMAINS:
        if (inputs / (domain + "-portfolio/crank") / label).exists():
            raise FileExistsError("numerical output namespace already allocated: " + label)
    locks = {str(p.relative_to(PROJECT)): file_hash(p) for p in (PUBLIC / "source-lock.json", *sorted(CONFIG.glob("*.json")))}
    return dict(git_commit=revision, inputs=str(inputs), run_label=label, native_workers=workers, source_locks=locks)


def run(workspace, inputs, workers):
    selection = credentials(workspace, inputs, workers)
    create_local_workspace(workspace, project_root=PROJECT, maximum_parallel_tasks=workers)
    write(workspace / "selection.json", encode(selection))
    writer = serial_writer(workspace)
    art = workspace / "artifacts"
    (art / "costs").mkdir()
    env = dict(os.environ, PYTHONPATH=str(PROJECT / "src"), PYTHONDONTWRITEBYTECODE="1",
               OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")

    def stage(name, command):
        print(name, flush=True)
        observe([sys.executable, *map(str, command)], art / "costs" / name, label="archive." + name,
                writer=writer, cwd=PROJECT, env=env)

    service = ["-m", "empirical_lawhood.api.archive_services"]
    common = ["--workspace", workspace / "six-questions", "--native-project", PROJECT]
    stage("six-run", [*service, "run", *common, "--inputs", inputs])
    stage("six-verify", [*service, "verify", *common])
    service_returns(workspace / "six-questions", selection["git_commit"])
    for domain in DOMAINS:
        for repeat in (1, 2):
            name = f"extension-{domain}-{repeat}"
            stage(name, ["-m", MODULE, "_extension", workspace, "--domain", domain, "--repeat", repeat])
    historical_root = workspace / "v1-producer"
    v1_sources(historical_root)
    for domain in DOMAINS:
        stage("prepare-" + domain, [historical_root / LEGACY / "scripts/run_archive_crank.py", "prepare",
              "--domain", domain, "--artifacts", inputs, "--run", workspace.name])
    for mode in ("execute", "verify"):
        stage("v1-" + mode, ["-m", MODULE, "_v1", workspace, "--mode", mode])
    write(workspace / "result.json", encode(evidence(workspace, commit())))


def verify(workspace):
    rev = commit()
    selection = load(workspace / "selection.json")
    if selection["git_commit"] != rev or any(file_hash(PROJECT / key) != h for key, h in selection["source_locks"].items()):
        raise ValueError("verification checkout or frozen configuration differs")
    inputs = Path(selection["inputs"])
    observed = execute("verify", inputs, selection["run_label"], workspace, rev, selection["native_workers"])
    if observed != load(workspace / "artifacts/v1-execute.json"):
        raise ValueError("v1 retained receipts differ from independent authentication")
    subprocess.run([sys.executable, "-m", "empirical_lawhood.api.archive_services", "verify",
                    "--workspace", str(workspace / "six-questions"), "--native-project", str(PROJECT)], check=True)
    result = evidence(workspace, rev)
    if result != load(workspace / "result.json"):
        raise ValueError("portfolio outcome or measurements differ")
    print(json.dumps({k: v for k, v in result.items() if k != "stage_measurements"}, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("run", "verify", "_v1", "_extension"):
        cmd = sub.add_parser(action)
        cmd.add_argument("workspace", type=Path)
        if action == "run":
            cmd.add_argument("--inputs", required=True, type=Path)
            cmd.add_argument("--workers", default=4, type=int)
        if action == "_v1":
            cmd.add_argument("--mode", choices=("execute", "verify"), required=True)
        if action == "_extension":
            cmd.add_argument("--domain", choices=DOMAINS, required=True)
            cmd.add_argument("--repeat", type=int, choices=(1, 2), required=True)
    args = parse_study_selection(parser, argv)
    workspace = args.workspace.resolve()
    if args.action == "run":
        run(workspace, args.inputs.resolve(strict=True), args.workers)
    elif args.action == "verify":
        verify(workspace)
    else:
        selection = load(workspace / "selection.json")
        revision = commit()
        if selection["git_commit"] != revision:
            raise ValueError("study changed source checkout")
        inputs = Path(selection["inputs"])
        if args.action == "_v1":
            result = execute(args.mode, inputs, selection["run_label"], workspace, revision, selection["native_workers"])
            write(workspace / f"artifacts/v1-{args.mode}.json", encode(result))
        else:
            extension(args.domain, inputs, workspace / f"artifacts/extension-{args.domain}-{args.repeat}")


if __name__ == "__main__":
    main()
