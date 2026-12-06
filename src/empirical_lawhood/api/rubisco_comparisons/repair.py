# SPDX-License-Identifier: MPL-2.0
"""Replay the pinned finite model and frozen observed-history studies through their registered calculations."""

from concurrent.futures import ThreadPoolExecutor
import sys
from io import BytesIO
from pathlib import Path
import subprocess

import numpy as np
from flint import arb, arb_mat, ctx

from empirical_lawhood.api import doob_studies
from empirical_lawhood.api.investigations import create_investigation_service
from empirical_lawhood.api.path_ensembles import portable_readout
from empirical_lawhood.methods.doob_response.enclosures import ball, precision_lock
from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.workspace import selected_workspace, HISTORICAL_MANIFEST, digest, file_digest, guard, meter, read, save, sign, verified


def _reference(law, scores):
    """Mixed derivatives of an independent forward tilted transition at fixed initial state."""
    n, m = law.terminal.shape
    p = [ball(v) for v in law.preparation]
    with precision_lock, ctx.workprec(256):
        rates = [ball(x) for x in law.rates[0]]
        endpoints = list(zip(*law.endpoints))
        q = arb_mat(n,n)
        inc = np.column_stack((law.increments[0],scores))
        width = inc.shape[1]
        first = [arb_mat(n,n) for _ in range(width)]
        for (i,j),rate in zip(endpoints,rates):
            q[i,j] += rate
            q[i,i] -= rate
        for a in range(width):
            for i in range(n):
                first[a][i,i] = ball(law.residence[0,i,a]) if a<m else 0
            for e, ((i,j),k) in enumerate(zip(endpoints,rates)):
                w = k*ball(inc[e,a])
                first[a][i,j] += w
                if a>=m:
                    first[a][i,i] -= w
        joint = np.empty((width,width),object)
        dt = ball(law.clock.boundaries[-1])
        for a in range(width):
            for b in range(a,width):
                op = arb_mat(4*n,4*n)
                for i in range(n):
                    for j in range(n):
                        for h in range(4):
                            op[h*n+i,h*n+j] = q[i,j]
                        op[i,n+j] = op[2*n+i,3*n+j] = first[a][i,j]
                        op[i,2*n+j] = op[n+i,3*n+j] = first[b][i,j]
                for e, ((i,j),k) in enumerate(zip(endpoints,rates)):
                    op[i,3*n+j] += k*ball(inc[e,a])*ball(inc[e,b])
                u = (dt*op).exp()
                joint[a,b] = joint[b,a] = sum(weight*(sum(u[i,3*n+j] for j in range(n))
                    - sum(u[i,n+j] for j in range(n))*sum(u[i,2*n+j] for j in range(n)))
                    for i,weight in enumerate(p))
        # Disjoint compensated marks have identically zero cross-variation.
        for i in range(width-m):
            for j in range(i+1,width-m):
                if not np.any(scores[:,i]*scores[:,j]):
                    if not joint[m+i,m+j].contains(0):
                        raise ArithmeticError("independent tilted interval excludes disjoint score identity")
                    joint[m+i,m+j] = joint[m+j,m+i] = arb(0)
    return joint


def _contains(points, radii, oracle):
    return all((ball(x)+arb(0,ball(r))).contains(o) for x,r,o in
               zip(np.ravel(points),np.ravel(radii),np.ravel(oracle),strict=True))


