# SPDX-License-Identifier: MPL-2.0
"""Acquire the exact native words. Original observations go to the selected guarded store."""

from dataclasses import dataclass, replace
from decimal import Decimal as D
from hashlib import sha256
from importlib.metadata import version
from typing import ClassVar

import numpy as np

from empirical_lawhood.domains.fusion.prospective_control.design import (
    Trial,
    heat_action,
    identity,
    word,
    CURRENT,
)
from empirical_lawhood.science.evidence.evidence import EvidenceCeiling, OutcomeAccess
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.response.action_contracts import (
    ActionDeliveryStage,
    ObservedActionOccurrence,
)
from empirical_lawhood.science.records.serialization import (
    CanonicalRecord,
    canonical_json_bytes,
)
from empirical_lawhood.domains.fusion.gym_torax_native.action_word import (
    build_gym_torax_native_schedule,
    build_gym_torax_retained_baseline_action,
)
from empirical_lawhood.domains.fusion.gym_torax_native.diagnostic_contracts import (
    GymToraxPreparation,
    gym_torax_numerical_members,
)
from empirical_lawhood.domains.fusion.gym_torax_native.field_metadata import (
    build_gym_torax_field_metadata_manifest,
)
from empirical_lawhood.domains.fusion.gym_torax_native.field_metadata_contracts import (
    GymToraxFieldMetadataEpisodeRequest,
    GymToraxRequestRole,
)
from empirical_lawhood.domains.fusion.gym_torax_native.metadata_barrier import (
    adjudicate_gym_torax_native_metadata_canary,
)
from empirical_lawhood.domains.fusion.gym_torax_native.source_qualification import (
    qualify_gym_torax_native_source,
)
from empirical_lawhood.domains.fusion.gym_torax_native.source_assessment_seeds import (
    gym_torax_metadata_canary_seed,
)
from empirical_lawhood.adapters.simulators.gym_torax_native.extraction_manifest import (
    build_gym_torax_extraction_manifest,
)
from empirical_lawhood.adapters.simulators.gym_torax_native.runtime import (
    acquire_gym_torax_episode,
)
from empirical_lawhood.adapters.simulators.torax_native.native_quickstart import (
    NativeToraxQuickstart,
)
from empirical_lawhood.adapters.simulators.torax_native.runtime import (
    execute_native_torax,
)


@dataclass(frozen=True, slots=True)
class SolverFailure(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/solver-failure"
    )
    error_type: str
    message: str


def prefix_digest(episode):
    """Authenticate every retained field and coordinate available through native state 104."""
    digest = sha256()
    for block in sorted(episode.blocks, key=lambda b: b.block_id):
        if block.category != "coordinate" and not block.category.startswith("source-"):
            continue
        values = block.array()
        clocks = tuple(c for c in block.clock_values if c <= 104)
        if block.clock_values:
            values = values[: len(clocks)]
        digest.update(
            canonical_json_bytes(
                (
                    block.block_id,
                    block.field_metadata_id,
                    block.native_unit,
                    block.native_frame_id,
                    block.dimension_ids,
                    values.shape,
                    clocks,
                )
            )
        )
        digest.update(values.tobytes(order="C"))
    return digest.hexdigest()


def observed_stages(occurrence, stages, observation_id, reasons=()):
    events = []
    for label, value in zip(ActionDeliveryStage, stages, strict=True):
        template = getattr(occurrence, label.value.lower())
        events.append(
            None
            if value is None
            else replace(
                template,
                value=value[0],
                coordinate=replace(template.coordinate, coordinate=value[1]),
            )
        )
    return ObservedActionOccurrence(
        observation_id, occurrence.occurrence_id, *events, tuple(reasons)
    )


class SourceUnavailable(RuntimeError):
    """The named native environment could not supply the registered source."""


