# SPDX-License-Identifier: CC-BY-4.0
"""Acquire the Ubuntu Focal R runtime and dependencies into an isolated research directory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import urllib.request
from urllib.parse import urlsplit


def download(package):
    url, name, size, digest = package
    path = args.scratch / "debs" / name
    if not path.exists():
        relative = urlsplit(url).path.split("/ubuntu/")[-1]
        mirrors = ("https://au.archive.ubuntu.com/ubuntu/", "https://mirrors.edge.kernel.org/ubuntu/",
                   "https://mirror.aarnet.edu.au/pub/ubuntu/archive/", "https://ubuntu.osuosl.org/ubuntu/")
        failures = []
        for base in mirrors:
            try:
                with urllib.request.urlopen(base + relative, timeout=25) as response:
                    data = response.read(size + 1)
                if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(f"Ubuntu package verification failed: {name}")
            except OSError as exc:
                failures.append(str(exc))
                continue
            break
        else:
            raise OSError(f"Failed to retrieve {name}: {failures}")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(name)
    return path


def main():
    root = args.scratch / "root"
    (args.scratch / "debs").mkdir(parents=True, exist_ok=True)
    root.mkdir(exist_ok=True)
    targets = ["r-base-core", "r-cran-minpack.lm", "r-cran-tidyr", "r-cran-ggplot2", "r-cran-mass"]
    if args.curator:
        targets.extend(["r-cran-readr", "r-cran-usethis"])
    if args.lock:
        packages=json.loads(args.lock.read_bytes())
    else:
        lines = subprocess.check_output(["apt-get", "-qq", "--print-uris", "--no-install-recommends",
                                         "install", *targets], text=True).splitlines()
        package_names = [shlex.split(line)[1].split("_")[0] for line in lines if line.startswith("'")]
        exact = subprocess.check_output(["apt-get", "--print-uris", "download", *package_names], text=True)
        packages = []
        for line in exact.splitlines():
            if line.startswith("'"):
                url, name, size, digest = shlex.split(line)
                if not digest.startswith("SHA256:"):
                    raise ValueError(name)
                packages.append((url.replace("http://", "https://", 1), name, int(size), digest[7:]))
    if not packages or any(Path(name).name!=name or not name.endswith(".deb") or len(digest)!=64
                           for url,name,size,digest in packages):
        raise ValueError("Invalid isolated R runtime lock")
    (args.scratch / "packages.json").write_text(json.dumps(packages, indent=2) + "\n")
    with ThreadPoolExecutor(max_workers=6) as executor:
        archives = list(executor.map(download, packages))
    for archive in archives:
        subprocess.run(["dpkg-deb", "-x", archive, root], check=True)
    rhome = root / "usr/lib/R"
    for link in (rhome / "etc").iterdir():
        if link.is_symlink():
            target = root / os.readlink(link).lstrip("/")
            if not target.exists() and link.name == "Renviron":
                target = rhome / "etc/Renviron.ucf"
            if target.exists():
                link.unlink()
                shutil.copyfile(target, link)
    script = rhome / "bin/R"
    text = script.read_text().replace("/usr/lib/R", str(rhome))
    for path in ("share", "include", "doc"):
        text = text.replace(f"/usr/share/R/{path}", str(root / "usr/share/R" / path))
    script.write_text(text)
    if args.plantecophys:
        src=args.plantecophys.resolve()
        if hashlib.sha256(src.read_bytes()).hexdigest()!=args.plantecophys_sha256:
            raise ValueError("plantecophys source does not match the supplied archive lock")
        lib=args.scratch.resolve()/"Rlib"
        lib.mkdir(exist_ok=True)
        env=dict(os.environ,R_HOME=str(rhome),R_LIBS=f"{lib}:{root}/usr/lib/R/site-library",
                 R_SHARE_DIR=str(root/"usr/share/R/share"),R_INCLUDE_DIR=str(root/"usr/share/R/include"),
                 R_DOC_DIR=str(root/"usr/share/R/doc"),LD_LIBRARY_PATH=f"{rhome}/lib:{root}/usr/lib/x86_64-linux-gnu",
                 TMPDIR=str(args.scratch.resolve()),TZ="UTC",LC_ALL="C.UTF-8")
        subprocess.run([script,"CMD","INSTALL","--no-multiarch","-l",lib,src],check=True,cwd=args.scratch,env=env)
    print(rhome, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--curator", action="store_true", help="Include the native R data-build dependencies")
    parser.add_argument("--lock",type=Path,help="Use exact versions, sizes and SHA-256 hashes recorded at execution")
    parser.add_argument("--plantecophys",type=Path,help="Install the pinned native Photosyn and fitaci R source archive")
    parser.add_argument("--plantecophys-sha256",help="Expected source digest for the native solver")
    args = parser.parse_args()
    args.scratch=args.scratch.resolve()
    main()