def b1(gas):
    workspace = selected_workspace()
    from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.transient import four_state_reference
    from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_model import FourStateRates, DissolvedGasQuery
    from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_selection import RetainedSelection
    path = workspace.root/"repair"/("b1-"+gas+".json")
    if path.exists() and path.with_suffix(".json.sig").exists():
        return verified(path)["census"]
    with meter("repair-b1-"+gas):
        selection = RetainedSelection(workspace.project)
        original = workspace.history/"retained"/path.name
        old = doob_studies.cold_read(original.read_bytes(),file_digest(original),selection)["result"]
        new = doob_studies.produce("b1",selection,workspace.project,gas=gas)
        if new["original_supply"]!=old["original_supply"] or new["selection"]!=old["selection"]:
            raise ValueError("B1 supply or selection changed")
        census = []
        for arm1,arm2 in zip(old["result"]["scenarios"][0]["arms"],new["result"]["scenarios"][0]["arms"],strict=True):
            for oldp,newp in zip(arm1["points"],arm2["points"],strict=True):
                x,y = oldp["result"],newp["result"]
                from decimal import Decimal
                rates = FourStateRates(**{k:Decimal(x["rate_source"]["value"][k]["decimal"]) for k in x["directions"]})
                gas_value = x["gas_source"]["value"]
                condition = DissolvedGasQuery(*[Decimal(gas_value[k]["decimal"]) for k in ("co2_um","o2_um")])
                law = four_state_reference(rates,condition,x["clock_s"],x["preparation"])
                score = np.eye(8)*(law.rates[0]>0)[:,None]
                oracle = _reference(law,score)
                m = 7
                bounds = y["numerical_enclosure"]
                tests = {}
                for name, ref in (("Cd",oracle[:m,:m]),("R",oracle[:m,m:]),("I",oracle[m:,m:])):
                    tests[name] = _contains(y[name], bounds["blocks"][name]["entrywise_radius"],ref)
                tests["exposures"] = _contains(y["expected_exposure"],bounds["exposure_radius"],oracle[m:,m:].diagonal())
                basis = {"mixed":[0,1,2,4,5,6],"zero-carbon":[1,2,4,6],"zero-reverse":[0,1,2]}[gas]
                rb = arb_mat(oracle[basis,m:].tolist())
                oracle_cost = rb.transpose()*arb_mat(oracle[np.ix_(basis,basis)].tolist()).solve(rb)
                panel = y["finite_panel"]
                tests["cost"] = panel["status"]=="FINITE" and all(
                    ball(panel["cost_interval"][0][i][j])<=oracle_cost[i,j] and
                    ball(panel["cost_interval"][1][i][j])>=oracle_cost[i,j] for i in range(8) for j in range(8))
                tests["old_support_and_rank"] = x["supported"]==y["supported"] and x["reward_response_rank"]==y["reward_response_rank"]==len(basis)
                census.append({"arm":arm1["arm"],"gas":gas,"clock":x["clock_s"],"preparation":x["preparation"],
                               "old_joint":{k:x[k] for k in ("Cd","C0","R","I","expected_exposure","supported","reward_response_rank","quadrature_error")},
                               "new":y,"independent_reference":tests,"passes":all(tests.values())})
        save(path,{"original_sha256":file_digest(original),"original_supply":old["original_supply"],
                   "new_record_sha256":new["record_sha256"],"unknown_scenario":new["result"]["scenarios"][1],
                   "census":census})
        sign(path)
    return census


def marked(label):
    workspace = selected_workspace()
    from empirical_lawhood.methods.doob_response.marked_control import extension as a3
    from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.hidden_response import extension as b2
    path = workspace.root/"repair"/(label+".json")
    if path.exists() and path.with_suffix(".json.sig").exists():
        return verified(path)
    with meter("repair-"+label):
        ws = workspace.history/"waves"/label
        service = create_investigation_service(project_root=workspace.project,operator_profile=ws/"operator-storage.json")
        packet = portable_readout(service.read(directory=ws/"artifacts/investigation"))
        old = read(workspace.history/"receipts"/(label+"-read.stdout"))
        if (packet["evaluation"]!=old["evaluation"] or packet["development"]!=old["development"] or
                packet["producer"]["observed_producing_git_head"]!="df43d72dc8dc7d99f592a606338f32ae4087e8d8"):
            raise ValueError("historical public read differs from the pinned original")
        ext = a3 if label.startswith("a3") else b2
        model = packet["development"]["measurement"]
        opts = model["model"]["parameters"]
        batches = []
        for batch in packet["batches"]:
            if batch["phase"]=="evaluate":
                raw = (ws/"artifacts/runs"/packet["run_id"]/"outputs"/batch["operation"]/"arrays.bin").read_bytes()
                if digest(raw)!=batch["array"]["value"]["sha256"]:
                    raise PermissionError("historical batch digest differs")
                with np.load(BytesIO(raw),allow_pickle=False) as data:
                    batches.append((batch,dict(data)))
        meas = ext.evaluate(opts,batches,model)
        prior = old["evaluation"]["measurement"]
        net = ext.network(opts)
        selected = np.array([e.mark==net.target and (opts["control"]=="matched" or e.source.endswith(".0")) for e in net.law.edges])
        # The two-column oracle needs only the specified target and its physical score.
        from dataclasses import replace
        from empirical_lawhood.methods.doob_response.operands import RewardPanel
        law = replace(net.law,rewards=RewardPanel(("target",),("count",)),residence=net.law.residence[:,:,:1],
                      terminal=net.law.terminal[:,:1],increments=np.array([[[float(e.mark==net.target)] for e in net.law.edges]]))
        oracle = _reference(law,selected[:,None])
        physical = meas["hidden_generator_intervention"]
        bounds = physical["numerical_enclosure"]["blocks"]
        phys_ok = (physical["reference_error"]<=physical["reference_allowance"] and
                   _contains([physical["backward_overlap"]],bounds["R"]["entrywise_radius"],[oracle[0,1]]) and
                   _contains([physical["full_score_cost"]],bounds["I"]["entrywise_radius"],[oracle[1,1]]))
        views = []
        for view, row in meas["views"].items():
            earlier = prior["views"][view]
            proj = row["projection"]
            independently = sum((proj["signed"][0]+s*proj["signed"][1])**2/(4*w) for s,w in zip((1,-1),proj["stratum_weights"]) if w)
            good = abs(independently-proj["projected"])<=1e-12 and abs(independently-proj["rescaled"])<=1e-12
            views.append({"view":view,"old":earlier,"new":row,"independent_projection":independently,
                          "passes":good and phys_ok and row["disposition"]==earlier["disposition"]
                              and meas["refinement_maximum"]<=meas["refinement_allowance"]})
        result = {"label":label,"old_physical":prior["hidden_generator_intervention"],"new_physical":physical,
                  "physical_pass":bool(phys_ok),"views":views,"reference":meas,"inputs":packet["batches"],
                  "frozen_fit":model,"source_receipt":packet["receipt_sha256"]}
        save(path,result)
        sign(path)
    return result


