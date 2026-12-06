/* SPDX-License-Identifier: GPL-2.0-or-later
 * Ordinary-player temporal guard. No bot commands, geometry or policy.
 */
#include "qwsvdef.h"
#include "el_guard.h"
#include "el_commands.h"
#include <math.h>
#include <stdio.h>

struct el_guard_state {
    int userid, world, body, command_sequence, request_sequence;
    int applied_ms, prethink_contacts, received_impulse, last_request, last_applied, last_command_request, admitted_body, budget_ms, impulse_used;
    double expires;
    double first_contact_time, last_contact_time, first_integration_time, last_integration_time;
    qbool enabled_command;
};
static struct el_guard_state states[MAX_CLIENTS];
static char boot_id[33];
static void EL_BootIdentity(void)
{
    FILE *source;
    unsigned char bytes[16];
    const char *hex = "0123456789abcdef";
    int i;
    if (boot_id[0]) return;
    source = fopen("/dev/urandom", "rb");
    if (!source || fread(bytes, 1, sizeof(bytes), source) != sizeof(bytes)) Sys_Error("EL world identity unavailable");
    fclose(source);
    for (i = 0; i < 16; i++) { boot_id[2*i] = hex[bytes[i] >> 4]; boot_id[2*i+1] = hex[bytes[i] & 15]; }
    boot_id[32] = 0;
}

qbool EL_GuardEnabled(client_t *client)
{
    return Info_Get(&client->_userinfo_ctx_, "el_actor")[0] != 0;
}

static struct el_guard_state *EL_State(client_t *client)
{
    struct el_guard_state *state = &states[client - svs.clients];
    eval_t *body = PR_GetEdictFieldValue(client->edict, "el_body_generation");
    int generation = body ? ((int)body->_float * 2 + (client->edict->v->health <= 0)) : 0;
    if (state->userid != client->userid || state->world != svs.spawncount) {
        memset(state, 0, sizeof(*state));
        state->userid = client->userid;
        state->world = svs.spawncount;
    }
    state->body = generation;
    return state;
}

qbool EL_GuardCommand(client_t *client, const char *text)
{
    struct el_guard_state *state;
    int world, userid, body, request, sequence, budget;
    double expiry;
    char world_id[33];
    if (strncmp(text, "el_guard ", 9)) return false;
    if (!EL_GuardEnabled(client)) return true;
    EL_BootIdentity();
    state = EL_State(client);
    state->enabled_command = false;
    if (sscanf(text + 9, "%32s %d %d %d %lf %d %d %d", world_id, &world, &userid, &body, &expiry, &request, &sequence, &budget) != 8) return true;
    if (strcmp(world_id, boot_id) || world != state->world || userid != state->userid || body != state->body || !body ||
        !isfinite(expiry) || expiry < sv.time || expiry > sv.time + 1.0 || request < state->last_request ||
        sequence != client->netchan.incoming_sequence || request < 1 || budget < 0 || budget > 250 ||
        (request == state->last_request && (budget != state->budget_ms || expiry != state->expires || body != state->admitted_body))) return true;
    if (request > state->last_request) {
        state->last_request = request;
        state->applied_ms = 0;
        state->prethink_contacts = 0;
        state->received_impulse = 0;
        state->first_contact_time = state->last_contact_time = -1;
        state->first_integration_time = state->last_integration_time = -1;
        state->budget_ms = budget;
        state->impulse_used = 0;
    }
    state->request_sequence = request;
    state->admitted_body = body;
    state->command_sequence = sequence;
    state->expires = expiry;
    state->enabled_command = true;
    return true;
}

void EL_GuardContext(client_t *client, sizebuf_t *message)
{
    struct el_guard_state *state;
    char text[512];
    if (!EL_GuardEnabled(client)) return;
    EL_BootIdentity();
    state = EL_State(client);
    snprintf(text, sizeof(text), "//el_native %s %d %d %d %.17g %d %d %d %d %.17g %.17g %.17g %.17g %d\n", boot_id, state->world, state->userid,
             state->body, sv.time, state->last_request, state->applied_ms, state->last_command_request, state->prethink_contacts,
             state->first_contact_time, state->last_contact_time, state->first_integration_time, state->last_integration_time, state->received_impulse);
    MSG_WriteByte(message, svc_stufftext);
    MSG_WriteString(message, text);
}

void EL_GuardMove(client_t *client, usercmd_t *command)
{
    struct el_guard_state *state;
    if (!EL_GuardEnabled(client)) return;
    state = EL_State(client);
    if (!state->enabled_command || state->command_sequence != client->netchan.incoming_sequence ||
        state->body == 0 || state->body != state->admitted_body || sv.time > state->expires ||
        command->msec > state->budget_ms - state->applied_ms) {
        command->forwardmove = command->sidemove = command->upmove = 0;
        command->buttons = command->impulse = 0;
        VectorCopy(client->edict->v->v_angle, command->angles);
        client->edict->v->button0 = client->edict->v->button1 = client->edict->v->button2 = 0;
        client->edict->v->impulse = 0;
        state->enabled_command = false;
    } else if (state->impulse_used) {
        command->impulse = 0;
    }
}

void EL_GuardIntent(client_t *client, const usercmd_t *command)
{
    struct el_guard_state *state;
    if (!EL_GuardEnabled(client)) return;
    state = EL_State(client);
    if (state->enabled_command && state->body == state->admitted_body &&
        state->command_sequence == client->netchan.incoming_sequence && sv.time <= state->expires)
    {
        if (!state->prethink_contacts) state->first_contact_time = sv.time;
        state->last_contact_time = sv.time;
        state->prethink_contacts++;
        if (command->impulse) state->received_impulse = command->impulse;
    }
}

void EL_GuardApplied(client_t *client, const usercmd_t *command)
{
    struct el_guard_state *state;
    if (!EL_GuardEnabled(client)) return;
    state = EL_State(client);
    if (state->enabled_command && state->body == state->admitted_body && state->command_sequence == client->netchan.incoming_sequence && sv.time <= state->expires)
    {
        if (!state->applied_ms && command->msec > 0) state->first_integration_time = sv.time;
        if (command->msec > 0) state->last_integration_time = sv.time;
        state->applied_ms += command->msec;
        if (command->impulse) state->impulse_used = 1;
    }
}

qbool EL_GuardOrdinaryCommand(client_t *client, const char *text)
{
    struct el_guard_state *state;
    const char **allowed = EL_COMMANDS;
    int i;
    if (!EL_GuardEnabled(client)) return true;
    for (i = 0; allowed[i]; i++) {
        size_t n = strlen(allowed[i]);
        if (!strncmp(text, allowed[i], n) && (!text[n] || text[n] == ' ')) {
            state = EL_State(client);
            if (!state->enabled_command || state->body != state->admitted_body || state->command_sequence != client->netchan.incoming_sequence ||
                state->expires < sv.time || state->last_command_request >= state->request_sequence) return false;
            state->last_command_request = state->request_sequence;
            return true;
        }
    }
    /* Protocol negotiation, downloads and userinfo remain native client duties.
       The actor transport never accepts these as ordinary action requests. */
    return true;
}
