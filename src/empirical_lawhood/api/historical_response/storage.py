# SPDX-License-Identifier: MPL-2.0
"""Immutable study products and the selected historical SEMIOS publications."""

from hashlib import sha256
from importlib import metadata
import json
import os
import platform
from pathlib import Path
import subprocess

from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext
from empirical_lawhood.api.investigations import create_local_workspace
from empirical_lawhood.api.study_requests import study_source_checkout
from empirical_lawhood.science.evidence.evidence import OutcomeAccess, VisibilityCeiling
from empirical_lawhood.storage.artifacts import GuardedExternalRoot
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from empirical_lawhood.storage.contracts.artifacts import (
    ArtifactProfile,
    ArtifactWriteRequest,
    ExternalRootContract,
)

ARCHIVE = ExternalRootContract(
    "semios-icf-yolo",
    "SEMIOS icf-yolo scientific artifact root",
    "/media/chevre/SEMIOS/icf-yolo",
    "/media/chevre/SEMIOS",
    "empirical-lawhood/storage/historical-response",
    0,
    expected_volume_identity="0C08-3C1A",
    allowed_filesystem_types=("vfat",),
)


def historical_bytes(path, digest):
    """Validate source identity, sidecar and exact selected bytes on the producing volume."""
    root = GuardedExternalRoot(ARCHIVE)
    manifest = json.loads(
        read_bounded_bytes(
            root.resolve(path + ".manifest.json", for_write=False),
            maximum_bytes=4 * 1024**2,
        )
    )
    if manifest["schema"] == "icf-yolo/artifact-manifest/v1":
        material = manifest["artifact"]
        recorded = material["sha256"]
    elif manifest["schema"] == "icf-yolo/runtime/artifact-manifest/v6":
        logical = manifest["value"]["logical"]["value"]
        material = manifest["value"]["materialization"]["value"]
        if (
            material["storage_root_id"] != ARCHIVE.storage_root_id
            or material["compression"] != "none"
            or logical["logical_artifact_id"] != material["logical_artifact_id"]
            or logical["content_sha256"] != digest
        ):
            raise ValueError(f"changed historical logical identity at {path}")
        publication = manifest["value"]["publication"]["value"]
        marker = read_bounded_bytes(
            root.resolve(publication["commit_marker_relative_path"], for_write=False),
            maximum_bytes=publication["commit_marker_size_bytes"],
        )
        member = [
            m["value"]
            for m in publication["members"]
            if m["value"]["relative_path"] == path
        ]
        if (
            sha256(marker).hexdigest() != publication["commit_marker_sha256"]
            or len(marker) != publication["commit_marker_size_bytes"]
            or json.loads(marker)["value"]
            != {
                k: publication[k]
                for k in ("members", "publication_scope", "publication_batch_id")
            }
            or len(member) != 1
            or member[0]["physical_sha256"] != digest
            or member[0]["size_bytes"] != material["size_bytes"]
            or member[0]["logical_artifact_id"] != logical["logical_artifact_id"]
            or member[0]["logical_identity_sha256"]
            != sha256(json_bytes(manifest["value"]["logical"])).hexdigest()
        ):
            raise ValueError(f"changed historical publication marker at {path}")
        recorded = material["physical_sha256"]
    else:
        raise ValueError(f"unknown historical publication format at {path}")
    if material["relative_path"] != path or recorded != digest:
        raise ValueError(f"changed historical publication at {path}")
    data = read_bounded_bytes(
        root.resolve(path, for_write=False), maximum_bytes=material["size_bytes"]
    )
    if len(data) != material["size_bytes"] or sha256(data).hexdigest() != digest:
        raise ValueError(f"changed historical bytes at {path}")
    root.verify(for_write=False)
    return data


