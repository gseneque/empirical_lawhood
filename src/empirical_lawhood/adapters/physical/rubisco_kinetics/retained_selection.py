# SPDX-License-Identifier: MPL-2.0
"""Positive member selection for retrospective science and field-limited cost accounting."""

from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile
import zipfile

from empirical_lawhood.domains.rubisco.rubisco_response.retained_operand import (
    OPERATIONAL_FIELDS,
    RetainedAdmission,
    RetainedOperand,
)

SELECTION = (
    "programmes/biology/photosynthesis/records/doob-retained-source-selection.json"
)
SELECTION_SHA256 = "4a562aebe96f26047ed2425afa24e7e204897d74dd7f17c2c8df2d86ed12b6e9"
MAX_ORIGINAL = 128 * 1024**2


class RetainedSelection:
    def __init__(self, root):
        self.root = Path(root).resolve()
        raw = (self.root / SELECTION).read_bytes()
        if sha256(raw).hexdigest() != SELECTION_SHA256:
            raise PermissionError(
                "selection differs from the separately pinned construction audit"
            )
        self.manifest = json.loads(raw)
        self.entries = {row["id"]: row for row in self.manifest["entries"]}
        self.operands = {}
        for key, row in self.entries.items():
            parents = tuple(self.operands[x].identity for x in row["parents"])
            kind = row["kind"]
            self.operands[key] = RetainedOperand(
                key,
                row["revision"],
                row["member"] or row["file"],
                row["sha256"],
                "field-projection" if parents else "original",
                parents,
                key,
                row["unit"],
                "document",
                "cost-only"
                if kind == "historical-work"
                else "derived"
                if parents
                else "source",
                (kind,),
                SELECTION_SHA256,
            )
        self.ledger = RetainedAdmission(
            tuple(self.operands.values()),
            tuple(r.identity for r in self.operands.values()),
        )

    def _bytes(self, key):
        row = self.entries[key]
        path = self.root / row["file"]
        with path.open("rb") as stream:
            value = stream.read(MAX_ORIGINAL + 1)
        if (
            len(value) > MAX_ORIGINAL
            or sha256(value).hexdigest() != row["container_sha256"]
        ):
            raise PermissionError("original container differs from the reviewed source")
        if row["member"]:
            if path.suffix == ".zip":
                with zipfile.ZipFile(BytesIO(value)) as z:
                    info = z.getinfo(row["member"])
                    if (
                        info.file_size != row["bytes"]
                        or z.namelist().count(info.filename) != 1
                    ):
                        raise PermissionError("ambiguous or changed source member")
                    value = z.read(info)
            else:
                with tarfile.open(fileobj=BytesIO(value), mode="r:gz") as t:
                    info = t.getmember(row["member"])
                    if (
                        not info.isfile()
                        or info.size != row["bytes"]
                        or t.getnames().count(info.name) != 1
                    ):
                        raise PermissionError("ambiguous or changed source member")
                    value = t.extractfile(info).read(row["bytes"] + 1)
        if len(value) != row["bytes"] or sha256(value).hexdigest() != row["sha256"]:
            raise PermissionError("original member differs from the reviewed source")
        return value

    def read_scientific(self, key, *, use, stage):
        if key not in self.operands or use == "historical-work":
            raise PermissionError(
                "scientific source absent from the independently reviewed roster"
            )
        row = self.operands[key]
        return self.ledger.read(
            row.identity, lambda _: self._bytes(key), use=use, stage=stage
        )

    def cost_fields(self, key, selector):
        """Only internal named economic selectors run on the original historical receipt."""
        from .workload_costs import COST_SELECTORS

        if key not in COST_SELECTORS or selector is not COST_SELECTORS[key]:
            raise PermissionError("unreviewed historical cost projection")
        original = self.operands[key]
        if original.admission != "cost-only":
            raise PermissionError("source is outside historical accounting")
        results = []
        for index, (label, field, value) in enumerate(selector(self._bytes(key))):
            if field not in OPERATIONAL_FIELDS:
                raise ValueError("unrecognized economic field")
            raw = json.dumps(value, allow_nan=False).encode()
            row = replace(
                original,
                operand_id=f"{key}.field.{index}",
                member=label,
                field=field,
                operation="field-projection",
                parents=(original.identity,),
                payload_sha256=sha256(raw).hexdigest(),
            )
            ledger = RetainedAdmission(
                (original, row), (original.identity, row.identity)
            )
            scalar = ledger.read(
                row.identity,
                lambda _: raw,
                use="historical-work",
                stage="reduce",
                economic=True,
            )
            results.append(
                {
                    "label": label,
                    "field": field,
                    "value": json.loads(scalar),
                    "parent": original.identity.to_document(),
                    "identity": row.identity.to_document(),
                    "purpose": "historical-work",
                }
            )
        return results

    def intake(self):
        """Verify source presence, custody and member hashes without conducting the study."""
        from empirical_lawhood.domains.rubisco.rubisco_response.finding_report import (
            COMPONENTS,
        )

        rows = []
        for key, entry in self.entries.items():
            try:
                self._bytes(key)
                status = "BOUND"
            except (FileNotFoundError, PermissionError) as error:
                status = str(error)
            rows.append(
                {
                    "source": key,
                    "use": entry["kind"],
                    "status": status,
                    "sha256": entry["sha256"],
                }
            )
        return {
            "bound_sources": rows,
            "construction_intake": self.manifest["construction_intake"],
            "gp_joint_use": {
                "disposition": "UNEVALUABLE",
                "eligible_pairs": 0,
                "components": {k: "NO_MATCHED_PHYSICAL_DELIVERY" for k in COMPONENTS},
                "requirements": self.manifest["missing"],
            },
            "missing": self.manifest["missing"],
            "eligible_project_built_gp_pairs": 0,
            "selection_sha256": SELECTION_SHA256,
        }
