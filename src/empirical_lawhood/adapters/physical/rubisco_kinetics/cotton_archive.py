# SPDX-License-Identifier: MPL-2.0
"""Read only the two specified cotton sheets and retain the literal cached cells and their formulas."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .workbook import NS, OFFICE_REL_NS

SHEETS={
    "temperature":("d9f7d184b952bc510340fc6ccd3f30461f7ee5458571b1617cfa02adff9bf630","Sheet 1",
       {"A":"Species nickname","B":"Temperature","C":"Biol Rep","D":"Tech Rep","E":"gm(bar-1)",
        "I":"Photo","J":"Cond","K":"Ci","N":"CTleaf","V":"CO2R","W":"CO2S","AC":"PARi","AE":"Press"}),
    "stress":("b5948d5aeffb5d67841d273c1d6e180800def396ace1c0a9fd7126977e8d3f41","Gas Exchange",
       {"A":"Plant ID","B":"Treatment ID","C":"Treatment","D":"Temp","E":"Water","F":"Species nickname (short)",
        "G":"Biol Rep","H":"Tech Rep","I":"Photo","J":"Cond","L":"Ci","O":"CTleaf","P":"Ci/Ca",
        "Q":"gm(mol m-2 s-1 bar-1)","R":"gm(mol m-2 s-1 Pa-1)"})}


@dataclass(frozen=True)
class CottonCell:
    coordinate: str
    value: str | None
    formula: str | None
    xml_value: str | None


def read_cotton_sheet(payload,cohort):
    digest,title,columns=SHEETS[cohort]
    if len(payload)>4*2**20 or sha256(payload).hexdigest()!=digest:
        raise ValueError("Unrecognised cotton deposit")
    with ZipFile(BytesIO(payload)) as z:
        names=z.namelist()
        if len(names)>160 or len(set(names))!=len(names):
            raise ValueError("Invalid original archive census")
        def xml(name):
            member=z.getinfo(name)
            if member.file_size>3*2**20:
                raise ValueError("Selected cotton XML exceeds its bounded source scope")
            return ET.fromstring(z.read(member))
        sheet,=(s for s in xml("xl/workbook.xml").iter(NS+"sheet") if s.get("name")==title)
        rels=list(xml("xl/_rels/workbook.xml.rels"))
        rel,=(r for r in rels if r.get("Id")==sheet.get(OFFICE_REL_NS+"id"))
        if rel.get("Target")!="worksheets/sheet1.xml" or rel.get("TargetMode","Internal")!="Internal":
            raise ValueError("Wrong selected original worksheet")
        shared=["".join(t.text or "" for t in si.iter(NS+"t")) for si in xml("xl/sharedStrings.xml")]
        result=[];header={}
        for r in xml("xl/"+rel.get("Target")).iter(NS+"row"):
            idx=int(r.get("r"))
            if idx<8:
                continue
            row={}
            for c in r.findall(NS+"c"):
                address=c.get("r")
                col=re.match("[A-Z]+",address).group()
                if col not in columns:
                    continue
                token=c.findtext(NS+"v")
                value=shared[int(token)] if c.get("t")=="s" and token is not None else token
                row[col]=CottonCell(address,value,c.findtext(NS+"f"),token)
            if idx==8:
                header={col:v.value for col,v in row.items()}
            elif row.get("A") and row["A"].value:
                result.append((idx,row))
        if header!=columns:
            raise ValueError("The selected native units or columns changed")
    return title,columns,result
