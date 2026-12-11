# SPDX-License-Identifier: MPL-2.0
"""Closed artifact profiles shared by current public integration composition."""

from functools import cache

from empirical_lawhood.domains.history.simulator_morphism_challenges.authoring import ARRAY_PAYLOAD_SCHEMA
from empirical_lawhood.storage.artifact_validation import ArtifactProfileValidatorRegistry, NumpyArrayContract
from empirical_lawhood.api.recursive_operations import operation_storage_codecs


def _integration_validators() -> ArtifactProfileValidatorRegistry:
    return ArtifactProfileValidatorRegistry(binary_codecs=operation_storage_codecs(),
        numpy_contracts=(NumpyArrayContract(ARRAY_PAYLOAD_SCHEMA, "float64", (None,)),
                         NumpyArrayContract("empirical-lawhood/studies/rf7-actions", "float64", (5, 80, 2)),
                         NumpyArrayContract("empirical-lawhood/studies/rf7-corpus", "float64", (4, 8, 5, 81, 8))))


# Preserve the source-bound RC and RF7 array contracts.
# No generic NumPy, Arrow, Parquet or HDF5 admission is introduced.
INTEGRATION_ARTIFACT_PROFILE_VALIDATORS = _integration_validators()


@cache
def _finite_response_validators() -> ArtifactProfileValidatorRegistry:
    from empirical_lawhood.adapters.simulators.finite_response_law.native_pair_profile import finite_response_pair_contract

    return ArtifactProfileValidatorRegistry(hdf5_contracts=(finite_response_pair_contract(),))


def integration_artifact_profile_validators(family: str | None = None) -> ArtifactProfileValidatorRegistry:
    """Return the code-owned registry; custody and current authority stay separate."""
    if family == "finite-response-law":
        return _finite_response_validators()
    return INTEGRATION_ARTIFACT_PROFILE_VALIDATORS
