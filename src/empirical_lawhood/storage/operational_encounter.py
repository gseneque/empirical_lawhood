# SPDX-License-Identifier: MPL-2.0
"""Bounded operational encounter records on the existing immutable artifact plane.

The mutable cursor is a rebuildable hint. Each selected record is authenticated
through its original manifest. No effect or actor access is granted by a reader.
"""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from empirical_lawhood.science.evidence.evidence import OutcomeAccess, VisibilityCeiling
from empirical_lawhood.science.records.decoding import decode_canonical_record
from empirical_lawhood.science.records.serialization import canonical_json_document_bytes, validate_relative_locator
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from empirical_lawhood.storage.contracts.artifacts import ArtifactProfile, ArtifactWriteRequest
from empirical_lawhood.storage.contracts.canonical_record_archive import CanonicalRecordArchive
from empirical_lawhood.storage.encounter_checkpoint import ACTOR_SCHEMA, BASE_INTERVAL, MAX_PARTS, PATCH_SCHEMA, SEPARATOR, ActorCheckpointBase, restore_ranges
from empirical_lawhood.storage.file_locks import exclusive_file_lock

SCHEMA = 'empirical-lawhood/operational-encounter/record'
MAX_RECORD_BYTES = 8 * 1024 * 1024


def _unarchive(doc, identity, schema):
    archive = decode_canonical_record(doc, CanonicalRecordArchive)
    if (archive.decoded_bytes > MAX_RECORD_BYTES or
            (archive.subject.object_id, archive.subject.object_schema, archive.subject.object_version)
            != (identity, schema, '1.0.0')):
        raise ValueError('invalid actor checkpoint archive identity or bound')
    return archive.unpack()


def document_bytes(value):
    return canonical_json_document_bytes({'schema': SCHEMA, 'version': '1.0.0', 'value': value})


