# SPDX-License-Identifier: MPL-2.0
"""Field-specific admission of already held evidence for the Doob investigation."""

from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
from typing import ClassVar

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import (
    CanonicalRecord,
    validate_nonempty,
    validate_sha256,
    validate_stable_id,
)


OPERATIONAL_FIELDS = frozenset(
    {
        "acquisition_id",
        "job_id",
        "attempt",
        "decision_time",
        "completion",
        "fallback",
        "reuse",
        "elapsed_seconds",
        "cpu_seconds",
        "gpu_seconds",
        "storage_bytes",
        "staff_seconds",
        "tariff",
        "billed_amount",
        "estimated_amount",
        "currency",
        "receipt",
        "shared_work",
        "billing_cutoff",
    }
)
STAGES = frozenset({"prepare", "fit", "evaluate", "reuse", "reduce", "read"})
BARRED = "5aad44198a13c9e11a0c7ca32e14bfa4c108a9a5b93576fc699606aac50702a7"
EARLY_MODEL = "molecular.gp-initial-amber.fa2e1ae6c51b863f47f152827b493ab2e0efae34f526808fb2238b02daadd0b1"


@dataclass(frozen=True, slots=True)
class RetainedOperand(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-response/retained-doob-operand"
    operand_id: str
    source_revision: str
    member: str
    payload_sha256: str
    operation: str
    parents: tuple[ObjectIdentity, ...]
    material: str
    independent_unit: str
    field: str
    admission: str
    uses: tuple[str, ...]
    evidence: str

    def __post_init__(self):
        validate_stable_id(self.operand_id)
        validate_sha256(self.payload_sha256, field_name="payload_sha256")
        for key in (
            "source_revision",
            "member",
            "material",
            "independent_unit",
            "field",
            "evidence",
        ):
            validate_nonempty(getattr(self, key), field_name=key)
        if (
            self.operation
            not in {"original", "field-projection", "derived", "fit", "join", "cache"}
            or (self.operation == "original") != (not self.parents)
            or any(type(p) is not ObjectIdentity for p in self.parents)
            or len(set(self.parents)) != len(self.parents)
            or len(self.parents) > 256
            or self.admission
            not in {"source", "synthetic", "derived", "excluded", "held", "cost-only"}
            or not self.uses
            or len(set(self.uses)) != len(self.uses)
            or any(not u.strip() for u in self.uses)
        ):
            raise ValueError("invalid retained operand, parent census or admission")

    @property
    def identity(self):
        return ObjectIdentity.from_record(self.operand_id, self)


class RetainedAdmission:
    """The caller supplies the independently frozen inventory; payloads cannot amend it."""

    def __init__(self, inventory, accepted):
        self.records = {r.operand_id: r for r in inventory}
        if len(self.records) != len(inventory) or len(self.records) > 4096:
            raise ValueError("duplicate or oversized source ledger")
        self.accepted = frozenset(accepted)

    def admit(self, subject, *, use, stage, economic=False):
        if stage not in STAGES or type(subject) is not ObjectIdentity:
            raise ValueError("unknown admission boundary")
        done, visiting = set(), set()

        def visit(pin):
            row = self.records.get(pin.object_id)
            if row is None or row.identity != pin or pin not in self.accepted:
                raise PermissionError(
                    "unresolved, substituted or unregistered operand ancestry"
                )
            if pin in visiting:
                raise ValueError("cyclic operand lineage")
            if pin in done:
                return
            if not economic and (
                row.admission in {"excluded", "held", "cost-only"}
                or row.payload_sha256 == BARRED
                or row.material == EARLY_MODEL
                or use not in row.uses
            ):
                raise PermissionError(
                    "scientific use refused by operand construction or receiver scope"
                )
            visiting.add(pin)
            for parent in row.parents:
                visit(parent)
            visiting.remove(pin)
            done.add(pin)

        visit(subject)
        row = self.records[subject.object_id]
        if economic and (
            use != "historical-work"
            or row.admission != "cost-only"
            or use not in row.uses
            or row.field not in OPERATIONAL_FIELDS
        ):
            raise PermissionError(
                "economic projection requires a reviewed operational field"
            )
        return row

    def read(self, subject, loader, *, use, stage, economic=False):
        """Adjudicate the complete input graph before asking custody for the selected member."""
        row = self.admit(subject, use=use, stage=stage, economic=economic)
        payload = loader(row)
        if (
            not isinstance(payload, bytes)
            or sha256(payload).hexdigest() != row.payload_sha256
        ):
            raise ValueError("retained field differs from the selected original bytes")
        if economic:
            value = json.loads(payload)
            if row.field in {
                "elapsed_seconds",
                "cpu_seconds",
                "gpu_seconds",
                "storage_bytes",
                "staff_seconds",
                "tariff",
                "billed_amount",
                "estimated_amount",
                "attempt",
            }:
                if value is not None and (
                    type(value) not in (int, float) or not isfinite(value) or value < 0
                ):
                    raise ValueError(
                        "economic numeric field requires a nonnegative scalar or explicit unknown"
                    )
            elif value is not None and (
                type(value) not in (str, int, bool) or len(str(value)) > 512
            ):
                raise ValueError(
                    "economic identifiers and outcomes require bounded scalar fields"
                )
        return payload


@dataclass(frozen=True, slots=True)
class MolecularCorrespondence:
    material: str
    processing: str
    atom_roles: tuple[str, ...]
    site: str
    chemistry: str
    operator: str
    units: str
    clock: str | None

    def require(self, reference, *, timed):
        if (
            self != reference
            or not self.atom_roles
            or len(set(self.atom_roles)) != len(self.atom_roles)
            or not all(
                (
                    self.material,
                    self.processing,
                    self.site,
                    self.chemistry,
                    self.operator,
                    self.units,
                )
            )
        ):
            raise ValueError(
                "molecular material, processing, atom/site roles or operator mismatch"
            )
        if timed and self.clock != "physical-time":
            raise ValueError("timed receiver needs a physical trajectory clock")
