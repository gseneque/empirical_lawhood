# SPDX-License-Identifier: CC-BY-4.0
"""Create a self-contained, content-named source checkout on the EL disk for native workers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from run_archive_crank import CONFIG, DOMAINS, HERE, PROJECT, check_volume, implementation, load_config
from archive_crank.common import encoded, fingerprint, digest

RECORDS=tuple("src/empirical_lawhood/domains/"+d+"/archive_investigations/records.py"
              for d in ("rubisco","materials/superconductivity"))


def git(root,*args,env=None):
    return subprocess.check_output(["git",*args],cwd=root,env=env,text=True).strip()


def main():
    root=Path("/media/chevre/EL/empirical-lawhood")
    check_volume(root/"artifacts/rubisco-portfolio",load_config("rubisco")[0]["volume_uuid"])
    base=git(PROJECT,"rev-parse","HEAD")
    files={}
    for domain in DOMAINS:files.update(implementation(domain))
    files.update({str(p.relative_to(PROJECT)):digest(p) for p in (*sorted(CONFIG.glob("*-crank-*.json")),Path(__file__).resolve())})
    # Only the two new native question registrations may change the admitted code selection.
    # All other tracked scientific dependencies must match the base tree byte for byte.
    plan_prefix="docs/plans/"
    for name,sha in files.items():
        if name.startswith(plan_prefix) or name in RECORDS:continue
        tracked=git(PROJECT,"rev-parse",base+":"+name)
        if git(PROJECT,"hash-object",name)!=tracked:raise ValueError("Additional tracked dependency changed: "+name)
    key=fingerprint(dict(base=base,files=files))
    parent=root/"scratch/archive-crank-sources";parent.mkdir(parents=True,exist_ok=True)
    dest=parent/key
    if not dest.exists():
        with TemporaryDirectory(dir=parent) as tmp:
            tree=Path(tmp)/"checkout";tree.mkdir()
            git(tree,"init","-q")
            git(tree,"-c","protocol.file.allow=always","fetch","--quiet","--depth=1","--no-tags",PROJECT.as_uri(),base)
            git(tree,"checkout","-q","--detach","FETCH_HEAD")
            for name,sha in files.items():
                if name in RECORDS or name.startswith(plan_prefix):
                    out=tree/name;out.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(PROJECT/name,out)
                if digest(tree/name)!=sha:raise ValueError("Staged source changed: "+name)
            git(tree,"add","--",*RECORDS)
            if git(tree,"diff","--cached","--name-only"):
                date=git(tree,"show","-s","--format=%aI",base)
                env=dict(os.environ,GIT_AUTHOR_DATE=date,GIT_COMMITTER_DATE=date)
                git(tree,"-c","user.name=EL archive execution","-c","user.email=archive@localhost",
                    "-c","commit.gpgsign=false","commit","-qm","Register the frozen Rubisco and materials archive questions",env=env)
            if git(tree,"status","--porcelain"):raise ValueError("Execution source snapshot is dirty")
            (tree/".git/archive-crank-selection.json").write_bytes(encoded(dict(base=base,files=files,key=key,commit=git(tree,"rev-parse","HEAD"))))
            try:tree.rename(dest)
            except OSError:
                if not dest.exists():raise
    receipt=json.loads((dest/".git/archive-crank-selection.json").read_bytes())
    if receipt["key"]!=key or receipt["commit"]!=git(dest,"rev-parse","HEAD") or git(dest,"status","--porcelain"):
        raise ValueError("Existing source checkout no longer matches")
    if any(digest(dest/n)!=v for n,v in files.items()):raise ValueError("Existing source bytes changed")
    print(dest,flush=True)
    if len(sys.argv)>1:
        if sys.argv[1] not in ("ready","prepare","execute","verify"):raise SystemExit("Choose ready, prepare, execute or verify")
        driver=dest/HERE.relative_to(PROJECT)/"run_archive_crank.py"
        env=dict(os.environ,PYTHONPATH=str(dest/"src"),OPENBLAS_NUM_THREADS="1")
        os.execve(sys.executable,[sys.executable,str(driver),*sys.argv[1:]],env)


if __name__=="__main__":main()
