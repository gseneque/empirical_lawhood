# SPDX-License-Identifier: MPL-2.0
"""Select the Quake checkout, workspace and authenticated parent apparatus."""
import os
from pathlib import Path

from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.science.records.serialization import validate_sha256


def source_checkout():
    """Select the source tree supplying the native build inputs."""
    root = Path(__file__).resolve().parents[4]
    if not (root / "configs/quake/native").is_dir():
        root = Path.cwd()
    if not (root / "configs/quake/native").is_dir():
        raise ValueError("Run the native preparation from the matching EL source checkout.")
    return root


def selected_path(variable, default):
    path = Path(os.environ.get(variable, default)).expanduser()
    if not path.is_absolute():
        raise ValueError(f"{variable} requires an absolute path")
    return path


def workspace(project):
    return selected_path("EL_QUAKE_WORK", project / ".empirical-lawhood")


def series_directory(project, encounter):
    return workspace(project) / f"quake-e{encounter}"


def native_directory(project, encounter):
    name = {15: "native-release", 16: "native-16", 17: "native-17",
            18: "native-18-stock", 19: "native-19-release", 20: "native-20", 21: "native-21"}[encounter]
    return series_directory(project, encounter) / name


def gallery_installation(project):
    return selected_path("EL_QUAKE_E14_INSTALLATION", series_directory(project, 14) / "installation.json")


def practice_parent(project):
    """Bind the selected E15 release, apparatus input and native manifest before E16 starts."""
    original = "2acc46f67c810a0eb8208656249538ea63b1c37d2afcaef582560556e09d0f00"
    expected = os.environ.get("EL_QUAKE_E15_BINDING_SHA256", original)
    validate_sha256(expected)
    previous = workspace(project) / "quake-e15"
    release = selected_path("EL_QUAKE_E15_RELEASE", previous / "release-15")
    native = selected_path("EL_QUAKE_E15_NATIVE", previous / "native-release")
    binding = release / "binding.json"
    if digest(binding) != expected:
        raise ValueError("Selected E15 binding differs from the declared SHA-256")
    document = read(binding)
    if document["schema"] != "el.quake.practice-release.v1":
        raise ValueError("Expected an E15 practice-release binding")
    # The old producer recorded absolute paths. Match the role at its original
    # relative suffix and authenticate the bytes at the selected new location.
    for suffix, target in (("configs/quake/native/el_practice.c", release / "configs/quake/native/el_practice.c"),
                           ("native-release/manifest.json", native / "manifest.json")):
        recorded = [v for k, v in document["files"].items() if k.endswith("/" + suffix)]
        if recorded != [digest(target)]:
            raise ValueError(f"E15 parent does not authenticate {suffix}")
    return release, native


def pair_operator_sources(root):
    """Return operator paths under the source layout that produced a paired encounter."""
    legacy = ("configure_quake_pair.py", "launch_quake_pair.py", "launch_quake_rolling.py")
    if not (root / "src/empirical_lawhood/api/quake_series/paired.py").is_file():
        return {name: root / "scripts" / name for name in legacy}
    return {"operate_quake.py": root / "scripts/operate_quake.py"}
