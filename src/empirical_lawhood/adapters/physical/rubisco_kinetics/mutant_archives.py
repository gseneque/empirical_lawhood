# SPDX-License-Identifier: MPL-2.0
"""Byte-bound projections of the Young, McDonald and Hoffmann deposits."""

import csv
from decimal import Decimal
from hashlib import sha1, sha256
from io import BytesIO, StringIO
import json
import math
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np

from .genbank import _translate_complete_cds
from .mcdonald2026 import decode_mcdonald2026

YOUNG = "77e277116975a59edc1517fba84cd82177a6c480cbafd41123ac6d46028f83a7"
ROUNDS = "2509404b378b4a90dcd06c9b51eea9dba39a250e3fc0ce890d57aec0cc9df2bd"
GALL = "3c4a2db009c586a0b878b5be18b321a021f62baa945710a7a1baec74bc4ffbd0"
FOCAL = (
    "I251L",
    "T391C",
    "T391I",
    "T391V",
    "A438R",
    "I465V",
    "N468D",
    "N468Q",
    "A470R",
)
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def pinned(raw, sha):
    if sha256(raw).hexdigest() != sha:
        raise PermissionError(f"original source differs from {sha}")
    return raw


def member(archive, suffix):
    paths = [p for p in archive.namelist() if p.endswith(suffix)]
    if len(paths) != 1:
        raise ValueError(f"missing or ambiguous archive member {suffix}")
    return archive.read(paths[0])


def young(raw):
    archive = ZipFile(BytesIO(pinned(raw, YOUNG)))
    prefix = "/code/AI_CHEM_code/"

    def records(name):
        return list(
            csv.DictReader(StringIO(member(archive, prefix + name).decode("utf-8-sig")))
        )

    roster = records("rubisco_datasets_embed_input.csv")
    merged = records("rubisco_datasets_merged.csv")
    by_id = {r["variant_id"]: r for r in merged}
    if (
        len(by_id) != len(merged)
        or len({r["variant_id"] for r in roster}) != len(roster)
        or set(by_id) != {r["variant_id"] for r in roster}
    ):
        raise ValueError("nonunique or incomplete Young join")
    # The top-level results release and the code-side directory contain different simulations.
    base = archive.namelist()[0] + "results/results_active_learning_pubready/"
    curves = list(
        csv.DictReader(
            StringIO(
                pinned(
                    archive.read(base + "active_learning_rounds.csv"), ROUNDS
                ).decode()
            )
        )
    )
    config = json.loads(archive.read(base + "config.json"))
    threshold = json.loads(archive.read(base + "hoff_constraint_threshold.json"))
    pools = {"DMS": [], "HOFF": []}
    excluded = []
    for row in roster:
        v = row["variant_id"]
        r = by_id[v]
        if not all(row[k] == r[k] for k in row):
            raise ValueError(
                "candidate sequence or metadata differs between archived inputs"
            )
        pool = r["dataset_id"]
        if pool == "DAVIDI" or r["has_stop"].lower() == "true":
            excluded.append([v, "outside study" if pool == "DAVIDI" else "stop"])
            continue
        y = r["dms_enrichment_mean"] if pool == "DMS" else r["hoff_delta_O2_minus_N2"]
        z = r["hoff_fitness_N2"] if pool == "HOFF" else None
        if not np.isfinite(float(y)) or (z is not None and not np.isfinite(float(z))):
            raise ValueError("unexpected missing objective in declared census")
        pools[pool].append(
            {
                "id": v,
                "sequence": r["aa_sequence"],
                "positions": r["mut_positions"],
                "site": r["position_external"],
                "edit_count": int(r["n_mut"]),
                "y": y,
                "n2": z,
                "quality": {
                    k: r[k]
                    for k in r
                    if k.startswith(("hoff_n_barcodes", "hoff_lfcSE"))
                },
            }
        )
    if (len(curves), len(pools["DMS"]), len(pools["HOFF"]), len(excluded)) != (
        2578,
        8628,
        14331,
        177,
    ):
        raise ValueError("Young roster census differs")
    return pools, curves, config, threshold, excluded


