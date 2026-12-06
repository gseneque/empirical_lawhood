/* SPDX-License-Identifier: GPL-2.0-or-later
 * Unix ordinary-player bridge. No behavioural selection is implemented here.
 */
#include "quakedef.h"
#include "el_bridge.h"
#include "el_commands.h"
#include <jansson.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <math.h>
#include <stdlib.h>

extern int MakeChar(int value);

#define EL_SCHEMA "el.quake.client.v1"
#define EL_MAX 262144
#define EL_QUEUE_PACKETS 256
#define EL_QUEUE_BYTES (2 * 1024 * 1024)
struct el_packet { char *data; size_t length; };
static struct el_packet outbound[EL_QUEUE_PACKETS];
static size_t queued_bytes;
static unsigned queue_head, queued;
static int listener = -1, peer = -1, initialized = 0, enabled = 0;
static unsigned long sequence = 0, dropped = 0;
static int world_generation = 0, connection_generation = 0, body_generation = 0;
static double server_time = 0;
static int server_request = 0, server_applied_ms = 0, server_prethink_contacts = 0, last_request = 0;
static char bridge_instance[65], world_instance[33];
struct el_request_receipt { int sequence, requested_ms, requested_impulse, emitted_ms, emitted_contacts, emitted_command, terminal, reannouncement, connection, body; double expiry; char id[65], world[33]; };
static struct el_request_receipt request_receipts[256];
static json_t *pending = NULL;
/* Reserve the packet's original sequence before the ordinary parser runs.
 * Server receipts parsed from that packet must remain after it on the bridge. */
static json_t *observed_packet, *following_records;
static int remaining_ms = 0, consumed_ms = 0, first_command = 0;
static int active_request = 0, active_body = 0;
static double active_expiry = 0;
static char command_text[257];
static double last_state_time = -1;
static int last_state_incoming = -1, last_state_body = -1;
static int last_scene_parse = -1, last_scene_valid = -1;

qbool EL_BridgeActive(void) { return enabled != 0; }

static void EL_ReannounceLatest(void)
{
    struct el_request_receipt *entry = &request_receipts[last_request % 256];
    if (!last_request || entry->sequence != last_request || !entry->terminal ||
        server_request > entry->sequence || strcmp(entry->world, world_instance) ||
        entry->connection != connection_generation) return;
    /* The next actual own-context packet can restate this finite disposition.
       No request, command or application timestamp is reconstructed or sent. */
    entry->terminal = 0;
    entry->reannouncement = 1;
}

static void EL_Disconnect(const char *reason, int error, unsigned lost)
{
    Com_Printf("EL bridge closed at sequence %lu: %s (errno %d, queued %u, bytes %zu)\n",
        sequence, reason, error, queued, queued_bytes);
    dropped += lost + queued;
    while (queued) {
        free(outbound[queue_head].data);
        queue_head = (queue_head + 1) % EL_QUEUE_PACKETS;
        --queued;
    }
    queued_bytes = 0;
    if (peer >= 0) close(peer);
    peer = -1;
    if (pending) json_decref(pending);
    pending = NULL;
    remaining_ms = active_request = 0;
    last_state_time = -1;
    last_state_incoming = last_state_body = -1;
    last_scene_parse = last_scene_valid = -1;
}

/* These are the ordinary client's decoded network records, not server queries,
 * rendered visibility, a route graph, or labelled opponents. Keep the current
 * delivery frontier and missing/invalid entity snapshots explicit. */
