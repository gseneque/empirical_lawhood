# SPDX-License-Identifier: MPL-2.0
"""Focused transport and native-guard conformance; no gameplay evidence."""
from __future__ import annotations

import json
import subprocess
import collections
import threading
import time
from pathlib import Path

import pytest

from empirical_lawhood.adapters.quake.client_bridge import QuakeClientBridge
from empirical_lawhood.adapters.quake.observations import control_menu, native_operands, ordinary_records, receipt_evidence, sensory, sensory_provenance, sensory_vector
from empirical_lawhood.domains.quake.native_contracts import ORDINARY_COMMANDS, PROTOCOL, validate_request

pytestmark = pytest.mark.conformance
ROOT = Path(__file__).resolve().parents[1]


def request(sequence: int = 1) -> dict:
    return {"request_id": f"effect-{sequence}", "request_sequence": sequence, "bridge_instance": "fixture-client",
            "world_instance": "fixture-world", "world_generation": 1, "connection_generation": 1, "body_generation": 2,
            "expires_client_time": 1.0, "expires_server_time": 1.0, "duration_ms": 100,
            "angles": [0.0, 0.0, 0.0], "forwardmove": 400, "sidemove": -400, "upmove": 0, "buttons": 3, "impulse": 7}


def test_native_request_surface_has_simultaneous_inputs_and_refuses_admin():
    value = validate_request(request())
    assert value["buttons"] == 3 and value["sidemove"] == -400 and value["impulse"] == 7
    for command in ("rcon secret map dm6", "give all", "say hello;kill", "botcmd debug", "pos_origin 0 0 0", "say\nkill"):
        with pytest.raises(ValueError):
            validate_request({**request(), "duration_ms": 0, "ordinary_command": command})
    for command in ORDINARY_COMMANDS:
        validate_request({**request(), "duration_ms": 0, "ordinary_command": command})
    with pytest.raises(ValueError):
        validate_request({**request(), "angles": [float("nan"), 0, 0]})
    with pytest.raises(ValueError):
        validate_request({**request(), "duration_ms": True})


def test_socket_retains_exact_bytes_and_does_not_repeat_uncertain_effect(monkeypatch):
    # This is an exposed transport seam. The workspace denies AF_UNIX creation.
    incoming = collections.deque([json.dumps({"schema": PROTOCOL, "type": "hello", "bridge_instance": "fixture-client"}).encode()])
    received = []
    raw = b'{"schema":"el.quake.client.v1","type":"observation","packet_hex":"deadbeef"}'
    class SocketFixture:
        def settimeout(self, value):
            pass
        def connect(self, path):
            assert path == "/fixture/bridge.sock"
        def recvmsg(self, limit):
            return incoming.popleft(), [], 0, None
        def send(self, data):
            received.append(data)
            incoming.append(raw)
            return len(data)
        def close(self):
            pass
    monkeypatch.setattr("empirical_lawhood.adapters.quake.client_bridge.socket.socket", lambda *args: SocketFixture())
    monkeypatch.setattr("empirical_lawhood.adapters.quake.client_bridge.select.select", lambda readers, *args: (readers if incoming else [], [], []))
    bridge = QuakeClientBridge("/fixture/bridge.sock")
    bridge.connect()
    receipt = bridge.submit(request(), timeout=0.005)
    assert receipt["status"] == "unknown_effect_do_not_repeat"
    assert bridge.submit(request(), timeout=0.005)["status"] == "unknown_effect_do_not_repeat"
    record = bridge.receive(timeout=0)
    assert record["raw_delivered_hex"] == raw.hex()
    with pytest.raises(ValueError):
        bridge.submit({**request(), "impulse": 8})
    assert len(received) == 1
    assert bridge.reconcile("effect-1") is None
    bridge.close()