def atomic_projection(path, value):
    """Replace a derived hint, never a primary record or authority decision."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n'
    descriptor, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class ExternalEncounterStore:
    """A domain-specific record composition, not an alternate artifact writer."""

    def __init__(self, plane, relative_root, *, minimum_free_bytes=0):
        validate_relative_locator(relative_root)
        self.plane, self.relative_root = plane, relative_root
        self.minimum_free_bytes = minimum_free_bytes
        self._owned = False
        self.data_bytes_written = 0
        self.manifest_bytes_written = 0
        self.last_actor_bytes = None
        self._actor_base = None
        self._base_epoch = self._base_segment = 0

    def path(self, relative, *, write=False):
        validate_relative_locator(relative)
        return self.plane.root.resolve(self.relative_root + '/' + relative, for_write=write,
            operation_minimum_free_bytes=self.minimum_free_bytes)

    @contextmanager
    def owner_lock(self):
        lock = self.path('owner.lock', write=True)
        lock.parent.mkdir(parents=True, exist_ok=True)
        with exclusive_file_lock(lock, blocking=False):
            self._owned = True
            try:
                yield self
            finally:
                self._owned = False

    def exists(self, relative):
        path = self.path(relative)
        return path.exists() or path.is_symlink() or self.path(relative + '.manifest.json').exists()

    def primary_reference(self, relative, segment):
        return {'path': relative, 'sha256': sha256(document_bytes(segment)).hexdigest()}

    def publish(self, relative, value):
        if not self._owned:
            raise PermissionError('primary publication requires current encounter ownership')
        actor_bytes = None
        new_base = False
        if value.get('kind') == 'actor-checkpoint':
            actor_bytes = canonical_json_document_bytes(value['actor'])
            if len(actor_bytes) > MAX_RECORD_BYTES:
                raise ValueError('actor exceeds its bounded checkpoint profile')
            if len(actor_bytes) >= 16384:
                value = dict(value)
                del value['actor']
                difference = None
                if (self._actor_base is not None and self._base_epoch == value['epoch']
                        and 0 < value['segment'] - self._base_segment < BASE_INTERVAL):
                    difference = self._actor_base.difference(actor_bytes)
                if difference is None:
                    value['actor_archive'] = CanonicalRecordArchive.pack_bytes(
                        'actor', ACTOR_SCHEMA, '1.0.0', actor_bytes, level=1).to_document()
                    new_base = True
                else:
                    value['actor_delta'] = difference
        raw = document_bytes(value)
        if not 0 < len(raw) <= MAX_RECORD_BYTES:
            raise ValueError('encounter record exceeds its bounded publication profile')
        token = sha256((self.relative_root + '/' + relative).encode()).hexdigest()
        result = self.plane.write(ArtifactWriteRequest(logical_artifact_id='encounter.' + token,
            relative_path=self.relative_root + '/' + relative, payload_schema=SCHEMA,
            profile=ArtifactProfile.CANONICAL_JSON, media_type='application/json',
            publication_scope_id='encounter.' + sha256(self.relative_root.encode()).hexdigest(),
            publication_scope_relative_root=self.relative_root, payload=raw,
            visibility_ceiling=VisibilityCeiling.DEVELOPMENT_ONLY,
            parent_visibility_ceilings=(), outcome_access=OutcomeAccess.DEVELOPMENT_VISIBLE,
            minimum_free_bytes=self.minimum_free_bytes))
        if result.created:
            self.data_bytes_written += result.materialization.size_bytes
            self.manifest_bytes_written += result.manifest_materialization.size_bytes
        # The ordinary artifact owner verifies publication. Read at recovery/read
        # boundaries, not a second full read on every high-rate native message.
        reference = {'path': relative, 'sha256': sha256(raw).hexdigest()}
        if actor_bytes is not None:
            self.last_actor_bytes = actor_bytes
            if new_base:
                self._actor_base = ActorCheckpointBase(reference, actor_bytes) if actor_bytes.count(SEPARATOR) < MAX_PARTS else None
                self._base_epoch, self._base_segment = value['epoch'], value['segment']
        return reference

    def _read_record(self, relative, expected_sha256):
        manifest = self.plane.read_manifest(self.relative_root + '/' + relative)
        if (manifest.logical.payload_schema != SCHEMA
                or manifest.logical.profile is not ArtifactProfile.CANONICAL_JSON
                or manifest.logical.visibility_ceiling is not VisibilityCeiling.DEVELOPMENT_ONLY
                or manifest.logical.outcome_access is not OutcomeAccess.DEVELOPMENT_VISIBLE
                or manifest.materialization.relative_path != self.relative_root + '/' + relative
                or manifest.materialization.size_bytes > MAX_RECORD_BYTES):
            raise ValueError('encounter publication has another schema, scope or path')
        self.plane.verify_manifest(manifest)
        raw = read_bounded_bytes(self.path(relative), maximum_bytes=MAX_RECORD_BYTES)
        digest = sha256(raw).hexdigest()
        if digest != manifest.logical.content_sha256 or (expected_sha256 and digest != expected_sha256):
            raise ValueError('encounter primary bytes differ from selected identity')
        document = json.loads(raw)
        if document_bytes(document['value']) != raw or document['schema'] != SCHEMA or document['version'] != '1.0.0':
            raise ValueError('encounter record is not its canonical version')
        return document['value']

    def read(self, relative, *, expected_sha256=None):
        value = self._read_record(relative, expected_sha256)
        if value.get('kind') == 'actor-checkpoint':
            if sum(k in value for k in ('actor', 'actor_archive', 'actor_delta')) != 1:
                raise ValueError('ambiguous or missing actor checkpoint')
            if 'actor' in value:
                return value
            if 'actor_delta' in value:
                delta = value.pop('actor_delta')
                ref = delta['base']
                base = self._read_record(ref['path'], ref['sha256'])
                if (base.get('kind') != 'actor-checkpoint' or base.get('epoch') != value['epoch']
                        or not 0 < value['segment'] - base['segment'] < BASE_INTERVAL
                        or ref['path'] != f"epochs/{base['epoch']:08}/checkpoints/{base['segment']:06}.json"
                        or 'actor_archive' not in base or 'actor' in base or 'actor_delta' in base):
                    raise ValueError('actor difference requires its preceding full checkpoint in the same epoch')
                base_bytes = _unarchive(base['actor_archive'], 'actor', ACTOR_SCHEMA)
                range_bytes = _unarchive(delta['ranges'], 'actor-ranges', PATCH_SCHEMA)
                ranges = json.loads(range_bytes)
                if canonical_json_document_bytes(ranges) != range_bytes:
                    raise ValueError('invalid canonical actor checkpoint ranges')
                payload = restore_ranges(base_bytes, ranges, delta['decoded_bytes'], delta['sha256'], MAX_RECORD_BYTES)
            else:
                payload = _unarchive(value.pop('actor_archive'), 'actor', ACTOR_SCHEMA)
            actor = json.loads(payload)
            if not isinstance(actor, dict) or canonical_json_document_bytes(actor) != payload:
                raise ValueError('invalid canonical actor checkpoint')
            value['actor'] = actor
        return value

    def read_ref(self, reference):
        return self.read(reference['path'], expected_sha256=reference['sha256'])

    def cursor(self):
        path = self.path('cursor.json')
        if not path.exists():
            return None
        hint = json.loads(read_bounded_bytes(path, maximum_bytes=64 * 1024))
        # A cursor can only select an authenticated checkpoint. It is never
        # sufficient evidence by itself, including after a process restart.
        checkpoint = self.read_ref(hint['checkpoint'])
        if checkpoint['epoch'] != hint['epoch'] or checkpoint['segment'] != hint['segment']:
            raise ValueError('encounter cursor differs from original checkpoint')
        return hint, checkpoint

    def rebuild_cursor(self):
        """Rebuild a missing hint from the latest authenticated checkpoint.

        Directory enumeration is confined to restart/index recovery. Per-event
        publication never scans earlier epochs or the growing operation census.
        A corrupt newest checkpoint refuses; it is not silently skipped.
        """
        if not self._owned:
            raise PermissionError('index recovery requires current exclusive ownership')
        root = self.path('epochs')
        if not root.exists():
            return None
        epochs = sorted((entry.name for entry in root.iterdir()
                         if entry.name.isdigit() and len(entry.name) == 8), reverse=True)
        for epoch_name in epochs:
            epoch = int(epoch_name)
            header = self.read(f'epochs/{epoch_name}/epoch.json')
            if header['epoch'] != epoch:
                raise ValueError('epoch header differs from directory identity')
            checkpoints = self.path(f'epochs/{epoch_name}/checkpoints')
            if not checkpoints.exists():
                continue
            indices = sorted(int(entry.stem) for entry in checkpoints.iterdir()
                             if entry.suffix == '.json' and entry.stem.isdigit())
            if not indices:
                continue
            index = indices[-1]
            relative = f'epochs/{epoch_name}/checkpoints/{index:06}.json'
            checkpoint = self.read(relative)
            if checkpoint['epoch'] != epoch or checkpoint['segment'] != index:
                raise ValueError('checkpoint index differs from retained identity')
            primary = self.read_ref(checkpoint['primary_segment'])
            if primary['epoch'] != epoch or primary['segment'] != index:
                raise ValueError('checkpoint selects a different original segment')
            raw = document_bytes(checkpoint)
            hint = {'epoch': epoch, 'segment': index,
                    'checkpoint': {'path': relative, 'sha256': sha256(raw).hexdigest()}}
            self.set_cursor(hint)
            return hint, checkpoint
        return None

    def uncheckpointed_requests(self, next_request_sequence):
        """Inspect only at restart; retain possible contacts after a checkpoint."""
        root = self.path('operations')
        if not root.exists():
            return ()
        results = []
        for entry in root.iterdir():
            if not entry.is_dir():
                continue
            relative = 'operations/' + entry.name + '/request.json'
            if not self.exists(relative):
                continue
            original = self.read(relative)
            request = json.loads(original['request_json'])
            if request['request_sequence'] >= next_request_sequence:
                results.append(original)
                if len(results) > 64:
                    raise ValueError('uncheckpointed possible contact census exceeds recovery bound')
        return tuple(sorted(results, key=lambda item: json.loads(item['request_json'])['request_sequence']))

    def set_cursor(self, value):
        if not self._owned:
            raise PermissionError('encounter cursor requires the primary owner')
        atomic_projection(self.path('cursor.json', write=True), value)

    def bounded_records(self, *, epoch, first, count):
        if any(type(v) is not int or v < 1 for v in (epoch, first, count)) or count > 16:
            raise ValueError('read at most sixteen explicit positive segment indices')
        records, gaps, missing_checkpoints = [], [], []
        prehistory = None
        for index in range(first, first + count):
            relative = f'epochs/{epoch:08}/segments/{index:06}.json'
            if not self.exists(relative):
                gaps.append(index)
                continue
            value = self.read(relative)
            if value['epoch'] != epoch or value['segment'] != index:
                raise ValueError('segment identity differs from selected window')
            predecessor = value.get('previous_checkpoint')
            if predecessor is not None:
                prior = self.read_ref(predecessor)
                self.read_ref(prior['primary_segment'])
                if prehistory is None:
                    prehistory = prior
            checkpoint_path = f'epochs/{epoch:08}/checkpoints/{index:06}.json'
            if not self.exists(checkpoint_path):
                missing_checkpoints.append(index)
                records.append({'primary': value, 'delivery_checkpoint': None, 'delivery_status': 'UNCONFIRMED'})
                continue
            checkpoint = self.read(checkpoint_path)
            if checkpoint['primary_segment']['path'] != relative or checkpoint['primary_segment']['sha256'] != sha256(document_bytes(value)).hexdigest():
                raise ValueError('actor delivery checkpoint differs from primary segment')
            records.append({'primary': value, 'delivery_checkpoint': checkpoint})
        return {'epoch': epoch, 'first': first, 'count': count, 'records': records,
                'missing_segment_indices': gaps, 'missing_delivery_checkpoint_indices': missing_checkpoints,
                'prehistory_checkpoint': prehistory, 'whole_encounter_complete': False}