static json_t *EL_OrdinaryScene(void)
{
    json_t *scene = json_object(), *players = json_array(), *entities = json_array();
    frame_t *frame = &cl.frames[cl.parsecount & UPDATE_MASK];
    packet_entities_t *pack = &cl.frames[cl.validsequence & UPDATE_MASK].packet_entities;
    int i, limit, complete = cl.validsequence > 0 && !cl.frames[cl.validsequence & UPDATE_MASK].invalid;
    for (i = 0; i < MAX_CLIENTS; ++i) {
        player_state_t *state = &frame->playerstate[i];
        if (i == cl.playernum || state->messagenum != cl.parsecount || cl.parsecount <= 0) continue;
        json_array_append_new(players, json_pack("[iffffffiiii]", i,
            (double)state->origin[0], (double)state->origin[1], (double)state->origin[2],
            (double)state->velocity[0], (double)state->velocity[1], (double)state->velocity[2],
            state->modelindex, state->frame, state->skinnum, state->effects));
    }
    limit = CL_RD_Valid() ? CL_RD_SlotLimit() : pack->num_entities;
    if (!CL_RD_Valid() && (limit < 0 || limit > MAX_MVD_PACKET_ENTITIES)) complete = 0;
    if (complete) for (i = 0; i < limit; ++i) {
        entity_state_t projected, *state;
        if (CL_RD_Valid()) {
            const rd_client_entity_t *entity = CL_RD_Entity(i, false);
            if (i <= MAX_CLIENTS || !entity) continue;
            CL_RD_ToLegacy(&entity->state, &projected);
            state = &projected;
        } else state = &pack->entities[i];
        /* A finite projection must never silently imply an absent entity. The
         * complete ordinary packet stream remains a separate received record. */
        if (json_array_size(entities) >= 1024) { complete = 0; break; }
        json_array_append_new(entities, json_pack("[iffffffiiii]", state->number,
            (double)state->origin[0], (double)state->origin[1], (double)state->origin[2],
            (double)state->angles[0], (double)state->angles[1], (double)state->angles[2],
            state->modelindex, state->frame, state->skinnum, state->effects));
    }
    json_object_set_new(scene, "players", players);
    json_object_set_new(scene, "players_complete", json_boolean(cl.parsecount > 0));
    if (!complete) { json_decref(entities); entities = json_null(); }
    json_object_set_new(scene, "entities", entities);
    json_object_set_new(scene, "entities_complete", json_boolean(complete));
    json_object_set_new(scene, "player_packet", json_integer(cl.parsecount));
    json_object_set_new(scene, "entity_packet", json_integer(cl.validsequence));
    return scene;
}

static json_t *EL_Record(const char *type)
{
    json_t *record = json_object();
    json_object_set_new(record, "schema", json_string(EL_SCHEMA));
    json_object_set_new(record, "type", json_string(type));
    json_object_set_new(record, "sequence", json_integer(++sequence));
    json_object_set_new(record, "bridge_instance", json_string(bridge_instance));
    json_object_set_new(record, "client_time", json_real(Sys_DoubleTime()));
    json_object_set_new(record, "world_instance", world_instance[0] ? json_string(world_instance) : json_null());
    json_object_set_new(record, "world_generation", json_integer(world_generation));
    json_object_set_new(record, "connection_generation", json_integer(connection_generation));
    json_object_set_new(record, "body_generation", json_integer(body_generation));
    json_object_set_new(record, "server_time", world_generation ? json_real(server_time) : json_null());
    return record;
}

/* SOCK_SEQPACKET preserves one entire record or reports a failed send. A
 * scheduler stall must not block the game loop or discard an ordered prefix. */
static int EL_TryPacket(const char *data, size_t length)
{
    ssize_t sent = send(peer, data, length, MSG_DONTWAIT | MSG_NOSIGNAL);
    if (sent == (ssize_t)length) return 1;
    if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return 0;
    return -1;
}

static void EL_Drain(void)
{
    int i;
    for (i = 0; i < 32 && queued; ++i) {
        struct el_packet *packet = &outbound[queue_head];
        int result = EL_TryPacket(packet->data, packet->length);
        if (result < 0) { EL_Disconnect("queued record send failed", errno, 0); return; }
        if (!result) return;
        queued_bytes -= packet->length;
        free(packet->data);
        queue_head = (queue_head + 1) % EL_QUEUE_PACKETS;
        --queued;
    }
}

