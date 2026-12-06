# SPDX-License-Identifier: MPL-2.0
"""Guarded, write-once native contacts, outputs and original task receipts."""

from dataclasses import dataclass
from hashlib import sha256
from typing import ClassVar
from uuid import uuid4
from time import monotonic_ns, process_time_ns

from empirical_lawhood.science.evidence.evidence import OutcomeAccess, VisibilityCeiling
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.identity.references import ArtifactIdentity
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.records.serialization import (
    CanonicalRecord,
    validate_stable_id,
)
from empirical_lawhood.science.records.status import OperationalStatus
from empirical_lawhood.storage.artifact_sidecars import read_artifact_sidecar
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from empirical_lawhood.storage.contracts.artifacts import (
    ArtifactProfile,
    ArtifactWriteRequest,
    CanonicalTaskReceipt,
    ReceiptCheck,
)
from empirical_lawhood.storage.file_locks import exclusive_file_lock
from empirical_lawhood.storage.task_receipts import ExternalTaskReceiptStore

VISIBLE = VisibilityCeiling.PROSPECTIVE
BLIND = OutcomeAccess.OUTCOME_BLIND
SEALED = OutcomeAccess.EVALUATION_SEALED


@dataclass(frozen=True, slots=True)
class StudyAcquisition(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/acquisition"
    study: str
    commit: str
    run_id: str


@dataclass(frozen=True, slots=True)
class Contact(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/native-intent"
    task: str
    parents: tuple[ObjectIdentity, ...]


@dataclass(frozen=True, slots=True)
class ContactCost(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/contact-cost"
    task: str
    wall_ns: int
    cpu_ns: int
    originals: tuple[ObjectIdentity, ...]
    original_payload_bytes: int


class StudyStore:
    def __init__(self, plane, run, sha):
        validate_stable_id(run)
        self.plane, self.run, self.sha = plane, run, sha
        self.base = "runs/" + run + "/fusion"
        self.receipts = ExternalTaskReceiptStore(plane)

    @classmethod
    def for_acquisition(cls, plane, study, commit, *, acquire):
        """Resume the workspace's original run or bind a fresh one before contact."""
        selection = cls(plane, "fusion." + study + "." + commit, commit)
        if acquire:
            lock = plane.root.resolve("fusion-acquisition.lock", for_write=True)
            with exclusive_file_lock(lock):
                record = selection.read("acquisition", StudyAcquisition, BLIND)
                if record is None:
                    record = StudyAcquisition(study, commit, "fusion." + uuid4().hex)
                    selection.write("acquisition", record)
        else:
            record = selection.read("acquisition", StudyAcquisition, BLIND)
        if record is None or (record.study, record.commit) != (study, commit):
            raise ValueError("no matching original fusion acquisition in this workspace")
        return cls(plane, record.run_id, commit)

    def path(self, key):
        validate_stable_id(key)
        # Long compiler identities remain in the logical manifest, independent of NAME_MAX.
        return self.base + "/" + sha256(key.encode()).hexdigest() + ".json"

    def write(self, key, record, access=BLIND):
        raw = record.canonical_bytes()
        return self.plane.write(
            ArtifactWriteRequest(
                key,
                self.path(key),
                record.SCHEMA,
                ArtifactProfile.CANONICAL_JSON,
                "application/json",
                self.run + ".fusion",
                self.base,
                raw,
                VISIBLE,
                (),
                access,
                logical_content_sha256=sha256(raw).hexdigest(),
            )
        )

    def manifest(self, key):
        rel = self.path(key)
        if not self.plane.root.resolve(rel, for_write=False).exists():
            return None
        m = read_artifact_sidecar(self.plane, rel + ".manifest.json")
        if (
            m.logical.logical_artifact_id != key
            or m.materialization.relative_path != rel
        ):
            raise ValueError("fusion artifact locator differs from its publication")
        self.plane.verify_manifest(m)
        return m

    def read(self, key, kind, access=None):
        m = self.manifest(key)
        if m is None:
            return None
        if (
            m.logical.payload_schema != kind.SCHEMA
            or access is not None
            and m.logical.outcome_access is not access
        ):
            raise ValueError("fusion record role or access differs")
        raw = read_bounded_bytes(
            self.plane.root.resolve(self.path(key), for_write=False),
            maximum_bytes=m.materialization.size_bytes,
        )
        if sha256(raw).hexdigest() != m.logical.content_sha256:
            raise ValueError("fusion record bytes differ from original custody")
        return decode_canonical_bytes(raw, kind, maximum_bytes=len(raw))

    def publish_record(self, key, record):
        self.write(key, record)
        return ArtifactIdentity(
            key,
            "fusion-control-product",
            record.SCHEMA,
            record.fingerprint(),
            "application/json",
            len(record.canonical_bytes()),
        )

    def receipt(self, task):
        return self.receipts.read_by_receipt_id(
            self.run, task, "receipt." + self.run + "." + task + ".a1"
        )

    def complete(self, task, record, inputs, access):
        result = self.write(task, record, access)
        attempt = f"{self.run}.{task}.a1"
        receipt = CanonicalTaskReceipt(
            "receipt." + attempt,
            self.run,
            task,
            attempt,
            self.sha,
            tuple(sorted(set(inputs))),
            (result.materialization,),
            (result.logical,),
            (ReceiptCheck("complete-assigned-return", True, ()),),
            OperationalStatus.SUCCEEDED,
            (),
        )
        self.receipts.commit(receipt, visibility_ceiling=VISIBLE, outcome_access=access)
        return record

    def effect(self, task, parents, kind, access, acquire):
        intent = Contact(task, tuple(parents))
        marker = task + ".intent"
        previous = self.read(marker, Contact, BLIND)
        if previous is not None:
            if previous != intent:
                raise ValueError("native acquisition parents changed")
            receipt = self.receipt(task)
            record = self.read(task, kind, access)
            m = self.manifest(task)
            marker_manifest = self.manifest(marker)
            cost = self.read(task + ".cost", ContactCost, access)
            if cost is None:
                raise ValueError(
                    f"unresolved prior contact: {task}; inspect its original workspace"
                )
            originals = [self.manifest(row.object_id) for row in cost.originals]
            if any(
                m is None or m.logical.content_sha256 != row.object_fingerprint
                for m, row in zip(originals, cost.originals, strict=True)
            ):
                raise ValueError("native original differs from the completed contact")
            inputs = tuple(
                sorted(
                    [
                        marker_manifest.materialization.materialization_id,
                        self.manifest(
                            task + ".cost"
                        ).materialization.materialization_id,
                        *(m.materialization.materialization_id for m in originals),
                    ]
                )
            )
            if (
                receipt is None
                or record is None
                or receipt.implementation_commit != self.sha
                or receipt.output_materializations != (m.materialization,)
                or receipt.output_logical_artifacts != (m.logical,)
                or receipt.input_materialization_ids != inputs
            ):
                raise ValueError(
                    f"unresolved prior contact: {task}; inspect its original workspace"
                )
            return record
        start = self.write(marker, intent, BLIND)
        if not start.created:
            raise ValueError("another worker owns the native contact")
        originals = []
        materials = [start.materialization.materialization_id]
        sizes = []

        def publish(label, record):
            key = task + "." + label
            raw = self.write(key, record, access)
            originals.append(ObjectIdentity.from_record(key, record))
            materials.append(raw.materialization.materialization_id)
            sizes.append(raw.materialization.size_bytes)

        wall, cpu = monotonic_ns(), process_time_ns()
        value = acquire(publish)
        cost = ContactCost(
            task,
            monotonic_ns() - wall,
            process_time_ns() - cpu,
            tuple(originals),
            sum(sizes),
        )
        materials.append(
            self.write(task + ".cost", cost, access).materialization.materialization_id
        )
        return self.complete(task, value, materials, access)