def test_intake_buffers_wire_order_and_receive_time_through_a_recorder_pause(monkeypatch):
    burst_read = threading.Event()
    greeting = {'schema': PROTOCOL, 'type': 'hello', 'bridge_instance': 'fixture-client'}
    burst = [json.dumps({'schema': PROTOCOL, 'type': 'observation', 'sequence': i}).encode()
             for i in range(16)]
    incoming = collections.deque([json.dumps(greeting).encode(), *burst, b''])

    class BurstSocket:
        def settimeout(self, timeout):
            pass
        def connect(self, path):
            pass
        def recvmsg(self, limit):
            raw = incoming.popleft()
            if raw == burst[8]:
                burst_read.set()
            return raw, [], 0, None
        def close(self):
            pass

    monkeypatch.setattr('empirical_lawhood.adapters.quake.client_bridge.socket.socket', lambda *args: BurstSocket())
    monkeypatch.setattr('empirical_lawhood.adapters.quake.client_bridge.select.select', lambda readers, *args: (readers, [], []))
    with QuakeClientBridge('/fixture/burst', max_pending=8) as bridge:
        assert burst_read.wait(timeout=1)
        before_consumption = time.monotonic_ns()
        assert len(bridge._intake.records) == 8
        reader = bridge._intake.thread
        records = [bridge.receive(timeout=1) for _ in burst]
        assert [bytes.fromhex(r['raw_delivered_hex']) for r in records] == burst
        assert records[7]['received_monotonic_ns'] <= before_consumption
        assert all(r['received_at_utc'].endswith('Z') for r in records)
        with pytest.raises(ConnectionError, match='continuity'):
            bridge.receive()
    assert not reader.is_alive()


def test_sensory_vector_keeps_missing_information_and_omits_control_metadata():
    native = {"type": "observation", "channel": "client_state", "position": [12, -8, 3],
        "velocity": [4, 5, 6], "view_angles": [10, 20, 30], "health": 71, "armor": 0,
        "ammo": 9, "ordinary_stats": {"active_weapon": 2, "inventory_bits": 17,
        "shells": 9, "nails": 10, "rockets": 11, "cells": 12, "weapon_model": 13, "weapon_frame": 14},
        "world_generation": 555, "body_generation": 777, "request_id": "private-control-id",
        "server_time": 9999, "packet_hex": "abcdef", "hidden_map": [300, 400]}
    vector = sensory_vector(native)
    assert vector == (12, -8, 3, 4, 5, 6, 10, 20, 30, 71, 0, 9, 2, 17, 9, 10, 11, 12, 13, 14)
    partial = {**native, "position": [True, float("nan"), 3], "velocity": None,
        "health": "71", "ordinary_stats": {"shells": 0}}
    values = sensory_vector(partial)
    assert values[:6] == (None, None, 3, None, None, None)
    assert values[9] is None and values[12] is None and values[14] == 0
    assert sensory_vector({**native, "type": "receipt"}) is None
    assert sensory_vector({**native, "channel": "ordinary_server_packet"}) is None
    provenance = sensory_provenance()
    assert len(provenance["coordinates"]) == 20
    assert all(item["native_origin"].startswith("ezQuake cl.") for item in provenance["coordinates"])


def test_anonymous_sensory_context_does_not_merge_bodies_or_unmapped_clocks():
    native = {"type": "observation", "channel": "client_state", "position": [1, 2, 3],
        "represented_client_prediction_time": 4.5, "bridge_instance": "client-1", "world_instance": "world-1",
        "world_generation": 1, "connection_generation": 2, "body_generation": 4}
    initial = sensory(native)
    next_body = sensory({**native, "body_generation": 6})
    next_client = sensory({**native, "bridge_instance": "client-2"})
    assert initial["source_time"] == 4.5 and initial["channel_ids"] == [f"s{i}" for i in range(20)]
    assert initial["clock_id"] == next_body["clock_id"] and initial["context_id"] != next_body["context_id"]
    assert initial["clock_id"] != next_client["clock_id"]
    assert sensory({**native, "represented_client_prediction_time": None}) is None
    assert sensory({**native, "body_generation": 0}) is None
    assert initial['channel_kinds'][6] == {'kind': 'periodic', 'period': 360}
    assert initial['channel_kinds'][12] == {'kind': 'categorical'}
    assert initial['channel_kinds'][13] == {'kind': 'bitset'}