static void EL_Send(json_t *record)
{
    if (observed_packet) {
        if (json_array_size(following_records) >= EL_QUEUE_PACKETS)
            Sys_Error("EL packet parser exceeded ordered evidence bound");
        json_array_append_new(following_records, record);
        return;
    }
    char *data = json_dumps(record, JSON_COMPACT | JSON_ENCODE_ANY);
    size_t length = data ? strlen(data) : 0;
    if (!data || length > EL_MAX) {
        EL_Disconnect("record encoding or size bound", 0, 1);
    } else if (peer >= 0) {
        int result = queued ? 0 : EL_TryPacket(data, length);
        if (result < 0) EL_Disconnect("record send failed", errno, 1);
        else if (!result) {
            if (queued == EL_QUEUE_PACKETS || queued_bytes + length > EL_QUEUE_BYTES)
                EL_Disconnect("ordered send queue full", 0, 1);
            else {
                struct el_packet *packet = &outbound[(queue_head + queued) % EL_QUEUE_PACKETS];
                packet->data = data;
                packet->length = length;
                ++queued;
                queued_bytes += length;
                data = NULL;
            }
        }
    } else {
        ++dropped;
    }
    free(data);
    json_decref(record);
}

static int EL_Integer(json_t *obj, const char *key, int low, int high);

static void EL_Receipt(json_t *request, const char *status)
{
    json_t *record = EL_Record("receipt");
    json_t *id = json_object_get(request, "request_id");
    if (id) json_object_set(record, "request_id", id);
    if (EL_Integer(request, "request_sequence", 1, 2147483647))
        json_object_set(record, "request_sequence", json_object_get(request, "request_sequence"));
    if (EL_Integer(request, "duration_ms", 0, 250))
        json_object_set(record, "requested_ms", json_object_get(request, "duration_ms"));
    if (EL_Integer(request, "impulse", 0, 255))
        json_object_set(record, "requested_impulse", json_object_get(request, "impulse"));
    if (!strcmp(status, "refused_invalid_or_stale") || !strcmp(status, "refused_busy")) {
        json_object_set_new(record, "status", json_string("refused"));
        json_object_set_new(record, "reason", json_string(status));
        json_object_set_new(record, "terminal", json_true());
        json_object_set_new(record, "client_encoded_ms", json_integer(0));
        json_object_set_new(record, "server_applied_ms", json_integer(0));
        json_object_set_new(record, "server_prethink_contacts", json_integer(0));
        json_object_set_new(record, "control_values_received", json_false());
        json_object_set_new(record, "application_scope", json_string("request refused before client admission"));
    } else {
        json_object_set_new(record, "status", json_string(status));
        json_object_set_new(record, "terminal", json_false());
        json_object_set_new(record, "application_scope", json_string("no terminal application evidence for this request"));
    }
    json_object_set_new(record, "server_last_request_sequence", json_integer(server_request));
    EL_Send(record);
}

static int EL_Integer(json_t *obj, const char *key, int low, int high)
{
    json_t *value = json_object_get(obj, key);
    if (!json_is_integer(value) || json_integer_value(value) < low || json_integer_value(value) > high) return 0;
    return 1;
}

