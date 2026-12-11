"""Secondary paired check, specified after the primary analysis and before execution.

Carry forward each of the 48 held-out Heisenberg pairs from the primary study,
both actual cutoff states, and no new roots. At each cutoff, apply both orders
and four timing-control branches at doses .05, .1, .2 and 1. Register all
outcomes. Use the primary 1e-8 arithmetic allowance on the normalized vector.
This tests the common state at one and two further action slots.
"""
import argparse
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np
import derive as main


def paired_check(directory):
    rows_path=directory/"records.jsonl"
    primary=json.loads((directory/"results.json").read_bytes())
    assert primary["source"]==main.DESIGN["source"] and primary["design_sha256"]==main.DESIGN_DIGEST
    assert primary["analysis_sha256"]==main.digest_file(Path(main.__file__))
    assert main.digest_file(rows_path)==primary["records_sha256"]
    rows=[json.loads(line) for line in rows_path.read_bytes().splitlines()]
    # Independently reconstruct the root counts, exact hidden collisions and signed branch gaps.
    hidden=defaultdict(dict)
    for r in rows:
        if r["kind"]=="action-path" and r["split"]==main.HELD and r["panel"]=="matched-visible-x":
            hidden[r["root"]][r["arm"]]=r
    tolerance=main.DESIGN["span"]["absolute_tolerance"]
    assert len(hidden)==48
    for pair in hidden.values():
        u,l=pair["upper"],pair["lower"]
        assert abs(u["prefix_states"][-1][1]-l["prefix_states"][-1][1])<=main.MATCH
        assert abs((u["next"]["a"][1]-l["next"]["a"][1])-0.14)<tolerance
        assert abs(u["next"]["b"][1]-l["next"]["b"][1])<tolerance
    for dose in main.DOSES:
        h=float(dose)
        r=primary["generator_span"]["in-span"]["signed_probes"][str(dose)]
        assert abs(r["calibration_coefficients"][0]-np.sinh(h/4)/h)<tolerance
        assert r["held_out_same_dose"]["relative"]<tolerance
        assert primary["generator_span"]["heisenberg"]["signed_probes"][str(dose)]["held_out_same_dose"]["relative"]>1-tolerance
    assert primary["finite_kernel_continuations"]["state_exact"]==primary["finite_kernel_continuations"]["history_exact"]==48
    for k in ["heisenberg","in-span","heisenberg-hidden-by-projection"]:
        assert max(w["max_difference_from_public_unit_contrast"] or 0
                   for w in primary["generator_span"][k]["word_witness"].values())<tolerance

    selected=[r for r in rows if r["kind"]=="action-path" and r["world"]=="case-005" and r["split"]==main.HELD]
    assert len(selected)==96 and len({r["root"] for r in selected})==48
    words={"AB":"ab","BA":"ba","A early":"a0","A late":"0a","B early":"b0","B late":"0b"}
    flows={"a":main.worlds._flow_a,"b":main.worlds._flow_b,"0":lambda s,h:s.copy()}
    observations=[]
    by_dose={}
    for dose in (*main.DOSES,main.Decimal("1")):
        h=float(dose)
        by_root=defaultdict(list)
        timing=[]
        for r in selected:
            cut=np.asarray(r["prefix_states"][-1])
            endpoints={}
            for label,word in words.items():
                s=cut.copy()
                for a in word:
                    s=flows[a](s,h)
                endpoints[label]=s
            if dose==1:
                for a in main.ACTIONS:
                    assert np.array_equal(endpoints[a.upper()+" early"],r["next"][a])
            null=(endpoints["A early"]+endpoints["B late"])-(endpoints["B early"]+endpoints["A late"])
            contrast=endpoints["AB"]-endpoints["BA"]-null
            by_root[r["root"]].append(contrast)
            timing.append(null)
            observations.append({"root":r["root"],"prefix":r["prefix"],"dose":str(dose),"cut":cut.tolist(),
                "endpoints":{k:v.tolist() for k,v in endpoints.items()},"timing":null.tolist(),"contrast":contrast.tolist()})
        assert all(len(branches)==2 for branches in by_root.values())
        cube=np.asarray(list(by_root.values()))
        error=float(np.max(np.abs(cube/(h*h)-[0,0,1])))
        by_dose[str(dose)]={"roots":len(by_root),"cutoffs":sum(len(v) for v in by_root.values()),
            "contrast_min":cube.min(axis=(0,1)).tolist(),"contrast_max":cube.max(axis=(0,1)).tolist(),
            "maximum_difference_between_histories":float(np.abs(cube[:,0]-cube[:,1]).max()),
            "maximum_normalized_error_from_unit_z":error,"maximum_abs_timing_null":float(np.abs(timing).max()),
            "verified_within_allowance":error<=tolerance}
    return {"primary_records_sha256":primary["records_sha256"],"design_sha256":main.DESIGN_DIGEST,
        "verifier_sha256":main.digest_file(Path(__file__)),"source":primary["source"],"independent_held_out_roots":48,
        "state_clock":"slot 4 to 5","order_clock":"slot 4 to 6","additional_independent_roots":0,
        "numerical_allowance":tolerance,"by_dose":by_dose,"observations":observations}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    payload=paired_check(args.evidence)
    with args.output.open("x") as stream:
        json.dump(payload,stream,sort_keys=True,indent=2,allow_nan=False)
        stream.write("\n")
