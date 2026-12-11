"""Derive paired predictive-state and operator-span results on tagged RC3 reference worlds."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import argparse
import json
import math
from pathlib import Path
import platform
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import replay as audit

from empirical_lawhood.api.codecs import decode_record
from empirical_lawhood.domains.reference_worlds import response_algebra as worlds
from empirical_lawhood.methods import response_algebra as method
from empirical_lawhood.methods import response_algebra_posthoc as posthoc
from empirical_lawhood.methods.contracts import DataSplit

DESIGN_PATH = HERE / "design.json"
DESIGN_DIGEST = "2653bf2502ed290f4b67a625e029b914bead25c186838d480bfbd5ad012bb61a"
assert sha256(DESIGN_PATH.read_bytes()).hexdigest() == DESIGN_DIGEST
DESIGN = json.loads(DESIGN_PATH.read_bytes())
SPLITS = (DataSplit.CALIBRATION, DataSplit.HELD_OUT)
CAL, HELD = (s.value for s in SPLITS)
MATCH = DESIGN["matching"]["state_difference_max_abs"]
ALLOWANCE = DESIGN["prediction"]["error_allowance"]
RIDGE = DESIGN["prediction"]["affine_ridge"]
ACTIONS = tuple(DESIGN["supplemental"]["suffixes"])
DOSES = tuple(Decimal(str(n)) for n in DESIGN["span"]["small_doses"])
RECORDS = []


def digest_file(path):
    return sha256(path.read_bytes()).hexdigest()


def canonical_line(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def vec(state):
    return np.array([float(v.value) for v in state.values], dtype=np.float64)


def design_rank(x):
    return int(np.linalg.matrix_rank(np.column_stack((x, np.ones(len(x))))))


def old_to_current(value, schemas):
    if isinstance(value, list):
        return [old_to_current(v, schemas) for v in value]
    if isinstance(value, dict):
        if set(value) == {"schema", "version", "value"}:
            s, v = schemas[value["schema"]+"@"+value["version"]].rsplit("@", 1)
            return {"schema":s, "version":v, "value":old_to_current(value["value"], schemas)}
        return {k:old_to_current(v, schemas) for k,v in value.items()}
    return value


def instruments(storage):
    inventory_path = HERE.parent / "archive-results.json"
    assert digest_file(inventory_path) == DESIGN["inputs"]["audit_receipt_sha256"]
    assert digest_file(HERE.parent / "replay.py") == DESIGN["inputs"]["control_script_sha256"]
    inventory = json.loads(inventory_path.read_bytes())
    all_invocations = {i.method_input.case_token:i for i in worlds.truth_blind_response_algebra_invocations()}
    selects = {}
    sources = {}
    for key in DESIGN["inputs"]["cases"]:
        expected = all_invocations[key]
        name = f"response_algebra_method_conformance_v1/sealed-inputs/{key}.json"
        archived = inventory["verified_artifacts"][name]
        if storage:
            p = storage / "runs" / name
            raw = p.read_bytes()
            meta = json.loads(p.with_name(p.name+".manifest.json").read_bytes())["value"]
            mat, logical, pub = [meta[k]["value"] for k in ("materialization","logical","publication")]
            assert mat["relative_path"] == str(p.relative_to(storage))
            assert len(raw) == mat["size_bytes"] == archived["bytes"]
            assert sha256(raw).hexdigest() == mat["physical_sha256"] == logical["content_sha256"] == archived["sha256"]
            marker = (storage/pub["commit_marker_relative_path"]).read_bytes()
            assert len(marker) == pub["commit_marker_size_bytes"]
            assert sha256(marker).hexdigest() == pub["commit_marker_sha256"] == archived["publication_marker_sha256"]
            members = json.loads(marker)["value"]["members"]
            assert members == pub["members"] and any(
                m["value"]["relative_path"] == mat["relative_path"] and m["value"]["physical_sha256"] == archived["sha256"]
                for m in members)
            modern = old_to_current(json.loads(raw), inventory["schema_pairs"])
            typed = decode_record(modern, type(expected))
            assert typed.canonical_bytes() == expected.canonical_bytes()
            selects[key] = typed
        else:
            selects[key] = expected
        sources[key] = {**archived, "relative_file":name, "method_input":expected.method_input.fingerprint(),
                        "config":expected.method_config.fingerprint(), "invocation":expected.fingerprint()}
    return selects, sources


def split_words(data, split, view, dose=Decimal(1)):
    grouped = defaultdict(dict)
    for r in data.word_responses:
        if r.split is split and r.numerical_view_id == "fine-view" and r.state_view_id == view and r.dose == dose:
            assert r.word_id not in grouped[r.independent_unit_id]
            grouped[r.independent_unit_id][r.word_id] = r
    return dict(sorted(grouped.items()))


def word_name(prefix, suffix):
    return prefix+"-repeat" if prefix == suffix else prefix+"-then-"+suffix


def archive_overlap(data, view):
    output = {}
    for split in SPLITS:
        units = split_words(data, split, view)
        hits = []
        for a_id,a in units.items():
            for b_id,b in units.items():
                gap = np.max(np.abs(vec(a["a-early"].final_state)-vec(b["b-early"].final_state)))
                if gap <= MATCH:
                    hits.append((a_id,b_id))
        output[split.value] = {"roots":len(units),"possible_root_joins":len(units)**2,"matching_joins":len(hits),
                                "within_root_matches":sum(a==b for a,b in hits)}
    return output


def path_record(key, panel, split, root, arm, prefix, states, clock):
    return {"world":key, "panel":panel, "split":split.value, "root":root, "arm":arm,
            "prefix":prefix, "cut_slot":clock, "prefix_states":[s.tolist() for s in states]}


def extend_paths(invocations):
    paths = []
    hidden = invocations["case-006"].method_input
    singles = [v["a-early"] for v in split_words(hidden, SPLITS[0], "augmented-view").values()]
    arrival = audit.affine_fit(singles, "initial_state", "final_state")[1]
    br, bx, bias = arrival
    assert abs(bx) > 1e-3
    definitions = {case.token:case for case in worlds._CASES}
    design = DESIGN["supplemental"]
    for key, seeds in design["seed_by_world_and_split"].items():
        definition = definitions[key]
        def step(v, action):
            return worlds._generic_word(definition, action+"-early", v, design["unit_dose"])
        for split in SPLITS:
            generator = np.random.default_rng(seeds[split.value])
            dimensions = 3 if key == "case-005" else 2
            starts = generator.uniform(-0.45,0.45,(design["root_pairs_per_split_per_world"],dimensions))
            for i,base in enumerate(starts):
                root = f"{key}.{split.value.lower()}.pair-{i:03d}"
                preparations = [("four-action-prefix", h,h,base) for h in design["balanced_prefixes"]]
                if key == "case-006":
                    center, target = base
                    for arm,sign in (("lower",-1),("upper",1)):
                        reservoir = center + sign*design["reservoir_half_offset"]
                        start = np.array((reservoir,(target-bias-br*reservoir)/bx))
                        preparations.append(("matched-visible-x",arm,"a",start))
                for panel, arm, prefix, start in preparations:
                    states = [start.copy()]
                    for p in prefix:
                        states.append(step(states[-1],p))
                    row = path_record(key,panel,split,root,arm,prefix,states,len(prefix))
                    row["next"] = {a:step(states[-1],a).tolist() for a in ACTIONS}
                    row["source"] = "supplemental-tagged-world"
                    paths.append(row)
                    RECORDS.append({"kind":"action-path",**row})
    return paths, {"rows":len(singles),"reservoir_coefficient":br,"x_coefficient":bx,"intercept":bias}


def rmse(a):
    return float(np.sqrt(np.mean(np.square(a))))


def error_summary(state_err, history_err, groups):
    groups = list(groups)
    ids = sorted(set(groups))
    indices = [np.flatnonzero(np.array(groups)==g) for g in ids]
    assert len({len(i) for i in indices}) == 1
    pair_mse = np.asarray([[np.mean(state_err[i]**2),np.mean(history_err[i]**2)] for i in indices])
    rng = np.random.default_rng(DESIGN["prediction"]["seed"])
    draws = rng.integers(len(ids),size=(DESIGN["prediction"]["bootstrap_replicates"],len(ids)))
    draw_rms = np.sqrt(pair_mse[draws].mean(axis=1))
    lo, hi = np.quantile(draw_rms[:,0]-draw_rms[:,1], [0.025,0.975])
    return {"held_out_roots":len(ids),"held_out_endpoints":len(groups),
            "state_rmse":rmse(state_err),"history_rmse":rmse(history_err),
            "paired_gain":rmse(state_err)-rmse(history_err),"gain_interval":[float(lo),float(hi)],
            "worst_state_error":float(np.abs(state_err).max()),"worst_history_error":float(np.abs(history_err).max())}


def fit_predict(name, cal, held, coordinates, action, match_required=True):
    def arrays(rows):
        current=np.asarray([np.asarray(r["prefix_states"][-1])[coordinates] for r in rows])
        prior=np.asarray([np.asarray(r["prefix_states"][-2])[coordinates] for r in rows])
        indicator=np.array([float(r["prefix"].endswith("b")) for r in rows])[:,None]
        history=np.column_stack((current,prior,indicator))
        target=np.asarray([np.asarray(r["next"][action])[coordinates] for r in rows])
        return current,history,target
    c, h, y = arrays(cal)
    ce, he, ye = arrays(held)
    cs = posthoc._rectangular_affine_fit(c,y,RIDGE)
    hs = posthoc._rectangular_affine_fit(h,y,RIDGE)
    ps = posthoc._rectangular_affine_apply(cs,ce)
    ph = posthoc._rectangular_affine_apply(hs,he)
    root_ids = [r["root"] for r in held]
    scores = error_summary(ps-ye,ph-ye,root_ids)
    scores["calibration"] = {"roots":len({r["root"] for r in cal}), "state_coef":cs.tolist(),"history_coef":hs.tolist(),
                             "state_design_rank":design_rank(c),"history_design_rank":design_rank(h)}
    gaps, futures = [], []
    for root in sorted(set(root_ids)):
        i,j = [i for i,r in enumerate(held) if r["root"]==root]
        gaps.append(float(max(abs(ce[i]-ce[j]))))
        futures.append(float(max(abs(ye[i]-ye[j]))))
    scores.update({"matched_pairs":sum(v<=MATCH for v in gaps),"maximum_cut_gap":max(gaps),
                   "outcome_gap_range":[min(futures),max(futures)], "persistence_rmse":rmse(ce-ye)})
    for r, yt, ys, yh in zip(held,ye,ps,ph,strict=True):
        RECORDS.append({"kind":"prediction","analysis":name,"root":r["root"],"arm":r["arm"],"suffix":action,
                        "observed":yt.tolist(),"from_state":ys.tolist(),"with_history":yh.tolist()})
    if not match_required:
        outcome="PREDICTION_ONLY"
    elif max(gaps)>MATCH:
        outcome="UNEVALUABLE"
    elif scores["worst_state_error"]<=ALLOWANCE and max(futures)<=ALLOWANCE and scores["gain_interval"][1]<=ALLOWANCE:
        outcome="SUPPORTED_AT_TESTED_RESOLUTION"
    elif scores["worst_history_error"]<=ALLOWANCE and max(futures)>2*ALLOWANCE and scores["gain_interval"][0]>ALLOWANCE:
        outcome="HISTORY_MATTERS"
    else:
        outcome="UNEVALUABLE"
    return {**scores,"state_disposition":outcome}


def continuous_report(paths):
    reports = {}
    for key,panel,coords,label,test_match in [
        ("case-005","four-action-prefix",[0,1,2],"heisenberg-xyz",True),
        ("case-006","matched-visible-x",[1],"hidden-x",True),
        ("case-006","matched-visible-x",[0,1],"hidden-augmented-on-x-pairs",False),
        ("case-006","four-action-prefix",[0,1],"hidden-augmented-matched",True)]:
        rows = [r for r in paths if r["world"]==key and r["panel"]==panel]
        cal,held = ([r for r in rows if r["split"]==s.value] for s in SPLITS)
        reports[label] = {a:fit_predict(label,cal,held,coords,a,test_match) for a in ACTIONS}
    return reports


def temporal_archive(invocation):
    data = invocation.method_input
    if not data.affine_transitions:
        return {"disposition":"UNEVALUABLE","reason":"no archived affine clock transitions"}
    report = {}
    for view in data.state_views:
        panels = {}
        for split in SPLITS:
            groups=defaultdict(dict)
            for r in data.affine_transitions:
                if r.state_view_id==view.view_id and r.split is split and r.numerical_view_id=="fine-view":
                    groups[r.independent_unit_id][(r.start_anchor_id,r.end_anchor_id)] = r
            mids,priors,ends,ids=[],[],[],[]
            for unit,g in sorted(groups.items()):
                first,second = g["t0","t1"],g["t1","t2"]
                assert np.array_equal(vec(first.end_state),vec(second.start_state))
                assert np.array_equal(vec(second.end_state),vec(g["t0","t2"].end_state))
                mids.append(vec(second.start_state)); priors.append(vec(first.start_state))
                ends.append(vec(second.end_state)); ids.append(unit)
            panels[split] = np.asarray(mids),np.column_stack((mids,priors)),np.asarray(ends),ids
        c,h,y,_ = panels[SPLITS[0]]
        ce,he,ye,ids = panels[SPLITS[1]]
        sf = posthoc._rectangular_affine_fit(c,y,RIDGE)
        hf = posthoc._rectangular_affine_fit(h,y,RIDGE)
        ps = posthoc._rectangular_affine_apply(sf,ce)
        ph = posthoc._rectangular_affine_apply(hf,he)
        report[view.view_id] = {**error_summary(ps-ye,ph-ye,ids),"calibration_roots":len(c),
            "matched_distinct_roots":int(sum(np.max(np.abs(ce[i]-ce[j]))<=MATCH for i in range(len(ce)) for j in range(i))),
            "state_coef":sf.tolist(),"history_coef":hf.tolist()}
        for unit,x,old,t,p,q in zip(ids,ce,he[:,ce.shape[1]:],ye,ps,ph,strict=True):
            RECORDS.append({"kind":"archive-temporal-prediction","world":data.case_token,"receiver":view.view_id,
                            "root":unit,"t0":old.tolist(),"t1":x.tolist(),"t2":t.tolist(),"from_state":p.tolist(),"with_lag":q.tolist()})
    return report


def discrete_report(invocation):
    data = invocation.method_input
    kernels = audit.finite_kernels(data)
    operators = dict(zip(ACTIONS,np.asarray(kernels[CAL]["kernels"]),strict=True))
    conditional = defaultdict(list)
    held = []
    by_destination = defaultdict(list)
    wrong_order = 0
    for split in SPLITS:
        groups = split_words(data,split,"receiver-view")
        for index,(unit,g) in enumerate(groups.items()):
            block=index//3
            previous=vec(g["identity"].initial_state)
            for prefix in ACTIONS:
                p=vec(g[prefix+"-early"].final_state)
                # The archived single is an endpoint on a sister branch. Verify it
                # as the live cut and roll the next action without resetting.
                live = worlds._stochastic_word(prefix+"-early",previous)
                assert np.array_equal(p,live)
                for suffix in ACTIONS:
                    y=vec(g[word_name(prefix,suffix)].final_state)
                    live_y=worlds._stochastic_word(suffix+"-late",live)
                    assert np.array_equal(y,live_y)
                    source=int(np.argmax(previous)); dest=int(np.argmax(p))
                    k=(source,prefix,dest,suffix)
                    if split is SPLITS[0]:
                        conditional[k].append(y)
                    else:
                        history_y=np.mean(conditional[k],axis=0)
                        state_y=p@operators[suffix]
                        held.append((np.array_equal(y,state_y),np.array_equal(y,history_y)))
                        by_destination[block,dest,suffix].append((prefix,unit,p,y))
                        if prefix!=suffix:
                            wrong_order+=int(np.array_equal(y,previous@operators[suffix]@operators[prefix]))
                        RECORDS.append({"kind":"archive-kernel-prediction","world":data.case_token,"root":unit,
                            "block":block,"prior_state":source,"prefix":prefix,"current_state":dest,"suffix":suffix,
                            "observed":y.tolist(),"from_state":state_y.tolist(),"with_history":history_y.tolist()})
    matched=Counter()
    endpoint_gap=0.
    for (block,dest,suffix),rows in by_destination.items():
        assert len(rows)==2 and {x[0] for x in rows}==set(ACTIONS)
        assert np.array_equal(rows[0][2],rows[1][2])
        matched[suffix]+=1
        endpoint_gap=max(endpoint_gap,float(np.max(np.abs(rows[0][3]-rows[1][3]))))
    per_suffix={}
    for action in ACTIONS:
        relevant=[r for r in RECORDS if r["kind"]=="archive-kernel-prediction" and r["suffix"]==action]
        cal_exact=sum(np.array_equal(r["observed"],r["from_state"]) for r in relevant)
        history_exact=sum(np.array_equal(r["observed"],r["with_history"]) for r in relevant)
        per_suffix[action]={"matched_pairs":matched[action],"assigned_endpoints":len(relevant),
            "state_exact":cal_exact,"history_exact":history_exact,
            "state_disposition":"SUPPORTED_AT_TESTED_RESOLUTION" if cal_exact==history_exact==len(relevant) and endpoint_gap==0 else "UNEVALUABLE"}
    return {"distinct_current_states":3,"word_preparations_per_split":len(groups),"blocks_per_split":len(groups)//3,
            "matched_pairs_per_suffix":dict(matched),"per_suffix":per_suffix,"endpoints":len(held),
            "state_exact":sum(x for x,y in held),"history_exact":sum(y for x,y in held),
            "max_matched_endpoint_gap":endpoint_gap,"mixed_words_correct_with_reversed_order":wrong_order,
            "held_out_one_steps":audit.predict_stochastic_words(data,kernels),"finite_span":kernels[HELD]}


def generator_basis(data,split,dose):
    generators=[]
    counts=[]
    for action in ACTIONS:
        fits=[]
        for sign in (-1,1):
            rows=[r for r in data.generator_transitions if r.action_id==action and r.split is split and r.signed_dose==dose*sign]
            counts.append(len({r.independent_unit_id for r in rows}))
            fits.append(audit.affine_fit(rows,"start_state","end_state"))
        generators.append((fits[1]-fits[0])/(2*float(dose)))
    assert len(set(counts))==1
    a,b=generators
    bracket=b@a-a@b
    basis=np.column_stack((a[:-1].ravel(),b[:-1].ravel()))
    rank=int(np.linalg.matrix_rank(basis))
    assert rank==2
    return {"a":a,"b":b,"basis":basis,"c":bracket,"rank":rank,"n":counts[0]}


def projection(reference,coef):
    vec_c=reference["c"][:-1].ravel()
    norm=float(np.linalg.norm(vec_c))
    residual=float(np.linalg.norm(vec_c-reference["basis"]@coef))
    relative=residual/norm if norm>DESIGN["span"]["absolute_tolerance"] else None
    if relative is None:
        disposition="UNEVALUABLE"
    elif residual<=DESIGN["span"]["absolute_tolerance"] and relative<=DESIGN["span"]["relative_tolerance"]:
        disposition="WITHIN_TOLERANCE"
    else:
        disposition="OUTSIDE_TOLERANCE"
    return {"relative":relative,"absolute":residual,"bracket_norm":norm,"disposition":disposition}


def span_series(data):
    training={}
    reports={}
    once=None
    for dose in DOSES:
        cal=generator_basis(data,SPLITS[0],dose)
        test=generator_basis(data,SPLITS[1],dose)
        coef,_,rank,_=np.linalg.lstsq(cal["basis"],cal["c"][:-1].ravel(),rcond=None)
        assert rank==2
        if once is None:
            once=coef.copy()
        reports[str(dose)]={"calibration_roots":cal["n"],"held_out_roots":test["n"],"span_rank":test["rank"],
            "calibration_coefficients":coef.tolist(),"fixed_at_smallest_dose":once.tolist(),
            "calibration_residual":projection(cal,coef),"held_out_same_dose":projection(test,coef),
            "held_out_fixed_across_dose":projection(test,once)}
        training[dose]=cal,coef
    return training,reports


def positive_word(word,start,h):
    # Independent expression of the disclosed in-span control's two word operators.
    def a(x):
        return x+np.array([h,0.,0.])
    def b(x):
        return x*np.array([math.exp(h/4),1.,1.])+np.array([0.,h,0.])
    if word in ("a-early","a-late"):
        return a(start)
    if word in ("b-early","b-late"):
        return b(start)
    if word=="a-then-b":
        return b(a(start))
    if word=="b-then-a":
        return a(b(start))
    raise KeyError(word)


def signed_words(data,config,view,kind,training):
    full=split_words(data,SPLITS[1],view)
    signed=method.response_algebra_unit_contrasts(data,config)
    checked={(r.independent_unit_id,r.coordinate_id):float(r.controlled_order) for r in signed}
    definition=next(x for x in worlds._CASES if x.token==data.case_token)
    native=lambda word,start,h: (positive_word(word,start,h) if kind=="in-span" else worlds._generic_word(definition,word,start,h))
    ports=("a-early","b-late","b-early","a-late")
    seq=("a-then-b","b-then-a")
    out={}
    for dose in (*DOSES,Decimal(1)):
        h=float(dose)
        panel=split_words(data,SPLITS[1],view,dose)
        scaled=[]; raw=[]; null=[]; errs=[]; span_errs=[]; double_checked=[]
        assert set(panel)==set(full)
        for unit,g in panel.items():
            start=vec(full[unit]["identity"].initial_state)
            y={w:vec(g[w].final_state) for w in seq}
            for w in seq:
                assert np.max(np.abs(y[w]-native(w,start,h)))<MATCH
            missing=[w for w in ports if w not in g]
            for w in ports:
                measured=native(w,start,h)
                y[w]=measured if w in missing else vec(g[w].final_state)
                assert np.max(np.abs(y[w]-measured))<MATCH
            lti=(y["a-early"]+y["b-late"])-(y["b-early"]+y["a-late"])
            order=y[seq[0]]-y[seq[1]]
            corrected=order-lti
            v=corrected/(h*h)
            if dose==1:
                coordinates=next(s.coordinate_ids for s in data.state_views if s.view_id==config.primary_state_view_id)
                shared=next(s.coordinate_ids for s in data.state_views if s.view_id==view)
                for coord in coordinates:
                    double_checked.append(abs(corrected[shared.index(coord)]-checked[(unit,coord)]))
            row={"kind":"order-contrast","control":kind,"receiver":view,"root":unit,"dose":str(dose),
                 "start":start.tolist(),"endpoint_by_word":{w:q.tolist() for w,q in y.items()},
                 "supplemental_single_actions":missing,"timing":lti.tolist(),"corrected":corrected.tolist(),
                 "corrected_divided_by_dose_squared":v.tolist()}
            if dose in training:
                cal,coeff=training[dose]
                aug=np.append(start,1.)
                bracket=(cal["c"]@aug)[:-1]
                projected=((coeff[0]*cal["a"]+coeff[1]*cal["b"])@aug)[:-1]
                row["predicted_from_calibration_bracket"]=bracket.tolist()
                row["predicted_from_calibration_span"]=projected.tolist()
                errs.append(v-bracket);span_errs.append(v-projected)
            RECORDS.append(row)
            scaled.append(v);raw.append(corrected);null.append(lti)
        raw=np.asarray(raw)
        norm=np.max(np.abs(raw),axis=1)
        out[str(dose)]={"roots":len(panel),"mean_corrected_displacement":raw.mean(axis=0).tolist(),
            "max_abs_timing_null":float(np.abs(null).max()),"mean_normalized_direction":np.mean(scaled,axis=0).tolist(),
            "max_normalized_component_spread":float(np.max(np.ptp(scaled,axis=0))),
            "word_roots_above_rc3_raw_floor":int(sum(norm>DESIGN["span"]["source_floor"])),
            "word_roots_above_rc3_raw_materiality":int(sum(norm>DESIGN["span"]["source_materiality"])),
            "supplemental_single_endpoints":len(missing)*len(panel),
            "rmse_normalized_word_vs_calibration_bracket":rmse(errs) if errs else None,
            "rmse_normalized_word_vs_calibration_span":rmse(span_errs) if span_errs else None,
            "max_difference_from_public_unit_contrast":max(double_checked) if double_checked else None}
    return out


def operator_report(inputs):
    heis=inputs["case-005"]
    projected=inputs["case-009"]
    positive=audit.closed_control(heis.method_input)
    out={}
    for name,data,cfg,view in [
        ("heisenberg",heis.method_input,heis.method_config,"receiver-view"),
        ("in-span",positive,heis.method_config,"receiver-view"),
        ("heisenberg-hidden-by-projection",projected.method_input,projected.method_config,"full-state-view")]:
        training,series=span_series(data)
        out[name]={"method_input_sha256":data.fingerprint(),"receiver":view,"signed_probes":series,
                   "word_witness":signed_words(data,cfg,view,name,training)}
    out["case-009-primary"]={"receiver":projected.method_config.primary_state_view_id,"coordinate_ids":["x","y"],
        "unit_dose_controlled_max":max(abs(float(r.controlled_order)) for r in
        method.response_algebra_unit_contrasts(projected.method_input,projected.method_config)),"primary_small_dose_word_rows":
            sum(1 for r in projected.method_input.word_responses if r.split is SPLITS[1] and r.state_view_id=="receiver-view" and r.dose in DOSES)}
    out["case-006-finite"]={"continuous_generator_status":"UNEVALUABLE","signed_generator_rows":len(inputs["case-006"].method_input.generator_transitions),
                            "augmented_finite_increment_span":audit.finite_hidden(inputs["case-006"].method_input,"augmented-view")}
    out["case-008-finite"]={"continuous_generator_status":"UNEVALUABLE","signed_generator_rows":len(inputs["case-008"].method_input.generator_transitions),
                            "finite_operators":audit.finite_kernels(inputs["case-008"].method_input)}
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root",type=Path,help="Authenticate the four original production files and publication markers.")
    parser.add_argument("--output",type=Path,required=True,help="New directory for the two generated evidence files.")
    args=parser.parse_args()
    if args.output.exists():
        raise SystemExit("Select a new output directory.")
    sources={}
    for module in (worlds,method,posthoc):
        path=Path(module.__file__).resolve()
        relative=path.relative_to(Path.cwd())
        stored=subprocess.check_output(["git","show",f"{DESIGN['source']}:{relative}"])
        assert path.read_bytes()==stored
        sources[str(relative)]=sha256(stored).hexdigest()
    inputs,archive_sources=instruments(args.archive_root)
    common_support={k:archive_overlap(v.method_input,v.method_config.primary_state_view_id) for k,v in inputs.items()}
    passive={k:temporal_archive(v) for k,v in inputs.items()}
    paths,arrival=extend_paths(inputs)
    continuous=continuous_report(paths)
    finite=discrete_report(inputs["case-008"])
    span=operator_report(inputs)
    body="".join(canonical_line(r)+"\n" for r in RECORDS).encode()
    output={"experiment":DESIGN["experiment"],"design_sha256":DESIGN_DIGEST,"source":DESIGN["source"],
            "analysis_sha256":digest_file(Path(__file__)),"module_sha256":sources,"python":platform.python_version(),"numpy":np.__version__,
            "sealed_inputs":archive_sources,"archive_bytes_opened":args.archive_root is not None,
            "word_prefix_overlap":common_support,"archive_passive_predictions":passive,"hidden_arrival_calibration":arrival,
            "continuous_continuations":continuous,"finite_kernel_continuations":finite,"generator_span":span,
            "record_counts":dict(Counter(r["kind"] for r in RECORDS)),"records_sha256":sha256(body).hexdigest()}
    summary=json.dumps(output,indent=2,sort_keys=True,allow_nan=False)+"\n"
    args.output.mkdir(parents=True,exist_ok=False)
    (args.output/"records.jsonl").write_bytes(body)
    (args.output/"results.json").write_text(summary)


if __name__=="__main__":
    main()