static int EL_ValidRequest(json_t *request)
{
    json_t *angles, *x;
    const char *instance = json_string_value(json_object_get(request, "bridge_instance"));
    const char *world_id = json_string_value(json_object_get(request, "world_instance"));
    const char *id = json_string_value(json_object_get(request, "request_id"));
    const char *schema = json_string_value(json_object_get(request, "schema"));
    const char *text = json_string_value(json_object_get(request, "ordinary_command"));
    double expiry, client_expiry;
    int i;
    if (!world_id || strcmp(world_id, world_instance) || !schema || strcmp(schema, EL_SCHEMA) || !instance || strcmp(instance, bridge_instance) || !id || !*id || strlen(id) > 64) return 0;
    if (!EL_Integer(request, "request_sequence", 1, 2147483647) ||
        !EL_Integer(request, "duration_ms", 0, 250) || !EL_Integer(request, "buttons", 0, 15) ||
        !EL_Integer(request, "impulse", 0, 255) || !EL_Integer(request, "forwardmove", -508, 508) ||
        !EL_Integer(request, "sidemove", -508, 508) || !EL_Integer(request, "upmove", -508, 508)) return 0;
    if (json_integer_value(json_object_get(request, "world_generation")) != world_generation ||
        json_integer_value(json_object_get(request, "connection_generation")) != connection_generation ||
        json_integer_value(json_object_get(request, "body_generation")) != body_generation || !body_generation ||
        cls.state != ca_active || cl.spectator || cls.demoplayback) return 0;
    x = json_object_get(request, "expires_server_time");
    if (!json_is_number(x)) return 0;
    expiry = json_number_value(x);
    x = json_object_get(request, "expires_client_time");
    if (!json_is_number(x)) return 0;
    client_expiry = json_number_value(x);
    if (!isfinite(expiry) || !isfinite(client_expiry) || expiry < server_time || expiry > server_time + 1.0 ||
        client_expiry < Sys_DoubleTime() || client_expiry > Sys_DoubleTime() + 1.0) return 0;
    angles = json_object_get(request, "angles");
    if (!json_is_array(angles) || json_array_size(angles) != 3) return 0;
    for (i = 0; i < 3; i++) {
        x = json_array_get(angles, i);
        if (!json_is_number(x) || !isfinite(json_number_value(x)) || fabs(json_number_value(x)) > 360000) return 0;
    }
    if (text && *text) {
        const char **allowed = EL_COMMANDS;
        int found = 0;
        const char *p;
        if (strlen(text) > 256 || json_integer_value(json_object_get(request, "duration_ms"))) return 0;
        for (p = text; *p; p++) if ((unsigned char)*p < 32 || *p == ';' || *p == '"' || *p == '\\') return 0;
        for (i = 0; allowed[i]; i++) {
            size_t n = strlen(allowed[i]);
            if (!strncmp(text, allowed[i], n) && (!text[n] || text[n] == ' ')) found = 1;
        }
        if (!found) return 0;
    } else if (!json_integer_value(json_object_get(request, "duration_ms"))) return 0;
    return 1;
}