class CurrentSource:
    def __init__(self, project):
        self.project = project
        self.extraction = build_gym_torax_extraction_manifest(project)
        self.metadata = build_gym_torax_field_metadata_manifest()
        self.members = {
            m.member_id.rsplit(".", 1)[-1]: m for m in gym_torax_numerical_members()
        }

    def acquire(self, preparation, action, view, qualification, publish):
        canary = qualification is None
        request = GymToraxFieldMetadataEpisodeRequest(
            f"request.{preparation.preparation_id}.{action}.{view}",
            GymToraxRequestRole.METADATA_CANARY
            if canary
            else GymToraxRequestRole.SCIENTIFIC_EPISODE,
            qualification,
            identity(self.extraction.manifest_id, self.extraction),
            identity(self.metadata.manifest_id, self.metadata),
            preparation,
            self.members[view],
            build_gym_torax_native_schedule(word(CURRENT, action)),
            64 * 1024**2,
            OutcomeAccess.OUTCOME_BLIND if canary else OutcomeAccess.EVALUATION_SEALED,
            EvidenceCeiling.NON_PROMOTABLE if canary else EvidenceCeiling.MEASUREMENT,
        )
        publish("request", request)
        episode = acquire_gym_torax_episode(
            request,
            extraction_manifest=self.extraction,
            field_metadata_manifest=self.metadata,
            repository_root=self.project,
        )
        publish("episode", episode)
        return request, episode

    def preflight(self, publish):
        for name, obj in (("extraction", self.extraction), ("metadata", self.metadata)):
            publish(name, obj)
        preparation = GymToraxPreparation(
            "prep.fusion-source-canary",
            "unit.fusion-source-canary",
            gym_torax_metadata_canary_seed().environment_seed,
            D(1),
            D(".85"),
            D(1),
            D(1),
        )
        from empirical_lawhood.domains.fusion.gym_torax_native.native_episode import (
            GymToraxRuntimePreflightError,
        )

        try:
            _, episode = self.acquire(preparation, "lower", "primary", None, publish)
        except (ImportError, GymToraxRuntimePreflightError) as error:
            raise SourceUnavailable(str(error)) from error
        canary = adjudicate_gym_torax_native_metadata_canary(
            episode=episode, field_metadata_manifest=self.metadata
        )
        publish("canary", canary)
        return qualify_gym_torax_native_source(
            episode=episode,
            canary=canary,
            extraction_manifest=self.extraction,
            field_metadata_manifest=self.metadata,
        )

    def trial(self, root, action, view, qualification, publish):
        from empirical_lawhood.domains.fusion.gym_torax_native.selected_parent_science import (
            validated_measurement_q,
        )

        request, episode = self.acquire(
            root.gym_preparation(), action, view, qualification, publish
        )
        native = (
            identity(request.request_id, request),
            identity(episode.episode_id, episode),
        )
        try:
            values = validated_measurement_q(request, episode, self.metadata)
            field = next(
                b
                for b in episode.blocks
                if b.category == "source-scalar" and b.native_field_id == "q95"
            )
            metadata = self.metadata.by_key()[("scalars", "q95")]
            q95 = field.array()
            if (
                q95.shape != (121, 1)
                or field.field_metadata_id != metadata.field_metadata_id
                or field.native_frame_id != metadata.native_frame_id
                or field.dimension_ids
                != ("state-clock", *metadata.native_dimension_ids)
                or field.native_unit != "1"
                or field.clock_values != tuple(range(121))
                or not np.isfinite(q95).all()
                or q95[104, 0] <= 0
            ):
                raise ValueError("q95-guard-unavailable")
            margin = D(repr(float(np.min(q95[104:121, 0]) / q95[104, 0]))) - D(".95")
        except (ValueError, StopIteration) as exc:
            return Trial(
                root,
                action,
                view,
                native,
                None,
                None,
                None,
                None,
                None,
                (str(exc) or "q95-missing",),
            )
        by_id = {d.occurrence_id: d for d in episode.deliveries if d.occurrence_id}
        observations = []
        for occurrence in request.schedule.action_word.occurrences:
            measured = by_id[occurrence.occurrence_id]
            stages = [
                (getattr(measured, stage.value.lower()).ip_a, D(measured.request_clock))
                for stage in ActionDeliveryStage
            ]
            observations.append(
                observed_stages(
                    occurrence, stages, measured.delivery_id, measured.reason_codes
                )
            )
        effort = sum(
            abs(
                d.realized.ip_a
                - build_gym_torax_retained_baseline_action(d.request_clock).ip_a
            )
            for d in episode.deliveries
        )
        # Each native request lasts one second. The causal falsifier also tests the delayed word.
        return Trial(
            root,
            action,
            view,
            native,
            prefix_digest(episode),
            sha256(values[105:111].tobytes()).hexdigest(),
            D(repr(float(np.mean(values[105:111])))),
            effort,
            margin,
            (),
            tuple(observations),
        )


