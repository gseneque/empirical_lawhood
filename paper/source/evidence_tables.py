# SPDX-License-Identifier: MPL-2.0
"""Typeset the editable claim register into a paginated, searchable evidence supplement."""
from collections import Counter
from datetime import date
from itertools import groupby
import json
from pathlib import Path

import matplotlib
import pymupdf as pdf

W, H = 842, 595
LEFT, RIGHT, TOP, FOOT = 34, 808, 82, 557
INK = (0.11, 0.17, 0.21)
QUIET = (0.26, 0.33, 0.37)
TEAL = (0.04, 0.36, 0.34)
RULE = (0.79, 0.83, 0.83)
OUTCOMES = {"SUPPORTED": TEAL, "UNSUPPORTED": (0.55, 0.18, 0.12),
            "UNEVALUABLE": (0.41, 0.32, 0.13)}
FONT_FILES = {"regular": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf",
              "title": "DejaVuSerif.ttf", "mono": "DejaVuSansMono.ttf"}


class Tables:
    def __init__(self):
        self.doc = pdf.open()
        root = Path(matplotlib.get_data_path()) / "fonts/ttf"
        self.fonts = {key: pdf.Font(fontfile=str(root / name)) for key, name in FONT_FILES.items()}
        self.stops = {}
        self.toc = []
        self.links = []
        self.registered_fonts = set()
        self.page = None

    def put(self, x, y, text, size=9.0, face="regular", color=INK):
        if not text:
            return
        font = self.fonts[face]
        font_key = self.page.number, face
        if font_key not in self.registered_fonts:
            self.page.insert_font(fontname=face, fontbuffer=font.buffer)
            self.registered_fonts.add(font_key)
        self.page.insert_text((x, y), str(text), fontsize=size, fontname=face, color=color)

    def wrapped(self, value, width, size, face):
        font = self.fonts[face]
        words = str(value).split()
        line = ""
        for word in words:
            combined = (line + " " + word).strip()
            if font.text_length(combined, fontsize=size) <= width:
                line = combined
                continue
            if line:
                yield line
            line = ""
            for letter in word:
                if line and font.text_length(line + letter, fontsize=size) > width:
                    yield line
                    line = ""
                line += letter
        if line:
            yield line

    def new(self, heading, labels=()):
        self.page = self.doc.new_page(width=W, height=H)
        self.put(LEFT, 27, "EMPIRICAL LAWHOOD    /    EVIDENCE SUPPLEMENT", 8.5, "bold", TEAL)
        self.put(LEFT, 60, heading, 19, "title")
        if labels:
            for x, label in labels:
                self.put(x, TOP, label, 8.0, "bold", QUIET)
            self.page.draw_line((LEFT, TOP+7), (RIGHT, TOP+7), color=TEAL, width=1)
        self.y = TOP+12 if labels else TOP

    def visit(self, key, title, level=1):
        self.stops[key] = self.page.number
        self.toc.append([level, title, self.page.number+1])

    def block(self, x, width, items):
        lines = []
        for value, size, face, color, target in items:
            if value:
                for line in self.wrapped(value, width, size, face):
                    lines.append((x, line, size, face, color, target))
                lines.append((x, "", 2.8, face, color, None))
        return lines

    def references(self, x, ids, per_line=3):
        """Keep every listed reference individually clickable in a compact grid."""
        lines = []
        for i in range(0, len(ids), per_line):
            group = tuple(ids[i:i+per_line])
            lines.append((x, "  ".join(group), 8.0, "mono", TEAL, group))
        return lines

    def row(self, columns, heading, labels):
        def height(cell):
            return sum(line[2]*1.35 for line in cell)
        remaining = max(height(cell) for cell in columns)+8
        if remaining > FOOT-self.y and self.y > TOP+20:
            self.new(heading, labels)
        first_page = self.page.number
        while any(columns):
            bottom = self.y
            for i, cell in enumerate(columns):
                y = self.y
                j = 0
                for x, line, size, face, color, target in cell:
                    advance = size*1.35
                    if y+advance > FOOT-5:
                        break
                    self.put(x, y+size, line, size, face, color)
                    if target and line:
                        link_labels = target if isinstance(target, tuple) else (line,)
                        targets = target if isinstance(target, tuple) else (target,)
                        cursor = x
                        for label, dest in zip(link_labels, targets):
                            width = self.fonts[face].text_length(label, fontsize=size)
                            self.links.append((self.page.number, pdf.Rect(cursor, y, cursor+width, y+advance), dest))
                            cursor += width+self.fonts[face].text_length("  ", fontsize=size)
                    y += advance
                    j += 1
                columns[i] = cell[j:]
                bottom = max(y, bottom)
            self.y = bottom+4
            self.page.draw_line((LEFT, self.y), (RIGHT, self.y), color=RULE, width=0.55)
            self.y += 6
            if any(columns):
                self.new(heading, labels)
        return first_page

    def study(self, row, heading, labels):
        col = self.block
        def piece(text, size=8.8, face="regular", color=INK, target=None):
            return text, size, face, color, target
        state = row["outcome"]
        revision = row.get("producing_commit")
        source = row["sources"]
        c1 = [piece(row["id"], 8, "mono", TEAL), piece(row["experiment"], 10, "bold"),
              piece(row["claim"]), piece(state, 8.3, "bold", OUTCOMES[state])]
        if row.get("record_date") or row.get("record_month"):
            c1.append(piece("Record   "+(row.get("record_date") or row["record_month"]), 7.8, "regular", QUIET))
        if row.get("execution_date"):
            c1.append(piece("Executed   "+row["execution_date"], 7.8, "regular", QUIET))
        c2 = [piece(k+("†" if k in row.get("operand_scope", {}) else "")+"   "+row[k])
              for k in ("D","H","A","R","T")]
        c3 = [piece(row["result"], 9.0), piece(row["uncertainty"], 8.5, "regular", QUIET)]
        if row.get("unit"):
            c3.append(piece("Unit   "+row["unit"], 8.2, "regular", QUIET))
        c4 = [piece("Producer", 8, "bold", QUIET), piece(revision or "Unverified", 7.7, "mono" if revision else "regular")]
        if row.get("run_id"):
            c4 += [piece("Run", 8, "bold", QUIET), piece(row["run_id"], 7.6)]
        if row.get("provenance_note"):
            c4.append(piece(row["provenance_note"], 7.4, "regular", QUIET))
        if row.get("source_archive_sha256") and not revision:
            c4.append(piece("Source archive SHA-256   "+row["source_archive_sha256"], 7.2, "mono", QUIET))
        native = row.get("native_disposition")
        if native and native.upper() != state:
            c3.append(piece("Native   "+native.replace("_", " "), 7.8, "regular", QUIET))
        c4 += [piece(s, 8.1, "mono", TEAL, s) for s in source]
        return [col(34, 169, c1), col(215, 213, c2), col(440, 224, c3), col(678, 130, c4)]

    def finish(self, output):
        for idx, rect, key in self.links:
            self.doc[idx].insert_link({"kind":pdf.LINK_GOTO, "from":rect,
                                       "page":self.stops[key], "to":pdf.Point(0,0)})
        total = len(self.doc)
        for idx in range(total):
            self.page = self.doc[idx]
            self.page.draw_line((LEFT, 566), (RIGHT, 566), color=RULE, width=0.65)
            self.put(LEFT, 581, "EMPIRICAL LAWHOOD     •     1.0.0 PREPRINT", 7.4, "bold", QUIET)
            self.put(734, 581, f"{idx+1}  /  {total}", 8, "mono", QUIET)
        self.doc.set_toc(self.toc)
        self.doc.set_metadata({"title":"Empirical Lawhood — Evidence supplement",
                               "author":"Gareth Seneque","subject":"Historical experiment and claim register"})
        self.doc.subset_fonts()
        self.doc.save(output, garbage=4, deflate=True, no_new_id=True)
        self.doc.close()


