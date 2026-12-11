"""Read-only reconstruction of the RC3 response-algebra classifications.

Run from the tagged checkout with its src directory on PYTHONPATH. Writes JSON
to stdout. All challenge inputs are in memory, and the oracle is joined last.
"""
from collections import Counter
from dataclasses import asdict, replace
from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import subprocess

import numpy as np
from empirical_lawhood.domains.reference_worlds import response_algebra as worlds
from empirical_lawhood.domains.reference_worlds.truth_known_response_study import reference_response_algebra_protocol
from empirical_lawhood.methods import response_algebra as method
from empirical_lawhood.methods.contracts import DataSplit
from empirical_lawhood.methods.response_algebra_protocol import (
    calibration_only_response_algebra_input, evaluate_frozen_response_algebra, freeze_response_algebra_development,
)

COMMIT = "ef165bb1e735d393ecde6ed892c7304bbc414714"
# Diagnostic on noiseless, dimensionless controls, chosen before calculating residuals.
ABSOLUTE_TOLERANCE = 1e-8
RELATIVE_TOLERANCE = 1e-8
SOURCE = Path(method.__file__).resolve()
DIGEST = sha256(SOURCE.read_bytes()).hexdigest()
assert SOURCE.is_relative_to(Path.cwd() / "src")
assert subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == COMMIT
assert subprocess.check_output(["git", "show", f"{COMMIT}:{SOURCE.relative_to(Path.cwd())}"]) == SOURCE.read_bytes()


def freeze_invocation(invocation):
    protocol = reference_response_algebra_protocol(invocation)
    freeze = freeze_response_algebra_development(
        freeze_id=f"freeze.ra3.{invocation.method_input.case_token}",
        protocol=protocol, method_input=calibration_only_response_algebra_input(invocation.method_input),
        config=invocation.method_config, implementation_sha256=DIGEST,
    )
    return protocol, freeze


def evaluate(data, binding):
    protocol, freeze = binding
    return evaluate_frozen_response_algebra(protocol=protocol, method_input=data, freeze=freeze)


def describe(evaluation, data, config):
    result = evaluation.method_result
    temporal = method._temporal_assessment(data, config, config.primary_state_view_id)
    temporal_metrics = {key: (value if np.isfinite(value) else None)
                        for key, value in asdict(temporal).items() if key.endswith("error")}
    groups = ("word_responses", "affine_transitions", "generator_transitions", "discrete_transitions")
    return {
        "signature": result.signature.axis_values(), "pair_label": result.pair_label,
        "smooth_eligible": result.smooth_lie_eligible, "result_fingerprint": result.fingerprint(),
        "input_fingerprint": data.fingerprint(), "config_fingerprint": config.fingerprint(),
        "reasons": result.reason_codes, "metrics": {m.value_id: str(m.value) for m in result.metrics},
        "primary_temporal": {"status": temporal.status, "denominator_stable": temporal.denominator_stable,
                             **temporal_metrics},
        "word_units": len(result.independent_unit_ids),
        "rows": {g: dict(Counter(row.split.value for row in getattr(data,g))) for g in groups},
        "units": {g: {s.value: len({r.independent_unit_id for r in getattr(data,g) if r.split is s})
                      for s in DataSplit} for g in groups},
        "matched_classes": [c.class_definition_id for c in evaluation.class_assessments if c.disposition == "MATCHED"],
        "class_dispositions": {c.class_definition_id: c.disposition for c in evaluation.class_assessments},
        "closed_class_axes": next({"matched": c.matched_axes, "opposed": c.opposed_axes}
                                  for c in evaluation.class_assessments if c.class_definition_id == "closed-noncommutative"),
    }


def xyz(state):
    return np.array([float(c.value) for c in state.values])


def state_like(state, coordinates):
    return replace(state, values=tuple(replace(c,value=Decimal(format(float(v),".15g")))
                                       for c,v in zip(state.values, coordinates, strict=True)))


def affine_fit(rows, initial_name, final_name):
    x = np.asarray([xyz(getattr(r,initial_name)) for r in rows])
    y = np.asarray([xyz(getattr(r,final_name)) for r in rows])
    design = np.column_stack((x, np.ones(len(x))))
    coeff, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    assert rank == design.shape[1]
    affine = np.eye(design.shape[1])
    affine[:-1] = coeff.T
    return affine


