# SPDX-License-Identifier: CC-BY-4.0
"""Rebuild the source patch and test historical substitutions in the paper's receiving model."""
import csv
from dataclasses import replace
from decimal import Decimal
import difflib
import io
import json
from math import isclose
from pathlib import Path
from xml.etree import ElementTree as ET

from empirical_lawhood.adapters.physical.rubisco_kinetics.harrison_tables import read_parameters
from empirical_lawhood.domains.rubisco.archive_investigations.cold_fixation import (
    comparison, enthalpy_at_equality, temperature_kinetics,
)

from .files import digest, source_fact, write_bytes, write_csv, write_json

CO2 = (5, 10, 20, 40, 80, 100, 200, 500, 1000)
O2 = (0, 100, 250, 500, 1000, 2000, 4000)


def correction(source, register, output):
    overlay = json.loads((register/"rubisco-evidence/rbcmodel-nine-rows.json").read_bytes())
    path = source/"public-cache/rbcmodel.csv"
    if digest(path) != overlay["csv"]["sha256"]:
        raise ValueError("Release CSV mismatch")
    source_bytes = path.read_bytes()
    text = source_bytes.decode("utf-8")
    lines = text.splitlines(keepends=True)
    journal = ET.parse(source/"public-cache/tsai-table.xml")
    table, = [t for t in journal.findall(".//table-wrap") if t.findtext("label","").rstrip(".")=="Table 1"]
    by_organism = {}
    for tr in table.findall(".//tbody/tr"):
        cells = [" ".join("".join(td.itertext()).split()) for td in tr.findall("td")]
        by_organism[cells[0]] = cells
    selected = {e["identifier"]:e for e in overlay["rows"]}
    reader = csv.reader(io.StringIO(text,newline=""))
    header = next(reader)
    corrected = lines[:reader.line_num]
    edits = []
    for before in reader:
        start = len(corrected)
        row = dict(zip(header,before,strict=True))
        entry = selected.get(row["identifier"])
        if entry is None:
            corrected.extend(lines[start:reader.line_num])
            continue
        source_row = by_organism[entry["organism_in_table"]]
        rate, affinity, efficiency = [source_row[i].split("±")[0].strip() for i in (1,3,5)]
        if (Decimal(rate) != Decimal(row["kcat_val"]) or row["Ko_val"]
                or Decimal(row["S_val"]) != entry["csv_S_val"] or Decimal(affinity) != entry["table_Kc"]):
            raise ValueError(row["identifier"])
        edits.append(dict(identifier=row["identifier"], native_organism=entry["organism_in_table"],
                          old_Kc_uM=row["Kc_val"], corrected_Kc_uM=affinity, old_specificity=row["S_val"],
                          corrected_specificity="", measured_efficiency_s_inv_mM_inv=efficiency,
                          table_source="Tsai corrected Table 1, Davidi corrected columns 2, 4, 6",
                          assay_specificity="unreported in this table", original_Ko_uM=row["Ko_val"]))
        row.update(Kc_val=affinity,S_val="")
        new_line = io.StringIO(newline="")
        csv.writer(new_line,lineterminator="\r\n" if lines[reader.line_num-1].endswith("\r\n") else "\n").writerow(row.values())
        if len(new_line.getvalue().splitlines(keepends=True)) != reader.line_num-start:
            raise ValueError("Target physical line count changed")
        corrected.extend(new_line.getvalue().splitlines(keepends=True))
    if len(edits)!=9 or sum(e["old_Kc_uM"]!=e["corrected_Kc_uM"] for e in edits)!=2:
        raise ValueError("Expected nine assigned source rows and two transpositions")
    changed = "".join(corrected).encode()
    newrows = list(csv.DictReader(io.StringIO(changed.decode())))
    oldrows = list(csv.DictReader(io.StringIO(text)))
    differences = [(a["identifier"],k) for a,b in zip(oldrows,newrows,strict=True) for k in header if a[k]!=b[k]]
    if len(differences)!=11 or len(newrows)!=1454 or len(header)!=30:
        raise ValueError("Unexpected repair extent")
    filename = "inst/extdata/Rubisco_kinetics_25C.csv"
    patch = "".join(difflib.unified_diff(lines,corrected,fromfile="a/"+filename,tofile="b/"+filename))
    write_csv(output/"curator-nine-rows.csv",edits)
    write_bytes(output/"rbcmodel-source.patch",patch.encode())
    write_bytes(output/"Rubisco_kinetics_25C.corrected.csv",changed)
    return oldrows, edits