void EL_BridgeFrame(void)
{
    struct sockaddr_un address;
    json_t *record, *request;
    json_error_t error;
    char buffer[8193];
    ssize_t length;
    int i;
    if (!initialized) {
        const char *path = getenv("EL_QUAKE_SOCKET");
        const char *instance = getenv("EL_QUAKE_BRIDGE_ID");
        initialized = 1;
        if (!path || !*path) return;
        enabled = 1;
        if (!instance || !*instance || strlen(instance) > 64 || strlen(path) >= sizeof(address.sun_path)) Sys_Error("Invalid EL bridge configuration");
        for (i = 0; instance[i]; i++) if (!((instance[i] >= 'a' && instance[i] <= 'z') || (instance[i] >= 'A' && instance[i] <= 'Z') || (instance[i] >= '0' && instance[i] <= '9') || strchr("_.:-", instance[i]))) Sys_Error("Invalid EL bridge identity");
        strcpy(bridge_instance, instance);
        memset(&address, 0, sizeof(address));
        address.sun_family = AF_UNIX;
        strcpy(address.sun_path, path);
        listener = socket(AF_UNIX, SOCK_SEQPACKET, 0);
        if (listener < 0 || bind(listener, (struct sockaddr *)&address, sizeof(address)) || chmod(path, 0600) || listen(listener, 1) || fcntl(listener, F_SETFL, O_NONBLOCK)) Sys_Error("EL bridge socket refused; use a fresh private path");
    }
    if (!enabled) return;
    if (peer < 0) {
        peer = accept(listener, NULL, NULL);
        if (peer < 0) return;
        if (fcntl(peer, F_SETFL, O_NONBLOCK) < 0) { EL_Disconnect("peer nonblocking setup failed", errno, 0); return; }
        EL_ReannounceLatest();
        record = EL_Record("hello");
        json_object_set_new(record, "last_request_sequence", json_integer(last_request));
        json_object_set_new(record, "dropped_records", json_integer(dropped));
        json_object_set_new(record, "selection_owner", json_string("external_actor_runtime"));
        json_object_set_new(record, "native_contains_policy", json_false());
        EL_Send(record);
        if (peer >= 0 && cls.state == ca_disconnected) {
            const char *target = getenv("EL_QUAKE_SERVER");
            if (target && *target) {
                for (i = 0; target[i]; i++) if (!strchr("0123456789.:", target[i])) Sys_Error("EL server must be an IPv4 address and port");
                Cbuf_AddText(va("connect %s\n", target));
            }
        }
    }
    EL_Drain();
    /* Four finite input messages per frame bound native-loop work. */
    for (i = 0; i < 4 && peer >= 0; i++) {
        length = recv(peer, buffer, sizeof(buffer), MSG_DONTWAIT);
        if (length < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
        if (length <= 0 || length >= (ssize_t)sizeof(buffer)) {
            EL_Disconnect(length == 0 ? "recorder closed connection" : "request read failed or exceeded bound",
                length < 0 ? errno : 0, 0);
            break;
        }
        request = json_loadb(buffer, length, JSON_REJECT_DUPLICATES, &error);
        if (!json_is_object(request)) { if (request) json_decref(request); EL_Disconnect("invalid request JSON", 0, 0); break; }
        if (EL_Integer(request, "request_sequence", 1, 2147483647) && json_integer_value(json_object_get(request, "request_sequence")) <= last_request) {
            EL_Receipt(request, "unknown_effect_do_not_repeat");
        } else if (!EL_ValidRequest(request)) {
            EL_Receipt(request, "refused_invalid_or_stale");
        } else if (pending) {
            EL_Receipt(request, "refused_busy");
        } else {
            const char *text = json_string_value(json_object_get(request, "ordinary_command"));
            last_request = json_integer_value(json_object_get(request, "request_sequence"));
            {
                struct el_request_receipt *entry = &request_receipts[last_request % 256];
                memset(entry, 0, sizeof(*entry));
                entry->sequence = last_request;
                entry->requested_ms = json_integer_value(json_object_get(request, "duration_ms"));
                entry->requested_impulse = json_integer_value(json_object_get(request, "impulse"));
                entry->expiry = json_number_value(json_object_get(request, "expires_server_time"));
                entry->connection = connection_generation;
                entry->body = body_generation;
                strcpy(entry->world, world_instance);
                strcpy(entry->id, json_string_value(json_object_get(request, "request_id")));
            }
            pending = json_incref(request);
            remaining_ms = json_integer_value(json_object_get(request, "duration_ms"));
            consumed_ms = 0;
            first_command = 1;
            command_text[0] = 0;
            if (text) strcpy(command_text, text);
            EL_Receipt(request, "accepted_by_client");
        }
        json_decref(request);
    }
    if (peer >= 0 && cls.state == ca_active && !cls.demoplayback && !cl.spectator &&
        (cl.time != last_state_time || cls.netchan.incoming_sequence != last_state_incoming || body_generation != last_state_body)) {
        /* CL_Frame is also called while its frame limiter is waiting. Preserve
           actual state frontiers without duplicating that busy-loop cadence. */
        last_state_time = cl.time;
        last_state_incoming = cls.netchan.incoming_sequence;
        last_state_body = body_generation;
        record = EL_Record("observation");
        json_object_set_new(record, "channel", json_string("client_state"));
        json_object_set_new(record, "position", json_pack("[fff]", (double)cl.simorg[0], (double)cl.simorg[1], (double)cl.simorg[2]));
        json_object_set_new(record, "velocity", json_pack("[fff]", (double)cl.simvel[0], (double)cl.simvel[1], (double)cl.simvel[2]));
        json_object_set_new(record, "view_angles", json_pack("[fff]", (double)cl.simangles[0], (double)cl.simangles[1], (double)cl.simangles[2]));
        json_object_set_new(record, "input_view_angles", json_pack("[fff]", (double)cl.viewangles[0], (double)cl.viewangles[1], (double)cl.viewangles[2]));
        json_object_set_new(record, "represented_client_prediction_time", json_real(cl.time));
        json_object_set_new(record, "client_realtime", json_real(cls.realtime));
        json_object_set_new(record, "position_semantics", json_string("client_prediction_quake_units"));
        json_object_set_new(record, "command_msec", json_integer(cl.frames[(cls.netchan.outgoing_sequence - 1) & UPDATE_MASK].cmd.msec));
        json_object_set_new(record, "health", json_integer(cl.stats[STAT_HEALTH]));
        json_object_set_new(record, "armor", json_integer(cl.stats[STAT_ARMOR]));
        json_object_set_new(record, "ammo", json_integer(cl.stats[STAT_AMMO]));
        json_object_set_new(record, "ordinary_stats", json_pack("{s:i,s:i,s:i,s:i,s:i,s:i,s:i,s:i}",
            "active_weapon", cl.stats[STAT_ACTIVEWEAPON], "inventory_bits", cl.stats[STAT_ITEMS],
            "shells", cl.stats[STAT_SHELLS], "nails", cl.stats[STAT_NAILS],
            "rockets", cl.stats[STAT_ROCKETS], "cells", cl.stats[STAT_CELLS],
            "weapon_model", cl.stats[STAT_WEAPON], "weapon_frame", cl.frames[cl.validsequence & UPDATE_MASK].playerstate[cl.playernum].weaponframe));
        if (last_scene_parse != cl.parsecount || last_scene_valid != cl.validsequence) {
            json_object_set_new(record, "ordinary_scene", EL_OrdinaryScene());
            last_scene_parse = cl.parsecount;
            last_scene_valid = cl.validsequence;
        }
        json_object_set_new(record, "incoming_sequence", json_integer(cls.netchan.incoming_sequence));
        json_object_set_new(record, "incoming_acknowledged", json_integer(cls.netchan.incoming_acknowledged));
        json_object_set_new(record, "outgoing_sequence", json_integer(cls.netchan.outgoing_sequence));
        json_object_set_new(record, "server_last_request_sequence", json_integer(server_request));
        json_object_set_new(record, "server_applied_ms", json_integer(server_applied_ms));
        EL_Send(record);
    }
}

void EL_BridgePacket(const byte *data, int length)
{
    static const char hex[] = "0123456789abcdef";
    json_t *record;
    char *encoded;
    int i;
    EL_BridgePacketEnd();
    if (!enabled || peer < 0 || cls.demoplayback || cl.spectator) return;
    if (length < 0 || length > 65535) { EL_Disconnect("ordinary packet size bound", 0, 1); return; }
    encoded = malloc(length * 2 + 1);
    if (!encoded) { EL_Disconnect("ordinary packet allocation failed", 0, 1); return; }
    for (i = 0; i < length; i++) { encoded[2*i] = hex[data[i] >> 4]; encoded[2*i+1] = hex[data[i] & 15]; }
    encoded[length * 2] = 0;
    record = EL_Record("observation");
    json_object_set_new(record, "channel", json_string("ordinary_server_packet"));
    json_object_set_new(record, "packet_hex", json_string(encoded));
    json_object_set_new(record, "native_occurrence", json_null());
    json_object_set_new(record, "incoming_sequence", json_integer(cls.netchan.incoming_sequence));
    json_object_set_new(record, "incoming_acknowledged", json_integer(cls.netchan.incoming_acknowledged));
    free(encoded);
    if (getenv("EL_QUAKE_PUBLIC_MARKS")) {
        observed_packet = record;
        following_records = json_array();
        json_object_set_new(record, "public_marks", json_array());
        if (cls.state == ca_active && cl.playernum >= 0 && cl.playernum < MAX_CLIENTS) {
            json_object_set_new(record, "ordinary_own_slot", json_integer(cl.playernum));
            json_object_set_new(record, "ordinary_own_userid", json_integer(cl.players[cl.playernum].userid));
            json_object_set_new(record, "ordinary_own_name", json_string(cl.players[cl.playernum].name));
        }
    } else EL_Send(record);
}

void EL_BridgePrint(int level, const char *line, int end)
{
    const char *separator;
    size_t name_length;
    if (!observed_packet || level != PRINT_CHAT || !(separator = strstr(line, ": "))) return;
    name_length = (size_t)(separator - line);
    if (name_length != 4 || (strncmp(line, "EL-A", 4) && strncmp(line, "EL-B", 4))) return;
    if (strcmp(separator + 2, "x\n") && strcmp(separator + 2, "q\n")) return;
    /* offset is relative to the exact ordinary datagram, including its header */
    if (end < 3 || end > net_message.cursize || net_message.data[end-3] != separator[2]) return;
    json_array_append_new(json_object_get(observed_packet, "public_marks"),
        json_pack("{s:s#,s:i}", "sender", line, (int)name_length, "offset", end - 3));
}

void EL_BridgePacketEnd(void)
{
    json_t *record = observed_packet, *following = following_records, *item;
    size_t i;
    if (!record) return;
    observed_packet = following_records = NULL;
    EL_Send(record);
    json_array_foreach(following, i, item) EL_Send(json_incref(item));
    json_decref(following);
}

qbool EL_BridgeServerText(const char *text)
{
    int world, connection, body, request, applied, command, contacts, received_impulse, i;
    double time, first_contact, last_contact, first_integration, last_integration;
    char world_id[33];
    if (strncmp(text, "//el_native ", 12)) return false;
    if (sscanf(text + 12, "%32s %d %d %d %lf %d %d %d %d %lf %lf %lf %lf %d", world_id, &world, &connection, &body, &time, &request, &applied, &command, &contacts,
        &first_contact, &last_contact, &first_integration, &last_integration, &received_impulse) == 14) {
        if (world_instance[0] && strcmp(world_instance, world_id) && pending) {
            json_t *old = pending;
            pending = NULL;
            EL_Receipt(old, "world_continuity_ended");
            json_decref(old);
        }
        strcpy(world_instance, world_id);
        world_generation = world;
        connection_generation = connection;
        body_generation = body;
        server_time = time;
        server_request = request;
        server_applied_ms = applied;
        server_prethink_contacts = contacts;
        for (i = 0; enabled && peer >= 0 && i < 256; i++) {
            struct el_request_receipt *entry = &request_receipts[i];
            int native_ms, native_contacts, dispatched, expired, terminal;
            const char *status;
            json_t *record;
            if (!entry->sequence || entry->terminal || strcmp(entry->world, world_instance) || entry->connection != connection_generation) continue;
            if (request > entry->sequence) continue; /* A superseded native receipt stays unresolved. */
            native_ms = request == entry->sequence ? applied : 0;
            native_contacts = request == entry->sequence ? contacts : 0;
            dispatched = command == entry->sequence;
            expired = time > entry->expiry;
            terminal = dispatched || (entry->requested_ms > 0 && native_ms >= entry->requested_ms) || expired;
            if (!terminal && native_ms <= entry->emitted_ms && native_contacts <= entry->emitted_contacts && !dispatched) continue;
            status = dispatched || (entry->requested_ms > 0 && native_ms >= entry->requested_ms) ? "applied" : ((native_ms || native_contacts) ? "partially_applied" : "not_applied");
            record = EL_Record("receipt");
            json_object_set_new(record, "request_id", json_string(entry->id));
            json_object_set_new(record, "request_sequence", json_integer(entry->sequence));
            json_object_set_new(record, "status", json_string(status));
            json_object_set_new(record, "terminal", json_boolean(terminal));
            json_object_set_new(record, "server_applied_ms", json_integer(native_ms));
            json_object_set_new(record, "server_prethink_contacts", json_integer(native_contacts));
            json_object_set_new(record, "first_contact_server_time", native_contacts ? json_real(first_contact) : json_null());
            json_object_set_new(record, "last_contact_server_time", native_contacts ? json_real(last_contact) : json_null());
            json_object_set_new(record, "first_integration_server_time", native_ms ? json_real(first_integration) : json_null());
            json_object_set_new(record, "last_integration_server_time", native_ms ? json_real(last_integration) : json_null());
            json_object_set_new(record, "application_clock_semantics", json_string("server simulation clock at command dispatch; not client prediction time or a reconstructed continuous interval"));
            json_object_set_new(record, "requested_ms", json_integer(entry->requested_ms));
            json_object_set_new(record, "requested_impulse", json_integer(entry->requested_impulse));
            json_object_set_new(record, "server_received_impulse", json_integer(request == entry->sequence ? received_impulse : 0));
            json_object_set_new(record, "control_values_received", json_boolean(native_ms > 0 && entry->requested_impulse == (request == entry->sequence ? received_impulse : 0)));
            json_object_set_new(record, "reannouncement", json_boolean(entry->reannouncement));
            json_object_set_new(record, "effect_replayed", json_false());
            json_object_set_new(record, "request_body_generation", json_integer(entry->body));
            json_object_set_new(record, "request_connection_generation", json_integer(entry->connection));
            json_object_set_new(record, "request_world_instance", json_string(entry->world));
            json_object_set_new(record, "ordinary_command_dispatched", json_boolean(dispatched));
            json_object_set_new(record, "application_scope", json_string(terminal ? "native finite-contact disposition; consequence remains separate" : "native integration prefix; consequence remains separate"));
            entry->emitted_ms = native_ms;
            entry->emitted_contacts = native_contacts;
            entry->emitted_command = dispatched;
            entry->terminal = terminal;
            EL_Send(record);
        }
    }
    return true;
}

void EL_BridgeMove(usercmd_t *command)
{
    int i, duration = command->msec;
    if (!enabled) return;
    command->forwardmove = command->sidemove = command->upmove = 0;
    command->buttons = command->impulse = 0;
#ifdef MVD_PEXT1_WEAPONPREDICTION
    command->impulse_pred = 0;
#endif
    active_request = 0;
    if (!pending) return;
    if (!EL_ValidRequest(pending)) {
        json_t *old = pending;
        pending = NULL;
        EL_Receipt(old, "expired_or_generation_changed");
        json_decref(old);
        return;
    }
    active_request = json_integer_value(json_object_get(pending, "request_sequence"));
    active_body = body_generation;
    active_expiry = json_number_value(json_object_get(pending, "expires_server_time"));
    if (*command_text) return;
    if (duration > remaining_ms) {
        json_t *old = pending;
        pending = NULL;
        active_request = 0;
        EL_Receipt(old, "client_quantized_remainder_unapplied");
        json_decref(old);
        return;
    }
    if (duration <= 0) return;
    /* Preserve the entire native frame time, including neutral remainder. */
    command->forwardmove = MakeChar(json_integer_value(json_object_get(pending, "forwardmove")));
    command->sidemove = MakeChar(json_integer_value(json_object_get(pending, "sidemove")));
    command->upmove = MakeChar(json_integer_value(json_object_get(pending, "upmove")));
    command->buttons = json_integer_value(json_object_get(pending, "buttons"));
    if (first_command) command->impulse = json_integer_value(json_object_get(pending, "impulse"));
#ifdef MVD_PEXT1_WEAPONPREDICTION
    command->impulse_pred = command->impulse;
#endif
    for (i = 0; i < 3; i++) {
        double angle = json_number_value(json_array_get(json_object_get(pending, "angles"), i));
        /* A wire angle and its signed representative describe the same pitch.
         * Compare with the native signed stops before quantizing the command. */
        if (i == PITCH) angle = bound(cl.minpitch, remainder(angle, 360.0), cl.maxpitch);
        command->angles[i] = (Q_rint(angle * 65536.0 / 360.0) & 65535) * (360.0 / 65536.0);
        cl.viewangles[i] = i == PITCH ? remainder(command->angles[i], 360.0) : command->angles[i];
    }
    first_command = 0;
    remaining_ms -= duration;
    consumed_ms += duration;
}

void EL_BridgeHeader(sizebuf_t *message)
{
    char header[256];
    if (!enabled || !pending || !active_request) return;
    snprintf(header, sizeof(header), "el_guard %s %d %d %d %.17g %d %d %d", world_instance, world_generation,
             connection_generation, active_body, active_expiry, active_request, cls.netchan.outgoing_sequence, (int)json_integer_value(json_object_get(pending, "duration_ms")));
    MSG_WriteByte(message, clc_stringcmd);
    MSG_WriteString(message, header);
    if (*command_text) {
        MSG_WriteByte(message, clc_stringcmd);
        MSG_WriteString(message, command_text);
        command_text[0] = 0;
    }
    if (remaining_ms <= 0) {
        json_t *old = pending;
        pending = NULL;
        EL_Receipt(old, "encoded_for_transport_application_unconfirmed");
        json_decref(old);
    }
}