def relative_residual(a,b, *, affine, frozen=None):
    # B A - A B has the same orientation as the RC3 smooth-bracket diagnostic.
    bracket = b @ a - a @ b
    rows = slice(None,-1) if affine else slice(None)
    v = bracket[rows].ravel()
    basis = np.column_stack((a[rows].ravel(), b[rows].ravel()))
    coeff, _, rank, _ = np.linalg.lstsq(basis,v,rcond=None)
    assert rank == 2
    norm = float(np.linalg.norm(v))
    assert norm > ABSOLUTE_TOLERANCE
    residual = float(np.linalg.norm(v - basis @ coeff))
    output = {"rank":int(rank),"bracket_norm":norm,"coefficients":coeff.tolist(),
              "residual":residual,"relative_residual":residual/norm}
    if frozen is not None:
        output["relative_residual_with_calibration_coefficients"] = float(np.linalg.norm(v-basis@frozen)/norm)
    return output


def signed_residuals(data):
    rows = data.generator_transitions
    answers = {}
    for h in sorted({r.signed_dose for r in rows if r.signed_dose>0}):
        by_split = {}
        frozen = None
        for s in (DataSplit.CALIBRATION,DataSplit.HELD_OUT):
            generators = []
            for action in ("a","b"):
                selected = [r for r in rows if r.split is s and r.action_id==action]
                plus = affine_fit([r for r in selected if r.signed_dose==h],"start_state","end_state")
                minus = affine_fit([r for r in selected if r.signed_dose==-h],"start_state","end_state")
                generators.append((plus-minus)/(2*float(h)))
            scores = relative_residual(*generators,affine=True,frozen=frozen)
            if s is DataSplit.CALIBRATION:
                frozen=np.asarray(scores["coefficients"])
            by_split[s.value]=scores
        answers[str(h)]=by_split
    return answers


def finite_hidden(data, view):
    # An explicitly different question: span of two unit-step action maps minus identity.
    output = {}
    frozen = None
    for s in (DataSplit.CALIBRATION, DataSplit.HELD_OUT):
        rows = [r for r in data.word_responses if r.split is s and r.state_view_id==view and r.dose==1]
        a,b = (affine_fit([r for r in rows if r.word_id==word],"initial_state","final_state")
               for word in ("a-early","b-early"))
        identity = np.eye(a.shape[0])
        score = relative_residual(a-identity,b-identity,affine=True,frozen=frozen)
        if s is DataSplit.CALIBRATION:
            frozen=np.asarray(score["coefficients"])
        output[s.value]=score
    return output


def finite_kernels(data):
    output={}
    for s in DataSplit:
        parts = [r for r in data.discrete_transitions if r.split is s]
        states=sorted({r.start_state_id for r in parts})
        kernels=[]
        for action in ("a","b"):
            counts=np.zeros((len(states),len(states)))
            for row in (r for r in parts if r.action_id==action):
                counts[states.index(row.start_state_id),states.index(row.end_state_id)] += 1
            kernels.append(counts/counts.sum(axis=1,keepdims=True))
        a,b=kernels
        eye=np.eye(len(states))
        output[s.value]={"kernels":[a.tolist(),b.tolist()],
                         "raw_maps":relative_residual(a,b,affine=False),
                         "increments":relative_residual(a-eye,b-eye,affine=False)}
    return output


def predict_stochastic_words(data, kernels):
    # Learn only from the calibration one-step counts. Score identities, singles,
    # repeats and both orders. A simultaneous intervention needs a separate model.
    a,b=np.asarray(kernels[DataSplit.CALIBRATION.value]["kernels"])
    operators={"identity":np.eye(len(a)),"a-early":a,"a-late":a,"b-early":b,"b-late":b,
               "a-repeat":a@a,"b-repeat":b@b,"a-then-b":a@b,"b-then-a":b@a}
    exact=Counter()
    assigned=Counter()
    wrong_order=0
    for r in data.word_responses:
        if r.split is not DataSplit.HELD_OUT or r.word_id not in operators:
            continue
        x,y=xyz(r.initial_state),xyz(r.final_state)
        assigned[r.word_id]+=1
        exact[r.word_id]+=int(np.array_equal(x@operators[r.word_id],y))
        if r.word_id in ("a-then-b","b-then-a"):
            swapped=b@a if r.word_id=="a-then-b" else a@b
            wrong_order+=int(np.array_equal(x@swapped,y))
    states=sorted({r.start_state_id for r in data.discrete_transitions})
    held_out=[r for r in data.discrete_transitions if r.split is DataSplit.HELD_OUT]
    one_step=sum(int((a if r.action_id=="a" else b)[states.index(r.start_state_id),states.index(r.end_state_id)]==1)
                 for r in held_out)
    return {"assigned_words":dict(assigned),"exact_words":dict(exact),"exact_with_reversed_order":wrong_order,
            "one_step_exact":one_step,"one_step_assigned":len(held_out)}


