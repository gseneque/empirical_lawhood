# SPDX-License-Identifier: MPL-2.0
"""Check assay provenance and recompute the two observation rules from the archived inputs."""

import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
TABLES = HERE.parents[1] / "tables"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
ERROR = 0.001


def sheet_rows(path, member):
    """Map native spreadsheet cell references to their stored text or numeric value."""
    with ZipFile(path) as book:
        strings = []
        if "xl/sharedStrings.xml" in book.namelist():
            shared = ET.fromstring(book.read("xl/sharedStrings.xml"))
            strings = ["".join(t.text or "" for t in s.findall(".//m:t", NS)) for s in shared]
        sheet = ET.fromstring(book.read("xl/worksheets/" + member))
    rows = {}
    for row in sheet.findall(".//m:sheetData/m:row", NS):
        values = {}
        for cell in row.findall("m:c", NS):
            value = cell.findtext("m:v", namespaces=NS)
            if cell.attrib.get("t") == "s" and value is not None:
                value = strings[int(value)]
            if cell.attrib.get("t") == "inlineStr":
                value = "".join(t.text or "" for t in cell.findall(".//m:t", NS))
            if value is not None:
                col = cell.attrib["r"].rstrip("0123456789")
                values[col] = value
        rows[int(row.attrib["r"])] = values
    return rows


def assays():
    screen = sheet_rows(HERE / "davidi-ev1.xlsx", "sheet2.xml")
    later = sheet_rows(HERE / "pnas.2501433122.sd03.xlsx", "sheet1.xml")[18]
    raw = sheet_rows(HERE / "pnas.2501433122.sd02.xlsx", "sheet1.xml")
    seq = screen[93]["F"]
    uc1 = json.loads((HERE / "UC1-RBC_30.json").read_text())
    assert len(seq) == 459 and seq == later["F"]
    assert hashlib.sha256(seq.encode()).hexdigest() == uc1["protein_sha256"]
    assert screen[93]["A"] == later["A"] == uc1["accession"]
    assert later["B"] == uc1["lab_id"] == "RBC_30"
    assert not {"I", "J", "K", "L"} & later.keys()
    assert all(r.get("A") != later["A"] and r.get("B") != later["B"] for r in raw.values())
    assert screen[93]["E"] == "yes" and float(screen[93]["C"]) == 1.7 and not screen[93].get("D")
    donor = sheet_rows(HERE / "davidi-ev1.xlsx", "sheet3.xml")[4]
    assert screen[7]["A"] == donor["I"] and float(screen[7]["C"]) == 11.3
    assert donor["A"] == "H. marinus" and donor["D"].startswith("15.6")
    table = ET.parse(HERE / "tsai-table.xml")
    rows = [[" ".join("".join(c.itertext()).split()) for c in tr.findall("td")]
            for tr in table.findall(".//table-wrap//tbody/tr")]
    corrected, = [r for r in rows if r and r[0] == "H. marinus"]
    assert corrected[1:5] == ["24.0 ± 0.8", "25.1 ± 0.6", "162 ± 16", "196 ± 11"]
    print("UC1, de Pins row 18 and Davidi row 93 share the 459-residue sequence. Warm screen 1.7 and 11.3 per second. Radiometric 15.6, corrected 24.0 and remeasured 25.1.")


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def thermal(row, temp):
    return math.exp(float(row["intercept"]) - float(row["enthalpy_kj_mol"]) / (0.00831 * (273.15 + temp)))


def flux(params, co2, oxygen):
    return params["kcat,C"] * (co2 - oxygen / (2 * params["SC/O"])) / (co2 + params["KC"] * (1 + oxygen / params["KO"]))


def predictions():
    coeffs = rows(HERE / "cold-parameter-crosswalk.csv")
    table = {r["identifier"]: r for r in rows(HERE / "rbcmodel.csv")}
    computed = []
    for obs in rows(TABLES / "rubisco.csv"):
        temp, co2, oxygen = (int(obs[k]) for k in ("temperature_c", "co2_uM", "oxygen_uM"))
        name = obs["donor"]
        def params(form, t):
            return {r["parameter"]: thermal(r, t) for r in coeffs if r["form"] == form}
        ii = params("II", temp)
        if name != "S3":
            ref = params("II", 25)
            for key, col in (("KO", "Ko_val"), ("SC/O", "S_val")):
                ii[key] = float(table[name][col]) * ii[key] / ref[key]
        iac = flux(params("IAc", temp), co2, oxygen)
        val = flux(ii, co2, oxygen)
        assert abs(val - float(obs["form_II"])) < 1e-12
        assert abs(iac - float(obs["form_IAc"])) < 1e-12
        for calibration, scale in (("frozen", 1), ("one-factor sensitivity", 24.0 / 15.6)):
            # Preserve all digits of the archived rate operands in the sensitivity.
            rate = float(obs["form_II"]) * scale
            fixed = float(obs["form_IAc"])
            computed.append(dict(calibration=calibration, donor=name, co2_uM=co2, oxygen_uM=oxygen,
                                 II=rate, IAc=fixed, II_minus_IAc=rate-fixed))
    return computed


def main():
    assays()
    cases = predictions()
    assert len(cases) == 28
    target = [r for r in cases if r["co2_uM"] == 5]
    proxy = [r for r in cases if r["co2_uM"] == 10]
    for calibration in ("frozen", "one-factor sensitivity"):
        t = {r["donor"]: r for r in target if r["calibration"] == calibration}
        p = {r["donor"]: r for r in proxy if r["calibration"] == calibration}
        assert len(t) == len(p) == 7
        safe = all(abs(r["II_minus_IAc"]) > 2 * ERROR and
                   (r["II_minus_IAc"] > 0) == (t[k]["II_minus_IAc"] > 0) for k, r in p.items())
        assert safe == (calibration == "frozen")
        print(calibration, "minimum absolute target/proxy margins",
              min(abs(r["II_minus_IAc"]) for r in t.values()), min(abs(r["II_minus_IAc"]) for r in p.values()))
    lo = max(r["II"] for r in target if r["II_minus_IAc"] < 0)
    hi = min(r["II"] for r in target if r["II_minus_IAc"] > 0)
    assert hi - lo > 2 * ERROR
    assert all(abs(r["II_minus_IAc"] - 0.010) > 2 * ERROR for r in proxy if r["calibration"] == "frozen")
    print("Across both calibrations, target form-II rate gap", hi-lo)
    if len(sys.argv) > 1:
        with Path(sys.argv[1]).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(cases[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(cases)


if __name__ == "__main__":
    main()