def sheet(raw, number):
    """Keep native string, formula and cached token, including a missing value."""
    archive = ZipFile(BytesIO(raw))
    strings = (
        [
            "".join(t.text or "" for t in item.iter(NS + "t"))
            for item in ET.fromstring(archive.read("xl/sharedStrings.xml"))
        ]
        if "xl/sharedStrings.xml" in archive.namelist()
        else []
    )
    rows = {}
    for row in ET.fromstring(archive.read(f"xl/worksheets/sheet{number}.xml")).iter(
        NS + "row"
    ):
        cells = {}
        for c in row.findall(NS + "c"):
            token = c.findtext(NS + "v")
            text = (
                strings[int(token)]
                if c.get("t") == "s" and token is not None
                else token
            )
            cells[re.match("[A-Z]+", c.get("r")).group()] = {
                "address": c.get("r"),
                "token": text,
                "v": token,
                "formula": c.findtext(NS + "f"),
            }
        rows[int(row.get("r"))] = cells
    return rows


def value(row, col):
    return (row.get(col, {}).get("token") or "").strip()


def workbook(outer, inner):
    return ZipFile(BytesIO(member(ZipFile(BytesIO(outer)), inner)))


def tobacco(original):
    archive = workbook(
        (original / "PMC13644767-supplements.zip").read_bytes(),
        "tables_s1_s4_s5_and_s8.zip",
    )
    raw = {i: member(archive, f"table_s{i}.xlsx") for i in (1, 4, 5, 8)}
    pinned(raw[1], "01c58e35fa43a8cc1a363d58ca4e4c5e3ff2c262c5c4f3b10002ceb3c869ff26")
    panel = decode_mcdonald2026(
        (original / "PMC13644767-sealed.xml").read_bytes(), raw[4], raw[5], raw[8]
    )
    contexts = {}
    for name in (
        "NtRbcL",
        *("NtRbcL " + e for e in (*FOCAL, "A369V")),
        "N. tabacum leaf",
    ):
        case = panel.context(name)
        qs = [case.quantity(key) for key in ("KCAT_C", "SPECIFICITY_CO")]
        contexts[name.removeprefix("NtRbcL ")] = [
            {
                "value": None if q.mean is None else str(q.mean),
                "sd": None if q.sd is None else str(q.sd),
                "n": q.measurement_count,
                "cell": None if q.mean_cell is None else q.mean_cell.address,
                "token": None if q.mean_cell is None else q.mean_cell.token,
                "raw": [v.to_document() for v in q.raw_values],
            }
            for q in qs
        ]
    author = ZipFile(original / "mcdonald-author.zip")
    figure = list(
        csv.reader(
            StringIO(member(author, "/figures/enrichment.csv").decode("utf-8-sig"))
        )
    )
    plotted = {r[1]: r[2] for r in figure[2:] if len(r) >= 3 and r[2].strip()}
    like = {
        value(r, "A"): value(r, "B")
        for r in sheet(raw[1], 3).values()
        if re.fullmatch(r"[A-Z]\d+[A-Z]", value(r, "A"))
    }
    conservation = {
        value(r, "A"): value(r, "C")
        for r in sheet(raw[1], 5).values()
        if value(r, "A").isdigit()
    }
    screen, excluded = {}, []
    for ix, r in sheet(raw[5], 1).items():
        edit = value(r, "A")
        if not re.fullmatch(r"[A-Z]\d+[A-Z]", edit):
            if edit:
                excluded.append(
                    {
                        "row": ix,
                        "edit": edit,
                        "reason": "other S5 annotation or WT marker",
                    }
                )
            continue
        site = edit[1:-1]
        selected = [Decimal(value(r, col) or "0") for col in "DEFG"]
        start = Decimal(value(r, "C") or "0")
        enrichment = None
        if start > 0 and sum(selected) > 0 and edit in plotted:
            reconstructed = math.log10(float(sum(selected) / (4 * start)))
            discrepancy = abs(reconstructed - float(plotted[edit]))
            if discrepancy <= 2e-6:
                enrichment = float(plotted[edit])
            else:
                excluded.append(
                    {
                        "row": ix,
                        "edit": edit,
                        "reason": "figure and S5 frequency reconstruction disagree",
                        "figure": plotted[edit],
                        "reconstructed": reconstructed,
                    }
                )
        elif edit:
            excluded.append(
                {
                    "row": ix,
                    "edit": edit,
                    "reason": "no verified finite figure enrichment",
                }
            )
        features = (
            [like[edit], conservation[site]]
            if edit in like and site in conservation
            else None
        )
        screen[edit] = {
            "site": int(site),
            "features": features,
            "enrichment": enrichment,
            "s5_row": ix,
            "figure_token": plotted.get(edit),
            "S5_tokens": {c: value(r, c) for c in "BCDEFGHIJK"},
        }
    return {
        "parent": "NtRbcL",
        "contexts": contexts,
        "screen": screen,
        "excluded": excluded,
        "native_panel": panel.fingerprint(),
        "material": "S8 recombinant A369 LSU 477 aa + cognate SSU 123 aa; 25 C",
        "source_discrepancy": "Some printed H-K ratios differ from D-G frequencies. Matched Fig 3C log10(mean D:G / C) uses four selections.",
        "limits": list(panel.limits) if hasattr(panel, "limits") else [],
    }