def render(register, introduction, output):
    data = json.loads(register.read_bytes())
    book = Tables()
    rows = data["studies"]
    book.new("Experimental evidence")
    book.visit("start","Experimental evidence")
    for paragraph in introduction.read_text().strip().split("\n\n"):
        if paragraph.startswith(("#","<!--")):
            continue
        for line in book.wrapped(" ".join(paragraph.split()), 657, 11.7, "regular"):
            book.put(LEFT, book.y+13, line, 11.7)
            book.y += 18
        book.y += 9
    counts = Counter(r["outcome"] for r in rows)
    book.put(LEFT, book.y+16, f"{len(rows):,} claim rows", 15.5, "title")
    book.put(LEFT, book.y+40, "     ".join(f"{v:,}  {k}" for k,v in sorted(counts.items())),9.5,"bold",TEAL)
    producers = sum(bool(row.get("producing_commit")) for row in rows)
    scoped = sum(bool(row.get("operand_scope")) for row in rows)
    book.put(LEFT, book.y+61, f"{producers:,} rows identify a producing commit. "
             f"{scoped:,} rows have at least one programme-level operand (†).",9.1,"regular",QUIET)
    book.new("Contents")
    book.visit("contents","Contents")
    groups = [(k,list(v)) for k,v in groupby(rows,key=lambda row:row["section"])]
    inventory = data["historical_inventory"]
    months = [(date.fromisoformat(m["month"]+"-01").strftime("%B %Y")+" records", m["entries"])
              for m in inventory["monthly_indexes"]]
    if inventory["undated_records"]:
        months.append(("Records without a verified date",inventory["undated_records"]))
    entries = [(name, f"{len(records)} entries") for name, records in months]
    entries += [(key, str(len(group))+" claims") for key, group in groups]
    entries.extend([("Public experiment catalogue", str(len(inventory["catalogue"]))+" entries"),
                    ("Historical run inventory", str(len(inventory["archive_roots"]))+" directories"),
                    ("Programme runs and analyses", str(len(inventory["satellite_records"]))+" entries"),
                    ("Source records", str(len(data["sources"]))+" records")])
    page_numbers = []
    for key, count in entries:
        if book.y > 534:
            book.new("Contents")
        book.put(LEFT,book.y+12,key,10,"regular")
        book.put(638,book.y+12,count,9,"regular",QUIET)
        page_numbers.append((book.page.number, book.y+12, key))
        book.links.append((book.page.number,pdf.Rect(LEFT,book.y,RIGHT,book.y+16),key))
        book.y += 16
    labels = [(34,"DATE AND BASIS"), (165,"HISTORICAL RECORD"), (502,"RECORD TYPE"), (660,"CLAIMS AND SOURCE")]
    for key, records in months:
        book.new(key, labels)
        book.visit(key, key)
        for entry in records:
            dates = [(entry.get("date") or "Unverified",8.6,"mono",INK,None),
                     (entry["date_basis"],7.7,"regular",QUIET,None)]
            if entry.get("last_record") and entry["last_record"] != entry["date"]:
                dates.append(("Revised "+entry["last_record"],7.7,"regular",QUIET,None))
            when = entry.get("execution_date")
            if when:
                dates.append(("Executed "+when,7.7,"regular",QUIET,None))
            if entry.get("stated_record_date") and entry["stated_record_date"] not in {entry["date"],when}:
                dates.append(("Report "+entry["stated_record_date"],7.7,"regular",QUIET,None))
            book.row([book.block(34, 117, dates),
                      book.block(165, 325, [(entry["title"],9.4,"bold",INK,None),
                                             (entry["path"],8.0,"mono",QUIET,None)]),
                      book.block(502, 147, [(entry["kind"],8.7,"regular",INK,None)]),
                      book.references(660,[entry["source"]]+entry["claim_ids"],4)], key, labels)
    labels = [(34,"EXPERIMENT AND CLAIM"),(215,"INPUTS TO L(D, H, A, R, T)"),
              (440,"RESULT AND UNCERTAINTY"),(678,"PROVENANCE")]
    for key, group in groups:
        book.new(key,labels)
        book.visit(key,key)
        for row in group:
            book.stops[row["id"]] = book.row(book.study(row,key,labels),key,labels)
    key = "Public experiment catalogue"
    labels = [(34,"CATALOGUE NAME"), (312,"REGISTERED QUESTION"), (637,"CLAIM REFERENCES")]
    book.new(key, labels)
    book.visit(key,key)
    for entry in inventory["catalogue"]:
        c1 = book.block(34,265,[(entry["experiment_id"],8.5,"mono",INK,None),
                                (entry["programme"],8,"regular",QUIET,None)])
        c2 = book.block(312,305,[(entry["title"],9.5,"regular",INK,None)])
        refs = entry["claim_ids"]
        c3 = book.references(637,refs,5)
        book.row([c1,c2,c3],key,labels)
    key = "Historical run inventory"
    labels = [(34,"ICF-YOLO ARCHIVE DIRECTORY"), (339,"RECORDED STANDING"), (600,"CLAIMS OR SOURCE")]
    book.new(key,labels)
    book.visit(key,key)
    source_paths = {s["path"]:s["id"] for s in data["sources"] if s["repository"]=="icf-yolo"}
    for item in inventory["archive_roots"]:
        c1 = book.block(34,290,[(item["root"],8.0,"mono",INK,None)])
        terminal = list(dict.fromkeys(r["value"] for r in item.get("terminal_fields",[])))
        c2 = book.block(339,246,[(item["standing"],9.0,"regular",INK,None),
                                 (" / ".join(terminal[:2]).replace("_", " "),7.8,"regular",QUIET,None)])
        refs = item["claim_ids"]
        neighbours = item["programme_claim_ids"]
        sources = [source_paths[p] for p in item["documents"] if p in source_paths]
        details = []
        if refs:
            details.append(("Run   "+" ".join(refs[:5]),8,"mono",TEAL,refs[0]))
        if neighbours:
            details.append(("Programme   "+" ".join(neighbours[:4]),8,"regular",TEAL,neighbours[0]))
        if sources:
            details.append(("Sources   "+" ".join(sources[:4]),8,"mono",TEAL,sources[0]))
        if not details:
            details.append(("Run inventory and retained stage paths in the editable register",8,"regular",QUIET,None))
        c3 = book.block(600,208,details)
        book.row([c1,c2,c3],key,labels)
    key = "Programme runs and analyses"
    labels = [(34,"ARCHIVE AND PATH"),(369,"RECORDED SCOPE OR DISPOSITION"),(650,"CLAIMS AND SOURCES")]
    book.new(key, labels)
    book.visit(key, key)
    for item in inventory["satellite_records"]:
        path = book.block(34,319,[(item["volume"]+" · "+item["repository"],8.0,"bold",QUIET,None),
                                  (item["path"],8.2,"mono",INK,None)])
        status = [(item["kind"],9,"regular",INK,None)]
        status.extend((v["field"].replace("_"," ")+"   "+v["value"],7.8,"regular",QUIET,None)
                      for v in item["terminal_fields"][:2])
        related = item["claim_ids"] + item["source_ids"]
        refs = [(ref,8,"mono",TEAL,ref) for ref in related[:3]]
        if len(related) > 3:
            refs.append((f"{len(related)} in register",7.8,"regular",QUIET,None))
        if not related:
            refs.append(("Directory inventory only",8,"regular",QUIET,None))
        book.row([path,book.block(369,267,status),book.block(650,158,refs)],key,labels)
    key = "Source records"
    labels = [(34,"RECORD"),(166,"REPOSITORY AND PATH"),(540,"SOURCE REVISION AND BYTE IDENTITY")]
    book.new(key,labels)
    book.visit(key,key)
    for s in data["sources"]:
        c1 = book.block(34,115,[(s["id"],10,"mono",TEAL,None)])
        c2 = book.block(166,359,[(s["repository"],9,"bold",INK,None),(s["path"],8,"mono",INK,None)])
        c3 = book.block(540,268,[(s.get("revision") or "No recorded repository revision",8,"mono",QUIET,None),
                       ("SHA-256   "+s["sha256"],7.7,"mono",INK,None)])
        book.stops[s["id"]] = book.row([c1,c2,c3],key,labels)
    for page, baseline, target in page_numbers:
        book.page = book.doc[page]
        book.put(771, baseline, str(book.stops[target]+1), 9, "mono", TEAL)
    book.finish(output)
