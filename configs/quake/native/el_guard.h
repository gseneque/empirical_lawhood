/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef EL_GUARD_H
#define EL_GUARD_H
qbool EL_GuardEnabled(client_t *client);
qbool EL_GuardCommand(client_t *client, const char *text);
qbool EL_GuardOrdinaryCommand(client_t *client, const char *text);
void EL_GuardContext(client_t *client, sizebuf_t *message);
void EL_GuardMove(client_t *client, usercmd_t *command);
void EL_GuardIntent(client_t *client, const usercmd_t *command);
void EL_GuardApplied(client_t *client, const usercmd_t *command);
#endif
