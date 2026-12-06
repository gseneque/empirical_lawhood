# SPDX-License-Identifier: MPL-2.0
"""Numerical references and causal delivery of a finite fate/time receiver."""
import json
from pathlib import Path
import numpy as np
import pytest
from empirical_lawhood.methods.absorbing_jump import AbsorbingModel,absorbing_reference,sample_absorption,waiting_posterior
from empirical_lawhood.domains.kinetics.precursor_fate.experiment import acquire,evaluate


def settings():
    return json.loads((Path(__file__).parents[1]/'programmes/foundations/measurement-and-response/workflows/precursor-fate/smoke.json').read_text())['parameters']


@pytest.mark.numerical(oracle='scalar exponential survival, exact fate proportions and integrated survival')
def test_backward_equation_against_scalar_exponential():
    model=AbsorbingModel(np.array([[-2.]]),np.array([[1.,.5,.5]]))
    result=absorbing_reference(model,.7)
    probability=1-np.exp(-1.4)
    np.testing.assert_allclose(result['fate'][0],probability*np.array([.5,.25,.25]),atol=1e-14)
    np.testing.assert_allclose(result['unresolved'],np.exp(-1.4),atol=1e-14)
    np.testing.assert_allclose(result['restricted_mean_time'],probability/2,atol=1e-14)
    np.testing.assert_allclose(result['mean_time'],.5,atol=1e-14)


@pytest.mark.numerical(oracle='competing absorbing and permanently trapped states with nonreturn mass one half')
def test_singular_nonreturn_is_preserved():
    model=AbsorbingModel(np.array([[-2.,1.],[0.,0.]]),np.array([[1.],[0.]]))
    result=absorbing_reference(model,3.)
    assert result['mean_time'] is None
    np.testing.assert_allclose(result['fate'].sum(1)+result['unresolved'],1)
    assert result['unresolved'][0]>.5
    assert sample_absorption(model,1,np.random.default_rng(1),3.)==(-1,3.,0)


@pytest.mark.numerical(oracle='closed scalar exponential distribution independent of the event sampler')
def test_independent_event_sampler_matches_exact_probability_and_clock():
    model=AbsorbingModel(np.array([[-2.]]),np.array([[1.,1.]]))
    stream=np.random.default_rng(715)
    draws=np.array([sample_absorption(model,0,stream,1.)[:2] for _ in range(4000)])
    assert abs(np.mean(draws[:,0]==-1)-np.exp(-2))<.025
    assert abs(np.mean(draws[:,0]==0)-(1-np.exp(-2))/2)<.03
    assert abs(np.mean(draws[:,1])-(1-np.exp(-2))/2)<.025


def test_invalid_generator_refuses_before_sampling():
    with pytest.raises(ValueError):AbsorbingModel(np.array([[-1.]]),np.array([[2.]]))
    with pytest.raises(ValueError):AbsorbingModel(np.array([[0.,-1.],[0.,0.]]),np.zeros((2,1)))


@pytest.mark.numerical(oracle='direct two-mode Bayes density and equal-rate prior identity')
def test_waiting_filter_uses_the_observed_wait():
    prior=np.array([.8,.2]);rates=np.array([.5,2.])
    direct=prior*rates*np.exp(-rates*3)
    np.testing.assert_allclose(waiting_posterior(prior,rates,3),direct/direct.sum())
    np.testing.assert_allclose(waiting_posterior(prior,[1,1],3),prior)


def test_issued_flow_is_batch_invariant_and_keeps_noentry_census():
    p=settings();p['entry_cutoff']=.1
    _,full=acquire('prefix',p,17,6,{}, {})
    _,a=acquire('prefix',p,17,2,{}, {});_,b=acquire('prefix',p,19,4,{}, {})
    for key in full:np.testing.assert_array_equal(full[key],np.concatenate((a[key],b[key])))
    _,observed=acquire('observe',p,17,6,{'prefix':full},{})
    assert set(observed)=={'root','wait','entered','issue_time'}
    assert np.all(observed['issue_time']==p['entry_cutoff'])
    _,issued=acquire('predict',p,17,6,{'observe':observed},{})
    _,future=acquire('evaluate',p,17,6,{'prefix':full,'predict':issued},{})
    np.testing.assert_allclose(future['cycle_time'],p['entry_cutoff']+future['continuation_time'])
    result=evaluate(p,[({},future)],{})
    assert result['assigned_roots']==6
    assert all(row['entered']+row['not_entered']==6 for rows in result['conditions'].values() for row in rows)
    assert np.any(future['outcome']==-3)
    assert result['implementation_controls_pass']
    for condition in ('equal-law','zero-change'):
        assert all(score['quadrature_rms']<1e-12 for row in result['conditions'][condition] for score in row['losses']['constant-present'])


def test_rare_waiting_tail_cannot_acquire_finite_mean():
    p=settings();p['rare_release_rate']=0
    _,draws=acquire('develop',p,1,3,{},None)
    result=evaluate(p,[({},draws)],None)
    assert all(arm['unrestricted_mean_continuation'] is None for row in result['conditions']['rare-dwell'] for arm in row['sampler'])
