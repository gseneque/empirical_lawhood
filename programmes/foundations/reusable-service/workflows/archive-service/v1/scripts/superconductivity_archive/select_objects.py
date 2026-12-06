# SPDX-License-Identifier: CC-BY-4.0
"""Select the MgB₂ source files and the authors' ten named manual comparisons before scoring."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile

if __package__:
    from .acquire import REV, ROOT
    from .aiida import database, group, linked, outputs, source_id
else:
    from acquire import REV, ROOT
    from aiida import database, group, linked, outputs, source_id


def manual_sources(source):
    with ZipFile(source/"bercx-manual-anistropic.zip") as archive:
        folders = {n.split("/")[1] for n in archive.namelist() if n.startswith("manual-anistropic/") and n.endswith("/scf.in")}
    result = {(name.split("_")[1].upper(), name.split("_")[2]) for name in folders}
    if len(result) != 10:
        raise ValueError("Manual case roster changed")
    return result


def selection(source,kind="EPW"):
    chosen = manual_sources(source) | {("MPDS", "S1637289")}
    keys = set()
    if kind=="QE":
        with database(source,"EPW") as epw:
            # All structures chosen for converged, high-cost EPW, regardless of their returned Tc.
            expensive={source_id(w) for w in group(epw,"paper/workchains/epw/chosen")}
        with database(source,"QE") as qe:
            for level in ("0.7","0.5","0.3"):
                for work in group(qe,"paper/workchains/elph/q"+level):
                    material=source_id(work)
                    if material in chosen or (level=="0.7" and material in expensive):
                        data=outputs(qe,work["pk"]).get("retrieved",{}).get("files",{})
                        if "lambda" in data:
                            keys.add(data["lambda"]["k"])
        return sorted(keys)
    with database(source,"EPW") as db:
        for work in group(db,"paper/workchains/scon"):
            if source_id(work) not in chosen:
                continue
            for label, job in linked(db,work["pk"],"out",("call_calc",)):
                if label == "epw_interp":
                    data = outputs(db,job["pk"]).get("retrieved",{}).get("files",{})
                    if "aiida.a2f" in data:
                        keys.add(data["aiida.a2f"]["k"])
        mg, = [job for job in group(db,"paper/calcjobs/epw-aniso") if source_id(job)==("MPDS","S1637289")]
        data = outputs(db,mg["pk"])["retrieved"]["files"]
        keys.update(v["k"] for k,v in data.items() if k.startswith("aiida.imag_aniso_gap") or k=="aiida.out")
    return sorted(keys)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--kind",choices=("QE","EPW"),default="EPW")
    parser.add_argument("--root",type=Path,default=ROOT)
    args=parser.parse_args()
    keys=selection(args.root/"sources"/REV,args.kind)
    args.destination.write_text(json.dumps(keys,indent=2)+"\n")
    print(len(keys),"published object keys")
