# SPDX-License-Identifier: MPL-2.0
"""Causal three-solute delivery, enzyme consumption and independent mass balance."""
import numpy as np
from scipy.integrate import solve_ivp


def finite_vector(value, length, *, positive=False):
    array = np.asarray(value, float)
    if array.shape != (length,) or not np.isfinite(array).all() or (array <= 0 if positive else array < 0).any():
        raise ValueError("finite appropriately signed vector required")
    return array


def enzyme_flux(concentrations, active_sites, parameters):
    """Competitive CO2/O2 use with RuBP saturation; all activities are mol/m3."""
    c = np.maximum(np.asarray(concentrations, float), 0)
    constants = finite_vector([parameters[k] for k in ("kcat_c", "kcat_o", "kc", "ko", "kr")], 5, positive=True)
    vc, vo, kc, ko, kr = constants
    if not np.isfinite(active_sites) or active_sites < 0:
        raise ValueError("active-site concentration must be finite and nonnegative")
    carbon, oxygen, rubp = c[..., 0], c[..., 1], c[..., 2]
    denominator = 1 + carbon / kc + oxygen / ko
    availability = rubp / (kr + rubp)
    return np.stack((active_sites * vc * carbon / kc / denominator * availability,
                     active_sites * vo * oxygen / ko / denominator * availability), axis=-1)


def consumption(flux):
    j = np.asarray(flux, float)
    return np.stack((j[..., 0], j[..., 1], j[..., 0] + j[..., 1]), axis=-1)


def delivery_forecast(times, commands, initial, active_sites, transfer_rates, enzyme):
    """Forecast from a scheduled command and predicted consumption only.

    Source command is held left-continuously on each specified interval.
    Future measured local concentrations and uptake are not arguments.
    """
    times = np.asarray(times, float)
    commands = np.asarray(commands, float)
    initial, rates = finite_vector(initial, 3), finite_vector(transfer_rates, 3, positive=True)
    if (times.ndim != 1 or len(times) < 2 or not np.isfinite(times).all() or times[0] != 0
            or (np.diff(times) <= 0).any() or commands.shape != (len(times), 3)
            or not np.isfinite(commands).all() or (commands < 0).any()):
        raise ValueError("strict future model-time grid and nonnegative command schedule required")
    local = np.empty((len(times), 3))
    local[0] = initial
    for i, dt in enumerate(np.diff(times)):
        source = commands[i]
        def rhs(_time, value):
            return rates * (source - value) - consumption(enzyme_flux(value, active_sites, enzyme))
        solved = solve_ivp(rhs, (0, float(dt)), local[i], rtol=1e-9, atol=1e-12, t_eval=(float(dt),))
        if not solved.success or np.min(solved.y) < -1e-9:
            raise ArithmeticError("delivery integration failed positivity or convergence")
        local[i + 1] = np.maximum(solved.y[:, -1], 0)
    return local, enzyme_flux(local, active_sites, enzyme)


def mass_balance_residual(times, commands, observed_local, observed_flux, rates):
    """Independent integral balance; no call to the prospective integrator."""
    dt = np.diff(np.asarray(times, float))[:, None]
    local, flux, commands = map(lambda x: np.asarray(x, float), (observed_local, observed_flux, commands))
    delivered = np.asarray(rates) * (commands[:-1] - (local[:-1] + local[1:]) / 2) * dt
    used = (consumption(flux[:-1]) + consumption(flux[1:])) * dt / 2
    return np.diff(local, axis=0) - delivered + used


def fit_transfer_rates(calibration):
    """Fit declared earlier calibration records; retain identifiable intervention controls."""
    if not calibration:
        raise ValueError("calibration is empty")
    x, y = [], []
    for row in calibration:
        t, local, command, flux = (np.asarray(row[k], float) for k in ("times", "local", "command", "flux"))
        dt = np.diff(t)[:, None]
        if len(t) < 2 or (dt <= 0).any() or local.shape != command.shape or local.shape != (len(t), 3) or flux.shape != (len(t), 2):
            raise ValueError("incompatible calibration dimensions or clock")
        x.append(command[:-1] - (local[:-1] + local[1:]) / 2)
        y.append(np.diff(local, axis=0) / dt + (consumption(flux[:-1]) + consumption(flux[1:])) / 2)
    x, y = np.concatenate(x), np.concatenate(y)
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("nonfinite calibration")
    denominator = np.sum(x*x, axis=0)
    if np.any(denominator <= 1e-20):
        raise ValueError("transfer rate is not identifiable from the supplied calibration")
    rates = np.sum(x*y, axis=0) / denominator
    finite_vector(rates, 3, positive=True)
    blank = any(float(r["active_sites"]) == 0 for r in calibration)
    load = any(a["command"] == b["command"] and a["times"] == b["times"] and a["active_sites"] != b["active_sites"] for a in calibration for b in calibration)
    supply = any(a["active_sites"] == b["active_sites"] and a["command"] != b["command"] for a in calibration for b in calibration)
    return rates, {"blank_control": blank, "load_contrast": load, "supply_contrast": supply,
        "residual_rms": np.sqrt(np.mean((y - x * rates)**2, axis=0)).tolist(),
        "qualified_uncertainty": False}
