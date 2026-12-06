# SPDX-License-Identifier: MPL-2.0
"""Finite panels in the fixed-preparation dynamical seminorm."""

from dataclasses import dataclass

import numpy as np

from .operands import array, axis
from .panel import PanelAdmissibility, panel_admissibility


@dataclass(frozen=True)
class ResponseGeometry:
    observables: tuple[str, ...]
    directions: tuple[str, ...]
    covariance: np.ndarray
    response: np.ndarray
    cost: np.ndarray


def response_geometry(consequences, scores, measure, observables, directions):
    obs, dirs = axis(observables), axis(directions)
    weights = np.asarray(measure, dtype=float)
    if (
        weights.ndim != 1
        or not len(weights)
        or not np.isfinite(weights).all()
        or np.any(weights < 0)
    ):
        raise ValueError("invalid bracket measure")
    scale = np.sqrt(weights)[:, None]
    u = scale * array(consequences, (len(weights), len(obs)))
    s = scale * array(scores, (len(weights), len(dirs)))
    return ResponseGeometry(obs, dirs, u.T @ u, u.T @ s, s.T @ s)


@dataclass(frozen=True)
class RetentionAssessment:
    signed_error: np.ndarray
    residual_covariance: np.ndarray
    projected_covariance: np.ndarray
    variational_value: np.ndarray


    score_gram: np.ndarray
    measure: np.ndarray
    row_ids: tuple
    measure_id: str | None
    frozen_fit: str | None
    rank: int


def assess_retained_description(true, frozen, scores, measure, observables, directions, *,
                                row_ids=None, frozen_row_ids=None, measure_id=None,
                                frozen_measure_id=None, frozen_fit=None):
    weights = np.asarray(measure,dtype=float)
    ids = tuple(range(len(weights))) if row_ids is None else tuple(row_ids)
    if len(set(ids)) != len(weights) or len(ids)!=len(weights):
        raise ValueError("invalid marked measure row identities")
    if (frozen_row_ids is not None and ids!=tuple(frozen_row_ids)) or measure_id!=frozen_measure_id:
        raise ValueError("incompatible measure or frozen row identities")
    target = array(true,(len(weights),len(observables)))
    delta = target-array(frozen,target.shape)
    reference = response_geometry(target,scores,weights,observables,directions)
    residual = response_geometry(delta,scores,weights,observables,directions)
    w = np.sqrt(weights)[:,None]
    marked = w*array(scores,(len(weights),len(directions)))
    size = np.max(np.abs(marked),axis=0)
    design = marked[:,size>0]/size[size>0]
    if design.shape[1]:
        u, singular, _ = np.linalg.svd(design,full_matrices=False)
        threshold = np.finfo(float).eps*max(design.shape)*singular[0]
        rank = int(sum(singular>threshold))
        if rank < len(singular):
            # Distinguish exact redundancy from a small positive direction.
            from .panel import null_basis
            raw = np.asarray(scores)[weights>0][:,size>0]
            if raw.shape[1]-len(null_basis(raw)) != rank:
                raise ArithmeticError("weighted score rank unresolved")
        coords = u[:,:rank].T@(w*delta)
        projected = coords.T@coords
    else:
        rank = 0
        projected = np.zeros_like(residual.covariance)
    return RetentionAssessment(residual.response,residual.covariance,projected,
                               reference.covariance-residual.covariance,reference.cost,
                               array(weights,weights.shape),ids,measure_id,frozen_fit,rank)