def source_identity(study):
    project = study_source_checkout()
    package = project / "src" / "empirical_lawhood"
    operators = {
        "p3a10": ("retained",),
        "p3a11": ("retained",),
        "rf7": ("rf7",),
        "ra5": ("ra5", "preparations"),
        "pybamm-v8": ("battery", "preparations"),
        "x5": ("x5", "preparations"),
        "sci01": ("sci01",),
    }
    paths = [
        package / "api/historical_response" / (name + ".py")
        for name in ("runner", "storage", *operators[study])
    ]
    paths.append(package / "cli/study_commands/historical_response.py")
    if study != "rf7":
        paths.append(package / "api/historical_response/operands.py")
    globs = {
        "p3a10": ("methods/retained_response_conditions.py",),
        "p3a11": ("methods/retained_response_conditions.py",),
        "rf7": (
            "domains/reference_worlds/analysis/response_transport_gluing.py",
            "domains/reference_worlds/topological_response.py",
        ),
        "ra5": (
            "adapters/simulators/ra5/*.py",
            "methods/response_algebra*.py",
            "science/response/response_algebra.py",
        ),
        "pybamm-v8": ("adapters/simulators/pybamm_v8.py",),
        "x5": ("adapters/simulators/torax_x5/*.py",),
        "sci01": ("domains/matrix/matrix_factor_response/refresh_matched.py",),
    }
    for glob in globs[study]:
        paths.extend(package.glob(glob))
    versions = {}
    for name in (
        "numpy",
        "scipy",
        "pyarrow",
        "gymtorax",
        "torax",
        "jax",
        "jaxlib",
        "pybamm",
        "casadi",
        "pybammsolvers",
    ):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    if study in ("ra5", "x5"):
        from empirical_lawhood.adapters.simulators.gym_torax_native.runtime import (
            inspect_gym_torax_runtime,
        )

        probe = inspect_gym_torax_runtime()
        if (
            probe.gymtorax_version,
            probe.torax_version,
            probe.backend,
            probe.x64_enabled,
        ) != ("1.1.1", "1.4.2", "cpu", True):
            raise ValueError(
                "RA5 and X5 require the original CPU/float64 Gym-TORAX denominator"
            )
    if study == "pybamm-v8" and versions.get("pybamm") != "26.6.2.0":
        raise ValueError(
            "the v8 word chart requires the PyBaMM 26.6.2.0 numerical environment"
        )
    commit = subprocess.check_output(
        ["git", "-C", str(project), "rev-parse", "HEAD"], text=True
    ).strip()
    numerical_env = {
        key: os.environ.get(key)
        for key in (
            "OPENBLAS_CORETYPE",
            "NPY_DISABLE_CPU_FEATURES",
            "OPENBLAS_NUM_THREADS",
            "OMP_NUM_THREADS",
            "MKL_NUM_THREADS",
            "JAX_ENABLE_X64",
            "JAX_PLATFORMS",
            "XLA_FLAGS",
        )
    }
    return {
        "git_revision": commit,
        "versions": versions,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "numerical_environment": numerical_env,
        "files": {
            str(p.relative_to(project)): sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)
        },
    }


def json_bytes(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


class StudyProducts:
    """Publish independent immutable products through the operator's normal artifact plane."""

    def __init__(self, plane, study):
        self.plane = plane
        self.study = study

    @classmethod
    def open(cls, workspace, study, *, new=False, for_write=True):
        import sys

        project = study_source_checkout()
        profile_id = "historical-response." + study
        if new and not workspace.exists():
            create_local_workspace(
                workspace,
                project_root=project,
                profile_id=profile_id,
                maximum_parallel_tasks=1,
            )
        context = ApplicationContext(
            context_id="historical.response",
            label="Historical response study",
            project_root=project,
            python_executable=Path(sys.executable).absolute(),
            operator_profile=workspace.absolute() / "operator-storage.json",
            artifact_root_contract=None,
            maximum_parallel_tasks=1,
        )
        _, profile, plane = application_storage(context, for_write=for_write)
        if (
            profile.profile_id != profile_id
            or Path(profile.external_root_locator) != workspace.absolute()
        ):
            raise ValueError("select the workspace issued for this historical study")
        return cls(plane, study)

    def exists(self, name):
        return self.plane.root.resolve(
            f"{self.study}/{name}.manifest.json", for_write=False
        ).is_file()

    def bytes(self, name):
        relative = f"{self.study}/{name}"
        manifest = self.plane.read_manifest(relative)
        self.plane.verify_manifest(manifest)
        data = read_bounded_bytes(
            self.plane.root.resolve(relative, for_write=False),
            maximum_bytes=manifest.materialization.size_bytes,
        )
        if (
            manifest.materialization.relative_path != relative
            or sha256(data).hexdigest() != manifest.logical.content_sha256
        ):
            raise ValueError(f"study product changed at {relative}")
        return data

    def read(self, name):
        return json.loads(self.bytes(name + ".json"))["value"]

    def publish(self, name, value, *, access=OutcomeAccess.DEVELOPMENT_VISIBLE):
        schema = "empirical-lawhood/studies/historical-response/" + self.study
        data = json_bytes({"schema": schema, "version": "1.0.0", "value": value})
        return self.publish_bytes(name + ".json", data, schema, access=access)

    def publish_bytes(self, name, data, schema, *, access, array=False):
        relative = f"{self.study}/{name}"
        identity = self.study + "." + sha256(relative.encode()).hexdigest()[:32]
        visibility = {
            OutcomeAccess.EVALUATION_SEALED: VisibilityCeiling.PROSPECTIVE,
            OutcomeAccess.EVALUATION_REVEALED: VisibilityCeiling.OUTCOME_VISIBLE,
            OutcomeAccess.OUTCOME_BLIND: VisibilityCeiling.PROSPECTIVE,
        }.get(access, VisibilityCeiling.DEVELOPMENT_ONLY)
        profile = (
            ArtifactProfile.NUMPY_NO_PICKLE if array else ArtifactProfile.CANONICAL_JSON
        )
        self.plane.write(
            ArtifactWriteRequest(
                identity,
                relative,
                schema,
                profile,
                "application/x-npy" if array else "application/json",
                identity,
                relative.rsplit("/", 1)[0],
                data,
                visibility,
                (),
                access,
            )
        )
        return sha256(data).hexdigest()