class HeatingSource:
    def __init__(self, project):
        name = "programmes/energy/fusion/workflows/tokamak-heat-response/config.json"
        self.config = decode_canonical_bytes(
            (project / name).read_bytes(),
            NativeToraxQuickstart,
            maximum_bytes=65536,
        )
        from empirical_lawhood.domains.fusion.prospective_control.laws import heat_views

        self.views = {v.view_id.rsplit("-", 1)[-1]: v for v in heat_views()}
        if (
            replace(self.config.view, view_id=self.views["primary"].view_id)
            != self.views["primary"]
        ):
            raise ValueError("direct TORAX primary view differs from the study design")

    def preflight(self, publish):
        import jax

        if (
            version("torax") != "1.4.2"
            or jax.default_backend() != "cpu"
            or not jax.config.x64_enabled
        ):
            raise SourceUnavailable(
                "direct TORAX requires version 1.4.2 and CPU float64"
            )
        return self.config

    def trial(self, root, action, view, qualification, publish):
        base = self.config.preparation
        prep = replace(
            base,
            preparation_id="prep." + root.root_id,
            absorbed_power_fraction=root.absorption,
            electron_temperature_ev=tuple(
                t * root.scale for t in base.electron_temperature_ev
            ),
            ion_temperature_ev=tuple(t * root.scale for t in base.ion_temperature_ev),
        )
        command = heat_action(action)
        numerical = self.views[view]
        for label, obj in (
            ("preparation", prep),
            ("action", command),
            ("view", numerical),
        ):
            publish(label, obj)
        try:
            trajectory, episode = execute_native_torax(prep, command, numerical)
        except (RuntimeError, ValueError, FloatingPointError) as error:
            failure = SolverFailure(type(error).__name__, str(error)[:1024])
            publish("solver-failure", failure)
            return Trial(
                root,
                action,
                view,
                (identity("solver-failure", failure),),
                prep.fingerprint(),
                None,
                None,
                None,
                None,
                ("native-solver-failure",),
            )
        publish("trajectory", trajectory)
        publish("episode", episode)
        native = (
            identity(trajectory.trajectory_id, trajectory),
            identity(episode.episode_id, episode),
        )
        occurrence = word(root.study, action).occurrences[0]
        # TORAX imposes this configured source at its first native time. Stage values are simulator inputs.
        delivered = observed_stages(
            occurrence,
            [(s.power_w, s.coordinate_s) for s in command.stages],
            command.action_id,
        )
        if (
            trajectory.action_id != command.action_id
            or episode.action_id != command.action_id
            or trajectory.time_s[0] != 0
        ):
            raise ValueError(
                "native heating trajectory differs from its programmed source"
            )
        duration = trajectory.time_s[-1] - trajectory.time_s[0]
        return Trial(
            root,
            action,
            view,
            native,
            prep.fingerprint(),
            None,
            trajectory.core_electron_temperature_ev[-1]
            - trajectory.core_electron_temperature_ev[0],
            command.realized_power_w * duration,
            prep.maximum_core_temperature_ev
            - max(trajectory.core_electron_temperature_ev),
            episode.reason_codes,
            (delivered,),
        )
