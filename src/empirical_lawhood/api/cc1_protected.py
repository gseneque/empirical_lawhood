# SPDX-License-Identifier: MPL-2.0
"""Dependency-receipted CC1 execution with independently supplied authority and custody.

The ordinary numerical specifications keep their development-only lifecycle. This
binding never relabels a previous product. A qualification run cannot become issued.
"""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import os
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from empirical_lawhood.design.approval import CompleteApprovalService
from empirical_lawhood.methods.path_likelihood import arrays
from empirical_lawhood.methods.path_likelihood.records import (
    PathDesign,
    numerical_json,
    operations,
    required_parents,
)
from empirical_lawhood.domains.matrix.cc1_response import extension as response
from empirical_lawhood.domains.matrix.cc1_response.symmetry import extension as symmetry
from empirical_lawhood.science.evidence.evidence import EvidenceCeiling, OutcomeAccess
from .inquiry_guard import canonical, identity, require_signatures, persist

ROLES = ("authority", "custodian", "evaluator")
PROVIDERS = {p.Specification.definition_schema_id(): p for p in (symmetry, response)}
ORDER = (
    "develop",
    "freeze",
    "prefix",
    "observe",
    "predict",
    "shoot",
    "evaluate",
    "assess",
)
SCOPE = "el.cc1.v1."


def candidate(definition, revision, previous):
    provider = PROVIDERS[definition["schema"]]
    cls = provider.Specification
    design = PathDesign(
        cls.FAMILY,
        definition["first_root"],
        definition["development_roots"],
        definition["evaluation_roots"],
        definition["batch_size"],
        numerical_json(definition["parameters"]),
    )
    spec = cls(design)
    if set(definition) != {
        "schema",
        "first_root",
        "development_roots",
        "evaluation_roots",
        "batch_size",
        "parameters",
    }:
        raise ValueError("unexpected scientific inputs")
    first = design.first_root
    end = first + design.development_roots + design.evaluation_roots
    if any(lo < end and first < hi for lo, hi in previous):
        raise ValueError("reused preparation or evaluation root")
    ops = operations(spec)
    edges = {op.node_id: [p.node_id for p in required_parents(op, ops)] for op in ops}
    payload = dict(
        revision=revision,
        specification=spec.fingerprint(),
        edges=identity(edges),
        operations=len(ops),
        definition=definition,
        first=first,
        end=end,
        previous=identity(previous),
        evidence_ceiling=EvidenceCeiling.NON_PROMOTABLE,
        per_worker_bytes=2 * 1024**3,
    )
    return payload, spec, provider, ops


@dataclass(frozen=True)
class IndependentApproval:
    """The application injects its own stores. An embedded approval is insufficient."""

    service: CompleteApprovalService
    system: object
    frozen_proposal: object
    authorization: object
    experiment: object

    def replay(self, plan):
        if not isinstance(self.service, CompleteApprovalService):
            raise PermissionError("independent EL approval service required")
        experiment = self.service.replay(
            system=self.system,
            frozen_proposal=self.frozen_proposal,
            authorization=self.authorization,
        )
        if (
            experiment.fingerprint() != self.experiment.object_fingerprint
            or experiment.experiment_id != f"cc1-{plan}"
            or self.experiment.object_id != experiment.experiment_id
            or experiment.authorization_record_id != self.authorization.object_id
        ):
            raise PermissionError("substituted experiment")
        return self.authorization.object_fingerprint


def signed_record(path, record, sign):
    signature = sign(canonical(record))
    return persist(path, dict(payload=record, signature=signature.hex()))


def verified(path, key):
    if path.is_symlink() or path.stat().st_size > 32 * 1024**2:
        raise ValueError("invalid receipt file")
    raw = path.read_bytes()
    doc = json.loads(raw)
    if set(doc) != {"signature", "payload"} or raw != canonical(doc) + b"\n":
        raise ValueError("noncanonical issue")
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
        bytes.fromhex(doc["signature"]), canonical(doc["payload"])
    )
    return doc["payload"], sha256(raw).hexdigest()