def gallionella(original):
    outer = workbook(
        (original / "PMC13544237-supplements.zip").read_bytes(),
        "data_files_s1_and_s2.zip",
    )
    raw = pinned(member(outer, "aee9222_data_file_s1.xlsx"), GALL)
    data = sheet(raw, 2)
    cases = {}
    for mean, name, first in (
        (31, "Ad1", 5),
        (32, "C6", 9),
        (33, "base", 13),
        (34, "WT", 17),
    ):
        cases[name] = []
        for col in ("F", "B"):
            entry = data[mean][col]
            tokens = [value(data[j], col) for j in range(first, first + 4)]
            vals = [Decimal(t) for t in tokens if t]
            if not re.fullmatch(
                r"(?:_xlfn\.)?AVERAGE\("
                + col
                + str(first)
                + ":"
                + col
                + str(first + 3)
                + r"\)",
                entry["formula"] or "",
                re.I,
            ) or abs(sum(vals) / len(vals) - Decimal(entry["token"])) > Decimal(
                "1e-12"
            ):
                raise ValueError(f"Fig. 4 formula or cache differs: {entry}")
            retained = [float(t) for j, t in enumerate(tokens, first) if t and j != 15]
            cases[name].append(
                {
                    "value": entry["token"],
                    "cell": entry["address"],
                    "formula": entry["formula"],
                    "tokens": tokens,
                    "n": len(vals),
                    "sd": float(np.std([float(v) for v in vals], ddof=1)),
                    "omit_row_15": float(np.mean(retained)),
                }
            )
    if [value(data[i], "B") for i in (8, 12, 16)] != ["", "", ""] or not value(
        data[15], "K"
    ):
        raise ValueError("missing cells or row-15 note changed")
    core = "".join((original / "gall-core.fa").read_text().splitlines()[1:])
    plasmid = (original / "gall-plasmid.gb").read_bytes()
    insert = (original / "gall-insert.fa").read_bytes()
    for payload, git_hash in (
        (plasmid, "190e4347310bc8ae8edc76cc2cc5f3a20c0cdb8f"),
        (insert, "a16beeeeff59b7e6c9239d6ba8f692264c505b0e"),
    ):
        if sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest() != git_hash:
            raise PermissionError("pinned Gallionella construct differs")
    gb = plasmid.decode()
    dna = "".join(re.findall("[acgt]+", gb.split("ORIGIN")[-1])).upper()
    plasmid_protein = _translate_complete_cds(dna[2792:4247])
    target = list(core)
    mutations = ["S162P", "G422R"]
    for edit in mutations:
        i = int(edit[1:-1]) - 1
        if target[i] != edit[0]:
            raise ValueError("base mutation disagrees with accession")
        target[i] = edit[-1]
    base = "".join(target)
    additions = ["H127V", "K247A", "H251A", "Q392E", "S432T"]
    material = {}
    for name, alleles in (
        ("base", []),
        ("C6", [*additions, "M140A"]),
        ("Ad1", [*additions, "W114I"]),
    ):
        seq = list(base)
        for edit in alleles:
            i = int(edit[1:-1]) - 1
            if seq[i] != edit[0]:
                raise ValueError("Fig. 4 core recipe disagrees with base")
            seq[i] = edit[-1]
        material[name] = {
            "edits_on_base": alleles,
            "core_sha256": sha256("".join(seq).encode()).hexdigest(),
        }
    diff = [
        f"{a}{i}{b}"
        for i, (a, b) in enumerate(
            zip(base[1:], plasmid_protein[-469:], strict=True), 2
        )
        if a != b
    ]
    if len(core) != 470 or len(plasmid_protein) != 484 or diff != ["F90A"]:
        raise ValueError(f"plasmid and stated base discrepancy differs: {diff}")
    insert_dna = "".join(insert.decode().splitlines()[1:])
    offset = insert_dna.index(dna[2792:2807])
    tagged = _translate_complete_cds(insert_dna[offset : offset + 1455])
    if (
        len(tagged) != 484
        or tagged[-469:] != base[1:]
        or tagged[:15] != plasmid_protein[:15]
    ):
        raise ValueError(
            "author target translation differs from the declared tagged base"
        )
    library = sheet(raw, 1)
    hits = {}
    for j, row in library.items():
        ed = frozenset(re.findall(r"[A-Z]\d+[A-Z]", value(row, "A")))
        for name in ("C6", "Ad1"):
            if ed == frozenset(material[name]["edits_on_base"]):
                hits[name] = {"row": j, "source": row}
    from empirical_lawhood.domains.rubisco.mutant_comparisons.kinetics import (
        growth_transfer_requirements,
    )

    development = gws_development(original)
    missing = growth_transfer_requirements(
        False, set(hits) == {"C6", "Ad1"}, development["growth_pairs"] > 0
    )
    return {
        "contexts": cases,
        "missing_transfer_requirements": missing,
        "tagged_target_sha256": sha256(tagged.encode()).hexdigest(),
        "plasmid_protein_sha256": sha256(plasmid_protein.encode()).hexdigest(),
        "gws_development": development,
        "base_edits": mutations,
        "core": material,
        "plasmid_extra": diff,
        "library_named_rows": hits,
        "row15_note": value(data[15], "K"),
        "unit": "25 C, pH 8.1; turnover s^-1; specificity mol/mol",
        "transfer": "Missing " + ", ".join(missing) + ".",
        "growth_material": "Tagged library, F90A and G442R/G422R source conflict; joint C6/Ad1 holdout",
    }