def test_ordinary_record_port_preserves_bytes_and_explicit_scene_unavailability():
    packet = {'type': 'observation', 'channel': 'ordinary_server_packet', 'packet_hex': '000aff',
              'hidden_state': 'must not cross the adapter', 'server_last_request_sequence': 123}
    records = ordinary_records(packet)
    assert len(records) == 1 and records[0]['value'] == '000aff' and records[0]['kind'] == 'bytes'
    assert 'hidden_state' not in repr(records) and 'server_last_request_sequence' not in repr(records)
    assert ordinary_records({**packet, 'packet_hex': 'bad'})[0]['available'] is False
    scene = {'players': [[2, 1, 2, 3, 0, 0, 0, 1, 0, 0, 0]], 'players_complete': True,
             'entities': [], 'entities_complete': True, 'player_packet': 17, 'entity_packet': 17}
    message = {'type': 'observation', 'channel': 'client_state', 'ordinary_scene': scene}
    received = ordinary_records(message)
    assert received[0]['value'] == scene['players']
    assert received[1]['value'] == [] and received[1]['available'] is True
    missing = ordinary_records({**message, 'ordinary_scene': {**scene, 'entities_complete': False}})
    assert missing[1]['value'] is None and missing[1]['available'] is False
    assert missing[1]['payload_sha256'] != received[1]['payload_sha256']
    assert ordinary_records({'type': 'observation', 'channel': 'client_state'}) == []
    assert ordinary_records({**message, 'type': 'receipt'}) == []


def test_native_scene_uses_received_frontiers_and_refuses_incomplete_projection(tmp_path):
    """Compile the actual new selector against independent native/JSON fixtures."""
    source = (ROOT / 'configs/quake/native/el_bridge.c').read_text()
    start = source.index('static json_t *EL_OrdinaryScene(void)')
    end = source.index('\nstatic json_t *EL_Record', start)
    prefix = r'''
#include <assert.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#define MAX_CLIENTS 4
#define MAX_MVD_PACKET_ENTITIES 300
#define UPDATE_MASK 7
#define false 0
typedef struct {int kind,count,first; struct j *unused;} unused_t;
typedef struct json {int kind,count,first; struct json *players,*entities,*pc,*ec;} json_t;
static json_t *make(int kind) {json_t *j=calloc(1,sizeof(*j));j->kind=kind;return j;}
static json_t *json_object(void){return make(1);}
static json_t *json_array(void){return make(2);}
static json_t *json_null(void){return make(0);}
static json_t *json_boolean(int n){json_t *j=make(3);j->first=!!n;return j;}
static json_t *json_integer(int n){json_t *j=make(4);j->first=n;return j;}
static json_t *json_pack(const char *fmt,...){va_list ap;json_t *j=make(2);assert(!strcmp(fmt,"[iffffffiiii]"));va_start(ap,fmt);j->first=va_arg(ap,int);va_end(ap);return j;}
static void json_decref(json_t *j){if(!j)return;json_decref(j->players);json_decref(j->entities);json_decref(j->pc);json_decref(j->ec);free(j);}
static int json_array_size(json_t *j){return j->count;}
static void json_array_append_new(json_t *a,json_t *j){if(!a->count)a->first=j->first;a->count++;json_decref(j);}
static void json_object_set_new(json_t *o,const char *k,json_t *j){
 if(!strcmp(k,"players"))o->players=j;else if(!strcmp(k,"entities"))o->entities=j;
 else if(!strcmp(k,"players_complete"))o->pc=j;else if(!strcmp(k,"entities_complete"))o->ec=j;else json_decref(j);}
typedef struct {int number,modelindex,frame,skinnum,effects;float origin[3],angles[3];} entity_state_t;
typedef struct {int messagenum,modelindex,frame,skinnum,effects;float origin[3],velocity[3];} player_state_t;
typedef struct {int num_entities;entity_state_t entities[MAX_MVD_PACKET_ENTITIES];} packet_entities_t;
typedef struct {player_state_t playerstate[MAX_CLIENTS];packet_entities_t packet_entities;int invalid;} frame_t;
static struct {int parsecount,validsequence,playernum;frame_t frames[8];} cl;
typedef struct {entity_state_t state;} rd_client_entity_t;
static rd_client_entity_t rd[1030];
static int rd_valid,rd_limit;
static int CL_RD_Valid(void){return rd_valid;}
static int CL_RD_SlotLimit(void){return rd_limit;}
static const rd_client_entity_t *CL_RD_Entity(int i,int previous){(void)previous;return i<rd_limit?&rd[i]:NULL;}
static void CL_RD_ToLegacy(const entity_state_t *a,entity_state_t *b){*b=*a;}
'''
    suffix = r'''
int main(void){
 json_t *j;int i;cl.parsecount=cl.validsequence=1;cl.playernum=0;
 cl.frames[1].playerstate[0].messagenum=1;
 cl.frames[1].playerstate[1].messagenum=1;
 cl.frames[1].playerstate[2].messagenum=0;
 cl.frames[1].packet_entities.num_entities=1;cl.frames[1].packet_entities.entities[0].number=19;
 j=EL_OrdinaryScene();assert(j->players->count==1&&j->players->first==1);
 assert(j->entities->count==1&&j->entities->first==19&&j->ec->first);json_decref(j);
 cl.frames[1].invalid=1;j=EL_OrdinaryScene();assert(!j->ec->first&&j->entities->kind==0);json_decref(j);
 cl.frames[1].invalid=0;cl.frames[1].packet_entities.num_entities=0;
 j=EL_OrdinaryScene();assert(j->ec->first&&j->entities->kind==2&&!j->entities->count);json_decref(j);
 rd_valid=1;rd_limit=7;for(i=0;i<1030;i++)rd[i].state.number=i;
 j=EL_OrdinaryScene();assert(j->ec->first&&j->entities->count==2&&j->entities->first==5);json_decref(j);
 rd_limit=1030;j=EL_OrdinaryScene();assert(!j->ec->first&&j->entities->kind==0);json_decref(j);
 return 0;
}
'''
    driver = tmp_path / 'scene.c'
    driver.write_text(prefix + source[start:end] + suffix)
    executable = tmp_path / 'scene'
    subprocess.run(['gcc', '-std=gnu99', '-Wall', '-Werror', str(driver), '-o', str(executable)],
                   check=True, capture_output=True, text=True)
    subprocess.run([str(executable)], check=True, capture_output=True, text=True)


