# SPDX-License-Identifier: MPL-2.0
"""Exact source identities in the historical namespace, carried as data."""

from dataclasses import dataclass
from typing import ClassVar

from empirical_lawhood.science.records.serialization import CanonicalRecord


@dataclass(frozen=True, slots=True)
class HistoricalMaterialization(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/ra5/historical-materialization"
    object_id: str
    object_schema: str
    object_version: str
    object_fingerprint: str


GYM_TORAX_MATERIALIZATION = HistoricalMaterialization(
    "materialization.gym-torax.v1.1.1.adopted-archive",
    "icf-yolo/planning/dataset-materialization/v1",
    "1.0.0",
    "560e85c10005fc151c2cf6686e537ced320137c3b2b87bc22a28cb3a1b850ba6",
)
TORAX_MATERIALIZATION = HistoricalMaterialization(
    "materialization.torax.v1.4.2.adopted-archive",
    "icf-yolo/planning/dataset-materialization/v1",
    "1.0.0",
    "fc08d81e96c16d2a5d385b72f787fee1331dbcda58b6f36e86df77a707c386c5",
)
