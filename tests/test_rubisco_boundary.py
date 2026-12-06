# SPDX-License-Identifier: MPL-2.0
"""Independent exposure references, cutoff protection and complete assay census."""
import copy
import json
from pathlib import Path
import numpy as np
import pytest
from empirical_lawhood.methods.causal_delivery import delivery_forecast,fit_transfer_rates,enzyme_flux
from empirical_lawhood.api.rubisco_boundary import evidence_from_definition
from empirical_lawhood.domains.rubisco.rubisco_boundary import design,science
from empirical_lawhood.domains.rubisco.rubisco_boundary.records import BoundarySpecification,BoundaryEvidence,decoded
from empirical_lawhood.science.records.decoding import decode_canonical_bytes


def definition():
    return json.loads((Path(__file__).parents[1]/'programmes/biology/photosynthesis/workflows/rubisco-boundary/exposed-example.json').read_text())


@pytest.mark.numerical(oracle='closed exponential relaxation without consumption')
def test_zero_consumption_delivery_matches_closed_exponential():
    t=np.linspace(0,1,11);commands=np.tile([2.,3.,4.],(11,1));initial=np.array([1.,1.,2.]);rates=np.array([.5,1.,2.])
    enzyme={'kcat_c':2.,'kcat_o':1.,'kc':.5,'ko':1.,'kr':.2}
    local,flux=delivery_forecast(t,commands,initial,0.,rates,enzyme)
    np.testing.assert_allclose(local,commands+(initial-commands)*np.exp(-t[:,None]*rates),atol=2e-9)
    assert not flux.any()


@pytest.mark.numerical(oracle='literal competitive occupancy and substrate saturation ratios')
def test_competing_enzyme_flux_has_expected_stoichiometry():
    enzyme={'kcat_c':2.,'kcat_o':1.,'kc':1.,'ko':1.,'kr':1.}
    np.testing.assert_allclose(enzyme_flux([1.,1.,1.],3.,enzyme),[1.,.5])
    np.testing.assert_allclose(enzyme_flux([1.,1.,0.],3.,enzyme),[0.,0.])


@pytest.mark.numerical(oracle='constructed steady-state balances with known independent transfer coefficients')
def test_transfer_fit_recovers_known_independent_balance():
    rates=np.array([.5,1.,2.]);rows=[]
    for load in (0.,.3):
        for scale in (1.,2.):
            command=np.array([2.,3.,4.])*scale;flux=np.array([.3,.1])*load
            local=command-np.array([flux[0],flux[1],flux.sum()])/rates
            rows.append({'times':[0,1],'command':[command.tolist()]*2,'local':[local.tolist()]*2,
                'flux':[flux.tolist()]*2,'active_sites':load})
    fitted,diagnostics=fit_transfer_rates(rows)
    np.testing.assert_allclose(fitted,rates,atol=1e-13)
    assert all(diagnostics[k] for k in ('blank_control','load_contrast','supply_contrast'))
    assert not diagnostics['qualified_uncertainty']


def test_source_bytes_roundtrip_and_outcome_isolation():
    d=definition();raw=json.dumps(d).encode()
    evidence,tolerance=evidence_from_definition(raw)
    assert decode_canonical_bytes(evidence.canonical_bytes(),BoundaryEvidence,maximum_bytes=64*1024**2)==evidence
    spec=BoundarySpecification('specification.test',evidence.identity,evidence.scope,evidence.independent_unit_ids,tolerance)
    config=design.config_for(spec,evidence)
    predictors,outcomes=design.inputs_for(evidence)
    issued=science.predict(science.prediction_config(config),predictors)
    assessment=science.assess(config,issued,outcomes)
    assert len(assessment.rows)==len(d['units'])
    assert {r.disposition for r in assessment.rows}=={'SATISFIED','FALSIFIED','UNEVALUABLE'}
    assert all('future_measured_uptake_consumed' in decoded(r.prediction_json) for r in issued.rows)
    changed=copy.deepcopy(d);changed['units'][0]['outcome']['local'][1][0]+=100
    later,_=evidence_from_definition(json.dumps(changed).encode())
    # Scientific source identity changes, but the permitted forecast operands do not.
    assert later.identity!=evidence.identity
    for a,b in zip(design.inputs_for(later)[0].rows,predictors.rows):
        assert a.prefix_json==b.prefix_json and a.context_json==b.context_json


def test_future_input_and_missing_host_refuse():
    d=definition();d['units'][0]['prefix']['model_available_time']=1.
    with pytest.raises(ValueError,match='unavailable'):evidence_from_definition(json.dumps(d).encode())
    d=definition();d['scope']['condition']='named-cellular-boundary'
    with pytest.raises(ValueError,match='complete selected host'):evidence_from_definition(json.dumps(d).encode())


def test_future_measured_uptake_not_accepted_as_predictor_field():
    d=definition();d['units'][0]['prefix']['future_uptake']=[99]
    with pytest.raises(ValueError,match='complete source'):evidence_from_definition(json.dumps(d).encode())


@pytest.mark.numerical(oracle='scalar nonnegative-uptake envelope: |dc/dt| <= k max(initial+error, source, local+error)')
def test_delay_bound_includes_local_uncertainty_and_initial_exposure():
    d=definition();p=d['units'][0]['prefix'];outcome=d['units'][0]['outcome']
    n=len(p['times'])
    p['command']=[[0.,0.,0.]]*n;p['initial_local']=[10.,20.,30.]
    p['local_error_bounds']=[1.,1.,1.];p['delay_bound_s']=2.;p['active_sites']=0.
    outcome['local']=[[9.,19.,29.]]*n;outcome['flux']=[[0.,0.]]*n
    prediction=science.predict_unit(p,d['model'])
    result=science.assess_unit(prediction,outcome,d['tolerances'])
    # Literal envelope [11,21,31], transfer [.5,1,2], delay2 plus discrepancy/error.
    np.testing.assert_allclose(result['exposure_error_bound'],[21.,62.,154.],atol=1e-12)