def run(source, register, output):
    oldrows, edits = correction(source, register, output)
    supplement = source/"supplements/aem.00604-25-s0001.docx"
    if digest(supplement) != "806db42a11c7f9e0e272004f22b01796b91b9241691532bcdfa29e2da1c77b26":
        raise ValueError("S3–S6 release changed")
    coeff, crosswalk = read_parameters(supplement.read_bytes())
    params = ("kcat","kc","ko","specificity")
    for v in crosswalk:
        idx = ("kcat,C","KC","KO","SC/O").index(v["parameter"])
        calc = getattr(temperature_kinetics(coeff[v["form"]],v["reference_c"]),params[idx])
        v.update(s3_at_reference=calc, difference_from_s5_percent=100*(calc/v["s5_value"]-1))
        if not isclose(calc,v["s5_value"],rel_tol=.008):
            raise ValueError("Source coefficients do not reproduce native reference conditions within printing precision")
    write_csv(output/"cold-parameter-crosswalk.csv",crosswalk)
    # Every qualifying natural Form II 25 C row with both quantities, retaining shared-study identity.
    donors = [r for r in oldrows if r["form"]=="2" and r["mutant"]=="FALSE" and r["Ko_val"] and r["S_val"]
              and (r["Ko_T"] or r["temp"])=="25" and (r["S_T"] or r["temp"])=="25"]
    if not donors:
        raise ValueError("No fully measured donor parameters")
    rows, bounds = [], []
    for temp in (0,25):
        ia = temperature_kinetics(coeff["IAc"],temp)
        ii = temperature_kinetics(coeff["II"],temp)
        ii25 = temperature_kinetics(coeff["II"],25)
        substitutions = [("S3","published",ii)]
        for d in donors:
            ko = float(d["Ko_val"]) * ii.ko/ii25.ko
            spec = float(d["S_val"]) * ii.specificity/ii25.specificity
            substitutions.extend([(d["identifier"],"Ko-only",replace(ii,ko=ko)),
                                  (d["identifier"],"Ko-and-specificity-from-same-record",replace(ii,ko=ko,specificity=spec))])
        for co2 in CO2:
            for oxygen in O2:
                eq = ii.specificity_at_equality(co2,oxygen,ia.fixation(co2,oxygen,"canonical-net"))
                bounds.append(dict(temp_c=temp,co2_uM=co2,oxygen_uM=oxygen,
                                   equality_specificity_at_temperature=eq,
                                   equality_slope_kj_mol=enthalpy_at_equality(ii25.specificity,eq,temp)))
                for model in ("gross","canonical-net"):
                    iac = ia.fixation(co2,oxygen,model)
                    baseline = comparison(ii.fixation(co2,oxygen,model),iac)
                    for donor,selection,kin in substitutions:
                        rate = kin.fixation(co2,oxygen,model)
                        choice = comparison(rate,iac)
                        rows.append(dict(temperature_c=temp,co2_uM=co2,oxygen_uM=oxygen,model=model,
                                         donor=donor,substitution=selection,form_II=rate,form_IAc=iac,
                                         difference_C_per_site_s=rate-iac,ordering=choice,published_ordering=baseline,
                                         changed=int(choice!=baseline)))
                    if oxygen==0 and not isclose(ia.fixation(co2,oxygen,"gross"),iac):
                        raise ValueError("Zero-oxygen control failed")
                    if model=="gross" and not isclose(replace(ii,specificity=2).fixation(co2,oxygen,model),
                                                      ii.fixation(co2,oxygen,model)):
                        raise ValueError("Gross fixation depends on specificity")
    write_csv(output/"form-ordering.csv",rows)
    write_csv(output/"form-ordering-boundaries.csv",bounds)
    main = [r for r in rows if r["substitution"]=="published"]
    totals = []
    for temp in (0,25):
        for model in ("gross","canonical-net"):
            subset=[r for r in main if (r["temperature_c"],r["model"])==(temp,model)]
            totals.append(dict(temp=temp,model=model,assigned=len(subset),II=sum(r["ordering"]=="II" for r in subset),
                               IAc=sum(r["ordering"]=="IAc" for r in subset),
                               both_loss=sum(r["ordering"]=="both-lose-carbon" for r in subset),
                               min_difference=min(r["difference_C_per_site_s"] for r in subset),
                               max_difference=max(r["difference_C_per_site_s"] for r in subset)))
    if any(r["IAc"] or r["both_loss"] for r in totals if r["model"]=="gross"):
        raise ValueError("Fig. 3 gross sign control disagrees")
    if any(min(r["II"],r["IAc"],r["both_loss"])==0 for r in totals if r["model"]=="canonical-net"):
        raise ValueError("Fig. 3 net sign/grey-region control disagrees")
    summary=dict(source_rows=len(oldrows),corrected_specificities=len(edits),crossed_Kc=2,
                 changed_cells=11,model_grid=totals,donors=[r["identifier"] for r in donors],
                 donor_assignments=len(rows)-len(main),changed_orderings=sum(r["changed"] for r in rows),
                 sensitivity_unit="one grid coordinate and comparator; grid points are dependent",
                 sources=[source_fact(supplement,"Tables S3–S6"),source_fact(source/"articles/harrison-f3.jpg","Figure 3"),
                          source_fact(source/"public-cache/tsai-table.xml","corrected Table 1"),
                          source_fact(source/"public-cache/rbcmodel.csv","nine stable identifiers")])
    write_json(output/"historical-summary.json",summary)
    return summary