def test_full_opaque_control_composition_preserves_angles_and_duration():
    declarations = control_menu()
    assert len(declarations) == 11
    assert declarations[-1] == {"id": "a10", "values": list(range(256)), "kind": "categorical"}
    selected = {item["id"]: "0" for item in declarations}
    selected.update(a0="-1", a1="1", a3="1", a4="-1", a6="1", a7="1", a8="1", a9="1", a10="255")
    native = {"type": "observation", "channel": "client_state", "input_view_angles": [10, -5, 2]}
    proposal = {"controls": selected, "duration_ms": 64}
    actual = native_operands(proposal, native)
    assert actual == {"duration_ms": 64, "angles": [25, -20, 2], "forwardmove": -508,
        "sidemove": 508, "upmove": 0, "buttons": 15, "impulse": 255}
    assert validate_request({**request(), **actual})["duration_ms"] == 64
    for altered in ({**proposal, "duration_ms": 32}, {**proposal, "controls": {**selected, "a0": "0.5"}},
                    {**proposal, "controls": {**selected, "a10": "256"}}, {**proposal, "controls": {**selected, "a6": True}}):
        with pytest.raises(ValueError):
            native_operands(altered, native)
    with pytest.raises(ValueError):
        native_operands(proposal, {**native, "input_view_angles": None})


def test_receipt_projection_does_not_infer_discrete_delivery_from_partial_movement():
    native = {"type": "receipt", "request_id": "effect-4", "request_sequence": 4,
        "sequence": 23, "status": "partially_applied", "terminal": True, "requested_ms": 64,
        "server_applied_ms": 52, "requested_impulse": 7, "server_received_impulse": 7,
        "control_values_received": True, "first_integration_server_time": 2.0}
    evidence = receipt_evidence(native)
    assert evidence == {"request_id": "effect-4", "request_sequence": 4, "sequence": 23,
        "status": "partially_applied", "terminal": True, "requested_duration_ms": 64,
        "applied_duration_ms": 52, "control_values_received": True, "first_integration_server_time": "2.0"}
    assert not receipt_evidence({**native, "server_received_impulse": 0})["control_values_received"]
    assert not receipt_evidence({**native, "server_applied_ms": 65})["control_values_received"]
    assert not receipt_evidence({**native, "control_values_received": "true"})["control_values_received"]
    assert not receipt_evidence({**native, "server_applied_ms": 0})["control_values_received"]
    assert receipt_evidence({**native, "type": "observation"}) is None


