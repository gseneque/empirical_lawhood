# SPDX-License-Identifier: MPL-2.0
"""Harrison et al. Tables S3–S6 in dissolved micromolar gas and turnovers per site per second."""
from dataclasses import dataclass
from math import exp, log


R_KJ = 0.00831  # Value printed in Table S3.


@dataclass(frozen=True)
class Kinetics:
    kcat: float
    kc: float
    ko: float
    specificity: float

    def fixation(self, co2, oxygen, model):
        if co2 <= 0 or oxygen < 0 or min(self.kcat, self.kc, self.ko, self.specificity) <= 0:
            raise ValueError("Fixation requires positive kinetics and CO₂ and nonnegative O₂")
        denominator = co2 + self.kc * (1 + oxygen / self.ko)
        if model == "gross":
            return self.kcat * co2 / denominator
        if model != "canonical-net":
            raise ValueError(model)
        return self.kcat * (co2 - oxygen / (2 * self.specificity)) / denominator

    def specificity_at_equality(self, co2, oxygen, other_rate):
        denominator = co2 + self.kc * (1 + oxygen / self.ko)
        gap = co2 - other_rate * denominator / self.kcat
        if oxygen > 0 and gap > 0:
            return oxygen / (2 * gap)
        return None


def temperature_kinetics(coefficients, temperature_c):
    return Kinetics(*(exp(intercept - enthalpy / (R_KJ * (273.15 + temperature_c)))
                      for intercept, enthalpy in coefficients))


def enthalpy_at_equality(specificity_25, required, temperature_c):
    if required is None or temperature_c == 25:
        return None
    return R_KJ * log(required / specificity_25) / (1 / 298.15 - 1 / (273.15 + temperature_c))


def comparison(a, b):
    if a < 0 and b < 0:
        return "both-lose-carbon"
    if a == b:
        return "tie"
    return "II" if a > b else "IAc"