def native_rebuild(source,register,output,runtime,scratch):
    import subprocess
    import tarfile
    from PIL import Image
    from tempfile import TemporaryDirectory
    from .native_r import run_r
    release=source/"public-cache/rbcmodel_1.0.1.tar.gz"
    meta=json.loads((register/"rubisco-evidence/rbcmodel-nine-rows.json").read_bytes())
    if digest(release)!=meta["cran_release"]["tar_sha256"]:
        raise ValueError("Wrong upstream R package")
    output=output.resolve()
    with (output/"form-ordering.csv").open() as stream:
        published={(int(v["temperature_c"]),int(v["co2_uM"]),int(v["oxygen_uM"])):v
                   for v in csv.DictReader(stream) if v["substitution"]=="published" and v["model"]=="canonical-net"}
    checks=[]
    with Image.open(source/"articles/harrison-f3.jpg") as fig:
        for temp,base_y in ((0,292),(25,631)):
            for co2,oxygen in ((5,2000),(40,2000),(80,2000),(500,2000),(200,500)):
                pixel=(round(445+244*co2/1000),round(base_y-237*oxygen/4000))
                red,green,blue=fig.getpixel(pixel)
                grey=max(red,green,blue)-min(red,green,blue)<6 and 168<red<211
                row=published[temp,co2,oxygen]
                if grey!=(row["ordering"]=="both-lose-carbon") or (
                        abs(float(row["difference_C_per_site_s"]))>.5 and not grey and red<=blue):
                    raise ValueError("Model fails the independent figure interior check")
                checks.append(dict(temperature=temp,co2=co2,oxygen=oxygen,x=pixel[0],y=pixel[1],
                                   red=red,green=green,blue=blue,ordering=row["ordering"],
                                   resolution="grey loss mask; sign where contrast exceeds 0.5 C/site/s"))
    write_csv(output/"figure-3-region-checks.csv",checks)
    assess=register.parent/"foundations-to-rubisco-matrix-analyses/evidence/public-oxygen-20261130/assess.json"
    controls=json.loads(assess.read_bytes())["value"]
    absolute=controls["cross_preparation_slope_with_measured_oxygen"]["decimal"]
    if not 12.60<float(absolute)<12.62:
        raise ValueError("Cross-preparation transfer control failed")
    write_json(output/"relative-absolute-transfer.json",dict(relative=controls["scores"],
        relative_mean_absolute_log_error=controls["mean_abs_log_error"]["decimal"],
        carrying_wt_error=controls["carry_parent_mean_abs_log_error"]["decimal"],
        cross_preparation_absolute_specificity=absolute,mixed_gas_observed="9.9",source=source_fact(assess,"WT and two matched mutations")))
    with TemporaryDirectory(dir=scratch) as tmp:
        root=Path(tmp)
        with tarfile.open(release) as tar:
            for member in tar:
                if not (member.isfile() or member.isdir()) or Path(member.name).is_absolute() or ".." in Path(member.name).parts:
                    raise ValueError("Invalid CRAN archive member")
                tar.extract(member,root)
        package=root/"rbcmodel"
        original=package/"inst/extdata/Rubisco_kinetics_25C.csv"
        original.write_bytes((source/"public-cache/rbcmodel.csv").read_bytes())
        subprocess.run(["git","apply","--check",str(output/"rbcmodel-source.patch")],cwd=package,check=True)
        subprocess.run(["git","apply",str(output/"rbcmodel-source.patch")],cwd=package,check=True)
        if original.read_bytes()!=(output/"Rubisco_kinetics_25C.corrected.csv").read_bytes():
            raise ValueError("Curator patch does not reproduce the verified corrected input")
        # readr 1.3 rejects two empty trailing arguments accepted by the authors' newer readr.
        author_script=register/"scripts/upstream/rbcmodel/data-raw/DATASET.R"
        script=author_script.read_text()
        if script.count(",\n)")!=2:
            raise ValueError("Unexpected upstream R script revision")
        compatible=script.replace(",\n)","\n)")
        (root/"DATASET.R").write_text(compatible)
        write_bytes(output/"readr-1.3-syntax.patch","".join(difflib.unified_diff(script.splitlines(True),
            compatible.splitlines(True),fromfile="upstream/DATASET.R",tofile="readr-1.3/DATASET.R")).encode())
        run_r(runtime,Path(__file__).with_name("rebuild_curator.R"),
              [package,root/"DATASET.R",output],root)