def identity_clock(data):
    # Each unit keeps its own t0 state throughout, with the original IDs, edges and splits.
    starts={(r.split,r.independent_unit_id,r.state_view_id):r.start_state
            for r in data.affine_transitions if r.start_anchor_id=="t0"}
    values=[]
    for r in data.affine_transitions:
        x=starts[r.split,r.independent_unit_id,r.state_view_id].values
        values.append(replace(r,start_state=replace(r.start_state,values=x),end_state=replace(r.end_state,values=x)))
    return replace(data,affine_transitions=tuple(values))


def closed_control(data):
    # A translates x; B scales x at rate 1/4 and translates y. [B,A] = A/4 for RC3's sign.
    def flow(word, t, start):
        def a(v):
            return v + [t,0,0]
        def b(v):
            return v * [math.exp(t/4),1,1] + [0,t,0]
        if word == "identity": return start
        if word in ("a","a-early","a-late"): return a(start)
        if word in ("b","b-early","b-late"): return b(start)
        if word=="a-repeat": return a(a(start))
        if word=="b-repeat": return b(b(start))
        if word=="a-then-b": return b(a(start))
        if word=="b-then-a": return a(b(start))
        if word=="simultaneous-a-b": return b(start)+[4*math.expm1(t/4),0,0]
        raise ValueError(word)
    words=tuple(replace(r,final_state=state_like(r.final_state,flow(r.word_id,float(r.dose),xyz(r.initial_state))))
                for r in data.word_responses)
    generators=tuple(replace(r,end_state=state_like(r.end_state,flow(r.action_id,float(r.signed_dose),xyz(r.start_state))))
                     for r in data.generator_transitions)
    return replace(data,word_responses=words,generator_transitions=generators)


