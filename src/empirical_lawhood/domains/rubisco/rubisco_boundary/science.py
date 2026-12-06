# SPDX-License-Identifier: MPL-2.0
"""Issue causal forecasts and independently assess supplied local exposure."""
from dataclasses import replace
from itertools import product
import numpy as np
from empirical_lawhood.methods.causal_delivery import (
    finite_vector, enzyme_flux, delivery_forecast, mass_balance_residual, fit_transfer_rates,
)
from .records import (BoundaryAssessment, BoundaryFinding, BoundaryForecast, BoundaryOutcomes,
    BoundaryPredictors, BoundaryPrediction, decoded, encoded)


def validate_prefix(p, model):
    if p is None:return
    expected = {"source_id", "material_id", "preparation_id", "issue_time", "initial_available_time",
        "command_available_time", "model_available_time", "times", "command", "initial_local", "active_sites",
        "delay_bound_s", "local_error_bounds", "flux_error_bounds", "calibration_bound_source",
        "log_t_sensitivity", "log_s_sensitivity", "history_flux_prediction"}
    if set(p) != expected:raise ValueError("boundary prefix requires its complete source, clock, input and uncertainty fields")
    if any(not isinstance(p[k], str) or not p[k].strip() for k in ("source_id", "material_id", "preparation_id", "calibration_bound_source")):
        raise ValueError("boundary inputs require their actual source and preparation identities")
    issue = float(p["issue_time"])
    if not np.isfinite(issue) or any(not np.isfinite(p[k]) or p[k] > issue for k in ("initial_available_time", "command_available_time", "model_available_time")):
        raise ValueError("a prospective forecast cannot consume information unavailable at issue")
    for row in model.get("calibration", []):
        if not np.isfinite(row["available_time"]) or row["available_time"] > issue:
            raise ValueError("transfer calibration was unavailable at the issue cutoff")
    for key, n in (("local_error_bounds",3),("flux_error_bounds",2),("log_t_sensitivity",3),("log_s_sensitivity",3)):
        finite_vector(p[key], n)
    if not np.isfinite(p["delay_bound_s"]) or p["delay_bound_s"] < 0:raise ValueError("measurement delay requires an explicit nonnegative bound")
    if set(model) != {"enzyme", "transfer_rates", "transfer_error_bounds", "fit_transfer", "calibration"}:
        raise ValueError("boundary model requires its declared enzyme, transfer and calibration inputs")
    finite_vector(model["transfer_rates"],3,positive=True)
    finite_vector(model["transfer_error_bounds"],3)
    if type(model["fit_transfer"]) is not bool:raise TypeError("fit_transfer must be boolean")


def predict_unit(p, model):
    if p is None:return {"available":False,"reason":"PREPARATION_OR_PREFIX_MISSING"}
    validate_prefix(p,model)
    rates = np.asarray(model["transfer_rates"],float)
    calibration = {"fit_selected":False}
    if model["fit_transfer"]:
        rates, calibration = fit_transfer_rates(model["calibration"])
        calibration["fit_selected"] = True
        if not all(calibration[k] for k in ("blank_control", "load_contrast", "supply_contrast")):
            raise ValueError("selected delivery fit lacks blank, load or supply controls")
    local, flux = delivery_forecast(p["times"], p["command"], p["initial_local"], p["active_sites"], rates, model["enzyme"])
    command_flux = enzyme_flux(p["command"],p["active_sites"],model["enzyme"])
    error = np.asarray(model["transfer_error_bounds"],float)
    if np.any(rates-error <= 0):raise ValueError("admitted transfer bounds include a nonpositive rate")
    corners = []
    for signs in product((-1,1),repeat=3):
        candidate,_ = delivery_forecast(p["times"],p["command"],p["initial_local"],p["active_sites"],rates+error*np.array(signs),model["enzyme"])
        corners.append(candidate)
    # Corner trajectories are diagnostics, not a certified enclosure for nonlinear composition.
    return {"available":True,"prefix":p,"enzyme":model["enzyme"],"transfer_rates":rates.tolist(),
        "transfer_error_bounds":error.tolist(),"local_forecast":local.tolist(),"flux_forecast":flux.tolist(),"command_flux_forecast":command_flux.tolist(),
        "transfer_corner_min":np.min(corners,axis=0).tolist(),"transfer_corner_max":np.max(corners,axis=0).tolist(),
        "corner_range_is_certified":False,"calibration":calibration,
        "future_measured_uptake_consumed":False,"future_local_measurements_consumed":False}


