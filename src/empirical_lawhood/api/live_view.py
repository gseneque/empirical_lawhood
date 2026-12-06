# SPDX-License-Identifier: MPL-2.0
"""Bounded, released presentation snapshots; no scientific or native execution.

The publisher reads an approved release once per change. Browser requests read
only its cache. These records describe presentation, never scientific custody.
"""
from __future__ import annotations

import argparse
import copy
import fcntl
import hashlib
import json
import math
import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA = "empirical-lawhood/live-view-snapshot"
VERSION = "1.2.0"
READ_VERSIONS = {"1.0.0", "1.1.0", VERSION}
PROGRAMMES = ("rubisco", "quake")
MAX_BYTES = 1024 * 1024
MAX_SOURCE_BYTES = 4 * MAX_BYTES
MAX_HISTORY = 32
MAX_EVENTS = 64
MAX_POINTS = 256
MAX_LEARNING_RECORDS = 16
MAX_LEARNING_BYTES = 256 * 1024
MAX_OPERATIVE_RECORD_SEQUENCES = 2048
LEARNING_COLLECTIONS = ("questions", "predictions", "assessments", "regularities", "prerequisites", "actions")
ORGANIZATION_COLLECTIONS = ("repertoire", "operative_records")
LEARNING_COUNTS = ("observations_consumed", "transitions_observed", "model_updates", "prospective_assessments")
SEQUENCE_BASES = {"publication-ordinal", "checkpoint-with-emergency-slot"}
SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$")
VIDEO = re.compile(r"^[A-Za-z0-9_-]{11}$")
STATES = {"unstarted", "active", "idle", "completed", "interrupted", "unavailable", "recorded"}
ORIGINS = {"observed", "client-derived", "reconstructed", "interpolated", "illustrative"}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def _text(value, maximum=2048, nullable=False):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ValueError("invalid public text")
    if any(token in value.lower() for token in ("/home/", "/workspace/", "stream_key", "stream-key", "access_token", "private_key")):
        raise ValueError("private operational content cannot enter a released view")
    return value


def _number(value, nullable=False):
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError("nonfinite presentation number")
    return value


