# SPDX-License-Identifier: MPL-2.0
"""Retain the measured cost of a fresh foreground process in an EL workspace."""
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import os
import subprocess
import sys
from time import perf_counter_ns

from empirical_lawhood.api.work_costs import read_work_cost_account, retain_work_cost_account
from empirical_lawhood.execution.work_costs import (
    CostCoverage, CostEvidence, CostQuantity, CostWorkScope, WorkCostAccount,
    WorkCostMeasurement, WorkCostOutcome,
)


def observe(argv, directory, *, label, writer, cwd=None, env=None):
    """Measure serial invocation from launch to exit, including interpreter startup.

    wait4 returns child CPU including reaped descendants on Linux. Peak RSS
    is the largest process high-water value. Never sum it across processes.
    """
    if sys.platform != "linux":
        raise OSError("this resource meter requires Linux wait4 semantics")
    directory.mkdir(parents=True, exist_ok=False)
    started = datetime.now(timezone.utc).isoformat()
    with (directory / "stdout.log").open("xb") as stdout, (directory / "stderr.log").open("xb") as stderr:
        begin = perf_counter_ns()
        with subprocess.Popen(argv, cwd=cwd, stdout=stdout, stderr=stderr, env=env) as process:
            _, status, usage = os.wait4(process.pid, 0)
            process.returncode = os.waitstatus_to_exitcode(status)
        elapsed = Decimal(perf_counter_ns() - begin) / 1_000_000_000
    cpu = Decimal(str(usage.ru_utime)) + Decimal(str(usage.ru_stime))
    meter = {"command": list(map(str, argv)), "started_utc": started, "exit_code": process.returncode,
             "cpu_seconds": str(cpu), "elapsed_seconds": str(elapsed), "peak_rss_bytes": usage.ru_maxrss * 1024}
    raw = (json.dumps(meter, sort_keys=True) + "\n").encode()
    source = CostEvidence("meter", sha256(raw).hexdigest(), len(raw), "Original Linux parent clock and wait4 return.")
    scope = CostWorkScope("invocation", source.identity, "meter", ("meter",), WorkCostOutcome.OBSERVED_INVOCATION,
                          "Foreground child including waited-for descendants. Exit status is in the original meter.")
    quantities = (("cpu_seconds", CostQuantity.CPU_SECONDS), ("elapsed_seconds", CostQuantity.ELAPSED_SECONDS),
                  ("peak_rss_bytes", CostQuantity.PEAK_RSS_BYTES))
    measurements = tuple(WorkCostMeasurement(key, scope.scope_id, CostCoverage.INCLUDING_DESCENDANTS,
                         quantity, Decimal(meter[key]), "meter", (key,), scope.description) for key, quantity in quantities)
    account = WorkCostAccount("cost." + label, scope.description, (source,), (scope,), measurements)
    retain_work_cost_account(account=account, evidence_bytes={"meter": raw}, artifact_writer=writer,
                             output_directory=directory / "cost")
    if process.returncode:
        raise RuntimeError(f"{label} exited {process.returncode}; measured failure retained at {directory}")
    return meter


def retain_delivery_overhead(worker, directory, *, controller, writer, name):
    """Join disjoint parent CPU and the original delivery worker. Exclude acquisition CPU."""
    original = read_work_cost_account(directory=worker, artifact_writer=writer)["account"]
    raw = (json.dumps(controller, sort_keys=True) + "\n").encode()
    source = CostEvidence("controller", sha256(raw).hexdigest(), len(raw), "Original seal-through-delivery controller meter.")
    scope = CostWorkScope("controller", source.identity, "controller", ("controller",), WorkCostOutcome.OBSERVED_INVOCATION,
                          "Parent process CPU from before issuing the request through checking the returned answer.")
    measured = WorkCostMeasurement("controller.cpu", "controller", CostCoverage.EXCLUSIVE, CostQuantity.CPU_SECONDS,
        Decimal(controller["self_cpu_seconds"]), "controller", ("self_cpu_seconds",), scope.description)
    account = WorkCostAccount("cost." + name, "Disjoint issuing controller and delivery process. Acquisition charged separately.",
        (source, *original.evidence), (scope, *original.work), (measured, *original.measurements))
    retain_work_cost_account(account=account, evidence_bytes={"controller": raw, "meter": (worker / "evidence.0000.json").read_bytes()},
                             artifact_writer=writer, output_directory=directory)