def predict(config,predictors):
    if type(predictors) is not BoundaryPredictors or config.phase != "predict":raise TypeError("wrong boundary prediction role")
    if (predictors.identity != config.predictors or predictors.scope != config.scope
            or tuple(r.unit_id for r in predictors.rows) != config.independent_unit_ids):raise ValueError("boundary forecast substitutes its original inputs")
    rows = tuple(BoundaryPrediction(r.unit_id,encoded(predict_unit(decoded(r.prefix_json),decoded(r.context_json)))) for r in predictors.rows)
    return BoundaryForecast(config.node_id+".product",config,rows)


def prediction_config(config):
    return replace(config,config_id=config.config_id.removesuffix(".assess")+".predict",phase="predict",outcomes=None,tolerances_json=None)


def assess_unit(forecast,outcome,tolerance):
    required = {"log_t_allowance", "log_s_allowance", "mass_balance_allowance", "local_forecast_allowance", "flux_forecast_allowance"}
    if set(tolerance) != required:raise ValueError("boundary assessment requires all receiver allowances")
    for key in ("log_t_allowance","log_s_allowance"):
        if not np.isfinite(tolerance[key]) or tolerance[key] < 0:raise ValueError("receiver allowances must be finite and nonnegative")
    for key,n in (("mass_balance_allowance",3),("local_forecast_allowance",3),("flux_forecast_allowance",2)):finite_vector(tolerance[key],n)
    if not forecast["available"] or outcome is None:return {"disposition":"UNEVALUABLE","reason":"MISSING_PREFIX_OR_OUTCOME"}
    if set(outcome) != {"local", "flux", "available_times", "source_id", "source_clock_id"}:raise ValueError("independent local observations require source and availability clocks")
    p = forecast["prefix"]
    n = len(p["times"])
    local, flux = np.asarray(outcome["local"],float),np.asarray(outcome["flux"],float)
    available = np.asarray(outcome["available_times"],float)
    if local.shape != (n,3) or flux.shape != (n,2) or available.shape != (n,) or not all(np.isfinite(x).all() for x in (local,flux,available)) or (local<0).any() or (flux<0).any():
        raise ValueError("local evidence dimensions, finite values or signs invalid")
    if (available < p["issue_time"] + np.asarray(p["times"])).any():raise ValueError("local evidence cannot arrive before its represented sample")
    command = np.asarray(p["command"],float)
    rates = np.asarray(forecast["transfer_rates"])
    # Nonnegative uptake cannot raise exposure above its initial/source envelope.
    # Measured and initial exposure retain the declared local uncertainty.
    local_allowance = np.asarray(p["local_error_bounds"])
    max_concentration = np.maximum.reduce((command.max(axis=0),
        local.max(axis=0) + local_allowance,
        np.asarray(p["initial_local"]) + local_allowance))
    max_flux = np.maximum(np.asarray(flux).max(axis=0) + np.asarray(p["flux_error_bounds"]),
        p["active_sites"] * np.array([forecast["enzyme"]["kcat_c"], forecast["enzyme"]["kcat_o"]]))
    # A supplied bound on source-local change propagates a bounded sensing delay.
    rate_bound = (rates+np.asarray(forecast["transfer_error_bounds"]))*max_concentration + np.array([max_flux[0],max_flux[1],max_flux.sum()])
    exposure_bound = np.max(np.abs(command-local),axis=0) + np.asarray(p["local_error_bounds"]) + p["delay_bound_s"]*rate_bound
    log_t = float(np.dot(exposure_bound,p["log_t_sensitivity"]))
    log_s = float(np.dot(exposure_bound,p["log_s_sensitivity"]))
    residual = mass_balance_residual(p["times"],command,local,flux,rates)
    balance_max = np.max(np.abs(residual),axis=0)
    balance_ok = bool(np.all(balance_max <= tolerance["mass_balance_allowance"]))
    clamp_ok = bool(balance_ok and log_t <= tolerance["log_t_allowance"] and log_s <= tolerance["log_s_allowance"])
    local_error = np.max(np.abs(np.asarray(forecast["local_forecast"])-local),axis=0) + np.asarray(p["local_error_bounds"]) + p["delay_bound_s"]*rate_bound
    flux_error = np.max(np.abs(np.asarray(forecast["flux_forecast"])-flux),axis=0) + np.asarray(p["flux_error_bounds"])
    composed_ok = bool(np.all(local_error <= tolerance["local_forecast_allowance"]) and np.all(flux_error <= tolerance["flux_forecast_allowance"]) and balance_ok)
    local_flux = enzyme_flux(local,p["active_sites"],forecast["enzyme"])
    errors = {"command":float(np.mean((np.asarray(forecast["command_flux_forecast"])-flux)**2)),
        "composed":float(np.mean((np.asarray(forecast["flux_forecast"])-flux)**2)),
        "measured_local_retrospective":float(np.mean((local_flux-flux)**2))}
    if p["history_flux_prediction"] is not None:
        history = np.asarray(p["history_flux_prediction"],float)
        if history.shape != flux.shape or not np.isfinite(history).all():raise ValueError("issued history forecast dimensions invalid")
        errors["issued_history"] = float(np.mean((history-flux)**2))
    attribution = "UNRESOLVED"
    if "issued_history" in errors:
        attribution = "BOUNDARY_EXPLAINS_REPORTED_ERROR_ADVANTAGE" if errors["measured_local_retrospective"] <= errors["issued_history"] < errors["command"] else "HISTORY_ADVANTAGE_REMAINS_OR_IS_ABSENT"
    return {"disposition":"SATISFIED" if clamp_ok or composed_ok else "FALSIFIED",
        "reason":"CLAMP_WITHIN_RECEIVER_ALLOWANCE" if clamp_ok else "COMPOSED_FORECAST_WITHIN_ALLOWANCE" if composed_ok else "BOUNDARY_OR_COMPOSED_FORECAST_EXCEEDS_ALLOWANCE",
        "clamp_adequate":clamp_ok,"composed_forecast_adequate":composed_ok,"exposure_error_bound":exposure_bound.tolist(),
        "propagated_log_t_bound":log_t,"propagated_log_s_bound":log_s,"mass_balance_max_residual":balance_max.tolist(),
        "local_forecast_max_error":local_error.tolist(),"flux_forecast_max_error":flux_error.tolist(),"flux_mse":errors,
        "attribution":attribution,"attribution_scope":"descriptive matched records; no general causal or memory-order claim",
        "calibration":forecast["calibration"],"calibration_bound_source":p["calibration_bound_source"],
        "qualification":"NOT_ESTABLISHED","native_contacts":0,"cellular_carbon_gain_inferred":False}


def assess(config,forecast,outcomes):
    if type(forecast) is not BoundaryForecast or type(outcomes) is not BoundaryOutcomes or config.phase != "assess":raise TypeError("wrong boundary assessment roles")
    if (forecast.config != prediction_config(config) or outcomes.identity != config.outcomes or outcomes.scope != config.scope
            or tuple(r.unit_id for r in outcomes.rows) != config.independent_unit_ids):raise ValueError("boundary assessment substitutes original forecast or outcome")
    findings=[]
    for prediction,observation in zip(forecast.rows,outcomes.rows,strict=True):
        result=assess_unit(decoded(prediction.prediction_json),decoded(observation.outcome_json),decoded(config.tolerances_json))
        outcome=decoded(observation.outcome_json)
        if outcome is not None and outcome['source_clock_id'] != config.scope.clock_id:raise ValueError("local evidence changes the selected physical clock")
        findings.append(BoundaryFinding(prediction.unit_id,encoded(result),result['disposition'],(result['reason'],)))
    return BoundaryAssessment(config.node_id+'.product',config,forecast.identity,tuple(findings))
