# SPDX-License-Identifier: MPL-2.0
"""Measure finite archive decisions and return authenticated descriptions to a later use."""
from empirical_lawhood.api.study_requests import parse_study_selection

import argparse
from decimal import Decimal
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter_ns, process_time_ns

from empirical_lawhood.api.archive_service_inputs import (
    digest, encode, pack_inputs, read_rows, write,
)
from empirical_lawhood.api.equal_service import acquisition_from_retained_account, validate_original_costs
from empirical_lawhood.api.investigations import create_investigation_service, create_local_workspace
from empirical_lawhood.api.measured_process import observe, retain_delivery_overhead
from empirical_lawhood.api.work_costs import read_work_cost_account
from empirical_lawhood.methods.equal_service.extension import (
    ComparisonConfig, Delivery, METRICS, MetricBound, PairedCase, PolicyRequest, Service, compare,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity


from empirical_lawhood.api.study_requests import study_source_checkout

PROJECT = study_source_checkout()
CONFIG = PROJECT / "configs/archive-service/december-2026.json"
MODULE = "empirical_lawhood.api.archive_services"
DOMAINS = ("rubisco", "superconductivity")
POLICIES = ("policy.rebuild", "policy.retain")
SOURCES = (
    "api/archive_service_inputs.py", "api/archive_services.py", "api/measured_process.py",
    "domains/rubisco/donor_service.py", "domains/materials/superconductivity/transition_service.py",
    "methods/finite_observation.py",
)


def identity(name, path):
    return ObjectIdentity(name, "empirical-lawhood/archive-service/original-bytes", "1.0.0", digest(path.read_bytes()))


def scientific_stage(base, name, request, writer):
    req = base / (name + ".request.json")
    write(req, encode(request))
    work = base / name
    output = work / "output.json"
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    meter = observe([sys.executable, "-m", "empirical_lawhood.api.archive_service_inputs", str(req), str(output)],
                    work, label=name, writer=writer, env=env)
    return output, meter


def equal_uses(config, domain, inputs, base, writer, profile):
    spec = config[domain]
    cases, requests, acquired, sources = [], [], [], {}
    retained = None

    def account(name, index):
        directory = base / name / "cost"
        acq, _ = acquisition_from_retained_account(acquisition_id=name, result_id="result." + name,
            available_index=index, outcome="RETURNED", directory=directory, artifact_writer=writer)
        sources[name] = {"operator_profile": str(profile), "directory": str(directory)}
        return acq

    for i, use in enumerate(spec["uses"], 1):
        case = "case." + str(i)
        service = Service("service." + case, spec["receiver"], ("assigned.archive",), ("pinned.inputs",),
                          ("archive.decision",), (Decimal(1),), Decimal(spec["minimum_decidable_fraction"]),
                          Decimal(1), "complete.roster", "BINARY_DECISION")
        deliveries, answers = [], []
        # Prior use concludes before the next selection. Counterbalance the
        # serial launch order across uses; the OS page cache is shared.
        order = POLICIES if i % 2 else POLICIES[::-1]
        for j, policy in enumerate(order):
            begin, cpu_start = perf_counter_ns(), process_time_ns()
            stem = f"use{i}.{policy}"
            issue = i * 100 + j * 10
            build = stem + ".build"
            reuse = i > 1 and policy == "policy.retain"
            path = base / (stem + ".commitment.json")
            issue_row = {"use": use, "case": case, "policy": policy, "receiver": spec["receiver"],
                         "configuration_sha256": digest(encode(config)), "issue_index": issue,
                         "source_sha256": spec["sha256"], "acquire": [] if reuse else [build],
                         "parent_sha256": retained[2] if reuse else None}
            write(path, encode(issue_row))
            requests.append(PolicyRequest("request." + stem, case, policy, issue,
                (retained[0].result_id,) if reuse else (), () if reuse else (build,), (), None,
                identity("issue." + stem, path)))
            if reuse:
                acquisition, parent, parent_hash = retained
            else:
                parent, _ = scientific_stage(base, build, dict(configuration=config, domain=domain,
                    operation="prepare", inputs=str(inputs)), writer)
                acquisition = account(build, issue + 1)
                acquired.append(acquisition)
                parent_hash = digest(parent.read_bytes())
                if policy == "policy.retain":
                    retained = acquisition, parent, parent_hash
            name = stem + ".deliver"
            output, _ = scientific_stage(base, name, dict(configuration=config, domain=domain,
                operation="deliver", use=use, parent=str(parent), parent_sha256=parent_hash,
                negative_receiver=spec["incompatible_receiver"]), writer)
            answer = json.loads(output.read_bytes())["answer"]
            answers.append(answer)
            if domain == "rubisco":
                fraction = Decimal(1)  # complete answer to design feasibility, including impossibility
            else:
                fraction = Decimal(sum(v is not None for v in answer.values())) / len(answer)
            elapsed = Decimal(perf_counter_ns() - begin) / 1_000_000_000
            controller_cpu = Decimal(process_time_ns() - cpu_start) / 1_000_000_000
            controller = {"policy": policy, "use": use, "issue_sha256": digest(path.read_bytes()),
                          "result_sha256": digest(output.read_bytes()), "elapsed_seconds": str(elapsed),
                          "self_cpu_seconds": str(controller_cpu)}
            overhead_name = stem + ".overhead"
            retain_delivery_overhead(base / name / "cost", base / overhead_name / "cost",
                                     controller=controller, writer=writer, name=overhead_name)
            overhead = account(overhead_name, issue + 2)
            assessment = base / (stem + ".assessment.json")
            write(assessment, encode(dict(controller, assigned_fraction="1", decidable_fraction=str(fraction),
                                          receiver=spec["receiver"], parent_sha256=parent_hash)))
            deliveries.append(Delivery(policy, identity("assessment." + stem, assessment), True, (None,),
                Decimal(1), fraction, "DELIVERED", elapsed_seconds=elapsed, overhead=overhead,
                reused_acquisition_ids=(acquisition.acquisition_id,) if reuse else ()))
        if answers[0] != answers[1]:
            raise ArithmeticError("rebuild and reuse disagree at their common receiver")
        cases.append(PairedCase(case, "root." + domain, i, i*100, service,
                                tuple(sorted(deliveries, key=lambda d: d.policy_id))))
    analysis = ComparisonConfig("comparison." + domain, "clock.serial-invocations", POLICIES, (), tuple(cases),
        tuple(sorted(acquired, key=lambda a: a.acquisition_id)), tuple(sorted(requests, key=lambda r: r.request_id)),
        tuple(MetricBound(m, None) for m in METRICS))
    validate_original_costs(analysis, cost_sources=sources, project_root=PROJECT)
    write(base / "analysis.json", analysis.canonical_bytes())
    write(base / "cost-sources.json", encode(sources))
    write(base / "comparison.json", compare(analysis).canonical_bytes())


def score_screen(config, inputs, base, writer):
    from empirical_lawhood.domains.materials.superconductivity.transition_service import score
    spec = config["superconductivity"]
    outputs = {}
    for policy in spec["policies"]:
        path, meter = scientific_stage(base, policy, dict(configuration=config, domain="superconductivity",
            operation="policy", inputs=str(inputs), policy=policy), writer)
        outputs[policy] = json.loads(path.read_bytes()), meter
    # The historical endpoint audit is read after proposals. It was previously
    # exposed. This is an independent implementation check on the finite census.
    rows = read_rows(inputs, spec)
    result = {}
    for g in spec["uses"]:
        truth = {}
        for r in rows:
            value = None
            if r["curve_status"] == "observed crossing":
                value = float(r["crossing_Tc_K"]) > g
            elif r["curve_status"] == "all sampled eigenvalues below 1" and float(r["minimum_T_K"]) <= g:
                value = False
            truth[r["workchain_uuid"]] = value
        stats = {}
        for policy, (proposed, meter) in outputs.items():
            scores = score(proposed["decisions"][str(g)], truth)
            stats[policy] = dict(scores, cpu_seconds_for_both_gates=meter["cpu_seconds"],
                elapsed_seconds_for_both_gates=meter["elapsed_seconds"],
                **{k: v for k, v in proposed.items() if k != "decisions"})
        if outputs["full-curve"][0]["decisions"][str(g)] != truth:
            raise ArithmeticError("original arrays disagree with archived endpoint adjudication")
        def objectives(row):
            return (Decimal(row["cpu_seconds_for_both_gates"]),
                    row["false_positive"] + row["false_negative"], row["abstained_verified"])
        for row in stats.values():
            vector = objectives(row)
            row["on_observed_frontier"] = not any(objectives(other) != vector and
                all(a <= b for a, b in zip(objectives(other), vector, strict=True)) for other in stats.values())
        result[str(g)] = stats
    write(base / "screen-frontier.json", encode(result))


def source_record(config, native):
    repo = PROJECT / "src/empirical_lawhood"
    return {"configuration": config, "python": platform.python_version(), "numpy": version("numpy"),
            "platform": platform.platform(), "uv_lock_sha256": digest((PROJECT / "uv.lock").read_bytes()),
            "native_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=native, text=True).strip(),
            "scientific_files": {p: digest((repo / p).read_bytes()) for p in SOURCES}}


def investigate(workspace, inputs, config, native, writer):
    artifacts = workspace / "artifacts"
    for domain in DOMAINS:
        base = artifacts / domain
        base.mkdir()
        if domain == "rubisco":
            scientific_stage(base, "finite-menu", dict(configuration=config, domain=domain,
                operation="frontier", inputs=str(inputs)), writer)
            scientific_stage(base, "form-order", dict(configuration=config, domain=domain,
                operation="target", inputs=str(inputs)), writer)
        else:
            score_screen(config, inputs, base, writer)
        equal_uses(config, domain, inputs, base, writer, workspace / "operator-storage.json")
        native_workspace = workspace / ("equal-service-" + domain)
        create_local_workspace(native_workspace, project_root=native, maximum_parallel_tasks=1)
        cli = [sys.executable, "-c", "from empirical_lawhood.api.equal_service import main; raise SystemExit(main())"]
        for op in ("prepare", "run", "read"):
            cmd = [*cli, op, "--workspace", str(native_workspace), "--project-root", str(native)]
            if op == "prepare":
                cmd.extend(["--analysis", str(base / "analysis.json"), "--cost-sources", str(base / "cost-sources.json")])
            stage = base / ("native-" + op)
            env = dict(os.environ, PYTHONPATH=str(native / "src"), PYTHONDONTWRITEBYTECODE="1",
                       OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
            observe(cmd, stage, label=domain + "." + op, writer=writer, cwd=native, env=env)
        # Operational success and agreement with the independent, direct read
        # of the typed comparison are both required for a completed study.
        original = json.loads((base / "comparison.json").read_bytes())
        def completed(node):
            if isinstance(node, dict):
                if node.get("scientific_completion") == "COMPLETED" and node.get("result") == original:
                    return True
                return any(completed(v) for v in node.values())
            return isinstance(node, list) and any(completed(v) for v in node)
        if not completed(json.loads((base / "native-read/stdout.log").read_bytes())):
            raise ValueError("registered worker did not return the expected typed comparison")


def inventory(workspace):
    return {str(p.relative_to(workspace)): digest(p.read_bytes()) for p in sorted(workspace.rglob("*"))
            if p.is_file() and p != workspace / "inventory.json"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for action in ("pack-inputs", "run", "study", "verify"):
        sub = commands.add_parser(action)
        sub.add_argument("--workspace", required=True, type=Path)
        if action != "verify":
            sub.add_argument("--inputs", required=True, type=Path)
            sub.add_argument("--config", type=Path, default=CONFIG)
        if action == "pack-inputs":
            sub.add_argument("--reviewer", action="store_true", help="Read the extracted edition evidence directory")
        if action != "pack-inputs":
            sub.add_argument("--native-project", type=Path, default=PROJECT)
    args = parse_study_selection(parser, argv)
    workspace = args.workspace.absolute()
    if args.operation != "verify":
        config = json.loads(args.config.read_bytes())
        inputs = args.inputs.resolve(strict=True)
    if args.operation == "pack-inputs":
        print(pack_inputs(config, inputs, workspace, reviewer=args.reviewer))
        return
    native = args.native_project.resolve(strict=True)
    if args.operation == "run":
        create_local_workspace(workspace, project_root=native, maximum_parallel_tasks=1)
    writer = create_investigation_service(project_root=native,
        operator_profile=workspace / "operator-storage.json").artifact_writer
    if args.operation == "verify":
        expected = json.loads((workspace / "inventory.json").read_bytes())
        if inventory(workspace) != expected:
            raise ValueError("workspace differs from its closed inventory")
        accounts = [p.parent for p in (workspace / "artifacts").rglob("cost/account.json")]
        for directory in accounts:
            read_work_cost_account(directory=directory, artifact_writer=writer)
        print(f"{len(expected)} files match; authenticated {len(accounts)} original work accounts")
    elif args.operation == "study":
        investigate(workspace, inputs, config, native, writer)
    else:
        selection = workspace / "selection.json"
        write(selection, encode(source_record(config, native)))
        saved = workspace / "config.json"
        write(saved, encode(config))
        cmd = [sys.executable, "-m", MODULE, "study", "--workspace", str(workspace), "--inputs", str(inputs),
               "--config", str(saved), "--native-project", str(native)]
        observe(cmd, workspace / "artifacts/whole-study", label="whole-study", writer=writer)
        if json.loads(selection.read_bytes()) != source_record(config, native):
            raise ValueError("selected code or configuration changed during execution")
        write(workspace / "inventory.json", encode(inventory(workspace)))


if __name__ == "__main__":
    main()