def main():
    invocations=worlds.truth_blind_response_algebra_invocations()
    inv={x.method_input.case_token:x for x in invocations}
    bindings={key:freeze_invocation(val) for key,val in inv.items()}
    evaluated={key:evaluate(val.method_input,bindings[key]) for key,val in inv.items()}
    baseline={key:describe(evaluated[key],val.method_input,val.method_config) for key,val in inv.items()}
    # The evaluator sees the truth only after the ten frozen evaluations exist.
    oracles=worlds.privileged_response_algebra_oracles()
    score=worlds.score_response_algebra_conformance(tuple(v.method_result for v in evaluated.values()),oracles)
    for oracle in oracles:
        baseline[oracle.case_token]["oracle_truth_kind"]=oracle.truth_kind
    # Sensitivity of the original oracle to an outright replacement of the closure field.
    closure_flipped=[]
    for v in evaluated.values():
        reasons=v.method_result.reason_codes or ("TEMPORAL_OR_COMPOSITION_UNEVALUABLE",)
        signature=replace(v.method_result.signature,algebra_closure=method.AlgebraClosure.UNEVALUABLE,
                          reason_codes=reasons)
        closure_flipped.append(replace(v.method_result,signature=signature,reason_codes=reasons))
    closure_rescore=worlds.score_response_algebra_conformance(tuple(closure_flipped),oracles)
    stochastic_counterfactual=tuple(replace(v.method_result,signature=replace(v.method_result.signature,
        state_sufficiency=method.StateSufficiency.UNEVALUABLE)) if k=="case-008" else v.method_result
        for k,v in evaluated.items())
    state_rescore=worlds.score_response_algebra_conformance(stochastic_counterfactual,oracles)
    challenges={}
    for key in ("case-005","case-007"):
        original=inv[key]; data=original.method_input
        thin=replace(data,affine_transitions=tuple(r for r in data.affine_transitions
            if not (r.split is DataSplit.HELD_OUT and (r.start_anchor_id,r.end_anchor_id)==("t1","t2"))))
        assert len(data.affine_transitions)-len(thin.affine_transitions)==18
        outcome=evaluate(thin,bindings[key])  # original calibration fingerprint and full unit roster
        challenges[key+"-missing-held-out-edge"]=describe(outcome,thin,original.method_config)
    original=inv["case-005"]
    for name,data in (
        ("wrong-horizon-indistinguishable",identity_clock(original.method_input)),
        ("nonzero-in-span",closed_control(original.method_input)),
        ("missing-signed-generator-measurements",replace(original.method_input,generator_transitions=(),two_sided_actions_delivered=False)),
    ):
        binding=freeze_invocation(replace(original,method_input=data))
        challenges[name]=describe(evaluate(data,binding),data,original.method_config)
        if name=="nonzero-in-span":
            challenges[name]["signed_projections"]=signed_residuals(data)

    heisenberg=signed_residuals(original.method_input)
    receiver_hidden=signed_residuals(inv["case-009"].method_input)
    finite=finite_hidden(inv["case-006"].method_input,inv["case-006"].method_config.augmented_state_view_id)
    kernels=finite_kernels(inv["case-008"].method_input)
    stochastic=inv["case-008"]
    states=sorted({r.end_state_id for r in stochastic.method_input.discrete_transitions})
    scrambled=replace(stochastic.method_input,discrete_transitions=tuple(
        replace(r,end_state_id=states[(states.index(r.end_state_id)+1)%len(states)])
        if r.split is DataSplit.HELD_OUT else r for r in stochastic.method_input.discrete_transitions))
    scrambled_result=evaluate(scrambled,bindings["case-008"])
    assert scrambled_result.method_result.canonical_bytes()==evaluated["case-008"].method_result.canonical_bytes()
    stochastic_prediction=predict_stochastic_words(stochastic.method_input,kernels)
    rotated_prediction=predict_stochastic_words(scrambled,kernels)
    assert sum(stochastic_prediction["exact_words"].values())==108 and stochastic_prediction["exact_with_reversed_order"]==0
    assert stochastic_prediction["one_step_exact"]==120 and rotated_prediction["one_step_exact"]==0
    assert score.gate_passed and score.passed_cases==10 and score.fingerprint()==closure_rescore.fingerprint()
    assert state_rescore.passed_cases==9 and not state_rescore.gate_passed
    assert baseline["case-005"]["primary_temporal"]["status"]=="STATIONARY_SEMIGROUP"
    assert baseline["case-005"]["signature"]["STATE_SUFFICIENCY"]=="MARKOV_SUFFICIENT"
    assert baseline["case-007"]["signature"]["STATE_SUFFICIENCY"]=="TIME_VARYING_DENOMINATOR"
    assert {k for k,v in baseline.items() if "closed-noncommutative" in v["matched_classes"]}=={"case-005","case-008"}
    assert {k for k,v in baseline.items() if v["signature"]["ALGEBRA_CLOSURE"]=="CLOSED_IN_GENERATOR_SPAN"}=={"case-005","case-006","case-008"}
    for name in ["case-005-missing-held-out-edge","case-007-missing-held-out-edge","wrong-horizon-indistinguishable"]:
        assert challenges[name]["primary_temporal"]["status"]=="UNEVALUABLE"
        assert challenges[name]["signature"]["STATE_SUFFICIENCY"]=="MARKOV_SUFFICIENT"
    for name in ["nonzero-in-span","missing-signed-generator-measurements"]:
        assert challenges[name]["signature"]["ALGEBRA_CLOSURE"]=="CLOSED_IN_GENERATOR_SPAN"
    for h in heisenberg:
        for split in heisenberg[h]:
            assert heisenberg[h][split]["relative_residual"]>0.99
            inside=challenges["nonzero-in-span"]["signed_projections"][h][split]
            assert inside["residual"]<ABSOLUTE_TOLERANCE and inside["relative_residual"]<RELATIVE_TOLERANCE
            if split==DataSplit.HELD_OUT.value:
                assert inside["relative_residual_with_calibration_coefficients"]<RELATIVE_TOLERANCE
                assert heisenberg[h][split]["relative_residual_with_calibration_coefficients"]>0.99
    return {"source":COMMIT,"method_sha256":DIGEST,"python":platform.python_version(),"numpy":np.__version__,
            "diagnostic_absolute_tolerance":ABSOLUTE_TOLERANCE,"diagnostic_relative_tolerance":RELATIVE_TOLERANCE,
            "reference_spec":worlds.reference_response_algebra_conformance_spec().fingerprint(),
            "baseline":baseline,"score":asdict(score),"closure_field_suppression_score_identical":True,
            "state_only_rescore":asdict(state_rescore),"challenges":challenges,
            "heisenberg_signed_projections":heisenberg,"receiver_hidden_full_view_projections":receiver_hidden,
            "hidden_augmented_finite_increments":finite,"stochastic_finite_operators":kernels,
            "stochastic_held_out_predictions":stochastic_prediction,
            "stochastic_rotated_held_out_predictions":rotated_prediction,
            "rotated_held_out_stochastic_result_identical":True}

if __name__=="__main__":
    print(json.dumps(main(),indent=2,sort_keys=True,allow_nan=False))

