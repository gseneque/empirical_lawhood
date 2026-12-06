# SPDX-License-Identifier: MPL-2.0
"""Read Harrison S3–S6 directly from Word table and equation text in the original DOCX."""
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PARAMETERS = ("kcat,C", "KC", "KO", "SC/O")
FORMS = ("IAq", "IAc", "II")


def read_parameters(data):
    with ZipFile(BytesIO(data)) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
    tables = []
    for table in document.iter(W + "tbl"):
        tables.append([[("".join(node.text or "" for node in cell.iter()
                                  if node.tag.rsplit("}", 1)[-1] == "t")).strip()
                        for cell in row.findall(W + "tc")] for row in table.findall(W + "tr")])
    s3, s4, s5, s6 = tables[4:8]
    if s3[0] != ["Parameter", "RbcIAq", "RbcIAc", "RbcII"] or s6[0] != ["Model", "Gross", "Canonical tradeoff"]:
        raise ValueError("Original supplement table assignment changed")
    if [row[0] for row in s3[1:]] != list(PARAMETERS) or [row[0] for row in s5[2:]] != list(PARAMETERS):
        raise ValueError("Parameter roster changed")
    parsed, crosswalk = {}, []
    for i, form in enumerate(FORMS):
        coefficients = []
        for j, param in enumerate(PARAMETERS):
            expression = s3[j + 1][i + 1]
            match = re.fullmatch(r"e(-?[\d.]+)([-+])([\d.]+)\.00831\*T", expression)
            if not match:
                raise ValueError(f"Unsupported S3 equation: {expression}")
            a, sign, h = match.groups()
            h = float(h) * (1 if sign == "-" else -1)
            coefficients.append((float(a), h))
            val, temp, ref = s5[j + 2][1 + 3*i:4 + 3*i]
            # Footnote 1 is a superscript attached to 1.375 and 2.980.
            numeric = val.split(" @")[0]
            if j == 0 and form in ("IAq", "IAc"):
                numeric = numeric.removesuffix("1")
            slope_row = s4[j + 2]
            si = 1 if i < 2 else (4 if len(slope_row) == 6 else 3)
            if float(slope_row[si]) != h:
                raise ValueError(f"S3/S4 enthalpy disagreement in {form} {param}")
            crosswalk.append(dict(form=form, parameter=param, s3_expression=expression,
                                  intercept=float(a), enthalpy_kj_mol=h, s4_source=slope_row[si+1],
                                  s5_value=float(numeric), reference_c=float(temp), s5_reference=ref,
                                  s5_note={"(28)2":"T. denitrificans", "(28)3":"mean of other form IA species",
                                           "(28)4":"species-weighted Form II mean"}.get(ref, "study measurement"),
                                  source_cell=f"S3 row {j+2} col {i+2}; S4 row {j+3}; S5 row {j+3} cols {2+3*i}–{4+3*i}"))
        parsed[form] = tuple(coefficients)
    return parsed, crosswalk
