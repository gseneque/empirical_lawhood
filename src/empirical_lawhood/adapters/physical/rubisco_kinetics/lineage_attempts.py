# SPDX-License-Identifier: MPL-2.0
"""Read both layers of the de Pins lab release using the enzyme and internal identifier."""
from collections import defaultdict
import re

from .workbook import decode_native_workbook

DE_PINS_DIGESTS={2:"c41fbc1716b82372b77924a606d87aa38e677aa58240c1877899e6b8aca731b7",
                 3:"6c78f62f0fb732883907b79676184d9c53744e0425983662563852cf088f20be"}


def source_rows(payload,number):
    sheet,=decode_native_workbook(payload,expected_sha256=DE_PINS_DIGESTS[number],
        selected_sheets=(f"Supplementary_Data_{number}",)).worksheets
    grouped=defaultdict(dict)
    for cell in sheet.cells:
        col,row=re.fullmatch(r"([A-Z]+)([0-9]+)",cell.address).groups()
        grouped[int(row)][col]=cell.token
    headers=grouped[3]
    result=[]
    for number,row in sorted(grouped.items()):
        if number<=3 or not row.get("A"):
            continue
        values={header:row.get(col) for col,header in headers.items() if header}
        values["source_row"]=number
        result.append(values)
    return result


def link_attempts(raw,corrected):
    keyed=lambda r:(r["identifier"],r["internal_id"])
    roster={keyed(row):row for row in corrected}
    if len(roster)!=len(corrected):
        raise ValueError("Repeated enzyme on the corrected roster")
    attempts=defaultdict(list)
    for r in raw:
        key=keyed(r)
        if key not in roster or not r["assay_name"]:
            raise ValueError("Raw reading has no unambiguous roster and assay join")
        attempts[key].append(r)
    return [(v,attempts[k]) for k,v in roster.items()]
