# SPDX-License-Identifier: CC-BY-4.0
"""Read individual original members from the versioned Materials Cloud AiiDA ZIP64 exports."""
import argparse
import binascii
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import re
import shutil
import sqlite3
import struct
import tempfile
import time
import zlib
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from acquire import ROOT, REV, hashes


RECORD = "0kqen-w8h90"


class ArchiveReader(io.RawIOBase):
    def __init__(self, kind):
        self.url = f"https://archive.materialscloud.org/records/{RECORD}/files/{kind}-screening.aiida"
        self.position = 0
        with self.request(0, 0) as response:
            interval = response.headers.get("Content-Range", "")
            match = re.fullmatch(r"bytes 0-0/(\d+)", interval)
            if response.status != 206 or not match:
                raise OSError(f"Remote archive did not honor range: {response.status} {interval}")
            self.size = int(match[1])
        self.cache = b""
        self.cache_start = 0

    def request(self, first, last):
        request = Request(f"{self.url}?download=1&el_range={first}-{last}",
                          headers={"Range": f"bytes={first}-{last}", "Accept-Encoding": "identity"})
        return urlopen(request, timeout=110)

    def seekable(self):
        return True

    def seek(self, position, whence=0):
        self.position = position + (0, self.position, self.size)[whence]
        return self.position

    def tell(self):
        return self.position

    def read(self, size=-1):
        if self.position >= self.size or size == 0:
            return b""
        start = self.position
        self.position = self.size if size < 0 else min(self.size, start + size)
        end = self.position
        if self.cache_start <= start and end <= self.cache_start + len(self.cache):
            return self.cache[start-self.cache_start:end-self.cache_start]
        # ZIP reads small local headers beside payloads. Cache contiguous content once.
        last = min(self.size, max(end, start + 2**19)) - 1
        with self.request(start, last) as response:
            if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{last}/{self.size}":
                raise OSError("Archive returned a different byte interval")
            self.cache = response.read()
        self.cache_start = start
        if len(self.cache) != last-start+1:
            raise OSError("Archive range truncated")
        return self.cache[:end-start]


def extract(archive, member, destination, content_hash=None):
    info = archive.getinfo(member)
    if not destination.exists():
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as out:
            tmp = Path(out.name)
            try:
                with archive.open(info) as src:
                    shutil.copyfileobj(src, out, length=4*2**20)
                out.flush()
                digest = hashes(tmp)
                if content_hash and digest["sha256"] != content_hash:
                    raise ValueError("AiiDA repository object differs from its key")
                os.replace(tmp, destination)
            finally:
                tmp.unlink(missing_ok=True)
    digest = hashes(destination)
    if digest["bytes"] != info.file_size or content_hash and digest["sha256"] != content_hash:
        raise ValueError("Cached member differs from archive inventory")
    return dict(member=member, crc32=f"{info.CRC:08x}", compressed=info.compress_size, **digest)


def repository_member(stream, info, folder):
    """The central directory fixes offset and CRC. One ranged GET contains the local header and data."""
    key = info.filename.removeprefix("repo/")
    dest = folder/key
    if not dest.exists():
        start = info.header_offset
        last = min(stream.size-1, start+info.compress_size+2047)
        for attempt in range(3):
            try:
                with stream.request(start,last) as response:
                    if response.headers.get("Content-Range") != f"bytes {start}-{last}/{stream.size}":
                        raise OSError("Wrong object interval")
                    raw = response.read()
                break
            except OSError:
                if attempt==2:
                    raise
                time.sleep(2**attempt)
        header = struct.unpack_from("<IHHHHHIIIHH",raw)
        pos = 30+header[-2]+header[-1]
        if header[0]!=0x04034b50 or raw[30:30+header[-2]].decode()!=info.filename:
            raise ValueError("Unexpected ZIP member header")
        packed = raw[pos:pos+info.compress_size]
        if len(packed)!=info.compress_size or header[3] not in (0,8):
            raise ValueError("Unsupported ZIP object")
        data = zlib.decompress(packed,-15) if header[3]==8 else packed
        if len(data)!=info.file_size or binascii.crc32(data)!=info.CRC:
            raise ValueError("ZIP member did not pass native length and CRC checks")
        import hashlib
        if hashlib.sha256(data).hexdigest()!=key:
            raise ValueError("Returned bytes differ from AiiDA repository identity")
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
            tmp.write(data)
        os.replace(tmp.name,dest)
    result=hashes(dest)
    if result["sha256"]!=key or result["bytes"]!=info.file_size:
        raise ValueError(f"Incorrect cached object {key}")
    return dict(member=info.filename,crc32=f"{info.CRC:08x}",compressed=info.compress_size,**result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("QE","EPW"))
    parser.add_argument("action", choices=("index","database","objects"))
    parser.add_argument("--object-list",type=Path)
    parser.add_argument("--root",type=Path,default=ROOT)
    args=parser.parse_args()
    source=args.root/"sources"/REV/("aiida-"+args.kind)
    source.mkdir(parents=True,exist_ok=True)
    with ArchiveReader(args.kind) as stream, ZipFile(stream) as archive:
        names=archive.namelist()
        members = {n:{"bytes":archive.getinfo(n).file_size,"compressed":archive.getinfo(n).compress_size,
                      "crc32":f"{archive.getinfo(n).CRC:08x}"} for n in names if not n.startswith("repo/")}
        print(args.kind,stream.size,len(names),str(members)[:650],flush=True)
        manifest=source/"archive.json"
        inventory=dict(record=RECORD, archive_bytes=stream.size, member_count=len(names), metadata_members=members)
        if manifest.exists() and json.loads(manifest.read_text()) != inventory:
            raise ValueError("Published archive inventory changed")
        manifest.write_text(json.dumps(inventory,sort_keys=True,indent=2)+"\n")
        if args.action=="database":
            results=[extract(archive,n,source/n) for n in ("metadata.json","db.sqlite3")]
            with sqlite3.connect(f"file:{source/'db.sqlite3'}?mode=ro",uri=True) as db:
                assert db.execute("pragma quick_check").fetchone()==("ok",)
            (source/"database-lock.json").write_text(json.dumps(results,sort_keys=True,indent=2)+"\n")
        elif args.action=="objects":
            ids=sorted(set(json.loads(args.object_list.read_text())))
            if any(not re.fullmatch("[a-f0-9]{64}", key) for key in ids):
                raise ValueError("Expected AiiDA SHA-256 repository keys")
            folder=source/"objects"
            folder.mkdir(exist_ok=True)
            path=source/"object-lock.json"
            locked={row["member"]:row for row in json.loads(path.read_text())} if path.exists() else {}
            with ThreadPoolExecutor(max_workers=4) as pool:
                for row in pool.map(lambda key:repository_member(stream,archive.getinfo("repo/"+key),folder),ids):
                    if row["member"] in locked and locked[row["member"]]!=row:
                        raise ValueError("A locked object changed")
                    locked[row["member"]]=row
            path.write_text(json.dumps([locked[k] for k in sorted(locked)],sort_keys=True,indent=2)+"\n")
            print(len(ids),"authenticated objects",flush=True)


if __name__=="__main__":
    main()
