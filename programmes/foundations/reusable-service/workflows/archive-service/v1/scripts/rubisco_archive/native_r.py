# SPDX-License-Identifier: CC-BY-4.0
"""Run native R without modifying host R libraries or user profiles."""
import os
from pathlib import Path
import subprocess


def run_r(runtime, script, args, cwd):
    runtime=Path(runtime).resolve()
    root=runtime/"root"
    home=root/"usr/lib/R"
    env=dict(os.environ,R_HOME=str(home),R_LIBS=f"{runtime}/Rlib:{root}/usr/lib/R/site-library",
             R_SHARE_DIR=str(root/"usr/share/R/share"),R_INCLUDE_DIR=str(root/"usr/share/R/include"),
             R_DOC_DIR=str(root/"usr/share/R/doc"),LC_ALL="C.UTF-8",TZ="UTC",TMPDIR=str(cwd),
             LD_LIBRARY_PATH=f"{home}/lib:{root}/usr/lib/x86_64-linux-gnu",OPENBLAS_NUM_THREADS="1")
    cmd=[str(home/"bin/R"),"--vanilla","--slave","-f",str(script.resolve()),"--args",*map(str,args)]
    result=subprocess.run(cmd,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors="replace")[-12000:])
    return result.stdout
