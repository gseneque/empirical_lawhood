# SPDX-License-Identifier: MPL-2.0
"""Source-selected directions and metadata for an original native force read."""
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import ClassVar

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord, validate_stable_id
from .records import number, pin


@dataclass(frozen=True, slots=True)
class ForceDirection(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/force-direction"
    direction_id: str
    representation: ObjectIdentity
    label: str
    components: tuple[tuple[str, Decimal, Decimal, Decimal], ...]

    def __post_init__(self):
        validate_stable_id(self.direction_id)
        pin(self.representation)
        if self.label not in ("KCX", "HIS302") or type(self.components) is not tuple or not self.components:
            raise ValueError("force direction requires its selected chemical label and atom components")
        names = []
        for row in self.components:
            if type(row) is not tuple or len(row) != 4:
                raise TypeError("force direction must bind every component to an exact atom")
            validate_stable_id(row[0])
            names.append(row[0])
            for value in row[1:]:
                number(value)
        if names != sorted(set(names)):
            raise ValueError("direction components must have unique sorted atom identities")
        norm = sum(Fraction(value) ** 2 for row in self.components for value in row[1:])
        if abs(norm - 1) > Fraction(1, 10**24):
            raise ValueError("force projection requires an explicitly normalized direction")

    @property
    def identity(self):
        return ObjectIdentity.from_record(self.direction_id, self)


@dataclass(frozen=True, slots=True)
class SurfaceExtractionSelection(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/surface-extraction-selection"
    selection_id: str
    observation_id: str
    independent_parent_id: str
    geometry_id: str
    role: str
    initialization_id: str
    kcx: ForceDirection
    his302: ForceDirection
    derivative_audit: ObjectIdentity | None
    gradient_check_error_hartree_per_bohr: Decimal | None

    def __post_init__(self):
        for value in (self.selection_id, self.observation_id, self.independent_parent_id,
                self.geometry_id, self.initialization_id):
            validate_stable_id(value)
        if self.role not in ("candidate", "reference"):
            raise ValueError("surface extraction needs its original assigned role")
        if type(self.kcx) is not ForceDirection or type(self.his302) is not ForceDirection:
            raise TypeError("surface extraction needs its exact selected projection records")
        if (self.kcx.label, self.his302.label) != ("KCX", "HIS302"):
            raise ValueError("surface extraction swaps its chemical projection labels")
        if self.derivative_audit is not None:
            pin(self.derivative_audit)
        if self.gradient_check_error_hartree_per_bohr is not None:
            number(self.gradient_check_error_hartree_per_bohr, nonnegative=True)
            if self.derivative_audit is None:
                raise ValueError("a derivative bound requires its actual independent source")

    @property
    def identity(self):
        return ObjectIdentity.from_record(self.selection_id, self)
