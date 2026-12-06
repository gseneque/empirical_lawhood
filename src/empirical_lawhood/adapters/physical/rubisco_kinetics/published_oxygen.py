# SPDX-License-Identifier: MPL-2.0
"""Select published gas/product assays and operate the registered recursive comparison."""
import json
import subprocess
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from empirical_lawhood.domains.rubisco.published_oxygen.records import (
    AtomContact,
    CrystalState,
    FiniteAssay,
    IsotopeEffect,
    Pair,
    RateDifference,
    Sample,
    Source,
    SourcePanel,
)

EXPECTED = {
    "bathellier-author.pdf":"43347d43de923d100c0564c53823e0788f20608406ee49ef773d7d110090d07e",
    "cousins-2010.pdf":"fd2b5d92623b390f3eb1dcb5e4e44ef095f7d8f2dca1f57d55ec7d643e751ea4",
    "gallionella.xml":"75d94fc4b27e72e27feca7cd3f44b9685c2209f1bd45d8e0b5ace0fe01d95064",
    "plantago-si.docx":"eaa59298ee194d98ba92968c5d9f4f72b94c28ef9625a6db22a07efdf186a9ea",
    "prywes-extended-9.jpg":"6ef3b7f7c5e665b4ecf8614396bae02694ab668cae0ddded8f5ae81d30b20ac5",
    "prywes-extended-table2.jpg":"d4c7f509d183759bfe776f3edc98e6ad40c144be819250a4598995a2bb717bb1",
    "rrubrum-5rub.cif":"8d3f3dbe1d9d7fd5406938383ec3b0a36c4cb799469485a1c7939c34683b97e4",
    "1gk8.cif":"b3c65659ce6af11f22ebc67149b6227d5f411002fc6b79f53a652dfdc27848c5",
    "1uwa.cif":"d492e34d794b8a7644b541437ba9fef7daeb9020ff9b29e0ea016b69b5bf2155",
    "1uw9.cif":"abdd52548ba4411d7ba26d781d8f4a27a2dee43dc7e4336eab07f69efa94025d",
}


def source(path, locator):
    digest = sha256(path.read_bytes()).hexdigest()
    if path.name in EXPECTED and EXPECTED[path.name] != digest:
        raise ValueError(f"Published original differs: {path.name}")
    return Source(path.name, digest, locator)


def number(token):
    return None if token is None else D(token.split(" ± ")[0])


def original_tables(root, project):
    table = project / "programmes/biology/photosynthesis/records/public-oxygen-assays/published-table-cells.json"
    panels = json.loads(table.read_bytes())
    output = []
    for key, panel in panels.items():
        file = root / panel["file"] if "file" in panel else table
        for identifier, label, turnover, specificity, kc, ko, oxygen in panel["rows"]:
            ref = source(file, panel["url"] + " | " + panel["citation"] + " | " + label)
            output.append(Sample(key + "." + identifier, label, key, panel["units"],
                *map(number, (turnover, specificity, kc, ko, oxygen)), panel["origin"],
                panel["conditions"], panel["replication"], ref))
    return output


def digitize(image, x, *, scan, fill, low, high, quantum):
    """Find the bar fill at an interior column. Midway to its outline is its plotted upper edge."""
    import numpy as np
    pixels = np.asarray(image.convert("RGB")).astype(int)
    window = pixels[scan[0]:scan[1],x-1:x+2]
    matches = (abs(window - fill).max(axis=2) <= 12).sum(axis=1) >= 2
    starts = np.flatnonzero(matches)
    if not len(starts):
        raise ValueError("The declared colour and bar are absent")
    y = D(scan[0] + int(starts[0])) - D("0.5")
    y0, v0 = map(D, low)
    y1, v1 = map(D, high)
    return (v0 + (y-y0)*(v1-v0)/(y1-y0)).quantize(D(quantum))


def mims_figure(root):
    from PIL import Image
    path = root / "prywes-extended-9.jpg"
    with Image.open(path) as im:
        if im.size != (704,778):
            raise ValueError("MIMS figure size differs")
        result = []
        for key, name, x, fill in (("figwt","WT",145,(213,190,219)),("h44n","H44N",234,(179,224,230)),
                                   ("d117v","D117V",323,(179,224,230))):
            s = digitize(im, x, scan=(183,560), fill=fill, low=(576,0), high=(7,18), quantum="0.1")
            ref = source(path, f"Extended Data Fig. 9a, measured {name} bar x={x}; axis (576,0),(7,18); 1 px = 0.032 specificity units.")
            result.append(Sample("prywes." + key, name, "prywes-fig9", "s^-1", None, s, None, None, None,
                "direct-gas-mims-specificity", "25 C, daily O2/CO2 calibrations, 2 mM RuBP, author DIC convention.",
                "Three measurements per mutant; shared WT bar. Graph digitized to 0.1.", ref))
    return result


