# SPDX-License-Identifier: MPL-2.0
"""CI uses synthetic receipts to exercise the same law and compiler boundary, without TORAX."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    HEAT,
    IP_DELIVERY_EQUIVALENCE,
    POWERS,
    VIEWS,
    Panel,
    Trial,
    actions,
    roots,
    word,
)
from empirical_lawhood.domains.fusion.prospective_control.discovery import (
    nominate,
    qualify,
)
from empirical_lawhood.domains.fusion.prospective_control.laws import Payload, issue_law
from empirical_lawhood.domains.fusion.prospective_control.prediction import (
    DecisionInput,
)
from empirical_lawhood.domains.fusion.prospective_control.control import issue
from empirical_lawhood.adapters.simulators.fusion_prospective_control.custody import (
    StudyStore,
    SEALED,
    VISIBLE,
)
from empirical_lawhood.storage.artifacts import (
    ExternalArtifactPlane,
    GuardedExternalRoot,
)
from empirical_lawhood.storage.candidate_payloads import ExternalCandidatePayloadPlane
from empirical_lawhood.storage.contracts.artifacts import ExternalRootContract
from empirical_lawhood.storage.workspaces import containing_mount
from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from empirical_lawhood.execution.controller_runtime import DeliveryPortResult
from empirical_lawhood.science.response.action_contracts import ObservedActionOccurrence
from empirical_lawhood.science.response.control import OperationalDeliveryState


def observed_word(action_word):
    return tuple(
        ObservedActionOccurrence(
            "observed." + o.occurrence_id, o.occurrence_id,
            o.requested, o.accepted, o.applied, o.realized, (),
        )
        for o in action_word.occurrences
    )


@pytest.mark.parametrize(
    ("stage", "delta", "delivered"),
    [
        ("requested", "0.000000002", False),
        ("accepted", "-0.000000002", False),
        ("applied", "0.5", True),
        ("applied", "-0.5", True),
        ("applied", "0.500000001", False),
        ("applied", "-0.500000001", False),
        ("realized", "0.5", True),
        ("realized", "-0.5", True),
        ("realized", "0.500000001", False),
        ("realized", "-0.500000001", False),
    ],
)
def test_current_delivery_bounds_each_native_stage_and_occurrence(stage, delta, delivered):
    expected = word(CURRENT, "lower")
    first, *rest = observed_word(expected)
    event = getattr(first, stage)
    measured = replace(event, value=event.value + D(delta))
    observed = (replace(first, **{stage: measured}), *rest)
    result = DeliveryPortResult.from_observations(
        "fusion.delivery", expected, observed, equivalence=IP_DELIVERY_EQUIVALENCE
    )
    assert result.observed_occurrences == observed
    assert result.failure_state is (None if delivered else OperationalDeliveryState.TERMINATED)


def test_current_delivery_preserves_clock_units_order_and_native_failures():
    expected = word(CURRENT, "lower")
    first, second, *rest = observed_word(expected)
    realized = first.realized
    late = replace(realized.coordinate, coordinate=realized.coordinate.coordinate + 1)
    for observed in (
        (replace(first, realized=replace(realized, coordinate=late)), second, *rest),
        (replace(first, realized=replace(realized, native_unit="MA")), second, *rest),
        (replace(first, realized=replace(realized, quantity_id="other-current")), second, *rest),
        (replace(first, realized=replace(realized, native_action_frame="other-frame")), second, *rest),
        (replace(first, realized=replace(realized, native_direction="other-direction")), second, *rest),
        (replace(first, expected_occurrence_id="other-occurrence"), second, *rest),
        (replace(first, reason_codes=("ACTION_CLIPPED",)), second, *rest),
        (replace(first, reason_codes=("ACTION_REJECTED",)), second, *rest),
        (replace(first, applied=None), second, *rest),
        (second, first, *rest),
        (second, *rest),
    ):
        result = DeliveryPortResult.from_observations(
            "fusion.delivery", expected, observed, equivalence=IP_DELIVERY_EQUIVALENCE
        )
        assert result.observed_occurrences == observed
        assert result.failure_state is OperationalDeliveryState.TERMINATED


def panel(root, winner="raise"):
    def trial(action, view):
        if root.study == CURRENT:
            y = D(1) + (
                {"lower": D("-.005"), "raise": D(".005")}.get(action, D(0))
                * (1 if winner == "raise" else -1)
            ) * (1 if view == "primary" else 3)
            effort = D(0) if action == "hold" else D(600000)
            guard = D(".05")
        else:
            y = POWERS[action] * D(".0014") * root.absorption
            effort = POWERS[action] * D(".04")
            guard = D(2000) - y
        return Trial(
            root,
            action,
            view,
            (),
            "0" * 64,
            "1" * 64 if action in ("hold", "delayed") else "2" * 64,
            y,
            effort,
            guard,
            (),
        )

    return Panel(root, tuple(trial(a, v) for a in actions(root.study) for v in VIEWS))


def test_discovery_reverses_current_nomination_and_refuses_failed_clock():
    dev = roots(CURRENT, "development")
    assert (
        nominate(CURRENT, tuple(panel(r, "lower") for r in dev)).fixed_action == "lower"
    )
    model = nominate(CURRENT, tuple(panel(r) for r in dev))
    assert model.fixed_action == "raise"
    observed = list(panel(r) for r in roots(CURRENT, "qualification"))
    original = observed[0]
    observed[0] = replace(
        original,
        trials=tuple(
            replace(t, window_sha256="3" * 64) if t.action == "delayed" else t
            for t in original.trials
        ),
    )
    q = qualify(model, tuple(observed))
    assert (
        not q.qualifies
        and not q.evaluable
        and q.within_bounds == (False,) + (True,) * 11
    )


@pytest.mark.parametrize("study", [CURRENT, HEAT])
@pytest.mark.parametrize("empty_delivery", [False, True], ids=["native-error", "no-occurrences"])
def test_qualified_native_chart_reaches_shared_compiler_and_precommits(study, empty_delivery, tmp_path):
    contract = ExternalRootContract(
        "fixture.fusion",
        "Fusion CI custody",
        str(tmp_path),
        str(containing_mount(tmp_path)),
        "empirical-lawhood/config/mount",
        0,
    )
    plane = ExternalArtifactPlane(GuardedExternalRoot(contract))
    store = StudyStore(plane, "fixture-fusion", "1" * 40)
    dev = tuple(panel(r) for r in roots(study, "development"))
    held = tuple(panel(r) for r in roots(study, "qualification"))
    model = nominate(study, dev)
    assessed = qualify(model, held)
    assert assessed.qualifies
    for p in held:
        store.complete(p.root.root_id, p, (), SEALED)
    source = ExternalCandidatePayloadPlane(
        plane,
        store.base + "/models",
        store.run + ".models",
        VISIBLE,
        OutcomeAccess.EVALUATOR_REVEAL,
        (),
        minimum_free_bytes=0,
    )
    payload = Payload(model, assessed)
    law_run = issue_law(
        payload,
        store,
        tuple(store.manifest(p.root.root_id) for p in held),
        tuple(store.receipt(p.root.root_id) for p in held),
        source,
        "f" * 64,
    )
    assert law_run[-1].response_law is not None, law_run[-1].reason_codes

    class Uncontacted:
        def __init__(self, binding, equivalence):
            self.implementation_binding = binding

        def deliver(self, **kwargs):
            pytest.fail("compilation contacted a future")

    root = roots(study, "efficacy")[0]
    op = DecisionInput.prepare(root, D(".0017") if study == CURRENT else D(600), True)
    issued = issue(op, law_run, payload, source, store, "f" * 64, Uncontacted)
    assert issued.selected == ("raise" if study == CURRENT else "nominal")
    assert issued.compiled and issued.commitment
    outside = issue(
        DecisionInput.prepare(roots(study, "outside")[0], op.target, True),
        law_run,
        payload,
        source,
        store,
        "f" * 64,
        Uncontacted,
    )
    assert outside.selected is None and outside.reasons == (
        "outside-preparation-support",
    )
    from empirical_lawhood.adapters.simulators.fusion_prospective_control.campaign import (
        deliver_assignment,
    )
    from empirical_lawhood.domains.fusion.prospective_control.evaluation import (
        freeze_assignments,
    )

    assignment = freeze_assignments(root, op, issued, model)[0]
    observations = observed_word(word(study, issued.selected))
    sample = replace(
        panel(root).by_key()[issued.selected, "primary"], deliveries=observations
    )
    trial, tick, reasons = deliver_assignment(
        assignment, "primary", store, lambda: sample
    )
    assert trial == sample and tick and not reasons
    first, *rest = observations
    if empty_delivery:
        degraded = ()
        expected_reason = "DELIVERY_OCCURRENCE_MISSING"
    elif study == CURRENT:
        degraded = (replace(first, reason_codes=("ACTION_CLIPPED",)), *rest)
        expected_reason = "DELIVERY_OCCURRENCE_REPORTED_FAILURE"
    else:
        reported_power = replace(first.realized, value=first.realized.value + D("0.000000002"))
        degraded = (replace(first, realized=reported_power), *rest)
        expected_reason = "DELIVERY_VALUE_OR_CLOCK_MISMATCH"
    _, bad_tick, bad_reasons = deliver_assignment(
        assignment, "refined", store,
        lambda: replace(sample, view="refined", deliveries=degraded),
    )
    assert bad_tick and bad_reasons == (expected_reason,)


def test_external_contact_cold_read_and_interruption(tmp_path):
    from empirical_lawhood.adapters.simulators.fusion_prospective_control.custody import (
        Contact,
        ContactCost,
    )
    from empirical_lawhood.domains.fusion.prospective_control.design import identity

    contract = ExternalRootContract(
        "fixture.fusion",
        "Fusion CI custody",
        str(tmp_path),
        str(containing_mount(tmp_path)),
        "empirical-lawhood/config/mount",
        0,
    )
    plane = ExternalArtifactPlane(GuardedExternalRoot(contract))
    store = StudyStore(plane, "fixture-fusion", "1" * 40)
    root = roots(HEAT, "efficacy")[0]
    sample = panel(root).trials[0]
    parents = (identity("original", root),)

    def obtain(publish):
        publish("preparation", root)
        return sample

    assert store.effect("acquire", parents, Trial, SEALED, obtain) == sample
    restored = StudyStore(plane, store.run, store.sha)
    assert (
        restored.effect(
            "acquire",
            parents,
            Trial,
            SEALED,
            lambda p: pytest.fail("duplicate contact"),
        )
        == sample
    )
    assert restored.read("acquire.cost", ContactCost).original_payload_bytes == len(
        root.canonical_bytes()
    )
    restored.write("partial.intent", Contact("partial", parents))
    with pytest.raises(ValueError, match="unresolved prior contact"):
        restored.effect(
            "partial",
            parents,
            Trial,
            SEALED,
            lambda p: pytest.fail("reacquired a partial attempt"),
        )


def test_fusion_acquisition_identity_is_distinct_and_survives_resumption(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    def workspace(name):
        root = tmp_path / name
        root.mkdir()
        contract = ExternalRootContract(
            "fixture.fusion", "Fusion CI custody", str(root), str(containing_mount(root)),
            "empirical-lawhood/config/mount", 0,
        )
        return ExternalArtifactPlane(GuardedExternalRoot(contract))

    first, second = workspace("first"), workspace("second")
    sha = "1" * 40
    with pytest.raises(ValueError, match="no matching original fusion acquisition"):
        StudyStore.for_acquisition(first, CURRENT, sha, acquire=False)
    with ThreadPoolExecutor(max_workers=2) as workers:
        calls = [
            workers.submit(StudyStore.for_acquisition, first, CURRENT, sha, acquire=True)
            for _ in range(2)
        ]
        runs = {call.result().run for call in calls}
    assert len(runs) == 1
    assert StudyStore.for_acquisition(first, CURRENT, sha, acquire=False).run in runs
    assert StudyStore.for_acquisition(first, CURRENT, sha, acquire=True).run in runs
    assert StudyStore.for_acquisition(second, CURRENT, sha, acquire=True).run not in runs


def test_native_config_and_registered_preparations():
    from pathlib import Path
    from empirical_lawhood.adapters.simulators.fusion_prospective_control.native import (
        HeatingSource,
    )
    from empirical_lawhood.adapters.simulators.fusion_prospective_control.campaign import (
        design,
    )

    from empirical_lawhood.adapters.simulators.fusion_prospective_control.native import (
        CurrentSource,
    )

    project = Path(__file__).resolve().parents[1]
    assert set(CurrentSource(project).members) == {"primary", "refined"}
    source = HeatingSource(project)
    assert source.config.preparation.maximum_core_temperature_ev == 3000
    assert len(design(HEAT, "1" * 40).preparations) == 36
    assert source.views["refined"].radial_cells > source.views["primary"].radial_cells
    r = roots(HEAT, "efficacy")[0]
    assert DecisionInput.prepare(r, D(450), False).absorption is None
    assert DecisionInput.prepare(r, D(450), True).absorption == r.absorption


def test_campaign_freezes_all_assignments_before_any_prospective_contact(
    tmp_path, monkeypatch
):
    from dataclasses import dataclass
    from pathlib import Path
    from typing import ClassVar
    from empirical_lawhood.api.fusion_control import fusion_study, report_summary
    from empirical_lawhood.api.investigations import create_local_workspace
    from empirical_lawhood.adapters.simulators.fusion_prospective_control.campaign import (
        run_campaign,
    )
    from empirical_lawhood.domains.fusion.prospective_control import design as protocol
    from empirical_lawhood.domains.fusion.prospective_control.evaluation import Roster
    from empirical_lawhood.execution.controller_runtime import (
        DeliveryControllerTickReceipt,
        TickDisposition,
    )
    from empirical_lawhood.science.records.serialization import CanonicalRecord
    import sys
    from empirical_lawhood.api.application_contracts import ApplicationContext
    from empirical_lawhood.api.application_context import application_storage

    # A small synthetic preparation roster keeps this chronological, normal-entry test within CI.
    monkeypatch.setattr(
        protocol,
        "COUNTS",
        (("development", 2), ("qualification", 3), ("efficacy", 2), ("outside", 1)),
    )
    project = Path(__file__).resolve().parents[1]
    workspace = tmp_path / "original"
    paths = create_local_workspace(
        workspace, project_root=project, maximum_parallel_tasks=1
    )
    ctx = ApplicationContext(
        "fusion.fixture",
        "Fixture",
        Path(sys.executable).absolute(),
        project,
        paths.profile_path,
    )
    _, _, plane = application_storage(ctx, for_write=False)
    sha = "1" * 40
    store = StudyStore.for_acquisition(plane, CURRENT, sha, acquire=True)

    @dataclass(frozen=True)
    class FixtureSource(CanonicalRecord):
        SCHEMA: ClassVar[str] = "empirical-lawhood/test/fusion-readiness"
        config_id: str

    class Synthetic:
        def preflight(self, publish):
            return FixtureSource("fixture.source")

        def trial(self, root, action, view, source, publish):
            if root.stage == "qualification":
                assert store.manifest("nomination." + CURRENT)
            if root.stage in ("efficacy", "outside"):
                assert len(store.read("roster", Roster).assignments) == 12
            observed = observed_word(word(CURRENT, action))
            if action == "lower":
                # Native Gym readback on all six requests in the run at 6674fa7e5.
                observed = tuple(
                    replace(o, realized=replace(o.realized, value=D("12400000.000000002")))
                    for o in observed
                )
            publish("preparation", root)
            return replace(panel(root, "lower").by_key()[action, view], deliveries=observed)

    report = run_campaign(CURRENT, store, "f" * 64, Synthetic())
    assert report.response_law and len(report.rows) == 24
    supported = [
        r
        for r in report.rows
        if r.assignment.policy == "compiled" and r.assignment.root.supported
    ]
    assert len(supported) == 4
    for row in supported:
        assert row.assignment.action == "lower"
        assert row.tick and row.reasons == ()
        tick = store.read(row.tick.object_id, DeliveryControllerTickReceipt, SEALED)
        assert tick.disposition is TickDisposition.ACTION_DELIVERED
        assert tick.delivery_trace.delivery_equivalence == IP_DELIVERY_EQUIVALENCE
        assert tuple(o.realized.value for o in tick.delivery_trace.observed_occurrences) == (
            D("12400000.000000002"),
        ) * 6
    compiled = next(c for c in report.comparisons if c.stage == "efficacy" and c.policy == "compiled")
    assert compiled.assigned_roots == compiled.paired_evaluable == compiled.successful_roots == 2
    assert compiled.status == "MATERIAL"
    assert len({c.task for c in report.costs}) == len(report.costs)
    original = fusion_study(
        "gym-torax-plasma-current-control", workspace, project, sha, acquire=False, verify_originals=True
    )
    summary = report_summary(original)
    assert summary["experiment_id"] == "gym-torax-plasma-current-control"
    assert summary["programme"] == "energy/fusion" and summary["protocol_revision"] == "sha256:" + report.design.fingerprint()
    assert summary["run_id"] == store.run
    assert (
        original == report
        and report_summary(original)["report_sha256"] == report.fingerprint()
    )
    from typer.testing import CliRunner
    from empirical_lawhood.cli.app import app
    from empirical_lawhood.api.fusion_control import read_fusion_report
    import json

    runner = CliRunner()
    read = [
        "campaign",
        "fusion-control-read",
        "--study",
        "gym-torax-plasma-current-control",
        "--expected-commit",
        sha,
    ]
    exported = runner.invoke(
        app,
        [
            *read,
            "--workspace",
            str(workspace),
            "--project-root",
            str(project),
            "--full",
        ],
    )
    assert exported.exit_code == 0, exported.output
    assert exported.stdout_bytes == report.canonical_bytes()
    deposit = tmp_path / "download.json"
    deposit.write_bytes(exported.stdout_bytes)
    reopened = runner.invoke(
        app,
        [*read, "--report-file", str(deposit), "--report-sha256", report.fingerprint()],
    )
    assert reopened.exit_code == 0, reopened.output
    deposited = json.loads(reopened.stdout)
    assert deposited["report_sha256"] == report.fingerprint()
    assert deposited["run_id"] == store.run
    with pytest.raises(ValueError, match="byte identity"):
        read_fusion_report(deposit, CURRENT, sha, "a" * 64)
    selected = next(
        c for c in report.comparisons if c.stage == "outside" and c.policy == "compiled"
    )
    assert selected.refused_roots == 1 and selected.successful_roots == 0


def test_heating_savings_require_two_safe_matched_successes():
    from empirical_lawhood.domains.fusion.prospective_control.control import (
        IssuedAction,
    )
    from empirical_lawhood.domains.fusion.prospective_control.design import identity
    from empirical_lawhood.domains.fusion.prospective_control.evaluation import (
        Outcome,
        comparisons,
        freeze_assignments,
        requests,
    )

    model = nominate(HEAT, tuple(panel(r) for r in roots(HEAT, "development")))
    records = []
    for r in roots(HEAT, "efficacy"):
        samples = panel(r).by_key()
        for op in requests(r):
            label = (
                (
                    "high"
                    if op.absorption is None or r.absorption == D(".65")
                    else "nominal"
                )
                if op.target == 900
                else "low"
            )
            issued = IssuedAction(
                op, identity("model", model), None, None, None, label, ()
            )
            for a in freeze_assignments(r, op, issued, model):
                for v in VIEWS:
                    t = samples.get((a.action, v))
                    if t and r.index == 1 and a.policy == "compiled" and v == "refined":
                        t = replace(
                            t,
                            safety_margin=D(-1),
                            reasons=("CORE_TEMPERATURE_SAFETY_CEILING_EXCEEDED",),
                        )
                    records.append(
                        Outcome(
                            a,
                            v,
                            identity("trial", t) if t else None,
                            None,
                            t.response if t else None,
                            t.effort if t else None,
                            t.safety_margin if t else None,
                            t.prefix_sha256 if t else None,
                            None,
                            t.reasons if t else a.reasons,
                        )
                    )
    rows = comparisons(HEAT, records)

    def select(p, known=True):
        return next(
            x
            for x in rows
            if x.target == 900 and x.deposition_disclosed == known and x.policy == p
        )

    assert select("fixed-high").paired_successes_with_compiled == 13
    assert select("fixed-high").mean_energy_saved_by_compiled_j == D(72000) / 13
    assert select("compiled").unsafe_roots == 1
    assert (
        select("persistence").refused_roots == 14
        and select("persistence").mean_energy_saved_by_compiled_j is None
    )
    assert select("fixed-high", False).mean_energy_saved_by_compiled_j == 0