class Provider:
    """The custody process owns the private directory, grants and receipt signer."""

    def __init__(
        self,
        root,
        definition,
        revision,
        previous,
        keys,
        grants,
        sign,
        *,
        approval=None,
        qualification=False,
    ):
        self.root = Path(root)
        if self.root != self.root.resolve() or self.root.stat().st_mode & 0o077:
            raise PermissionError("private custody required")
        self.payload, self.spec, self.provider, self.ops = candidate(
            definition, revision, previous
        )
        self.keys = dict(keys)
        self.grants = grants
        self.sign = sign
        self.approval = approval
        self.qualification = qualification
        if not qualification and (
            not isinstance(approval, IndependentApproval) or not previous
        ):
            raise PermissionError(
                "original independent authorization and exposure census required"
            )
        if not qualification and self.spec.design.evaluation_roots not in (64, 128):
            raise PermissionError("commissioning definitions cannot be promoted")
        if not qualification:
            import subprocess

            project = Path(__file__).resolve().parents[3]

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(project), *args], text=True
                ).strip()

            if git("rev-parse", "HEAD") != revision or git("status", "--porcelain"):
                raise PermissionError("clean approved source required")
        self.plan = identity(self.payload)
        self.scope = (
            "EXPOSED_COMMISSIONING" if qualification else "PROTECTED_REPETITION"
        )
        self.issue = self.root / "issue.json"

    def binding(self):
        return dict(
            candidate=self.plan,
            scope=self.scope,
            root=str(self.root),
            authorization=None
            if self.qualification
            else self.approval.replay(self.plan),
        )

    def check(self, action, *, parent=None, at=None):
        roles = ROLES[:2] if action != "reveal" else ROLES
        if len({bytes.fromhex(self.keys[k]) for k in ROLES}) != len(ROLES):
            raise PermissionError(
                "distinct grant, custody and adjudication roles required"
            )
        permit = self.grants(action)
        if not permit or require_signatures(
            permit, self.keys, roles, SCOPE + action, now=at
        ) != dict(self.binding(), parent=parent):
            raise PermissionError("missing or foreign independent grant")
        return identity(permit)

    def freeze(self):
        if any(self.root.iterdir()):
            raise FileExistsError("fresh custody directory required")
        grant = self.check("issue")
        signed_record(
            self.issue,
            dict(
                self.binding(), grant=grant, plan=self.payload, created=time.time_ns()
            ),
            self.sign,
        )
        self.validate_issue()

    def validate_issue(self):
        x, pin = verified(self.issue, self.keys["custodian"])
        if x["grant"] != self.check("issue", at=x["created"] / 1e9):
            raise PermissionError("unverified issue grant")
        if identity(x["plan"]) != self.plan or any(
            x[k] != v for k, v in self.binding().items()
        ):
            raise ValueError("foreign issue")
        return pin

    def receipt(self, op):
        p = self.root / op.node_id
        rec, pin = verified(p / "receipt.json", self.keys["custodian"])
        if (
            rec["node"] != op.node_id
            or rec["candidate"] != self.plan
            or rec["issue"] != self.validate_issue()
        ):
            raise ValueError("receipt substitution")
        return rec, pin

    def read_array(self, op, receipt):
        p = self.root / op.node_id / "original.npz"
        if p.is_symlink() or p.stat().st_size > arrays.LIMIT:
            raise ValueError("invalid original archive")
        raw = p.read_bytes()
        if sha256(raw).hexdigest() != receipt["original"]:
            raise ValueError("changed CC1 original")
        values = arrays.decode(raw, receipt["result"]["array_manifest"])
        if values["root"].tolist() != list(range(op.first, op.first + op.count)):
            raise ValueError("foreign CC1 batch")
        return values

    def perform(self, op):
        if op not in self.ops:
            raise ValueError("not assigned")
        pin = self.validate_issue()
        action = "reveal" if op.phase == "assess" else "execute"
        grant = self.check(action, parent=pin)
        parents = required_parents(op, self.ops)
        receipts = {p: self.receipt(p) for p in parents}
        dest = self.root / op.node_id
        dest.mkdir(mode=0o700, exist_ok=False)
        envelope = dict(
            node=op.node_id,
            issue=pin,
            candidate=self.plan,
            phase=op.phase,
            grants=grant,
            parents={p.node_id: v[1] for p, v in receipts.items()},
        )
        # The signed claim survives a crash. A touched node can never be re-issued.
        claim = signed_record(
            dest / "contact.json", dict(envelope, at=time.time_ns()), self.sign
        )
        frozen = None
        batches = []
        inputs = {}
        for p, (r, _) in receipts.items():
            if p.phase == "freeze":
                frozen = r["result"]
            else:
                a = self.read_array(p, r)
                batches.append((r["result"], a))
                inputs[p.phase] = a
        original = None
        if op.acquires:
            settings = dict(
                op.design.parameters,
                retained_root=op.design.first_root
                + (0 if op.phase == "develop" else op.design.development_roots),
            )
            if self.spec.ISSUED_FORECAST:
                settings["first_root"] = op.design.first_root
                result, values = self.provider.acquire(
                    op.phase, settings, op.first, op.count, inputs, frozen
                )
            else:
                result, values = self.provider.acquire(
                    settings, op.first, op.count, frozen
                )
            raw, manifest = arrays.encode(values)
            result["array_manifest"] = manifest
            with (dest / "original.npz").open("xb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            original = sha256(raw).hexdigest()
        else:
            result = self.provider.evaluate(op.design.parameters, batches, frozen)
        if grant != self.check(action, parent=pin):
            raise PermissionError("access changed during operation")
        signed_record(
            dest / "receipt.json",
            dict(
                envelope,
                result=result,
                original=original,
                claim=claim,
                finished=time.time_ns(),
            ),
            self.sign,
        )
        return self.receipt(op)[1]

    def run(self):
        for phase in ORDER:
            for op in self.ops:
                if op.phase == phase:
                    self.perform(op)

    def adjudicate(self):
        pin = self.validate_issue()
        grant = self.check("reveal", parent=pin)
        census = {op: self.receipt(op) for op in self.ops}
        issue, _ = verified(self.issue, self.keys["custodian"])
        for op, (rec, _) in census.items():
            expected = {p.node_id: census[p][1] for p in required_parents(op, self.ops)}
            claim, sha = verified(
                self.root / op.node_id / "contact.json", self.keys["custodian"]
            )
            if (
                claim["at"] < issue["created"]
                or rec["phase"] != op.phase
                or rec["grants"]
                != self.check(
                    "reveal" if op.phase == "assess" else "execute",
                    parent=pin,
                    at=claim["at"] / 1e9,
                )
                or claim["parents"] != expected
                or rec["parents"] != expected
                or rec["claim"] != sha
                or any(rec[k] != claim[k] for k in claim if k != "at")
                or rec["finished"] < claim["at"]
                or any(
                    census[p][0]["finished"] > claim["at"]
                    for p in required_parents(op, self.ops)
                )
            ):
                raise ValueError("missing or late parent")
            if op.acquires:
                self.read_array(op, rec)
        assess = next(r for op, (r, _) in census.items() if op.phase == "assess")
        if grant != self.check("reveal", parent=pin):
            raise PermissionError("access changed during assessment")
        return dict(
            scope=self.scope,
            issue=pin,
            outcome_access=OutcomeAccess.DEVELOPMENT_VISIBLE
            if self.qualification
            else OutcomeAccess.EVALUATOR_REVEAL,
            ceiling=EvidenceCeiling.NON_PROMOTABLE,
            census=len(census),
            assessment=assess["result"],
        )

    def independent_readout(self):
        """Rebuild the paired intervals and menu checks from each signed evaluation."""
        from empirical_lawhood.methods.path_likelihood.forecast import joined
        from empirical_lawhood.domains.matrix.cc1_response.analysis import (
            common,
            symmetry as paired,
        )

        report = self.adjudicate()
        grant = self.check("reveal", parent=report["issue"])
        rows = []
        for op in self.ops:
            if op.phase == "freeze":
                model = self.receipt(op)[0]["result"]
            elif op.phase == "evaluate":
                item = self.receipt(op)[0]
                rows.append((item["result"], self.read_array(op, item)))
        data = joined(rows)
        assessment = report["assessment"]
        if not data or assessment["evaluable"] != assessment["assigned"]:
            result = dict(
                supported=False,
                reason="incomplete independent units",
                assigned=assessment["assigned"],
                evaluable=assessment["evaluable"],
            )
        else:
            data["root"] = data["evaluable_root"]
            reduction = common if self.spec.ISSUED_FORECAST else paired
            result = reduction(
                data,
                dict(
                    development=dict(measurement=model),
                    evaluation=dict(measurement=assessment),
                ),
            )
        if grant != self.check("reveal", parent=report["issue"]):
            raise PermissionError("changed access during reduction")
        return dict(report, independent=result)