def test_native_reannouncement_changes_receipt_state_without_replaying_effect(tmp_path):
    source = (ROOT / "configs/quake/native/el_bridge.c").read_text()
    start = source.index("static void EL_ReannounceLatest(void)")
    end = source.index("\nstatic void EL_Disconnect", start)
    actual_function = source[start:end]
    prefix = r'''
#include <assert.h>
#include <string.h>
struct el_request_receipt {int sequence,terminal,reannouncement,connection;char world[33];};
static struct el_request_receipt request_receipts[256];
static int last_request=4,server_request=4,connection_generation=7;
static char world_instance[33]="world-original";
'''
    suffix = r'''
int main(void){
 struct el_request_receipt *entry=&request_receipts[4];
 entry->sequence=4;entry->terminal=1;entry->connection=7;strcpy(entry->world,world_instance);
 EL_ReannounceLatest();assert(!entry->terminal && entry->reannouncement);
 assert(entry->sequence==4 && entry->connection==7 && last_request==4 && server_request==4);
 entry->terminal=1;entry->reannouncement=0;server_request=5;
 EL_ReannounceLatest();assert(entry->terminal && !entry->reannouncement);
 server_request=4;strcpy(world_instance,"other-world");
 EL_ReannounceLatest();assert(entry->terminal && !entry->reannouncement);
 strcpy(world_instance,"world-original");connection_generation=8;
 EL_ReannounceLatest();assert(entry->terminal && !entry->reannouncement);
 connection_generation=7;server_request=3;
 EL_ReannounceLatest();assert(!entry->terminal && entry->reannouncement);
 return 0;
}
'''
    (tmp_path / "driver.c").write_text(prefix + actual_function + suffix)
    subprocess.run(["gcc", "-std=gnu99", "-Werror", str(tmp_path / "driver.c"), "-o", str(tmp_path / "reannouncement-test")], check=True, capture_output=True, text=True)
    subprocess.run([str(tmp_path / "reannouncement-test")], check=True, capture_output=True, text=True)


def test_submit_receipt_remains_in_original_native_event_order(monkeypatch):
    incoming = collections.deque([
        json.dumps({"schema": PROTOCOL, "type": "hello", "bridge_instance": "fixture-client", "sequence": 1}).encode()
    ])
    messages = [
        {"schema": PROTOCOL, "type": "observation", "sequence": 2},
        {"schema": PROTOCOL, "type": "receipt", "sequence": 3, "request_id": "effect-1", "status": "accepted_by_client"},
        {"schema": PROTOCOL, "type": "observation", "sequence": 4},
    ]
    raw = [json.dumps(message).encode() for message in messages]

    class SocketFixture:
        def settimeout(self, value):
            pass
        def connect(self, path):
            pass
        def recvmsg(self, limit):
            return incoming.popleft(), [], 0, None
        def send(self, data):
            incoming.extend(raw)
            return len(data)
        def close(self):
            pass

    monkeypatch.setattr("empirical_lawhood.adapters.quake.client_bridge.socket.socket", lambda *args: SocketFixture())
    monkeypatch.setattr("empirical_lawhood.adapters.quake.client_bridge.select.select", lambda readers, *args: (readers if incoming else [], [], []))
    bridge = QuakeClientBridge("/fixture/bridge.sock")
    bridge.connect()
    immediate = bridge.submit(request())
    retained = [bridge.receive(timeout=0) for _ in messages]
    assert [record["sequence"] for record in retained] == [2, 3, 4]
    assert immediate is retained[1]
    assert [record["raw_delivered_hex"] for record in retained] == [message.hex() for message in raw]
    bridge.close()


def test_native_guard_budget_expiry_generation_and_impulse(tmp_path):
    """Compile the delivered native guard against an exposed minimal engine seam."""
    header = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
