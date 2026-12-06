# SPDX-License-Identifier: MPL-2.0
"""Public local operations for the continuing Quake encounter.

All primary bytes use the existing selected-source and artifact plane owners.
The viewer receives an independent bounded release. It has no control port.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
from datetime import datetime, timezone
from hashlib import sha256
import json
import heapq
import math
import os
from pathlib import Path
import signal
import resource
import sys
import time
import uuid

from empirical_lawhood.execution.operational_encounter import OperationalEncounter, terminal_native_receipt
from empirical_lawhood.storage.operational_encounter import ExternalEncounterStore, atomic_projection
from empirical_lawhood.science.records.serialization import validate_stable_id

PAIR_PROFILE = 'held-pair-and-command'
PITCH_PROFILE = 'held-pair-command-and-signed-pitch'
PUBLIC_PROFILE = 'held-pair-signed-pitch-and-public-marks'


def _instrument(profile):
    from empirical_lawhood.methods import receipt_igus
    if profile == receipt_igus.PROFILE:
        return receipt_igus.ReceiptIGUS, receipt_igus.INSTRUMENT
    from empirical_lawhood.methods import online_graining, procedural_igus
    from empirical_lawhood.methods import peer_response_igus, public_mark_igus
    from empirical_lawhood.methods import first_use_igus, reidentification_igus
    if profile == reidentification_igus.PROFILE:
        return reidentification_igus.ReidentificationIGUS, reidentification_igus.INSTRUMENT
    if profile == first_use_igus.PROFILE:
        return first_use_igus.FirstUseIGUS, first_use_igus.INSTRUMENT
    if profile == peer_response_igus.PROFILE:
        return peer_response_igus.PeerResponseIGUS, peer_response_igus.INSTRUMENT
    if profile == public_mark_igus.PROFILE:
        return public_mark_igus.PublicMarkIGUS, public_mark_igus.INSTRUMENT
    from empirical_lawhood.methods.situated_igus import SituatedIGUS
    if profile == online_graining.PROFILE:
        return SituatedIGUS, online_graining.INSTRUMENT
    if profile == procedural_igus.PROFILE:
        return procedural_igus.ProceduralIGUS, procedural_igus.INSTRUMENT
    raise ValueError('unknown participant inquiry profile')


def _load(path, maximum=1024 * 1024):
    from empirical_lawhood.storage.bounded_io import read_bounded_bytes
    return json.loads(read_bounded_bytes(Path(path), maximum_bytes=maximum))


def _storage(config, *, for_write=False, artifact_root_contract=None):
    from empirical_lawhood.api.application_context import application_storage
    from empirical_lawhood.api.application_contracts import ApplicationContext
    root, profile, plane = application_storage(ApplicationContext(
        context_id='quake.encounter', label='Persistent ordinary-player Quake encounter',
        project_root=Path(config['project_root']), python_executable=Path(sys.executable),
        operator_profile=Path(config['operator_profile']), artifact_root_contract=artifact_root_contract), for_write=for_write)
    directory = Path(config['directory'])
    if not directory.is_absolute():
        raise ValueError('encounter directory must be absolute')
    relative = directory.relative_to(plane.root.contract.canonical_path).as_posix()
    released = config.get('released_projection')
    if released is not None:
        public = Path(released)
        if not public.is_absolute() or '..' in public.parts or any(part.is_symlink() for part in (public, *public.parents)):
            raise ValueError('released projection requires an absolute non-symlink path')
        if public.is_relative_to(root) or public.is_relative_to(plane.root.contract.canonical_path):
            raise ValueError('released projection cannot overwrite source or primary artifact custody')
    if 'rolling_retention' in config:
        from empirical_lawhood.adapters.quake.rolling_store import RollingQuakeStore
        store = RollingQuakeStore(plane, relative, minimum_free_bytes=profile.minimum_free_bytes,
                                  retention=config['rolling_retention'], work=profile.external_root_locator,
                                  native_demos=Path(_load(config['native_build_manifest'])['game_directory']) / 'ktx/demos')
    else:
        store = ExternalEncounterStore(plane, relative, minimum_free_bytes=profile.minimum_free_bytes)
    return root, profile, plane, store


def initialize(*, project_root, work_root, socket_path, encounter_id, duration_seconds=86400, youtube_video_id=None):
    """Write explicit editable local selections; no native process is launched."""
    from empirical_lawhood.execution.operator_profile import OperatorStorageAccessMode, OperatorStorageProfile
    project = Path(project_root).resolve(strict=True)
    work = Path(work_root).absolute()
    if work == project or work.is_relative_to(project) or work == Path('/tmp') or work.is_relative_to('/tmp'):
        raise ValueError('select an external work root outside the checkout and /tmp')
    if not Path(socket_path).is_absolute():
        raise ValueError('select an absolute Unix socket path')
    validate_stable_id(encounter_id)
    if not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError('select a finite positive practical duration')
    if any(part.is_symlink() for part in (work, *work.parents)):
        raise ValueError('external work root must not traverse a symbolic link')
    work.mkdir(parents=True, exist_ok=True)
    mount = work
    while not os.path.ismount(mount):
        if mount == mount.parent:
            raise ValueError('cannot identify the selected work root mount')
        mount = mount.parent
    (work / 'artifacts').mkdir(exist_ok=True)
    (work / 'scratch').mkdir(exist_ok=True)
    profile_path, config_path = work / 'operator-storage.json', work / 'quake.json'
    if config_path.exists() or profile_path.exists():
        raise FileExistsError('initialize requires new config/profile destinations')
    profile = OperatorStorageProfile(profile_id='quake.local', backend_key='external-filesystem',
        backend_version='1.0.0', external_root_locator=str(work), required_mount_path=str(mount),
        artifact_namespace='artifacts', scientific_scratch_namespace='scratch',
        access_mode=OperatorStorageAccessMode.READ_WRITE, expected_mount_source=None,
        expected_volume_identity=None, allowed_filesystem_types=(),
        containment_policy_key='explicit-local-contained-no-symlink', minimum_free_bytes=1024**3,
        read_only_mirror_ids=(), maximum_parallel_tasks=1, authority_granted=False)
    profile_path.write_bytes(profile.canonical_bytes())
    config = {'schema': 'el.quake.encounter-config.v1', 'project_root': str(project),
        'operator_profile': str(profile_path), 'directory': str(work / 'artifacts' / encounter_id),
        'socket_path': str(socket_path), 'encounter_id': encounter_id,
        'world_id': 'dm6.' + uuid.uuid4().hex, 'actor_id': 'el.' + uuid.uuid4().hex,
        'dependence_root': encounter_id, 'source_generation': 1,
        'duration_seconds': duration_seconds, 'maximum_silence_seconds': 30,
        'flush_seconds': 0.5, 'events_per_segment': 32, 'segments_per_epoch': 128,
        'maximum_pending_effects': 16, 'youtube_video_id': youtube_video_id,
        'auto_respawn': True, 'effect_duration_ms': 64,
        'camera_reference': None, 'capture_segment': None, 'represented_interval': None,
        'native_build_manifest': None, 'commissioning_config': None, 'commissioning_profile': PAIR_PROFILE,
        'released_projection': str(work / 'released' / 'public-view.json'),
        'initiation_status': 'exploratory-el-organisation', 'representation': 'ordinary-client-typed-coordinates-scene-and-packets',
        'participant_notice': 'Gameplay and ordinary in-game communication are recorded. The selected spectator view may be broadcast.'}
    atomic_projection(config_path, config)
    return {'config': str(config_path), 'operator_profile': str(profile_path),
            'next': 'Configure native_build_manifest, complete disposable commissioning, then launch the fresh encounter.'}


def _manifest(config, root, *, commissioning=False):
    from empirical_lawhood.api.recursive_authoring import implementation_binding
    from empirical_lawhood.methods.online_igus import SCHEMA as organization_revision
    if config.get('schema') != 'el.quake.encounter-config.v1' or config.get('initiation_status') != 'exploratory-el-organisation':
        raise ValueError('unsupported encounter configuration or initiation policy')
    if type(config.get('auto_respawn')) is not bool or config.get('effect_duration_ms') != 64:
        raise ValueError('select the disclosed automatic-respawn option and 64 ms default contact')
    native_path = config.get('native_build_manifest')
    if not native_path:
        raise ValueError('select native_build_manifest after installing the pinned stack')
    from empirical_lawhood.adapters.quake.installation import verify_installation
    from empirical_lawhood.adapters.quake.observations import control_provenance, sensory_provenance
    from empirical_lawhood.methods.procedural_igus import PROFILE as omission_profile
    from empirical_lawhood.methods.public_mark_igus import PROFILE as mark_profile
    from empirical_lawhood.methods.peer_response_igus import PROFILE as gallery_profile
    from empirical_lawhood.methods.first_use_igus import PROFILE as transfer_profile
    from empirical_lawhood.methods.reidentification_igus import PROFILE as successor_profile
    from empirical_lawhood.methods.receipt_igus import PROFILE as receipt_profile
    transfer = config.get('inquiry_profile') in (transfer_profile, successor_profile, receipt_profile)
    gallery = config.get('inquiry_profile') == gallery_profile or (transfer and bool(config.get('gallery')))
    marks = transfer or gallery or config.get('inquiry_profile') == mark_profile
    signed = config.get('inquiry_profile') == omission_profile or marks
    if signed and config.get('commissioning_profile') != (PUBLIC_PROFILE if marks else PITCH_PROFILE):
        raise ValueError('the component inquiry requires signed-pitch commissioning')
    if gallery:
        native = verify_installation(Path(native_path), gallery=True)
    elif marks:
        native = verify_installation(Path(native_path), public_marks=True)
    else:
        native = verify_installation(Path(native_path), signed_pitch=True) if signed else verify_installation(Path(native_path))
    binding = implementation_binding(root)
    original_source = binding.to_document()
    source_revision = binding.observed_git_head
    manifest = {key: config[key] for key in ('encounter_id', 'world_id', 'actor_id', 'dependence_root',
        'source_generation', 'events_per_segment', 'segments_per_epoch', 'maximum_pending_effects',
        'youtube_video_id', 'representation', 'duration_seconds', 'auto_respawn', 'effect_duration_ms')}
    manifest.update({key: config.get(key) for key in ('camera_reference', 'capture_segment', 'represented_interval')})
    manifest.update({'schema': 'el.quake.encounter-manifest.v1', 'source_revision': source_revision,
        'source_binding_json': json.dumps(original_source, sort_keys=True, separators=(',', ':')),
        'native_build_manifest_json': json.dumps(native, sort_keys=True, separators=(',', ':')),
        'native_build_manifest_sha256': sha256(Path(native_path).read_bytes()).hexdigest(),
        'configuration_json': json.dumps(config, sort_keys=True, separators=(',', ':')),
        'initiation_status': 'engineering-fixture' if commissioning else 'exploratory-el-organisation',
        'purpose': 'disposable-engineering-commissioning' if commissioning else 'open-exploratory-encounter',
        'inherited': {'organization': 'methods.online_igus.OnlineIGUS',
            'actor_models': [], 'quake_tasks': [],
            'organization_revision': organization_revision,
            'event_inquiry': 'Source-clock receiver windows, measured parent contacts and retained pairs supplying a separately frozen consumer',
            'numeric_comparison': 'Sealed persistence at the same receiver, cutoff, delivered dose and horizon. Absolute normalized increment tolerance 0.01.',
            'method': 'Bounded record-origin inquiry, scoped operation reuse, and construction of missing conditions; no global information reward',
            'experimental_inheritance': 'programmes/interactive/quake/experimental-inheritance.md',
            'historical_inheritance': 'programmes/interactive/quake/historical-inheritance.md',
            'sensory_interface': sensory_provenance(), 'actuator_interface': control_provenance(),
            'automatic_respawn': {'enabled': config['auto_respawn'], 'source': 'runtime_auto_respawn',
                'meaning': 'Disclosed substrate accommodation; excluded from scientific action selection and learned transition attribution.'},
            'random_sources': ['OS random UUIDs for administrative identities only; no behavioural sampling'],
            'commissioning_state': 'excluded; final scientific organization starts empty'},
        'independent_units': 'one dependent continuing world; no frame/life/action replication',
        'clock_policy': 'host monotonic arrival exact; native and media alignment unavailable unless separately established',
        'startup_audit': 'programmes/interactive/quake/startup-audit.md',
        'programme_disposition': 'programmes/biology/photosynthesis/records/2026-11-24-computational-testing.md'})
    if 'inquiry_profile' in config:
        actor, instrument = _instrument(config['inquiry_profile'])
        if signed:
            from empirical_lawhood.api.quake_component_audit import READOUT
            instrument = {**instrument, 'investigator_readout': READOUT}
            manifest['inherited']['actuator_interface']['pitch_encoding'] = 'Signed native limits, nearest 16-bit wire angle, signed client pitch.'
        manifest['inherited'].update(organization=actor.__module__.removeprefix('empirical_lawhood.') + '.' + actor.__name__,
            organization_revision=actor.schema, instrument=instrument,
            instrument_sha256=sha256(json.dumps(instrument, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
        if marks:
            manifest['inherited']['random_sources'].append('Investigator-only independent committed assignment streams.' if gallery or transfer else 'Investigator-only concealed permutation of six ordinary and six exchanged deliveries at B.')
            if transfer:
                manifest['transfer_commitments'] = config['transfer']['commitments']
            manifest['inherited']['public_mark_observer'] = config['public_mark_observer']
            if gallery:
                manifest['gallery_commitments'] = config['gallery']['commitments']
        records = manifest['inherited']['sensory_interface']['ordinary_records']
        records.update(r1='Ordinary player slots with declared position columns and remaining received fields.',
                       r2='Ordinary entity slots with declared position columns and remaining received fields.',
                       position_relation={'columns': instrument['relative_position_columns'],
                                          'body_channels': instrument['relative_position_body_channels'],
                                          'units': 'Quake units, common native axes'})
    return manifest


def _publish_view(config, encounter):
    path = config.get('released_projection')
    if path:
        try:
            if Path(path).exists() and _load(path).get('schema') != 'quake.encounter-view.v1':
                raise ValueError('public projection refuses an unrelated existing file')
            atomic_projection(path, encounter.projection())
        except (OSError, ValueError):
            # Presentation is a disposable projection; never stop native/primary
            # custody because a viewer, disk target or encoder is unavailable.
            return False
    return True


def run(config, *, resume=False, commissioning=False, seconds=None):
    from empirical_lawhood.adapters.quake.client_bridge import QuakeClientBridge
    from empirical_lawhood.adapters.quake.observations import control_menu, native_operands, ordinary_records, receipt_evidence, sensory
    from empirical_lawhood.methods.online_igus import OnlineIGUS
    root, profile, plane, store = _storage(config, for_write=True)
    duration = config['duration_seconds'] if seconds is None else seconds
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
        raise ValueError('run duration must be finite and positive')
    if not 0.05 <= config['flush_seconds'] <= 10 or not 1 <= config['maximum_silence_seconds'] <= 600:
        raise ValueError('flush and silence limits are outside the selected operational profile')
    # Every fresh encounter has a fresh source-bound initialization. Recovery
    # authenticates the original source/config; it never quietly migrates state.
    manifest = store.read('manifest.json') if resume else _manifest(config, root, commissioning=commissioning)
    if resume:
        commissioning = manifest['purpose'] == 'disposable-engineering-commissioning'
        selected = _manifest(config, root, commissioning=manifest['purpose'] == 'disposable-engineering-commissioning')
        if selected['source_binding_json'] != manifest['source_binding_json'] or selected['native_build_manifest_sha256'] != manifest['native_build_manifest_sha256']:
            raise PermissionError('recovery refuses changed executing source or native installation')
    if 'rolling_retention' in config:
        if not store.demo.is_file() or store.demo.is_symlink() or store.path('demo-closure.json').exists():
            raise ValueError('rolling intake requires the selected open native recording')
        if resume:
            first_epoch = store.read('epochs/00000001/epoch.json')
            start = datetime.fromisoformat(first_epoch['started_at_utc'].replace('Z', '+00:00'))
            elapsed = (datetime.now(timezone.utc) - start).total_seconds()
            if not 0 <= elapsed < config['duration_seconds']:
                raise ValueError('the original rolling encounter time window has ended or its host clock changed')
            duration = min(duration, config['duration_seconds'] - elapsed)
    if resume and manifest['configuration_json'] != json.dumps(config, sort_keys=True, separators=(',', ':')):
        raise ValueError('recovery requires the original exact configuration')
    if not commissioning and not resume:
        commissioning_config = config.get('commissioning_config')
        if not commissioning_config:
            raise ValueError('select the disposable commissioning config before the fresh encounter')
        _, _, _, commissioned_store = _storage(_load(commissioning_config))
        commissioned_manifest = commissioned_store.read('manifest.json')
        if commissioned_manifest['purpose'] != 'disposable-engineering-commissioning':
            raise ValueError('selected source is not a disposable commissioning encounter')
        commissioned_cursor = commissioned_store.cursor()
        if commissioned_cursor is None:
            raise ValueError('commissioning has no completed primary checkpoint')
        report_relative = f"epochs/{commissioned_cursor[1]['epoch']:08}/run-report.json"
        report_record = commissioned_store.read(report_relative)
        report = json.loads(report_record['report_json'])
        if report_record.get('checkpoint') != commissioned_cursor[0]['checkpoint']:
            raise ValueError('commissioning report does not close the selected original checkpoint')
        if commissioned_manifest['source_binding_json'] != manifest['source_binding_json'] or commissioned_manifest['native_build_manifest_sha256'] != manifest['native_build_manifest_sha256']:
            raise ValueError('commissioning manifest has another original source or native installation')
        if commissioned_manifest.get('inherited', {}).get('instrument_sha256') != manifest.get('inherited', {}).get('instrument_sha256'):
            raise ValueError('commissioning selected a different participant instrument')
        if report.get('status') != 'PASS' or not report.get('ordinary_inputs_observed') or report.get('pending_effects'):
            raise ValueError('selected commissioning report has not accepted ordinary intake')
        if report.get('native_build_manifest_sha256') != manifest['native_build_manifest_sha256']:
            raise ValueError('commissioning belongs to another native stack')
        _verify_commissioning_profile(commissioned_store, report, config.get('commissioning_profile', 'single-held'),
                                      gallery=bool(config.get('gallery')), transfer=bool(config.get('transfer')))
        if commissioned_cursor[1]['actor']['observations_consumed'] <= 0 or commissioned_cursor[1]['gap_count'] or commissioned_cursor[1]['pending_effects']:
            raise ValueError('commissioning original checkpoint does not establish complete intake and retired effects')
        if report['source_revision'] != manifest['source_revision']:
            raise ValueError('commissioning belongs to another selected source revision')
        manifest['commissioning_report_sha256'] = sha256(report_record['report_json'].encode()).hexdigest()
        manifest['commissioning_encounter'] = commissioned_manifest['encounter_id']
    stop = [False]
    previous_handlers = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            previous_handlers[sig] = signal.signal(sig, lambda *_: stop.__setitem__(0, True))
        except ValueError:
            pass  # A caller-owned thread uses the explicit stop-request file.
    began, last_delivery, last_view = time.monotonic(), time.monotonic(), 0.0
    contact_closeout = min(0.5, duration / 10)
    paired_science = bool(config.get('gallery') or config.get('transfer'))
    gallery_science = paired_science and not commissioning
    receipt_deadline = None
    closing_requests = []
    fixture = _CommissioningContacts(config.get('commissioning_profile', 'single-held'),
                                     gallery=bool(config.get('gallery')), transfer=bool(config.get('transfer')))
    view_failures, native_messages = 0, 0
    peak_batch = 0
    stall = config.get('fixture_stall_seconds', 0)
    if stall and not commissioning:
        raise ValueError('intake stall belongs to a disposable commissioning observer')
    bridge = (QuakeClientBridge(config['socket_path'], intake_records=8192, fixture_stall=stall) if paired_science
              else QuakeClientBridge(config['socket_path']))
    encounter = None
    try:
        with store.owner_lock():
            try:
                organization_factory = None if commissioning else OnlineIGUS
                if config.get('inquiry_profile') and not commissioning:
                    from empirical_lawhood.adapters.quake.observations import situated_records, situated_sensory
                    organization_factory = _instrument(config['inquiry_profile'])[0]
                    sensory, ordinary_records = situated_sensory, situated_records
                port = None
                if config.get('public_mark_observer'):
                    from empirical_lawhood.adapters.quake.public_marks import PublicMarkPort
                    if (config.get('transfer') or {}).get('receipt_source'):
                        from empirical_lawhood.adapters.quake.receipt_port import ReceiptPort
                        port = ReceiptPort(config)
                    elif config.get('transfer'):
                        from empirical_lawhood.adapters.quake.transfer_port import TransferPort
                        port = TransferPort(config)
                    elif config.get('gallery'):
                        from empirical_lawhood.adapters.quake.gallery_port import GalleryPort
                        port = GalleryPort(config)
                    else:
                        port = PublicMarkPort(config)
                encounter = OperationalEncounter(store=store, manifest=manifest, bridge=bridge, observation_port=port,
                    organization_factory=organization_factory, sensory_mapper=sensory,
                    receipt_mapper=receipt_evidence, ordinary_record_mapper=ordinary_records, resume=resume)
                if resume and store.path('stop.request.json').exists():
                    store.publish(f'epochs/{encounter.epoch:08}/stop-request-acknowledgement.json', {
                        'kind': 'operator-resume', 'original_stop_request': _load(store.path('stop.request.json')),
                        'meaning': 'Explicit recover invocation begins a fresh administrative epoch.'})
                    store.path('stop.request.json', write=True).unlink()
                store.publish(f'epochs/{encounter.epoch:08}/invocation.json', {
                    'kind': 'actual-operational-invocation', 'operation': 'recover' if resume else ('commission' if commissioning else 'run'),
                    'selected_duration_seconds': str(duration), 'source_revision': manifest['source_revision'],
                    'argument_override': seconds is not None, 'native_effects_replayed': False,
                    'contact_closeout_seconds': str(contact_closeout)})
                _publish_view(config, encounter)
                hello = bridge.connect()
                encounter.ingest(hello, raw_bytes=bytes.fromhex(hello['raw_delivered_hex']))
                stop_request = store.path('stop.request.json')
                while True:
                    if stop_request.exists():
                        stop[0] = True
                    now = time.monotonic()
                    closing = stop[0] or now - began >= duration
                    if closing:
                        if not gallery_science or not encounter.pending or not encounter.healthy:
                            break
                        if receipt_deadline is None:
                            closing_requests = list(encounter.pending)
                            receipt_deadline = now + 8
                        if now >= receipt_deadline:
                            break
                    message = bridge.receive(timeout=0.25)
                    now = time.monotonic()
                    if message is not None:
                        native_messages += 1
                        last_delivery = now
                        peak_batch = max(peak_batch, len(encounter.events) + 1)
                        encounter.ingest(message, raw_bytes=bytes.fromhex(message['raw_delivered_hex']))
                        if commissioning and (port is None or port.ready()):
                            fixture.advance(message, hello, encounter)
                            if getattr(port,'workload',None) and fixture.complete:
                                port.workload.advance(message, hello, encounter, context_ready=_context_ready,
                                                      operational_request=_operational_request)
                            if config.get('gallery') and not config.get('transfer') and fixture.complete:
                                from empirical_lawhood.adapters.quake.gallery_fixture import contact
                                contact(port, message, hello, encounter, context_ready=_context_ready,
                                        operational_request=_operational_request)
                    elif now - last_delivery > config['maximum_silence_seconds']:
                        raise TimeoutError('ordinary client delivery exceeded selected silence limit')
                    if encounter.events and encounter.clock_ns() - encounter.last_flush_ns >= config['flush_seconds'] * 1e9:
                        encounter.flush()
                    if not commissioning and not stop[0] and not closing and time.monotonic() - began < duration - contact_closeout:
                        _advance_organization(encounter, hello, config, control_menu, native_operands)
                    if now - last_view >= 1:
                        if not _publish_view(config, encounter):
                            view_failures += 1
                        last_view = now
                encounter.stop('operator-stop' if stop[0] else 'selected-duration-completed')
                _publish_view(config, encounter)
                report = {'status': 'PASS' if encounter.actor.state['observations_consumed'] > 0 and encounter.gap_count == 0 and not encounter.pending and (not commissioning or fixture.complete) else 'INCOMPLETE',
                    'scope': 'installed-interface-commissioning' if commissioning else 'exploratory-encounter',
                    'ordinary_inputs_observed': encounter.actor.state['observations_consumed'] > 0,
                    'native_messages': native_messages, **fixture.report(encounter),
                    'pending_effects': list(encounter.pending), 'elapsed_seconds': round(time.monotonic() - began, 6),
                    'peak_batch_events': peak_batch, 'projection_failures': view_failures,
                    'peak_state_delivery_age_ns': encounter.peak_delivery_age_ns,
                    'state_deliveries_over_500ms': encounter.stale_state_deliveries,
                    'stale_decisions': encounter.stale_decision_count,
                    'epochs': encounter.epoch, 'primary_input_bytes': encounter.published_bytes,
                    'persistence_nanoseconds': encounter.persistence_ns, 'gap_count': encounter.gap_count,
                    'primary_payload_bytes_written': store.data_bytes_written,
                    'primary_manifest_bytes_written': store.manifest_bytes_written,
                    'process_peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    'process_cpu_seconds': resource.getrusage(resource.RUSAGE_SELF).ru_utime + resource.getrusage(resource.RUSAGE_SELF).ru_stime,
                    'resource_scope': 'Recorder process only; native server/client/OBS, filesystem allocation, publication markers and prior process history are separate.',
                    'native_build_manifest_sha256': manifest['native_build_manifest_sha256'],
                    'source_revision': manifest['source_revision'],
                    'scientific_qualification': 'NOT_ESTABLISHED',
                    'initiation_status': 'engineering-fixture' if commissioning else 'exploratory-el-organisation',
                    'scientific_proposals': encounter.scientific_proposal_count,
                    'scientific_contacts': encounter.scientific_contact_count,
                    'infrastructure_contacts': encounter.infrastructure_contact_count,
                    'automatic_respawn': config.get('auto_respawn', True),
                    'installed_acceptance_limits': ['human departure/rejoining and long-duration resource capacity require the selected native session observations',
                        'dispatch does not establish a game or participant response', 'native source/build checks and portable failure fixtures are separate']}
                # The immutable report is primary; the named JSON is an operator copy.
                if hasattr(store, 'write_timing'):
                    report['rolling_write_timing'] = dict(store.write_timing)
                if paired_science:
                    report['ordinary_intake_queue'] = bridge.intake_occupancy()
                if config.get('transfer'):
                    report['native_outbound_queue'] = bridge.native_queue
                if gallery_science:
                    report['receipt_closeout'] = {'pending_at_stop': closing_requests,
                        'remaining': list(encounter.pending), 'maximum_seconds': 8, 'new_contacts': 0}
                if commissioning and port is not None:
                    report['public_mark_calibration'] = port.calibration()
                    if len(report['public_mark_calibration']) != 4:
                        report['status'] = 'INCOMPLETE'
                store.publish(f'epochs/{encounter.epoch:08}/run-report.json', {'report_json': json.dumps(report, sort_keys=True), 'checkpoint': store.cursor()[0]['checkpoint']})
                output = store.path(f'run-report-{encounter.epoch:08}.json', write=True)
                atomic_projection(output, report)
                report['report_path'] = str(output)
                return report
            except Exception as error:
                if encounter is not None:
                    try:
                        encounter.fail('runtime-failure', f'{type(error).__name__}: {error}')
                    except Exception:
                        pass
                    _publish_view(config, encounter)
                raise
    finally:
        bridge.close()
        if encounter is not None and encounter.observation_port is not None:
            encounter.observation_port.close()
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)


def _advance_organization(encounter, hello, config, control_menu, native_operands):
    """One prospective EL selection from a fresh, durably delivered context.

    Missing or ambiguous native outcomes block contact. A later observation is
    required after every contact; elapsed wall time is never an instruction to
    repeat an old input. Automatic respawn is the separately tagged exception.
    """
    context = encounter.latest_context
    if (not encounter.healthy or encounter.stopped or encounter.events or not context
            or encounter.latest_context_sequence <= encounter.last_decision_sequence):
        return None
    if (encounter.pending or encounter.infrastructure_interval_open or not encounter.continuity_ready
            or encounter.latest_sensory_sequence != encounter.latest_context_sequence or not _context_ready(context, hello)):
        reason = ('pending-request' if encounter.pending else 'assistance' if encounter.infrastructure_interval_open
                  else 'awaiting-continuity' if not encounter.continuity_ready else 'unavailable-context')
        if hasattr(encounter, 'opportunity'):
            encounter.opportunity(reason, inhibited=True)
        return None
    arrival_ns = encounter.latest_context_arrival_ns
    maximum_age = 200_000_000 if config.get('transfer') else 500_000_000
    if arrival_ns is None or not 0 <= encounter.clock_ns() - arrival_ns <= maximum_age:
        if hasattr(encounter, 'opportunity'):
            encounter.opportunity('stale', inhibited=True)
        encounter.stale_decision_count += 1
        encounter.last_decision_sequence = encounter.latest_context_sequence
        return None
    angles = context.get('input_view_angles')
    contact_available = isinstance(angles, list) and len(angles) == 3 and all(type(a) in (int, float) and math.isfinite(a) for a in angles)
    if config.get('auto_respawn', True) and _respawn_due(encounter, context):
        if hasattr(encounter, 'opportunity'):
            encounter.opportunity('respawn-assistance' if contact_available else 'respawn-unavailable',
                                  contact_available=contact_available, inhibited=True)
        if not contact_available:
            return None
        operands = {'duration_ms': 64, 'angles': angles,
            'forwardmove': 0, 'sidemove': 0, 'upmove': 0, 'buttons': 1, 'impulse': 0}
        request = _operational_request(context, hello, encounter.next_request_sequence,
                                       operands, prefix='respawn')
        return encounter.submit(request, origin='runtime_auto_respawn')
    from empirical_lawhood.adapters.quake.observations import contact_profile
    decision_context = {'controls': control_menu(), 'duration_ms': config.get('effect_duration_ms', 64),
                        'contact_available': contact_available, 'contact_profile': contact_profile()}
    port = getattr(encounter, 'observation_port', None)
    if config.get('transfer'):
        decision_context['transfer_tie_seed'] = config['transfer_tie_seed']
    if config.get('gallery') or config.get('transfer'):
        decision_context['peer_issue_monotonic_ns'] = encounter.clock_ns()
        encounter.inquiry_evidence.append({'kind':'public-mark-peer-decision-clock',
            'cutoff':encounter.actor.last_input_sequence,'clock_ns':decision_context['peer_issue_monotonic_ns']})
    if port is None:
        proposal = encounter.actor.propose(decision_context)
    else:
        proposal = port.propose(encounter.actor, decision_context, encounter.inquiry_evidence, context)
    encounter.last_decision_sequence = encounter.latest_context_sequence
    if hasattr(encounter, 'opportunity'):
        reason = 'hold' if proposal is None else ('observation' if proposal.get('kind') == 'observation-window' else 'contact')
        encounter.opportunity(reason, proposal=proposal, contact_available=contact_available)
    if proposal is None:
        # The next intake or closure checkpoints this frontier. No external
        # contact needs a separate pre-contact publication here.
        return None
    if proposal.get('kind') == 'observation-window':
        return encounter.observe(proposal)
    operands = native_operands(proposal, context)
    recheck = proposal['scientific'].get('consumer_recheck') or proposal['scientific'].get('first_condition_recheck')
    lifetime = min(0.5, max(0., float(recheck['remaining_seconds']))) if recheck else 0.5
    request = _operational_request(context, hello, encounter.next_request_sequence,
                                   operands, prefix='el', lifetime=lifetime)
    return encounter.submit(request, proposal=proposal, origin='online-el')


def _respawn_due(encounter, context):
    health = context.get('health')
    own = context.get('own_state')
    if health is None and isinstance(own, dict):
        health = own.get('health')
    if type(health) not in (int, float) or not math.isfinite(health) or health > 0 or context['body_generation'] % 2 != 1:
        return False
    previous = encounter.last_respawn
    if (previous is None or previous['world_instance'] != context['world_instance']
            or previous['body_generation'] != context['body_generation']
            or previous['connection_generation'] != context['connection_generation']):
        return True
    # Native neutral frames release the previous button; a fresh press after a
    # terminal receipt may retry the *new* ordinary respawn opportunity. An
    # unknown old request remains in encounter.pending and never reaches here.
    return (float(context['client_time']) - float(previous['client_time']) >= 0.5
            and float(context['server_time']) - float(previous['server_time']) >= 0.5)


def _operational_request(context, hello, sequence, operands, *, prefix, lifetime=0.5):
    return {'request_id': f'{prefix}.{sequence}', 'request_sequence': sequence,
        'bridge_instance': hello['bridge_instance'],
        'world_generation': context['world_generation'], 'world_instance': context['world_instance'],
        'connection_generation': context['connection_generation'], 'body_generation': context['body_generation'],
        'expires_server_time': float(context['server_time']) + lifetime,
        'expires_client_time': float(context['client_time']) + lifetime, **operands}


def _application_complete(receipt, request):
    from empirical_lawhood.adapters.quake.observations import receipt_evidence
    if receipt.get('request_id') != request['request_id'] or receipt.get('request_sequence') != request['request_sequence'] or receipt.get('requested_ms') != request['duration_ms']:
        return False
    if str(receipt.get('status', '')).lower() not in ('applied', 'partially_applied') or receipt.get('terminal') is not True:
        return False
    if 'ordinary_command' in request:
        return (receipt['status'] == 'applied' and receipt.get('ordinary_command_dispatched') is True
                and type(receipt.get('server_applied_ms')) is int and receipt['server_applied_ms'] == 0)
    evidence = receipt_evidence(receipt)
    if evidence is None or evidence['control_values_received'] is not True or receipt.get('requested_impulse') != request['impulse']:
        return False
    requested, consumed = receipt.get('requested_ms'), receipt.get('server_applied_ms')
    return type(requested) is int and type(consumed) is int and requested > 0 and 0 < consumed <= requested


def _verify_commissioning_receipt(store, report):
    request = report.get('commissioning_request')
    reference = report.get('commissioning_receipt_reference')
    if not isinstance(request, dict) or not isinstance(reference, dict):
        raise ValueError('commissioning lacks its exact original request and receipt')
    original = store.read('operations/' + sha256(request['request_id'].encode()).hexdigest() + '/request.json')
    if json.loads(original['request_json']) != request:
        raise ValueError('commissioning request differs from original possible-contact custody')
    segment = store.read_ref(reference['primary'])
    matching = [event for event in segment['events'] if event['sequence'] == reference['event_sequence']]
    if len(matching) != 1 or matching[0]['kind'] != 'native-control-evidence':
        raise ValueError('commissioning receipt has no original native event')
    receipt = json.loads(matching[0]['raw_json'])
    if (sha256(matching[0]['raw_json'].encode()).hexdigest() != matching[0]['payload_sha256']
            or receipt.get('type') != 'receipt' or not _application_complete(receipt, request)):
        raise ValueError('commissioning original receipt does not establish selected finite application')
    return receipt


def _context_ready(message, hello):
    return (all(type(message.get(key)) is int and message[key] > 0
                for key in ('world_generation', 'connection_generation', 'body_generation'))
            and bool(message.get('world_instance')) and bool(hello.get('bridge_instance'))
            and all(type(message.get(key)) in (int, float) and math.isfinite(message[key])
                    for key in ('server_time', 'client_time')))


_COMMISSION_OPERANDS = (
    {'duration_ms': 32, 'angles': [0, 15, 0], 'forwardmove': 12, 'sidemove': 12, 'upmove': 0, 'buttons': 2, 'impulse': 0},
    {'duration_ms': 48, 'angles': [0, 15, 0], 'forwardmove': 0, 'sidemove': 16, 'upmove': 0, 'buttons': 0, 'impulse': 0},
    {'duration_ms': 0, 'angles': [0, 15, 0], 'forwardmove': 0, 'sidemove': 0, 'upmove': 0, 'buttons': 0, 'impulse': 0,
     'ordinary_command': 'scores'},
)
# These absolute native targets are confined to a disposable DM6 calibration world.
_PITCH_TARGETS = (-15, -30, 297.531, -100, -55, 15, 100, 0)
_PITCH_OPERANDS = tuple({**_COMMISSION_OPERANDS[1], 'sidemove': 0, 'angles': [angle, 15, 0]}
                        for angle in _PITCH_TARGETS)
_GALLERY_PITCH_OPERANDS = tuple({**s, 'duration_ms': 192} for s in _PITCH_OPERANDS)
_PUBLIC_OPERANDS = tuple({**_COMMISSION_OPERANDS[-1], 'ordinary_command': 'say ' + mark} for mark in ('x', 'q'))


def _pitch_reading(message, target):
    angles = message.get('input_view_angles') or []
    if message.get('channel') != 'client_state' or len(angles) != 3:
        return None
    expected = min(80.0, max(-70.0, math.remainder(target, 360)))
    measured = angles[0]
    view = message.get('view_angles') or []
    predicted = view[0] if len(view) == 3 else None
    wire = 360 / 65536
    # Input can already be moving toward neutral on the first observed frame.
    # Keep its signed side and native stops, and require a wire-accurate input or predicted view.
    if (type(measured) not in (int, float) or not math.isfinite(measured)
            or not -70-wire <= measured <= 80+wire or measured*expected < 0):
        return None
    if abs(measured - expected) <= wire:
        channel = 'input'
    elif type(predicted) in (int, float) and math.isfinite(predicted) and abs(math.remainder(predicted-expected, 360)) <= wire:
        channel = 'predicted-with-signed-input'
    else:
        return None
    return {'target': target, 'expected_signed': expected, 'input_pitch': measured, 'predicted_pitch': predicted, 'channel': channel}


_BODY = ('world_instance', 'world_generation', 'connection_generation', 'body_generation')


def _commission_spacing(receipts):
    if len(receipts) < 2:
        return None
    first, second = receipts[:2]
    times = [first.get('first_integration_server_time'), first.get('last_integration_server_time'),
             second.get('first_integration_server_time')]
    if any(type(t) not in (int, float) or not math.isfinite(t) for t in times):
        return None
    start, end, later = (Decimal(str(t)) for t in times)
    if not start <= end <= later:
        return None
    return {'clock': 'server-integration', 'onset_to_onset_seconds': str(later - start),
            'end_to_onset_seconds': str(later - end)}


class _CommissioningContacts:
    def __init__(self, profile, *, gallery=False, transfer=False):
        if profile not in ('single-held', PAIR_PROFILE, PITCH_PROFILE, PUBLIC_PROFILE):
            raise ValueError('unknown commissioning profile')
        self.profile = profile
        self.gallery = gallery
        self.transfer = transfer
        self.fixture_attempts = []
        self.operands = _COMMISSION_OPERANDS[:1] if profile == 'single-held' else _COMMISSION_OPERANDS
        if profile in (PITCH_PROFILE, PUBLIC_PROFILE):
            self.operands += _GALLERY_PITCH_OPERANDS if gallery or transfer else _PITCH_OPERANDS
        if profile == PUBLIC_PROFILE:
            self.operands += _PUBLIC_OPERANDS
        self.count = len(self.operands)
        self.pitch_witnesses = []
        self.accepted_sequence = None
        self.requests, self.receipts = [], []
        self.scope, self.start_time = None, None

    @property
    def complete(self):
        return (len(self.receipts) == self.count and (self.count == 1 or _commission_spacing(self.receipts) is not None)
                and (self.profile not in (PITCH_PROFILE, PUBLIC_PROFILE) or len(self.pitch_witnesses) == len(_PITCH_TARGETS)))

    def accept(self, message):
        if (self.profile in (PITCH_PROFILE, PUBLIC_PROFILE) and self.requests and message.get('request_id') == self.requests[-1]['request_id']
                and message.get('status') == 'accepted_by_client' and message.get('terminal') is False):
            self.accepted_sequence = message['sequence']
        if len(self.receipts) < len(self.requests):
            if _application_complete(message, self.requests[-1]):
                self.receipts.append(message)
            if ((self.gallery or self.transfer) and message.get('terminal') and message.get('request_id') == self.requests[-1]['request_id']):
                required = max(0, min(len(_PITCH_TARGETS), len(self.requests) - len(_COMMISSION_OPERANDS)))
                if len(self.receipts) != len(self.requests) or len(self.pitch_witnesses) < required:
                    self.fixture_attempts.append({
                        'requests': [r['request_id'] for r in self.requests], 'terminal': message.get('status'),
                        'positive_receipts': len(self.receipts), 'pitch_witnesses': len(self.pitch_witnesses),
                        'terminal_sequence': message.get('sequence')})
                    self.requests, self.receipts, self.pitch_witnesses = [], [], []
                    self.scope = self.start_time = self.accepted_sequence = None

    def advance(self, message, hello, encounter):
        if message.get('type') == 'receipt':
            self.accept(message)
            return
        stage = len(self.requests)
        if not _context_ready(message, hello):
            return
        if self.count > 1:
            health = message.get('health', (message.get('own_state') or {}).get('health'))
            if (message.get('channel') != 'client_state' or type(health) not in (int, float) or health <= 0
                    or encounter.clock_ns() - message['received_monotonic_ns'] > 500_000_000):
                return
            if self.profile == PUBLIC_PROFILE:
                if encounter.clock_ns() - message['received_monotonic_ns'] > 100_000_000:
                    return
                if self.receipts and message['client_time'] - self.receipts[-1]['client_time'] < 0.4:
                    return
            scope = tuple(message[k] for k in _BODY)
            if self.scope != scope:
                if stage and self.transfer and not self.complete and not encounter.pending:
                    self.fixture_attempts.append({'requests': [r['request_id'] for r in self.requests],
                                                  'terminal': 'fixture-body-changed', 'terminal_sequence': message['sequence']})
                    self.requests, self.receipts, self.pitch_witnesses = [], [], []
                    self.accepted_sequence = None
                    stage = 0
                if stage:
                    return
                self.scope, self.start_time = scope, message['client_time']
            if message['client_time'] - self.start_time < 0.25:
                return
        if (self.profile in (PITCH_PROFILE, PUBLIC_PROFILE) and len(self.pitch_witnesses) < len(_PITCH_TARGETS)
                and stage > len(_COMMISSION_OPERANDS) + len(self.pitch_witnesses)):
            target = _PITCH_TARGETS[len(self.pitch_witnesses)]
            if self.accepted_sequence is None or message.get('sequence', 0) <= self.accepted_sequence or stage == len(self.receipts):
                return
            reading = _pitch_reading(message, target)
            if reading is None:
                return
            encounter.flush()
            self.pitch_witnesses.append({**reading, 'event': encounter.sequence,
                'checkpoint': encounter.previous, 'request_id': self.requests[-1]['request_id']})
        if stage >= self.count or stage != len(self.receipts):
            return
        self.accepted_sequence = None
        lifetime = 0.9 if self.profile == PUBLIC_PROFILE else 0.5
        request = _operational_request(message, hello, encounter.next_request_sequence, self.operands[stage],
                                       prefix='commission', lifetime=lifetime)
        self.requests.append(request)
        receipt = encounter.submit(request, origin='engineering-commissioning')
        self.accept(receipt)
        print(json.dumps({'commissioning_request': request['request_id'], 'receipt_status': receipt.get('status')}), file=sys.stderr, flush=True)

    def report(self, encounter):
        contacts = [{'commissioning_request': r, 'commissioning_receipt_reference': encounter.effect_receipt_references.get(r['request_id'])}
                    for r in self.requests]
        first = contacts[0] if contacts else {'commissioning_request': None, 'commissioning_receipt_reference': None}
        calibration = {'signed_pitch_witnesses': self.pitch_witnesses} if self.profile in (PITCH_PROFILE, PUBLIC_PROFILE) else {}
        if self.gallery:
            calibration['earlier_gallery_fixture_attempts'] = self.fixture_attempts
        if self.transfer:
            calibration['earlier_transfer_fixture_attempts'] = self.fixture_attempts
        return {**first, **calibration, 'commissioning_profile': self.profile, 'commissioning_contacts': contacts,
                'commissioning_request_contacted': bool(contacts), 'commissioning_application_observed': self.complete,
                'commissioning_spacing': _commission_spacing(self.receipts)}


def _verify_commissioning_profile(store, report, profile, *, gallery=False, transfer=False):
    if profile == 'single-held':
        return [_verify_commissioning_receipt(store, report)]
    contacts = report.get('commissioning_contacts', [])
    pitches = _GALLERY_PITCH_OPERANDS if gallery or transfer else _PITCH_OPERANDS
    operands = _COMMISSION_OPERANDS + (pitches if profile in (PITCH_PROFILE, PUBLIC_PROFILE) else ())
    if profile == PUBLIC_PROFILE:
        operands += _PUBLIC_OPERANDS
        marks = report.get('public_mark_calibration', {})
        if set(marks) != {sender + '/' + mark for sender in ('EL-A', 'EL-B') for mark in ('x', 'q')}:
            raise ValueError('commissioning lacks the four ordinary public print witnesses')
        for key, witness in marks.items():
            cp = store.read_ref(witness['checkpoint'])
            if not any(e['kind'] == 'public-mark-delivery' and not e['assisted']
                       and e['cutoff'] == witness['sequence'] and e['observation']['offset'] == witness['offset']
                       and e['observation']['sender'] + '/' + e['original'] == key
                       and e['original'] == e['observation']['mark'] for e in cp['inquiry_evidence']):
                raise ValueError('ordinary public print differs from its commissioning checkpoint')
    if profile not in (PAIR_PROFILE, PITCH_PROFILE, PUBLIC_PROFILE) or report.get('commissioning_profile') != profile or len(contacts) != len(operands):
        raise ValueError('commissioning requires the selected held pair and command')
    receipts = [_verify_commissioning_receipt(store, contact) for contact in contacts]
    first = contacts[0]['commissioning_request']
    previous_event = 0
    for i, (expected, contact, receipt) in enumerate(zip(operands, contacts, receipts, strict=True)):
        request = contact['commissioning_request']
        event = contact['commissioning_receipt_reference']['event_sequence']
        if (any(request.get(k) != value for k, value in expected.items())
                or any(request[k] != first[k] for k in (*_BODY, 'bridge_instance'))
                or request['request_sequence'] != first['request_sequence'] + i or event <= previous_event
                or any(receipt.get('request_' + k) != request[k] for k in ('world_instance', 'connection_generation', 'body_generation'))):
            raise ValueError('commissioning contacts differ from the selected operands, order or body')
        previous_event = event
    if profile in (PITCH_PROFILE, PUBLIC_PROFILE):
        for i, (target, witness) in enumerate(zip(_PITCH_TARGETS, report['signed_pitch_witnesses'], strict=True), len(_COMMISSION_OPERANDS)):
            cp = store.read_ref(witness['checkpoint'])
            segment = store.read_ref(cp['primary_segment'])
            event, = [e for e in segment['events'] if e['sequence'] == witness['event']]
            msg = json.loads(event['raw_json'])
            rid = contacts[i]['commissioning_request']['request_id']
            initial = store.read('operations/' + sha256(rid.encode()).hexdigest() + '/receipt-initial.json')
            ack = json.loads(initial['receipt_json'])
            if (event['kind'] != 'ordinary-player-input' or ack.get('request_id') != rid
                    or ack.get('status') != 'accepted_by_client' or not ack['sequence'] < msg['sequence'] < receipts[i]['sequence']
                    or any(msg.get(k) != first[k] for k in _BODY)
                    or witness['request_id'] != contacts[i]['commissioning_request']['request_id']
                    or _pitch_reading(msg, target) != {k: witness[k] for k in ('target', 'expected_signed', 'input_pitch', 'predicted_pitch', 'channel')}):
                raise ValueError('signed-pitch calibration differs from its ordinary native observation')
    spacing = _commission_spacing(receipts)
    if spacing is None or report.get('commissioning_spacing') != spacing:
        raise ValueError('commissioning spacing differs from the original integration clocks')
    return receipts


def status(config):
    _, _, _, store = _storage(config)
    manifest = store.read('manifest.json')
    selected = store.cursor()
    if selected is None:
        return {'encounter_id': manifest['encounter_id'], 'status': 'incomplete-startup', 'complete': False}
    _, checkpoint = selected
    closure = f"epochs/{checkpoint['epoch']:08}/closure.json"
    closed = store.exists(closure) and store.read(closure).get('checkpoint') == selected[0]['checkpoint']
    return {'encounter_id': manifest['encounter_id'], 'actor_id': manifest['actor_id'],
        'epoch': checkpoint['epoch'], 'segment': checkpoint['segment'], 'sequence': checkpoint['sequence'],
        'status': checkpoint['status'], 'actor': checkpoint['actor'],
        'pending_effects': checkpoint['pending_effects'], 'gap_count': checkpoint['gap_count'],
        'last_checkpoint_at_utc': checkpoint['checkpoint_at_utc'],
        'clean_closure_verified': bool(closed), 'live_health': 'not-inferred-from-historical-checkpoint'}


def read(config, *, epoch, first, count):
    _, _, _, store = _storage(config)
    manifest = store.read('manifest.json')
    result = store.bounded_records(epoch=epoch, first=first, count=count)
    result.update({'encounter_id': manifest['encounter_id'], 'actor_id': manifest['actor_id'],
        'dependence_root': manifest['dependence_root'], 'evidence_scope': 'original retained client records; no live replay'})
    return result


def _record_names(store, directory, pattern):
    if hasattr(store, 'matching'):
        return store.matching(directory, pattern)
    return (path.name for path in store.path(directory).glob(pattern) if not path.name.endswith('.manifest.json'))


def _ordered_terminals(store, original, directory, request_id):
    def matching(segment, sequence=None):
        if segment.get('kind') != 'primary-event-segment' or segment['encounter_id'] != original['encounter_id']:
            raise ValueError('terminal receipt selects another primary encounter')
        for event in segment['events']:
            if event['kind'] != 'native-control-evidence' or (sequence is not None and event['sequence'] != sequence):
                continue
            receipt = json.loads(event['raw_json'])
            if receipt.get('type') == 'receipt' and receipt.get('request_id') == request_id and terminal_native_receipt(receipt):
                if sha256(event['raw_json'].encode()).hexdigest() != event['payload_sha256']:
                    raise ValueError('ordered terminal receipt payload differs')
                yield event

    if original.get('ordered_terminal_index') == 'primary-event-v1':
        for name in _record_names(store, directory, 'terminal-*.json'):
            index = store.read(directory + '/' + name)
            if index['request_id'] != request_id:
                raise ValueError('terminal receipt index selects another operation')
            reference = index['primary']
            if not store.exists(reference['path']):
                continue  # An interrupted writer can leave a hint ahead of its original.
            event, = matching(store.read_ref(reference), index['event_sequence'])
            yield event, reference
        return
    # Earlier stores have no per-operation index. Stream the original segments
    # from this possible contact through any later epoch or reannouncement.
    cutoff = store.read_ref(original['actor_checkpoint'])
    start = cutoff['epoch'], cutoff['segment']
    for epoch in store.path('epochs').iterdir():
        if not epoch.name.isdigit() or int(epoch.name) < start[0]:
            continue
        for path in (epoch / 'segments').glob('*.json'):
            if not path.stem.isdigit() or (int(epoch.name), int(path.stem)) <= start:
                continue
            relative = f'epochs/{epoch.name}/segments/{path.name}'
            segment = store.read(relative)
            for event in matching(segment):
                yield event, store.primary_reference(relative, segment)


def _operation_outcomes(store, directory, request_id, field='request_id'):
    for name in sorted(_record_names(store, directory, 'outcomes-*.json')):
        index = store.read(directory + '/' + name)
        if index[field] != request_id:
            raise ValueError('outcome index selects another request or inquiry')
        checkpoint = store.read_ref(index['checkpoint'])
        for group, identity in index['records']:
            if group not in ('assessments', 'prerequisites', 'questions'):
                raise ValueError('unexpected scientific outcome collection')
            record, = (item for item in checkpoint['actor'][group] if item['id'] == identity)
            identities = (record.get('trial_id'),) if field == 'trial_id' else (
                record.get('request_id'), record.get('supplier_request_id'), *record.get('related_requests', ()))
            if request_id not in identities:
                raise ValueError('checkpoint outcome selects another request')
            yield {'collection': group, 'record': record, 'checkpoint': index['checkpoint']}


def read_inquiry(config, *, trial_id):
    """Read the immutable question, comparison and outcomes, including observation-only work."""
    return _inquiry_from_store(_storage(config)[3], config['encounter_id'], trial_id)


def _inquiry_from_store(store, encounter_id, trial_id):
    validate_stable_id(trial_id)
    directory = 'inquiries/' + sha256(trial_id.encode()).hexdigest()
    selected = store.read(directory + '/selection.json')
    if selected['trial_id'] != trial_id or selected['encounter_id'] != encounter_id:
        raise ValueError('inquiry selection differs from original identity')
    plan = json.loads(selected['plan_json'])
    prior = store.read_ref(selected['actor_checkpoint'])
    if plan['id'] != trial_id or plan['cutoff_sequence'] != prior['actor']['last_input_sequence']:
        raise ValueError('inquiry differs from its original preselection cutoff')
    return {'selection': selected, 'plan': plan, 'outcomes': list(_operation_outcomes(store, directory, trial_id, 'trial_id')),
            'live_contact': False}


def read_operation(config, *, request_id, count=16):
    """Inspect contact replies and original ordered terminal evidence, newest bounded window."""
    return _operation_from_store(_storage(config)[3], request_id, count)


def _operation_from_store(store, request_id, count=16):
    if type(count) is not int or not 1 <= count <= 16:
        raise ValueError('select at most sixteen receipt records')
    validate_stable_id(request_id)
    token = sha256(request_id.encode()).hexdigest()
    directory = f'operations/{token}'
    original = store.read(directory + '/request.json')
    request = json.loads(original['request_json'])
    if request['request_id'] != request_id:
        raise ValueError('request selection differs from original identity')
    total = 0
    def receipts():
        nonlocal total
        terminal_keys = set()
        for event, reference in _ordered_terminals(store, original, directory, request_id):
            wire = json.loads(event['raw_json'])
            terminal_keys.add(sha256(json.dumps(wire, sort_keys=True, separators=(',', ':')).encode()).digest())
            total += 1
            yield {'kind': 'native-effect-receipt', 'request_id': request_id, 'receipt_json': event['raw_json'],
                   'received_at_utc': event['channel_arrival_at_utc'], 'primary': reference, 'event_sequence': event['sequence']}
        for name in _record_names(store, directory, 'receipt-*.json'):
            item = store.read(directory + '/' + name)
            wire = json.loads(item['receipt_json'])
            if item['request_id'] != request_id or wire.get('request_id') != request_id:
                raise ValueError('contact reply selects another operation')
            if terminal_native_receipt(wire):
                for key in ('raw_delivered_hex', 'received_at_utc', 'received_monotonic_ns'):
                    wire.pop(key, None)
                if sha256(json.dumps(wire, sort_keys=True, separators=(',', ':')).encode()).digest() in terminal_keys:
                    continue  # The same native record was also the synchronous reply.
            total += 1
            yield item
    def order(item):
        return (datetime.fromisoformat(item['received_at_utc']), item.get('event_sequence', 0))
    selected = heapq.nlargest(count, receipts(), key=order)
    selected.reverse()
    scientific = None if original.get('scientific_proposal') is None else store.read_ref(original['scientific_proposal'])
    result = {'request': original, 'scientific_proposal': scientific,
            'receipts': selected, 'omitted_receipt_count': total - len(selected),
            'live_contact': False, 'disposition': 'Original evidence only; missing/uncertain effects are never resubmitted.'}
    if scientific and (json.loads(scientific['proposal_json']).get('scientific') or {}).get('schema') in (
            'el.online-inquiry-proposal.v3', 'el.online-inquiry-proposal.v4', 'el.online-inquiry-proposal.v5', 'el.online-inquiry-proposal.v6', 'el.online-inquiry-proposal.v7', 'el.online-inquiry-proposal.v8', 'el.online-inquiry-proposal.v9', 'el.online-inquiry-proposal.v10', 'el.online-inquiry-proposal.v11', 'el.online-inquiry-proposal.v12'):
        outcomes = list(_operation_outcomes(store, directory, request_id))
        result.update(scientific_outcomes=outcomes[-count:], omitted_outcome_count=max(0, len(outcomes) - count),
                      outcome_status='recorded' if outcomes else 'awaiting-recorded-outcome')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    from empirical_lawhood.api.quake_series.commands import add_commands
    add_commands(sub)
    series = sub.add_parser('series-role', help='Run a bound E15–E19 server, ordinary client, or recorder')
    series.add_argument('--config', type=Path, required=True)
    series.add_argument('--role', choices=('server', 'client', 'recorder'), required=True)
    init = sub.add_parser('initialize', help='Write editable external configuration and storage profile')
    init.add_argument('--project-root', type=Path, default=Path.cwd())
    init.add_argument('--work-root', type=Path, required=True)
    init.add_argument('--socket', type=Path, required=True)
    init.add_argument('--encounter-id', required=True)
    init.add_argument('--duration-seconds', type=int, default=86400)
    init.add_argument('--youtube-video-id')
    unpack = sub.add_parser('restore-closed', help='Restore and compare a closed loose-encounter archive')
    unpack.add_argument('--archive', type=Path, required=True)
    unpack.add_argument('--output', type=Path, required=True)
    analysis = sub.add_parser('post-encounter', help='Analyse an explicitly bounded encounter from its original publications')
    analysis.add_argument('--config', type=Path, required=True)
    analysis.add_argument('--output', type=Path, required=True)
    frontier = analysis.add_mutually_exclusive_group(required=True)
    frontier.add_argument('--through-block', type=int)
    frontier.add_argument('--through-checkpoint', metavar='EPOCH:SEGMENT')
    analysis.add_argument('--scratch', type=Path)
    analysis.add_argument('--access-profile', type=Path, help='Read-only storage profile for a relocated loose encounter')
    analysis.add_argument('--root-contract', type=Path)
    analysis.add_argument('--demo', type=Path)
    analysis.add_argument('--demo-sha256')
    analysis.add_argument('--server-log', type=Path)
    analysis.add_argument('--log-bytes', type=int)
    verification = sub.add_parser('post-encounter-verify', help='Verify a derived report and optional historical acceptance values')
    verification.add_argument('--output', type=Path, required=True)
    verification.add_argument('--reference', type=Path)
    for command, selected in (('reel-plan', 'recipe'), ('reel-render', 'plan')):
        item = sub.add_parser(command, help='Resolve or render an offline investigator-authored show reel')
        item.add_argument('--' + selected, type=Path, required=True)
        item.add_argument('--output', type=Path, required=True)
        item.add_argument('--scratch', type=Path)
        if command == 'reel-render':
            item.add_argument('--playback', type=Path, required=True)
    for name in ('archive-closed', 'run', 'recover', 'commission', 'status', 'read', 'export', 'operation', 'inquiry', 'decisions', 'compare-forecast', 'component-readout', 'stop', 'archive-status', 'finalize-demo', 'restore-archive', 'restore-demo'):
        item = sub.add_parser(name)
        item.add_argument('--config', type=Path, required=True)
        if name in ('run', 'recover', 'commission'):
            item.add_argument('--seconds', type=int)
        if name in ('read', 'export'):
            item.add_argument('--epoch', type=int, required=True)
            item.add_argument('--first', type=int, default=1)
            item.add_argument('--count', type=int, default=1)
        if name == 'inquiry':
            item.add_argument('--trial-id', required=True)
        if name == 'component-readout':
            item.add_argument('--through-block', type=int, required=True)
        if name == 'decisions':
            item.add_argument('--epoch', type=int, required=True)
            item.add_argument('--segment', type=int, required=True)
        if name in ('operation', 'compare-forecast'):
            item.add_argument('--request-id', required=True)
        if name == 'archive-closed':
            item.add_argument('--demo', type=Path, required=True)
        if name in ('export', 'restore-archive', 'restore-demo', 'archive-closed'):
            item.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if hasattr(args, "operator"):
        return args.operator(args)
    if args.command == "series-role":
        selection = _load(args.config)
        if selection.get("succession") is True:
            from empirical_lawhood.api.quake_succession_series import run_role
        elif selection.get("schema") == "el.quake.experimental-inheritance.v1":
            from empirical_lawhood.api.quake_practice_series import run_role
        else:
            from empirical_lawhood.api.quake_observer_series import run_role
        run_role(args.config, args.role)
        return 0
    if args.command == 'post-encounter-verify':
        from empirical_lawhood.api.quake_post_encounter import verify
        result = verify(args.output, args.reference)
    elif args.command == 'post-encounter':
        from empirical_lawhood.api.quake_post_encounter import analyse, checkpoint_option
        result = analyse(args.config, args.output, through_block=args.through_block,
                         through_checkpoint=checkpoint_option(args.through_checkpoint) if args.through_checkpoint else None,
                         scratch=args.scratch, demo=args.demo, demo_sha256=args.demo_sha256,
                         server_log=args.server_log, log_bytes=args.log_bytes,
                         access_profile=args.access_profile, root_contract=args.root_contract)
    elif args.command == 'reel-plan':
        from empirical_lawhood.api.quake_reel import plan_reel
        result = plan_reel(args.recipe, args.output, scratch=args.scratch)
    elif args.command == 'reel-render':
        from empirical_lawhood.api.quake_reel import render_reel
        result = render_reel(args.plan, args.playback, args.output, scratch=args.scratch)
    elif args.command == 'restore-closed':
        from empirical_lawhood.adapters.quake.closed_archive import unpack_closed
        result = unpack_closed(args.archive, args.output)
    elif args.command == 'initialize':
        result = initialize(project_root=args.project_root, work_root=args.work_root, socket_path=args.socket,
            encounter_id=args.encounter_id, duration_seconds=args.duration_seconds, youtube_video_id=args.youtube_video_id)
    else:
        config = _load(args.config)
        if args.command in ('run', 'recover', 'commission'):
            try:
                result = run(config, resume=args.command == 'recover', commissioning=args.command == 'commission', seconds=args.seconds)
            except (ConnectionError, TimeoutError, FileNotFoundError) as error:
                print(f'Quake recorder stopped. {error}. Inspect the retained encounter with '
                      f'{parser.prog} status --config {args.config} before selecting a new run or recovery.',
                      file=sys.stderr)
                return 1
        elif args.command == 'archive-closed':
            from empirical_lawhood.adapters.quake.closed_archive import pack_closed
            if 'rolling_retention' in config:
                raise ValueError('rolling encounters already retain five-minute blocks')
            _, profile, _, store = _storage(config)
            result = pack_closed(store, profile.external_root_locator, args.demo, args.output)
        elif args.command in ('archive-status', 'finalize-demo', 'restore-archive', 'restore-demo'):
            from empirical_lawhood.adapters.quake import rolling_export
            if 'rolling_retention' not in config:
                raise ValueError('this encounter uses loose-file storage')
            store = _storage(config, for_write=args.command == 'finalize-demo')[3]
            if args.command == 'archive-status':
                result = rolling_export.report(store)
            elif args.command == 'finalize-demo':
                result = rolling_export.finalize_demo(store)
            elif args.command == 'restore-demo':
                result = rolling_export.restore_demo(store, args.output)
            else:
                result = rolling_export.restore(store, args.output)
        elif args.command == 'status':
            result = status(config)
        elif args.command == 'inquiry':
            result = read_inquiry(config, trial_id=args.trial_id)
        elif args.command == 'operation':
            result = read_operation(config, request_id=args.request_id)
        elif args.command == 'component-readout':
            from empirical_lawhood.api.quake_component_audit import readout
            result = readout(_storage(config)[3], args.through_block)
        elif args.command == 'decisions':
            from empirical_lawhood.api.quake_inquiry_audit import decisions
            result = decisions(_storage(config)[3], args.epoch, args.segment, config['effect_duration_ms'])
        elif args.command == 'compare-forecast':
            from empirical_lawhood.api.quake_inquiry_audit import compare_forecast
            result = compare_forecast(_storage(config)[3], args.request_id)
        elif args.command in ('read', 'export'):
            result = read(config, epoch=args.epoch, first=args.first, count=args.count)
            if args.command == 'export':
                if args.output.exists():
                    raise FileExistsError('export destination already exists')
                atomic_projection(args.output, result)
                result = {'export': str(args.output), 'records': len(result['records']), 'live_actions_replayed': 0}
        else:
            _, _, _, store = _storage(config, for_write=True)
            if store.cursor() is None:
                raise ValueError('no original live encounter checkpoint exists')
            atomic_projection(store.path('stop.request.json', write=True), {'requested_at_utc': datetime.now(timezone.utc).isoformat(), 'operation': 'stop-local-recorder'})
            result = {'stop_requested': True, 'server_reset': False, 'note': 'The next native intake poll closes recorder ownership; no game command is injected.'}
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