def _stamp(value):
    if value is None:
        return None
    parsed = datetime.fromisoformat(_text(value, 64).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("UTC timestamp requires a timezone")
    return parsed.astimezone(timezone.utc)


def _identifier(value):
    if not isinstance(value, str) or not SAFE.fullmatch(value):
        raise ValueError("invalid public identity")
    return value


def _clock(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {"clock_id", "coordinate", "unit", "origin", "event", "generation"}:
        raise ValueError("invalid clock descriptor")
    _text(value["clock_id"], 256)
    coordinate = value["coordinate"]
    if isinstance(coordinate, str):
        _text(coordinate, 128)
        try:
            if not Decimal(coordinate).is_finite():
                raise ValueError("nonfinite clock coordinate")
        except InvalidOperation as error:
            raise ValueError("invalid decimal clock coordinate") from error
    else:
        _number(coordinate)
    _text(value["unit"], 32)
    for key in ("origin", "event", "generation"):
        if key in value:
            _text(value[key], 256, nullable=True)
    return value


def _link(value):
    _text(value, 2048)
    if re.fullmatch(r"/evidence/[A-Za-z0-9._-]+", value):
        return value
    parts = urlsplit(value)
    if (parts.scheme != "https" or parts.username or parts.password or parts.port
            or parts.hostname not in {"github.com", "doi.org", "arxiv.org", "empiricallawhood.org"}
            or parts.query):
        raise ValueError("unselected evidence URL")
    return value


def canonical(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def read_json(path, limit=MAX_SOURCE_BYTES):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("selected presentation input exceeds its byte bound")
    value = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
    return value, raw


def _public_learning_value(value, depth=0, array_limit=128):
    """Bound released learner detail without interpreting or recomputing it."""
    if depth > 8:
        raise ValueError("learner detail exceeds its nesting bound")
    if value is None or type(value) is bool:
        return
    if isinstance(value, str):
        _text(value, 4096)
    elif isinstance(value, (float, int)):
        _number(value)
        if isinstance(value, int) and abs(value) > 2**53 - 1:
            raise ValueError("large learner integers require exact decimal strings")
    elif isinstance(value, list):
        if len(value) > array_limit:
            raise ValueError("learner detail exceeds its array bound")
        for item in value:
            _public_learning_value(item, depth + 1)
    elif isinstance(value, dict):
        if len(value) > 96:
            raise ValueError("learner detail exceeds its object bound")
        for key, item in value.items():
            _text(key, 256)
            limit = MAX_OPERATIVE_RECORD_SEQUENCES if key == "record_sequences" else 128
            _public_learning_value(item, depth + 1, array_limit=limit)
    else:
        raise ValueError("invalid learner detail value")


def _learning_numeric_value(value):
    """Preserve exact released decimal values; never fit or assess a model."""
    if value is None:
        return
    if type(value) is int and abs(value) <= 2**53 - 1:
        return
    if isinstance(value, dict):
        for item in value.values():
            _learning_numeric_value(item)
    elif isinstance(value, list):
        for item in value:
            _learning_numeric_value(item)
    elif isinstance(value, str):
        try:
            if not Decimal(value).is_finite():
                raise ValueError("nonfinite learner value")
        except InvalidOperation as error:
            raise ValueError("learner numeric values require exact decimal strings") from error
    else:
        raise ValueError("learner numeric values require exact decimal strings")


def validate_learning(learning):
    """Read exact organisation projections, including retained historical v1.

    The envelope field keeps its original transport identity. Revision two
    exposes operative use; the viewer never infers a question or capability.
    """
    if learning is None:
        return None
    if not isinstance(learning, dict):
        raise ValueError("invalid released online inquiry fields")
    revision = learning.get("version")
    if type(revision) is not int or (learning.get("schema"), revision) not in {
            ("el.online-inquiry-view.v1", 1), ("el.online-inquiry-view.v2", 2), ("el.online-inquiry-view.v3", 3),
            ("el.online-inquiry-view.v4", 4), ("el.online-inquiry-view.v5", 5)}:
        raise ValueError("unsupported online inquiry revision")
    collections = LEARNING_COLLECTIONS + (ORGANIZATION_COLLECTIONS if revision >= 2 else ())
    fields = {"schema", "version", "status", "selection_criterion", "evidence_ceiling", *LEARNING_COUNTS, *LEARNING_COLLECTIONS}
    if revision >= 2:
        fields.update({"active_work", *ORGANIZATION_COLLECTIONS})
    if revision >= 3:
        fields.add("deferrals")
    if revision >= 4:
        fields.add("receiver_counts")
    if revision >= 5:
        fields.add("procedures")
        collections += ("procedures",)
    if set(learning) != fields:
        raise ValueError("invalid released online inquiry fields")
    if revision >= 5 and (not isinstance(learning["procedures"], list) or len(learning["procedures"]) > 12):
        raise ValueError("invalid procedure census")
    if revision >= 3 and (not isinstance(learning["deferrals"], dict)
                          or any(type(value) is not int or value < 0 for value in learning["deferrals"].values())):
        raise ValueError("invalid inquiry deferral census")
    if revision >= 4 and (not isinstance(learning["receiver_counts"], dict) or
                          any(type(v) is not int or v < 0 for v in learning["receiver_counts"].values())):
        raise ValueError("invalid receiver census")
    _public_learning_value(learning)
    for key in ("status", "selection_criterion", "evidence_ceiling"):
        _text(learning[key], 2048)
    for key in LEARNING_COUNTS:
        if type(learning[key]) is not int or learning[key] < 0:
            raise ValueError("invalid online inquiry count")
    required = {"id", "status", "summary", "source_input_sequence"}
    optional = {"proposal_id", "requirement_id", "model_id", "error", "support", "predicted", "observed"}
    if revision >= 2:
        optional.update({"operation_id", "question_id", "supplier_id", "consumer_id", "related_ids", "record_sequences"})
    if revision >= 3:
        optional.update({"adequacy", "advantage", "gain", "use", "request_id", "supplier_request_id"})
    if revision >= 4:
        optional.update({"trial_id", "related_requests"})
    for collection in collections:
        records = learning[collection]
        if not isinstance(records, list) or len(records) > MAX_LEARNING_RECORDS:
            raise ValueError("online inquiry window exceeds its record bound")
        ids = set()
        for record in records:
            if not isinstance(record, dict) or not required <= set(record) or set(record) - required - optional:
                raise ValueError("invalid released online inquiry record")
            for key in ("id", "status", "summary"):
                _text(record[key], 2048)
            if record["id"] in ids:
                raise ValueError("duplicate online inquiry record identity")
            ids.add(record["id"])
            if type(record["source_input_sequence"]) is not int or record["source_input_sequence"] < 0:
                raise ValueError("invalid inquiry input sequence")
            for key in ("proposal_id", "requirement_id", "model_id", "operation_id", "question_id", "supplier_id", "consumer_id"):
                if key in record:
                    _text(record[key], 512, nullable=True)
            if "related_ids" in record:
                if not isinstance(record["related_ids"], list) or len(record["related_ids"]) > 128:
                    raise ValueError("invalid organisation record dependencies")
                for identity in record["related_ids"]:
                    _text(identity, 512)
            if "record_sequences" in record:
                _validate_record_sequences(record["record_sequences"], record["source_input_sequence"])
            if collection == "operative_records" and isinstance(record.get("support"), dict):
                support = record["support"]
                if "record_sequences" in support:
                    _validate_record_sequences(support["record_sequences"], record["source_input_sequence"])
                if "required_by" in support:
                    if not isinstance(support["required_by"], list) or len(support["required_by"]) > 128:
                        raise ValueError("invalid operative record consumers")
                    for identity in support["required_by"]:
                        _text(identity, 512)
            if revision >= 3 and collection == "assessments":
                if record.get("adequacy") not in {"within-tolerance", "outside-tolerance", "out-of-scope", "unevaluable", "no-forecast"}:
                    raise ValueError("missing forecast adequacy disposition")
                advantages = {"better", "tied", "worse", "out-of-scope", "unevaluable", "no-forecast"}
                if revision >= 4:
                    advantages.add("no-comparator")
                if record.get("advantage") not in advantages:
                    raise ValueError("missing comparator disposition")
            for key in ("error", "predicted", "observed", "gain"):
                if key in record:
                    _learning_numeric_value(record[key])
    if revision >= 2 and learning["active_work"] is not None:
        work = learning["active_work"]
        required_work = {"id", "kind", "status", "question_id", "operation_id", "requirement_id", "source_input_sequence", "record_sequences", "reason"}
        if not isinstance(work, dict) or set(work) != required_work:
            raise ValueError("invalid active organisation work")
        for key in ("id", "kind", "status", "reason"):
            _text(work[key], 2048)
        for key in ("question_id", "operation_id", "requirement_id"):
            _text(work[key], 512, nullable=True)
        if type(work["source_input_sequence"]) is not int or work["source_input_sequence"] < 0:
            raise ValueError("invalid active work input sequence")
        _validate_record_sequences(work["record_sequences"], work["source_input_sequence"])
    if len(canonical(learning)) > MAX_LEARNING_BYTES:
        raise ValueError("online inquiry projection exceeds its byte bound")
    return learning


def _validate_record_sequences(sequences, cutoff):
    if (not isinstance(sequences, list) or len(sequences) > MAX_OPERATIVE_RECORD_SEQUENCES
            or any(type(item) is not int or not 0 <= item <= cutoff for item in sequences)):
        raise ValueError("invalid operative record availability")


def publication_sequence_basis(document):
    return document["publication"].get("sequence_basis", "publication-ordinal")


def presentation_gap(previous, current):
    before, after = previous["identity"]["sequence"], current["identity"]["sequence"]
    if publication_sequence_basis(current) == "checkpoint-with-emergency-slot":
        before, after = before // 2, after // 2
        label = "Presentation checkpoint gap"
    else:
        label = "Presentation sequence gap"
    if after > before + 1:
        return f"{label}: {before + 1}–{after - 1}; primary recording status is independent"
    return None


def validate_snapshot(document, programme=None):
    """Validate every rendered field and reject unrecognized contract revisions."""
    required = {"schema", "version", "programme", "identity", "time", "state", "question", "activity_detail", "findings", "unknowns", "quantities", "stages", "visual", "events", "coverage", "media", "evidence", "publication"}
    if isinstance(document, dict) and document.get("version") in {"1.1.0", VERSION}:
        required.update({"learning", "infrastructure"})
    if not isinstance(document, dict) or set(document) != required:
        raise ValueError("invalid LiveViewSnapshot fields")
    if document["schema"] != SCHEMA or document["version"] not in READ_VERSIONS:
        raise ValueError("unsupported LiveViewSnapshot revision")
    if document["programme"] not in PROGRAMMES or programme not in (None, document["programme"]):
        raise ValueError("wrong programme")
    validate_learning(document.get("learning"))
    infrastructure = document.get("infrastructure")
    if infrastructure is not None:
        if not isinstance(infrastructure, dict) or set(infrastructure) != {"automatic_respawn", "last_action"}:
            raise ValueError("invalid infrastructure projection")
        if type(infrastructure["automatic_respawn"]) is not bool:
            raise ValueError("automatic respawn requires an explicit boolean")
        if infrastructure["last_action"] is not None and not isinstance(infrastructure["last_action"], dict):
            raise ValueError("invalid infrastructure action")
        _public_learning_value(infrastructure)
    identity = document["identity"]
    if set(identity) != {"selection_id", "run_id", "actor_id", "dependence_root", "source_revision", "source_reference", "source_sha256", "publisher_generation", "sequence", "materials"}:
        raise ValueError("invalid source binding")
    _identifier(identity["selection_id"])
    _identifier(identity["publisher_generation"])
    for key in ("run_id", "source_revision", "source_reference", "dependence_root"):
        _text(identity[key], 512)
    _text(identity["actor_id"], 512, nullable=True)
    if not re.fullmatch(r"[a-f0-9]{64}", identity["source_sha256"]):
        raise ValueError("source bytes require a SHA-256 binding")
    if type(identity["sequence"]) is not int or identity["sequence"] < 0:
        raise ValueError("invalid publisher sequence")
    if not isinstance(identity["materials"], list) or len(identity["materials"]) > 32:
        raise ValueError("invalid material census")
    for material in identity["materials"]:
        _text(material, 512)
    timing = document["time"]
    if set(timing) != {"source", "available", "sampled_at_utc", "collected_at_utc", "published_at_utc", "observation_utc_interval", "source_date", "freshness_seconds", "freshness_basis"}:
        raise ValueError("invalid presentation times")
    if timing["freshness_basis"] not in {"observation-sample", "actor-availability", "unknown"}:
        raise ValueError("invalid source-age meaning")
    _clock(timing["source"])
    _clock(timing["available"])
    for key in ("sampled_at_utc", "collected_at_utc", "published_at_utc"):
        _stamp(timing[key])
    if timing["published_at_utc"] is None or timing["collected_at_utc"] is None:
        raise ValueError("publisher and collection times are required")
    _text(timing["source_date"], 128, nullable=True)
    interval = timing["observation_utc_interval"]
    if interval is not None:
        if set(interval) != {"earliest", "latest"} or _stamp(interval["earliest"]) is None or _stamp(interval["latest"]) is None:
            raise ValueError("invalid UTC alignment")
        if _stamp(interval["earliest"]) > _stamp(interval["latest"]):
            raise ValueError("inverted UTC alignment")
    if _number(timing["freshness_seconds"]) <= 0:
        raise ValueError("freshness duration must be positive")
    state = document["state"]
    if set(state) != {"activity", "scientific_disposition", "recording", "initiation"} or state["activity"] not in STATES:
        raise ValueError("invalid activity state")
    for key in ("scientific_disposition", "recording", "initiation"):
        _text(state[key], 512, nullable=True)
    for key in ("question", "activity_detail"):
        _text(document[key])
    for key in ("findings", "unknowns"):
        if not isinstance(document[key], list) or len(document[key]) > 16:
            raise ValueError("unbounded presentation text")
        for value in document[key]:
            _text(value)
    if not isinstance(document["quantities"], list) or len(document["quantities"]) > 24:
        raise ValueError("unbounded quantity list")
    for quantity in document["quantities"]:
        if set(quantity) != {"label", "value", "unit", "definition", "uncertainty", "assigned", "assessed", "independent_unit", "source_reference"}:
            raise ValueError("invalid quantity fields")
        _number(quantity["value"], nullable=True)
        for key in ("label", "unit", "definition", "uncertainty", "independent_unit", "source_reference"):
            _text(quantity[key], nullable=key == "uncertainty")
        for key in ("assigned", "assessed"):
            if quantity[key] is not None and (type(quantity[key]) is not int or quantity[key] < 0):
                raise ValueError("invalid quantity denominator")
    if not isinstance(document["stages"], list) or len(document["stages"]) > 16:
        raise ValueError("unbounded stages")
    for stage in document["stages"]:
        if set(stage) != {"label", "status", "source_reference"}:
            raise ValueError("invalid stage")
        for value in stage.values():
            _text(value, 512)
    visual = document["visual"]
    if set(visual) != {"kind", "origin", "label", "unit", "x_unit", "series", "atoms", "bonds", "source_reference", "coverage"}:
        raise ValueError("invalid visual fields")
    if visual["kind"] not in {"schematic", "geometry", "series", "worldline", "none"} or visual["origin"] not in ORIGINS:
        raise ValueError("invalid visual meaning")
    for key in ("label", "unit", "x_unit", "source_reference", "coverage"):
        _text(visual[key], 2048)
    if len(visual["series"]) > 8 or sum(len(row["points"]) for row in visual["series"]) > MAX_POINTS:
        raise ValueError("presentation point window exceeds limit")
    for series in visual["series"]:
        if set(series) != {"label", "source_reference", "points"}:
            raise ValueError("invalid visual series")
        _text(series["label"], 512)
        _text(series["source_reference"], 1024)
        for point in series["points"]:
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError("invalid plot point")
            for number in point:
                _number(number, nullable=True)
    if len(visual["atoms"]) > 256 or len(visual["bonds"]) > 512:
        raise ValueError("geometry exceeds the display selection")
    ids = set()
    for atom in visual["atoms"]:
        if set(atom) != {"id", "element", "residue", "position", "source_reference"} or len(atom["position"]) != 3:
            raise ValueError("invalid selected atom")
        if atom["id"] in ids:
            raise ValueError("duplicate selected atom")
        ids.add(atom["id"])
        for key in ("id", "element", "residue", "source_reference"):
            _text(atom[key], 512)
        for number in atom["position"]:
            _number(number)
    for bond in visual["bonds"]:
        if not isinstance(bond, list) or len(bond) != 2 or not set(bond) <= ids:
            raise ValueError("bond lacks an explicitly selected atom")
    events = document["events"]
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        raise ValueError("unbounded worldline events")
    for event in events:
        if set(event) != {"sequence", "kind", "source_reference", "occurred_at", "available_at_utc", "summary", "origin"}:
            raise ValueError("invalid worldline event")
        if type(event["sequence"]) is not int or event["sequence"] < 0 or event["origin"] not in ORIGINS:
            raise ValueError("invalid event identity")
        for key in ("kind", "source_reference", "summary"):
            _text(event[key])
        _clock(event["occurred_at"])
        _stamp(event["available_at_utc"])
    coverage = document["coverage"]
    if set(coverage) != {"description", "from_sequence", "to_sequence", "complete", "gaps"} or type(coverage["complete"]) is not bool:
        raise ValueError("invalid recording coverage")
    _text(coverage["description"])
    for key in ("from_sequence", "to_sequence"):
        if coverage[key] is not None and (type(coverage[key]) is not int or coverage[key] < 0):
            raise ValueError("invalid coverage sequence")
    if len(coverage["gaps"]) > 64:
        raise ValueError("unbounded gap list")
    for gap in coverage["gaps"]:
        _text(gap, 1024)
    media = document["media"]
    if media is not None:
        if set(media) != {"youtube_video_id", "encounter_id", "camera", "camera_tracking", "alignment", "capture_segment", "represented_interval"}:
            raise ValueError("invalid media binding")
        if media["youtube_video_id"] is not None and not VIDEO.fullmatch(media["youtube_video_id"]):
            raise ValueError("invalid YouTube video ID")
        for key in ("encounter_id", "camera", "camera_tracking", "alignment", "capture_segment", "represented_interval"):
            _text(media[key], 1024, nullable=True)
        if media["alignment"] != "unknown":
            raise ValueError("this viewer release does not assert video/native alignment")
        if media["encounter_id"] != identity["run_id"]:
            raise ValueError("camera belongs to a different encounter")
    if len(document["evidence"]) > 12:
        raise ValueError("unbounded evidence references")
    for reference in document["evidence"]:
        if set(reference) != {"label", "url", "sha256"}:
            raise ValueError("invalid evidence link")
        _text(reference["label"], 256)
        _link(reference["url"])
        if reference["sha256"] is not None and not re.fullmatch(r"[a-f0-9]{64}", reference["sha256"]):
            raise ValueError("invalid evidence digest")
    publication = document["publication"]
    publication_fields = {"expires_at_utc", "scope"}
    if document["version"] == VERSION:
        publication_fields.add("sequence_basis")
    if set(publication) != publication_fields:
        raise ValueError("invalid release scope")
    if publication_sequence_basis(document) not in SEQUENCE_BASES:
        raise ValueError("invalid publication sequence meaning")
    _stamp(publication["expires_at_utc"])
    _text(publication["scope"], 512)
    if len(canonical(document)) > MAX_BYTES:
        raise ValueError("snapshot exceeds the selected presentation byte bound")
    return document


def base_snapshot(programme, *, selection, run, source_reference, source_revision, source_sha256, generation, sequence=0, now=None):
    now = now or utc_now()
    return dict(schema=SCHEMA, version=VERSION, programme=programme,
        identity=dict(selection_id=selection, run_id=run, actor_id=None, dependence_root=run,
            source_revision=source_revision, source_reference=source_reference, source_sha256=source_sha256,
            publisher_generation=generation, sequence=sequence, materials=[]),
        time=dict(source=None, available=None, sampled_at_utc=None, collected_at_utc=now, published_at_utc=now,
            observation_utc_interval=None, source_date=None, freshness_seconds=120, freshness_basis="unknown"),
        state=dict(activity="unstarted", scientific_disposition="Not assessed", recording="No recording supplied", initiation=None),
        question="", activity_detail="", findings=[], unknowns=[], quantities=[], stages=[],
        visual=dict(kind="none", origin="illustrative", label="No visual data supplied", unit="", x_unit="", series=[], atoms=[], bonds=[], source_reference=source_reference, coverage="No spatial samples supplied"),
        events=[], coverage=dict(description="No source observation supplied", from_sequence=None, to_sequence=None, complete=False, gaps=[]),
        media=None, evidence=[], learning=None, infrastructure=None, publication=dict(expires_at_utc=None, sequence_basis="publication-ordinal", scope="Released presentation only; original custody remains with its owner"))


def quantity(label, value, unit, definition, source_reference, *, assigned=None, assessed=None, independent_unit="Unavailable", uncertainty=None):
    return dict(label=label, value=value, unit=unit, definition=definition, source_reference=source_reference,
        assigned=assigned, assessed=assessed, independent_unit=independent_unit, uncertainty=uncertainty)


def quake_snapshot(released_document, *, now=None):
    """Project the recorder's already released, bounded participant record."""
    from empirical_lawhood.methods.online_question_text import original_question_reason
    source = released_document
    if source.get("schema") != "quake.encounter-view.v1":
        raise ValueError("select a released Quake encounter view")
    raw = canonical(source)
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("Quake release exceeds its selected bound")
    generation = _identifier(source["source_generation"])
    result = base_snapshot("quake", selection="quake-encounter", run=source["encounter_id"],
        source_reference=source.get("source_reference", "quake:released-participant-view"),
        source_revision=source.get("producing_source_revision", "Unavailable in released record"),
        source_sha256=hashlib.sha256(raw).hexdigest(), generation=generation,
        sequence=source["producer_sequence"], now=now)
    result["identity"].update(actor_id=source["actor_id"], dependence_root=source.get("dependence_root", source["encounter_id"]))
    result["publication"]["sequence_basis"] = source.get("publication_sequence_basis", "publication-ordinal")
    sampled = source.get("last_sampled_at_utc")
    available_utc = source.get("last_available_at_utc")
    dated_observation = sampled or available_utc
    result["time"].update(source=source.get("last_source_at"), available=source.get("last_available_at"),
        sampled_at_utc=sampled, collected_at_utc=source.get("collected_at_utc") or result["time"]["collected_at_utc"],
        observation_utc_interval={"earliest": dated_observation, "latest": dated_observation} if dated_observation else None,
        freshness_basis="observation-sample" if sampled else "actor-availability" if available_utc else "unknown",
        source_date="Latest actor availability: " + available_utc if not sampled and available_utc else None)
    status = source.get("status", "unavailable")
    activity = {"inactive-no-initiation": "idle", "active-online-el": "active", "running": "active", "active": "active", "stopped": "recorded", "recorder-failed": "interrupted", "source-disconnected": "interrupted", "unstarted": "unstarted"}.get(status, "unavailable")
    initiation = source.get("initiation") or {}
    result["state"].update(activity=activity, scientific_disposition="Open exploratory encounter; no agency or learning score",
        recording="Primary recorder healthy" if source.get("recorder", {}).get("healthy") else "Primary recording unavailable or interrupted",
        initiation="No initiating mechanism supplied" if initiation.get("status") == "absent" else initiation.get("status", "Initiation status unavailable"))
    if activity == "interrupted":
        result["state"]["recording"] = "Primary recording interrupted"
    elif status == "stopped":
        result["state"]["recording"] = "Primary recording stopped"
    result["question"] = "What happens when an EL actor encounters a continuing Quake world?"
    result["activity_detail"] = {"inactive-no-initiation": "The participant can receive ordinary observations. No initiating mechanism is supplied, so inactivity is expected.", "source-disconnected": "The participant source is disconnected. The last retained window remains dated.", "recorder-failed": "Primary recording failed. Native action must remain stopped."}.get(status, "Latest released participant status: " + status + ".")
    result["unknowns"] = ["One encounter is one dependent history. Actions, frames and respawns are not independent trials.", "The video and latest EL status have no established time alignment."]
    result["quantities"] = [quantity("Recorded observations", source.get("observation_count"), "observations", "Participant observations retained by the primary recorder", result["identity"]["source_reference"], independent_unit="One continuing encounter")]
    if "stale_decisions" in source.get("resources", {}):
        result["quantities"].append(quantity("Expired decision opportunities", source["resources"]["stale_decisions"],
            "opportunities", "Otherwise ready context exceeded the recorder's 500 ms deadline before selection",
            result["identity"]["source_reference"], independent_unit="One continuing encounter"))
    for event in source.get("events", [])[-MAX_EVENTS:]:
        result["events"].append(dict(sequence=event["sequence"], kind=event["kind"], source_reference=event["source_reference"],
            occurred_at=event.get("occurred_at"), available_at_utc=event.get("available_at_utc"),
            summary=event["summary"], origin=event.get("origin", "observed")))
    coverage = source.get("coverage") or {}
    gaps = [item if isinstance(item, str) else json.dumps(item, sort_keys=True) for item in coverage.get("gaps", [])][-64:]
    result["coverage"].update(description="Bounded released event window; primary history remains with the recorder", from_sequence=coverage.get("from_sequence"), to_sequence=coverage.get("to_sequence"), complete=bool(coverage.get("complete", False)), gaps=gaps)
    points = []
    for sample in source.get("worldline", [])[-MAX_POINTS:]:
        position = sample.get("position")
        if isinstance(position, list) and len(position) >= 2:
            points.append([position[0], position[1]])
    if points:
        result["visual"].update(kind="worldline", origin="client-derived", label="Actor-visible horizontal positions", unit="Quake map units", x_unit="Quake map units", series=[dict(label="Released actor positions", source_reference=result["identity"]["source_reference"], points=points)], coverage="At most 256 released samples; projection only, no interpolation across gaps")
    media = source.get("media") or {}
    if media.get("youtube_video_id"):
        result["media"] = dict(youtube_video_id=media["youtube_video_id"], encounter_id=source["encounter_id"], camera=media.get("camera", "Selected broadcast camera"), camera_tracking=media.get("camera_tracking", "unknown"), alignment="unknown", capture_segment=media.get("capture_segment"), represented_interval=media.get("represented_interval"))
    result["infrastructure"] = copy.deepcopy(source.get("infrastructure"))
    learning = copy.deepcopy(source.get("learning"))
    if isinstance(learning, dict) and learning.get("schema") == "el.online-inquiry-view.v2":
        # Historical releases retain their exact source digest above. Only
        # remove the known producer-added question reopening prefix for display.
        questions = learning.get("questions")
        if isinstance(questions, list):
            for question in questions:
                if isinstance(question, dict) and "summary" in question:
                    question["summary"] = original_question_reason(question["summary"], retain_reopening=True)
        work = learning.get("active_work")
        if isinstance(work, dict) and "reason" in work:
            work["reason"] = original_question_reason(work["reason"], retain_reopening=True)
    result["learning"] = validate_learning(learning)
    if result["learning"] is not None:
        learning = result["learning"]
        result["state"]["scientific_disposition"] = "Exploratory organisation; encountered relations retain their local evidence limits"
        learning_detail = "The released organisation records its conduct, retained distinctions, conditions and later uses. A scientific question is shown only when the actor records one."
        if status in {"recorder-failed", "source-disconnected"}:
            result["activity_detail"] += " " + learning_detail
        else:
            result["activity_detail"] = learning_detail
        if learning["version"] >= 2:
            work = learning["active_work"]
            question_id = work.get("question_id") if work else None
            question = next((item for item in learning["questions"] if item["id"] == question_id), None)
            if question is not None:
                result["question"] = question["summary"]
        elif learning["questions"]:
            # Preserve the historical projection's interpretation. Do not add
            # current operative state to the original v1 records.
            result["question"] = learning["questions"][-1]["summary"]
        result["unknowns"].append("Local candidate regularities and constructed prerequisites do not establish qualified laws, general intelligence or performance in another encounter.")
    if "emergency" in str(source.get("projection_origin", "")).lower():
        result["activity_detail"] += " This emergency health notice retains scientific values from the last authenticated checkpoint."
        result["publication"]["scope"] = "Emergency health notice; scientific values retain the last authenticated checkpoint"
    return validate_snapshot(result)


def retained_rubisco_snapshot(record, *, source_sha256, report_sha256, now=None):
    """Display exact released frame values, not a fresh molecular assessment."""
    if record.get("source_study") != "gp-coupled-release-20261120" or record.get("frame_columns") != ["time_fs", "maximum_contact_A", "nearest_water_A", "water_intact", "precursor", "water_clearance_A", "source_shape_RMS_A"]:
        raise ValueError("the selected Rubisco source changed; select a new adapter explicitly")
    reference = "gp-coupled-release-20261120:released-frame-data"
    result = base_snapshot("rubisco", selection="gp-precursor-release-20261120", run=record["source_study"], source_reference=reference,
        source_revision="Original producer commit is not recorded in this released derivative; source SHA-256 is retained",
        source_sha256=source_sha256, generation="gp-precursor-release-20261120", now=now)
    result["identity"]["materials"] = ["Galdieria partita activated L8S8; Met1 WT", "Galdieria partita activated L8S8; Met1 I95M", "Galdieria partita activated L8S8; Val1 WT", "Galdieria partita activated L8S8; Val1 I95M"]
    result["time"].update(source_date="20 November 2026; exact UTC acquisition time unavailable", freshness_seconds=86400)
    result["state"].update(activity="recorded", scientific_disposition="Turnover and CO₂/O₂ specificity remain unresolved", recording="Released molecular frame data retained")
    result["question"] = "Can the I95M change improve Rubisco turnover while preserving CO₂/O₂ specificity?"
    result["activity_detail"] = "No current molecular acquisition is connected. The latest selected molecular record follows the magnesium site for 60 femtoseconds. FTR-00 and FTR-01 are complete; the next molecular acquisition is FTR-02."
    result["findings"] = ["Initially coordinated water left the first shell in all four matched constructions. No outer-start path established the joint precursor by 60 fs.", "The starting preparation still determined the sampled local structures. Met1 and Val1 processing assignments remain distinct."]
    result["unknowns"] = ["Equilibrium populations, productive-cycle time, paired turnover and specificity are unresolved.", "These are molecular model trajectories, not biochemical assays. The equal-reliability cost reduction is unmeasured.", "Cartesian atomic coordinates are absent from this public derivative. The molecular drawing is a labelled schematic."]
    accounting = record["accounting"]
    result["quantities"] = [quantity("Native calls in campaign", accounting["native_calls"], "calls", "Complete campaign count, including wrapper failures", reference, assigned=accounting["native_calls"], assessed=None, independent_unit="Calls are nested within the original campaign; not biological replicates"), quantity("CPU time", accounting["native_CPU_hours"], "CPU hours", "Native campaign CPU time; installation, labour and electricity are unpriced", reference, independent_unit="Original complete campaign"), quantity("Paired kinetic forecast", None, "ratio", "I95M / WT turnover and specificity in both processing assignments", reference, independent_unit="Unavailable biological replication")]
    result["stages"] = [dict(label="Matched molecular constructions", status="Recorded; one per genotype and processing assignment", source_reference=reference), dict(label="Gas-free precursor paths", status="Recorded; local preparation dependence persists", source_reference=reference), dict(label="FTR-00 / FTR-01", status="Completed 24 November; exact circuit response is separate context", source_reference="thermal-rc-response:released-readout"), dict(label="FTR-02 molecular references", status="Next selected acquisition; no new result supplied", source_reference="FOUNDATIONSTORUBISCO:FTR-02"), dict(label="Joint kinetic forecast", status="Unresolved; assays unentered", source_reference=reference)]
    series = []
    for key, trajectory in sorted(record["trajectories"].items()):
        series.append(dict(label=key, source_reference=f"{reference}:trajectories/{key}", points=[[frame[0], frame[1]] for frame in trajectory["frames"]]))
    result["visual"].update(kind="series", origin="observed", label="Maximum magnesium contact along the returned paths", unit="Å", x_unit="fs (molecular model time)", series=series, coverage="All 31 released frames from each of eight paths; 2 fs spacing, nested within four constructions")
    result["coverage"].update(description="Eight gas-free paths, four constructions, one active site per assembly. No biological replicates.", complete=True)
    result["evidence"] = [dict(label="Molecular findings and limits", url="/evidence/gp-precursor-release.md", sha256=report_sha256), dict(label="Exact molecular frame values", url="/evidence/gp-precursor-release.json", sha256=source_sha256)]
    return validate_snapshot(result)


def _atomic(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".pending")
    with temporary.open("wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class SnapshotPublisher:
    """One writer, bounded retained display windows, explicit source replacement."""
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)

    def publish(self, document, *, replace_selection=False):
        with (self.directory / ".publisher.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self._publish(document, replace_selection=replace_selection)

    def _publish(self, document, *, replace_selection=False):
        value = copy.deepcopy(validate_snapshot(document))
        programme, identity = value["programme"], value["identity"]
        current_path = self.directory / (programme + ".json")
        if current_path.exists():
            current, _ = read_json(current_path, MAX_BYTES)
            validate_snapshot(current, programme)
            old = current["identity"]
            binding = ("selection_id", "run_id", "actor_id", "dependence_root", "materials", "publisher_generation", "source_revision", "source_reference")
            if (any(old[key] != identity[key] for key in binding)
                    or publication_sequence_basis(current) != publication_sequence_basis(value)):
                if not replace_selection or old["publisher_generation"] == identity["publisher_generation"]:
                    raise ValueError("source replacement requires an explicit selection and new generation")
            elif identity["sequence"] == old["sequence"]:
                # The receiver adds this presentation-only gap note once. An
                # identical upstream retry need not contain that local note.
                generated = [g for g in current["coverage"]["gaps"] if g.startswith(("Presentation sequence gap: ", "Presentation checkpoint gap: "))]
                for gap in generated:
                    if gap not in value["coverage"]["gaps"]:
                        value["coverage"]["gaps"].append(gap)
                value["coverage"]["gaps"] = value["coverage"]["gaps"][-64:]
                if canonical(value) != canonical(current):
                    raise ValueError("conflicting bytes at an existing generation and sequence")
                return False
            elif identity["sequence"] < old["sequence"]:
                raise ValueError("publisher sequence regressed")
            elif (gap := presentation_gap(current, value)) is not None:
                value["coverage"]["gaps"] = (value["coverage"]["gaps"] + [gap])[-64:]
        raw = canonical(value)
        history = self.directory / "history" / programme
        history.mkdir(parents=True, exist_ok=True)
        name = f"{identity['publisher_generation']}.{identity['sequence']:020d}.json"
        destination = history / name
        if destination.exists() and destination.read_bytes() != raw:
            raise ValueError("immutable presentation history conflicts")
        _atomic(destination, raw)
        _atomic(self.directory / "bindings" / (programme + ".json"), canonical(dict(
            schema="el.live-view-selection-receipt.v1", programme=programme,
            selection_id=identity["selection_id"], publisher_generation=identity["publisher_generation"],
            run_id=identity["run_id"], snapshot_sha256=hashlib.sha256(raw).hexdigest(),
            explicit_replacement=replace_selection)))
        _atomic(current_path, raw)
        retained = sorted(history.glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
        for path in retained[MAX_HISTORY:]:
            path.unlink()
        return True


def prepare(directory, repository):
    """Retain approved public derivatives and prepare both inactive pages."""
    publisher = SnapshotPublisher(directory)
    if any(publisher.directory.iterdir()):
        raise ValueError("prepare requires an empty cache directory")
    root = Path(repository).resolve()
    sources = [("programmes/biology/photosynthesis/records", "gp-precursor-release.json"), ("programmes/biology/photosynthesis/records", "gp-precursor-release.md"), ("programmes/foundations/measurement-and-response/records", "thermal-rc-response.json"), ("programmes/foundations/measurement-and-response/records", "thermal-rc-response.md")]
    manifest = {"schema": "el.live-view-source-selection.v1", "routes": ["/rubisco", "/quake"], "evidence": {}, "source_selection": "Retained Gp precursor release; completed FTR-01 is separate circuit context", "host": "http://127.0.0.1:8765"}
    originals = {}
    for parent, name in sources:
        path = root / parent / name
        with path.open("rb") as stream:
            raw = stream.read(MAX_SOURCE_BYTES + 1)
        if len(raw) > MAX_SOURCE_BYTES:
            raise ValueError("selected evidence exceeds the release limit")
        digest = hashlib.sha256(raw).hexdigest()
        originals[name] = raw
        manifest["evidence"][name] = {"sha256": digest, "source_reference": parent + "/" + name, "bytes": len(raw), "programme": "rubisco"}
        _atomic(publisher.directory / "evidence" / name, raw)
    rubisco = retained_rubisco_snapshot(json.loads(originals["gp-precursor-release.json"]), source_sha256=manifest["evidence"]["gp-precursor-release.json"]["sha256"], report_sha256=manifest["evidence"]["gp-precursor-release.md"]["sha256"])
    rubisco["evidence"].extend([dict(label="Completed FTR-01 circuit result (separate substrate)", url="/evidence/thermal-rc-response.md", sha256=manifest["evidence"]["thermal-rc-response.md"]["sha256"]), dict(label="Exact FTR-01 portable readout", url="/evidence/thermal-rc-response.json", sha256=manifest["evidence"]["thermal-rc-response.json"]["sha256"])])
    quake = base_snapshot("quake", selection="quake-unstarted", run="quake-not-started", source_reference="quake:source-not-supplied", source_revision="No native encounter has been supplied", source_sha256=hashlib.sha256(b"quake source not supplied").hexdigest(), generation="quake-unstarted")
    quake["question"] = "What happens when an EL actor encounters a continuing Quake world?"
    quake["activity_detail"] = "No native encounter or broadcast is connected. This is an unstarted view."
    quake["unknowns"] = ["Participant observations, actor actions and video are unavailable.", "No initiating mechanism, learning result or agency claim is inferred from this empty page."]
    _atomic(publisher.directory / "source-manifest.json", canonical(manifest))
    for value in (rubisco, quake):
        if (publisher.directory / (value["programme"] + ".json")).exists():
            raise ValueError("prepare requires a new cache directory; use publish or explicit replacement for an existing selection")
        publisher.publish(value)
    return manifest


def publish_source(directory, source, *, replace_selection=False, programme="quake"):
    """A changed approved input creates one snapshot, never a visitor-side read."""
    document, raw = read_json(source)
    publisher = SnapshotPublisher(directory)
    current_path = publisher.directory / (programme + ".json")
    expected_digest = hashlib.sha256(canonical(document) if programme == "quake" and document.get("schema") == "quake.encounter-view.v1" else raw).hexdigest()
    if current_path.exists():
        current, _ = read_json(current_path, MAX_BYTES)
        if current["identity"]["source_sha256"] == expected_digest:
            return False
    snapshot = quake_snapshot(document) if programme == "quake" and document.get("schema") == "quake.encounter-view.v1" else validate_snapshot(document, programme)
    return publisher.publish(snapshot, replace_selection=replace_selection)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    initial = sub.add_parser("prepare", help="Create a new two-page cache from the selected released repository records")
    initial.add_argument("--directory", type=Path, required=True)
    initial.add_argument("--repository", type=Path, required=True)
    for name in ("publish", "watch"):
        command = sub.add_parser(name)
        command.add_argument("--directory", type=Path, required=True)
        command.add_argument("--source", type=Path, required=True)
        command.add_argument("--programme", choices=PROGRAMMES, default="quake")
        command.add_argument("--replace-selection", action="store_true")
        if name == "watch":
            command.add_argument("--interval", type=float, default=2.0)
    withdraw = sub.add_parser("withdraw", help="Replace the public selection with an empty unavailable view")
    withdraw.add_argument("--directory", type=Path, required=True)
    withdraw.add_argument("--programme", choices=PROGRAMMES, required=True)
    withdraw.add_argument("--reason", required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        print(json.dumps(prepare(args.directory, args.repository), indent=2))
        return
    if args.command == "withdraw":
        now = utc_now()
        generation = "withdrawn-" + str(time.time_ns())
        value = base_snapshot(args.programme, selection=args.programme + "-withdrawn", run="source-withdrawn", source_reference="operator:withdrawal", source_revision="No source shown", source_sha256=hashlib.sha256(args.reason.encode()).hexdigest(), generation=generation, now=now)
        value["question"] = "The selected source is unavailable."
        value["activity_detail"] = _text(args.reason)
        value["state"]["activity"] = "unavailable"
        SnapshotPublisher(args.directory).publish(value, replace_selection=True)
        # Withdrawal removes previous public display windows; primary custody is untouched.
        for path in (args.directory / "history" / args.programme).glob("*.json"):
            if not path.name.startswith(generation + "."):
                path.unlink()
        manifest_path = args.directory / "source-manifest.json"
        if manifest_path.exists():
            manifest, _ = read_json(manifest_path, MAX_BYTES)
            if manifest.get("schema") != "el.live-view-source-selection.v1":
                raise ValueError("unsupported source manifest during withdrawal")
            manifest["evidence"] = {name: value for name, value in manifest["evidence"].items()
                if value.get("programme") != args.programme}
            _atomic(manifest_path, canonical(manifest))
        print("Public selection withdrawn.")
        return
    if args.command == "watch" and not 0.5 <= args.interval <= 60:
        parser.error("--interval must be between 0.5 and 60 seconds")
    while True:
        try:
            changed = publish_source(args.directory, args.source, replace_selection=args.replace_selection, programme=args.programme)
            if changed:
                print(f"Published {args.programme} snapshot.", flush=True)
        except (ValueError, OSError, KeyError, TypeError) as error:
            if args.command != "watch":
                raise
            print(f"Source unavailable; last valid snapshot stays dated ({type(error).__name__}).", flush=True)
        if args.command != "watch":
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