def run_repair():
    workspace = selected_workspace()
    guard(workspace.root)
    manifest = workspace.history/"reports/SHA256SUMS"
    if file_digest(manifest)!=HISTORICAL_MANIFEST:
        raise PermissionError("original historical manifest differs")
    subprocess.run(["sha256sum","--check","--quiet","reports/SHA256SUMS"],cwd=workspace.history,check=True)
    labels = sorted(k for k in read(workspace.history/"selection.json")["path_definitions"] if k.startswith(("a3-","b2-")))
    def replay(label):
        cmd = [sys.executable, "-m", __name__,label]
        with (workspace.root/"repair"/(label+"-replay.log")).open("ab") as log:
            subprocess.run(cmd,stdout=log,stderr=log,check=True)
    gases = ("mixed","zero-carbon","zero-reverse")
    sign(workspace.root/"repair/initial-doob-SHA256SUMS")
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(replay,[*("b1-"+s for s in gases),*labels]))
    panels = [verified(workspace.root/"repair"/("b1-"+s+".json"))["census"] for s in gases]
    histories = [verified(workspace.root/"repair"/(s+".json")) for s in labels]
    rows = [r for panel in panels for r in panel]
    views = [r for h in histories for r in h["views"]]
    cases = [workspace.root/"repair"/(s+".json") for s in ["b1-mixed","b1-zero-carbon","b1-zero-reverse",*labels]]
    report = {"historical_manifest":HISTORICAL_MANIFEST,"producer_head":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
              "cases":{p.name:file_digest(p) for p in cases},"b1_panels":len(rows),
              "b1_verified":sum(r["passes"] for r in rows),"positive_exposures":sum(sum(r["new"]["supported"]) for r in rows),
              "zero_exposures":sum(8-sum(r["new"]["supported"]) for r in rows),"physical_controls":sum(r["physical_pass"] for r in histories),
              "description_decisions":len(views),"within_margin":sum(r["new"]["disposition"]=="WITHIN_MARGIN" for r in views),
              "verified_views":sum(r["passes"] for r in views),"independent_enzyme_assay_units":0}
    report.update(inputs_sha256={p.relative_to(workspace.project).as_posix():file_digest(p) for p in
        sorted({*list((workspace.project/"src/empirical_lawhood/methods/doob_response").rglob("*.py")),
                Path(__file__),workspace.project/"src/empirical_lawhood/domains/rubisco/rubisco_prediction/kinetic_join/transient.py",
                *list((workspace.project/"tests").glob("test_doob_*.py"))})},
        regressions={"log":"repair-tests-03.log","sha256":file_digest(workspace.root/"repair/repair-tests-03.log")},
        fixed_preparation="Eq. 25 checked against physical tangent and two-step perturbed forward means.",
        covariance="Eq. 26 checked by polarized forward moments, mixed tilted derivatives, and interior cut composition with C0 once.",
        decisions="All original support, rank and frozen margin decisions reproduced. Unknown rate scenarios retain zero points.",
        bounds="Arb entrywise numerical intervals on supplied binary64 operands. Sampling intervals retain the original full-path unit.",
        outside_margin=sum(r["new"]["disposition"]=="OUTSIDE_MARGIN" for r in views),
        unresolved_views=sum(not r["passes"] for r in views))
    report["passed"] = (report["b1_verified"],report["positive_exposures"],report["zero_exposures"],
                         report["physical_controls"],report["verified_views"])==(90,540,180,8,40)
    if not report["passed"]:
        raise ArithmeticError(f"repair replay unresolved: {report}")
    path = workspace.root/"repair/report.json"
    save(path,report)
    sign(path)
    return report


if __name__=="__main__":
    guard(selected_workspace().root)
    ctx.prec = 256
    label = sys.argv[1]
    if label.startswith("b1-"):
        b1(label[3:])
    else:
        marked(label)