typedef int qbool;
#define true 1
#define false 0
#define MAX_CLIENTS 2
#define svc_stufftext 9
#define VectorCopy(a,b) memcpy((b),(a),3*sizeof(float))
typedef union { float _float; } eval_t;
typedef struct {float health, button0, button1, button2, impulse; float v_angle[3];} entityvars;
typedef struct {entityvars *v;} edict_t;
typedef struct {int _userinfo_ctx_,userid; edict_t *edict; struct {int incoming_sequence;} netchan;} client_t;
typedef struct {int forwardmove,sidemove,upmove,buttons,impulse,msec; float angles[3];} usercmd_t;
typedef struct {char text[512];} sizebuf_t;
extern struct server_state {double time;} sv;
extern struct server_static {client_t clients[MAX_CLIENTS]; int spawncount;} svs;
extern eval_t body_value;
static const char *Info_Get(int *ctx,const char *key) {(void)ctx;(void)key;return "EL";}
static eval_t *PR_GetEdictFieldValue(edict_t *edict,char *field) {(void)edict;(void)field;return &body_value;}
static void MSG_WriteByte(sizebuf_t *buffer,int byte) {(void)buffer;(void)byte;}
static void MSG_WriteString(sizebuf_t *buffer,const char *text) {strcpy(buffer->text,text);}
static void Sys_Error(const char *text) {fprintf(stderr,"%s",text);abort();}
'''
    (tmp_path / "qwsvdef.h").write_text(header)
    for name in ("el_guard.c", "el_guard.h"):
        (tmp_path / name).write_bytes((ROOT / "configs/quake/native" / name).read_bytes())
    (tmp_path / "el_commands.h").write_text('static const char *EL_COMMANDS[] = {"say", "kill", NULL};\n')
    driver = r'''
