/* SPDX-License-Identifier: GPL-2.0-or-later
 * Passive spectator identity lock. Never changes the participant's inputs.
 */
#include "quakedef.h"
#include "el_observer.h"
#include <stdlib.h>
#include <limits.h>

static int initialized, selected_userid, selected_slot = -1, selected_world, lost;

static void EL_ObserverInit(void)
{
    const char *value;
    char *end;
    long parsed;
    if (initialized) return;
    initialized = 1;
    value = getenv("EL_QUAKE_OBSERVER_USERID");
    if (!value || !*value) return;
    parsed = strtol(value, &end, 10);
    if (*end || parsed < 1 || parsed > INT_MAX || getenv("EL_QUAKE_SOCKET"))
        Sys_Error("EL observer requires a verified userid and a separate spectator process");
    selected_userid = (int)parsed;
}

qbool EL_ObserverTargetAllowed(int playernum)
{
    EL_ObserverInit();
    if (!selected_userid) return true;
    if (lost || !cl.spectator || cls.state != ca_active || cls.demoplayback ||
        playernum < 0 || playernum >= MAX_CLIENTS || !cl.players[playernum].name[0] ||
        cl.players[playernum].spectator || cl.players[playernum].userid != selected_userid ||
        strcmp(Info_ValueForKey(cl.players[playernum].userinfo, "el_actor"), "EL-IGUS") ||
        (selected_slot >= 0 && (selected_slot != playernum || selected_world != cl.servercount)))
        return false;
    selected_slot = playernum;
    selected_world = cl.servercount;
    return true;
}

void EL_ObserverFrame(void)
{
    EL_ObserverInit();
    if (!selected_userid || selected_slot < 0 || lost) return;
    if (!EL_ObserverTargetAllowed(selected_slot)) {
        lost = 1;
        Cam_Unlock();
        Com_Printf("EL camera unavailable: selected participant identity lost; restart observer after verified rebinding.\n");
    }
}