def bathellier(root, scratch):
    from PIL import Image
    path = root / "bathellier-author.pdf"
    ref = source(path, "Figures 3 and 4, author PDF pages 18 and 19. Digitized at 1250 px. Fig. 3: single-gas uptake per CABP site; Fig. 4: independent mixed-gas 31P-NMR product partition. n=4, displayed SD.")
    results = []
    with TemporaryDirectory(dir=scratch) as tmp:
        prefix = Path(tmp)
        for page in (18,19):
            subprocess.run(["pdftoppm","-f",str(page),"-l",str(page),"-scale-to","1250","-png","-singlefile",
                str(path), str(prefix/str(page))], check=True, capture_output=True)
        with Image.open(prefix/"18.png") as rates, Image.open(prefix/"19.png") as partition:
            if rates.size != (966,1250) or rates.size != partition.size:
                raise ValueError("Figure projection differs from the declared pixel coordinates")
            for name, co2, xs, grey, upper_rate, scale_low, scale_high in (
                ("Tobacco",45,(318,358,398,438),(325,358,392,425),5,(373,40),(177,100)),
                ("R. rubrum",150,(557,597,637,677),(501,535,568,602),7,(356,4),(194,12))):
                for condition, x, g in zip(("H2O/h-RuBP","D2O/h-RuBP","H2O/d-RuBP","D2O/d-RuBP"), xs, grey, strict=True):
                    c = digitize(rates, x, scan=(177,375), fill=(0,0,255), low=(377,0), high=(176,upper_rate), quantum="0.01")
                    o = digitize(rates, x, scan=(395,593), fill=(255,0,0), low=(595,0), high=(394,1), quantum="0.01")
                    s = digitize(partition, g, scan=(191,372), fill=(192,192,192), low=scale_low, high=scale_high, quantum="0.1")
                    results.append(FiniteAssay(name, condition, D(co2), D(200), c, o, s, ref))
    return tuple(results)


def plantago(root):
    path = root / "plantago-si.docx"
    with ZipFile(path) as z:
        doc = ET.fromstring(z.read("word/document.xml"))
    def table(i):
        return [["".join(x.text or "" for x in c.findall(".//{*}t")) for c in row.findall("{*}tc")]
                for row in doc.findall(".//{*}tbl")[i].findall("{*}tr")]
    rates = []
    for i, channel in ((1,"carboxylation"),(2,"oxygenation")):
        for n, (term, val, lower, upper, p) in enumerate(table(i)[2:], 3):
            rates.append(RateDifference(channel, term, *map(D,(val,lower,upper,p)),
                source(path, f"Supplement Table S{i}, row {n}. Source spelling and adjusted P-value preserved.")))
    table3 = table(3)
    columns = ("ambient-mg","ambient-mn","spring-mg","spring-mn")
    samples = []
    for i,key in enumerate(columns,1):
        vals = [number(table3[n][i]) for n in (3,7,5,6,4)]
        samples.append(Sample("plantago."+key, key, "plantago", "s^-1", *vals,
            "oxygen-optode-fit-specificity-derived", "25 C, matched ecotype and metal as labelled; 2-PGA coupled readout and O2 optode in separate assays.",
            "Source Figure 3 uses n=4–20; Table S3 estimates ±SE. Assay covariance not supplied.",
            source(path, "Table S3, column " + str(i+1) + ", original estimates and standard errors")))
    return samples, tuple(rates)


def gallionella(root):
    path = root / "gallionella.xml"
    table = ET.parse(path).find(".//table-wrap")
    result = []
    for key, row in zip(("wt","r98a","r131a"), table.findall(".//tbody/tr"), strict=True):
        label, assembly, kc_cat, kc, s, ko_cat, ko = ["".join(c.itertext()).strip() for c in row]
        result.append(Sample("gallionella."+key, label, "gallionella", "s^-1",
            *map(number,(kc_cat,s,kc,ko,ko_cat)), "derived-from-specificity",
            "25 C, pH 8, 14C-CABP active-site normalization, oligomer " + assembly + ", cell-wise independent assay counts in Table 1.",
            "Published mean ± SEM, n=4–6 depending on endpoint. WT shared by both mutants.",
            source(path, "Table 1, " + label + "; Kinetic measurements, including origin of oxygen turnover")))
    return result