#include "el_guard.c"
#include <assert.h>
struct server_state sv;
struct server_static svs;
eval_t body_value;
int main(void) {
    entityvars vars = {0}; edict_t edict = {&vars};
    client_t *client = &svs.clients[0];
    sizebuf_t buffer; char boot[33], header[512];
    usercmd_t cmd = {0}; int world, uid, body; double time;
    client->userid=7; client->edict=&edict;client->netchan.incoming_sequence=10;
    svs.spawncount=2;sv.time=2.0;vars.health=100;body_value._float=1;
    EL_GuardContext(client,&buffer);
    assert(sscanf(buffer.text,"//el_native %32s %d %d %d %lf",boot,&world,&uid,&body,&time)==5);
    assert(world==2 && uid==7 && body==2 && time==2.0);
    snprintf(header,sizeof(header),"el_guard %s 2 7 2 2.5 1 10 30",boot);
    assert(EL_GuardCommand(client,header));
    cmd.msec=13;cmd.forwardmove=400;cmd.buttons=3;cmd.impulse=7;
    EL_GuardMove(client,&cmd);assert(cmd.forwardmove==400 && cmd.impulse==7);
    EL_GuardIntent(client,&cmd);assert(states[0].first_contact_time==2.0 && states[0].received_impulse==7);
    EL_GuardApplied(client,&cmd);assert(states[0].applied_ms==13);
    assert(states[0].first_integration_time==2.0);
    sv.time=2.1;
    cmd.impulse=7;EL_GuardMove(client,&cmd);assert(cmd.impulse==0);
    EL_GuardIntent(client,&cmd);assert(states[0].prethink_contacts==2 && states[0].received_impulse==7);
    EL_GuardApplied(client,&cmd);assert(states[0].applied_ms==26);
    assert(states[0].first_integration_time==2.0 && states[0].last_integration_time==2.1);
    EL_GuardMove(client,&cmd);assert(cmd.msec==13 && cmd.forwardmove==0 && cmd.buttons==0);
    EL_GuardApplied(client,&cmd);assert(states[0].applied_ms==26);
    client->netchan.incoming_sequence=11;
    snprintf(header,sizeof(header),"el_guard %s 2 7 2 2.5 2 11 50",boot);
    EL_GuardCommand(client,header);cmd.forwardmove=400;cmd.buttons=1;cmd.impulse=7;
    assert(states[0].received_impulse==0);
    EL_GuardIntent(client,&cmd);assert(states[0].prethink_contacts==1 && states[0].applied_ms==0 && states[0].received_impulse==7);
    body_value._float=2;vars.button0=vars.button1=vars.button2=1;vars.impulse=7;
    EL_GuardMove(client,&cmd);assert(cmd.forwardmove==0 && !vars.button0 && !vars.impulse && cmd.msec==13);
    EL_GuardApplied(client,&cmd);assert(states[0].applied_ms==0 && states[0].prethink_contacts==1);
    snprintf(header,sizeof(header),"el_guard %s 2 7 4 2.5 3 11 50",boot);
    EL_GuardCommand(client,header);sv.time=2.6;cmd.forwardmove=400;
    EL_GuardMove(client,&cmd);assert(cmd.forwardmove==0 && cmd.msec==13);
    sv.time=3.0;client->netchan.incoming_sequence=12;
    snprintf(header,sizeof(header),"el_guard %s 2 7 4 3.5 4 12 30",boot);
    EL_GuardCommand(client,header);cmd.forwardmove=400;cmd.buttons=1;cmd.impulse=0;
    EL_GuardMove(client,&cmd);EL_GuardIntent(client,&cmd);EL_GuardApplied(client,&cmd);
    assert(states[0].applied_ms==13 && states[0].received_impulse==0);
    snprintf(header,sizeof(header),"el_guard wrong-boot 2 7 4 3.5 5 12 50");
    EL_GuardCommand(client,header);cmd.buttons=1;EL_GuardMove(client,&cmd);assert(!cmd.buttons);
    puts("native guard controls passed");return 0;
}
'''
    (tmp_path / "driver.c").write_text(driver)
    subprocess.run(["gcc", "-std=gnu99", "-Werror", "-I", str(tmp_path), str(tmp_path / "driver.c"), "-o", str(tmp_path / "guard-test")], check=True, capture_output=True, text=True)
    result = subprocess.run([str(tmp_path / "guard-test")], check=True, capture_output=True, text=True)
    assert "native guard controls passed" in result.stdout


def test_passive_observer_never_rebinds_reused_slot(tmp_path):
    (tmp_path / "quakedef.h").write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef int qbool;
#define true 1
#define false 0
#define MAX_CLIENTS 2
#define ca_active 4
struct player {int userid,spectator;char name[32],userinfo[32];};
struct client {int spectator,servercount;struct player players[MAX_CLIENTS];} cl;
struct client_static {int state,demoplayback;} cls;
int unlocked;
static const char *Info_ValueForKey(const char *value,const char *key){(void)key;return value;}
static void Sys_Error(const char *message){(void)message;abort();}
static void Cam_Unlock(void){unlocked++;}
static void Com_Printf(const char *message){(void)message;}
''')
    for name in ("el_observer.c", "el_observer.h"):
        (tmp_path / name).write_bytes((ROOT / "configs/quake/native" / name).read_bytes())
    (tmp_path / "driver.c").write_text(r'''
#include "el_observer.c"
#include <assert.h>
int main(void) {
    unsetenv("EL_QUAKE_SOCKET");setenv("EL_QUAKE_OBSERVER_USERID","7",1);
    cl.spectator=1;cls.state=ca_active;cl.servercount=9;
    cl.players[0].userid=7;strcpy(cl.players[0].name,"EL-IGUS");
    strcpy(cl.players[0].userinfo,"wrong-actor");
    assert(!EL_ObserverTargetAllowed(0));
    strcpy(cl.players[0].userinfo,"EL-IGUS");
    assert(EL_ObserverTargetAllowed(0));
    assert(!EL_ObserverTargetAllowed(1));
    cl.players[0].userid=8;EL_ObserverFrame();
    assert(lost && unlocked==1);
    cl.players[0].userid=7;assert(!EL_ObserverTargetAllowed(0));
    EL_ObserverFrame();assert(unlocked==1);
    return 0;
}
''')
    subprocess.run(["gcc", "-std=gnu99", "-Werror", "-I", str(tmp_path), str(tmp_path / "driver.c"), "-o", str(tmp_path / "observer-test")], check=True, capture_output=True, text=True)
    subprocess.run([str(tmp_path / "observer-test")], check=True, capture_output=True, text=True)
