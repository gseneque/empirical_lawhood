# SPDX-License-Identifier: MPL-2.0
"""Join stage evidence only at the native study, material, treatment and replicate level."""
from dataclasses import dataclass


@dataclass(frozen=True)
class HostRecord:
    study: str
    control: str
    material: str
    treatment: str
    level: str
    plant: str | None = None
    leaf: str | None = None

    def __post_init__(self):
        if not all((self.study,self.control,self.material,self.treatment)) or self.level not in ("line","construct","plant","leaf"):
            raise ValueError("A source-defined host comparison and replicate level are required")
        if self.level in ("plant","leaf") and not self.plant or self.level=="leaf" and not self.leaf:
            raise ValueError("Missing nested biological identity")

    def join_level(self,other):
        if (self.study,self.control,self.material,self.treatment)!=(other.study,other.control,other.material,other.treatment):
            return None
        if self.plant and self.plant==other.plant:
            return "leaf" if self.leaf and self.leaf==other.leaf else "plant"
        return "construct" if "construct" in (self.level,other.level) else "line"