def contacts(root):
    from empirical_lawhood.domains.rubisco.rubisco_insilico_structure.science import (
        cif_tables,
    )
    path = root / "rrubrum-5rub.cif"
    ref = source(path, "5RUB, model 1; author chain and residue numbers; nearest imidazole N / carboxylate O at HIS44 and ASP117.")
    atoms = cif_tables(path.read_text())["_atom_site"]
    result = []
    for chain in ("A","B"):
        def pick(res, number, names):
            return [(a["auth_atom_id"], tuple(D(a["Cartn_"+i]) for i in ("x","y","z"))) for a in atoms
                    if (a["pdbx_PDB_model_num"],a["auth_asym_id"],a["auth_comp_id"],a["auth_seq_id"]) == ("1",chain,res,number)
                    and a["auth_atom_id"] in names and a["label_alt_id"] in (".","A")]
        pairs = [(sum((x-y)**2 for x,y in zip(u,v,strict=True)).sqrt(), an+"-"+bn)
                 for an,u in pick("HIS","44",("ND1","NE2")) for bn,v in pick("ASP","117",("OD1","OD2"))]
        if len(pairs)!=4:
            raise ValueError("The deposited pair must have all four heteroatom distances")
        distance, atoms_pair = min(pairs)
        result.append(AtomContact(chain,atoms_pair,distance.quantize(D("0.001")),ref))
    return tuple(result)


def crystal_states(root):
    from empirical_lawhood.domains.rubisco.rubisco_insilico_structure.science import (
        cif_tables,
    )
    states = []
    for pdb, expected in (("1gk8",("ALA","LEU")), ("1uwa",("ALA","PHE")), ("1uw9",("THR","PHE"))):
        path = root / (pdb+".cif")
        positions = {}
        for atom in cif_tables(path.read_text())["_atom_site"]:
            pos = atom["auth_seq_id"]
            if (atom["pdbx_PDB_model_num"] == "1" and pos in ("222","290")
                    and atom["auth_atom_id"] == "CA" and atom["label_alt_id"] in (".","A")):
                positions.setdefault(atom["auth_asym_id"], {})[pos] = atom["auth_comp_id"]
        if not positions or any((v["222"],v["290"]) != expected for v in positions.values()):
            raise ValueError("Deposited residues differ from the assigned intervention")
        states.append(CrystalState(pdb.upper(), tuple(sorted(positions)), *expected, source(path,
            "Model 1, author-numbered large-subunit alpha carbons 222 and 290; chains are nested crystallographic copies.")))
    return tuple(states)


def selected(root, project, scratch):
    table_rows = original_tables(root, project)
    old = tuple(s for s in table_rows if s.study == "mueller")
    old_pairs = tuple(Pair("mueller.wt",s.sample_id,"single substitution") for s in old if s.sample_id!="mueller.wt")
    p, effects = plantago(root)
    samples = table_rows + mims_figure(root) + p + gallionella(root)
    pairs = list(old_pairs)
    def group(study, parent, changes, kind):
        pairs.extend(Pair(study+"."+parent,study+"."+c,kind) for c in changes)
    group("prywes","wt",("a102y","v266t"),"single substitution")
    group("prywes","figwt",("h44n","d117v"),"single substitution; oxygen-specificity assay only")
    group("gallionella","wt",("r98a","r131a"),"single substitution")
    for level in ("high","low"):
        group("terzaghi","wt-"+level,("m330l-"+level,),"single substitution at source RuBP setting")
    group("du","wt",("l290f",),"single substitution")
    group("du","l290f",("n54s","a57v"),"single RbcS2 suppressor in presence of wild-type RbcS1")
    group("du","wt",("delta-n54s","delta-a57v"),"small-subunit deletion and edit")
    group("spreitzer1","wt",("v235i","double"),"published parent contrast")
    group("spreitzer1","v235i",("double",),"incremental V221C on V235I parent")
    group("spreitzer2","wt",("triple","penta","abso","penta-abso"),"published construct")
    group("spreitzer2","penta",("penta-abso",),"spinach small-subunit loop on pentamutant")
    group("spreitzer3","wt",("penta-abso","spinach"),"second-series construct or natural species reference")
    group("cousins","wheat",("maize",),"natural species comparison")
    for pop in ("ambient","spring"):
        group("plantago",pop+"-mg",(pop+"-mn",),"replace metal within ecotype")
    return (SourcePanel("panel.earlier-rrum", old, old_pairs),
            SourcePanel("panel.published-observations", tuple(samples), tuple(pairs),
                        bathellier(root,scratch), effects, contacts(root),
                        IsotopeEffect(D("1.021"), D("1.021"), D("1.033"), source(root/"bathellier-author.pdf",
                        "Discussion, Fig. 6 and SI Fig. S4. Observed 16O/18O effect, published Marcus calculation at selected redox parameters, and equilibrium reference.")), crystal_states(root)))