def gws_development(original):
    """Audit the previous Form II panel as a potential source of paired growth and kinetics."""
    raw = pinned(
        (original / "GWS1B-S3.xlsx").read_bytes(),
        "1fbb073dbcc50e96d40677e0d38a817944a3cc1d859fdd38d9dc8c6c8f5e3f98",
    )
    table = sheet(raw, 2)
    contexts = {
        value(table[i], "A"): {col: table[i][col] for col in ("F", "J")}
        for i in range(3, 11)
    }
    inventory = [
        s.attrib["name"]
        for s in ET.fromstring(ZipFile(BytesIO(raw)).read("xl/workbook.xml")).iter(
            NS + "sheet"
        )
    ]
    ref = pinned(
        (original / "GWS1B-5C2G.fa").read_bytes(),
        "01cfe10dd482c91a47f5b948d7b0db5d60a981accd15451a764b8dc3e19a9b8b",
    )
    protein = "".join(ref.decode().splitlines()[1:])
    tag, core = protein[:20], protein[20:]
    article = " ".join(
        "".join(ET.parse(original / "GWS1B.xml").getroot().itertext()).split()
    )
    if (
        len(core) != 459
        or tag != "MGSSHHHHHHSSGLVPRGSH"
        or "C-terminal polyhistidine-tagged GWS1B" not in article
    ):
        raise ValueError("GWS1B structural reference or assay preparation changed")
    for key in contexts:
        for residue, site, _ in re.findall(
            r"([A-Z])(\d+)([A-Z])", key.removeprefix("GWS1B")
        ):
            if core[int(site) - 1] != residue:
                raise ValueError("GWS1B substitution differs from the structural core")
    return {
        "structural_reference": "5C2G, N-terminal His6 fusion",
        "structural_fasta_url": "https://www.rcsb.org/fasta/entry/5C2G/display",
        "structural_fasta_sha256": sha256(ref).hexdigest(),
        "core_length": len(core),
        "core_sha256": sha256(core.encode()).hexdigest(),
        "assay_context": "GWS1B hexamer, C-terminal polyhistidine-tag for this kinetic series; exact assayed plasmid not reconstructed.",
        "sheets": inventory,
        "kinetics": contexts,
        "complete_mutants": sum(
            key != "GWS1B" and row["F"]["token"] != "nm"
            for key, row in contexts.items()
        ),
        "missing_specificity": "GWS1B-TM",
        "growth_pairs": 0,
        "reason": "The two oxygen-condition sheets contain carboxylation rates. The 2025 kinetic mutants have no matched pair of 2026 continuous-light O2 and N2 fitness observations.",
    }
