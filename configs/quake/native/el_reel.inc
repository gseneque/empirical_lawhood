// SPDX-License-Identifier: GPL-2.0-or-later
// Included only in the separately built offline playback client.
extern void EL_ReelGuard(FILE *trace);

static void EL_ReelFrame(void)
{
    static FILE *trace;
    static int phase, shown, frames, slot;
    static double start, origin;
    const char *label = getenv("EL_REEL_PLAYER");
    char command[80];
    if (!label || !cls.mvdplayback || cls.state != ca_active)
        return;
    if (phase == 0) {
        slot = atoi(getenv("EL_REEL_SLOT"));
        frames = atoi(getenv("EL_REEL_FRAMES"));
        origin = atof(getenv("EL_REEL_ORIGIN"));
        start = atof(getenv("EL_REEL_START")) + origin;
        if (slot < 0 || slot >= MAX_CLIENTS || frames < 1)
            Sys_Error("Invalid offline capture selection");
        trace = fopen(getenv("EL_REEL_TRACE"), "w");
        if (!trace)
            Sys_Error("Cannot open capture trace");
        if (start - 1.5 > cls.demotime)
            CL_Demo_Jump(start - 1.5 - demostarttime, 0, DST_SEEKING_NORMAL);
        phase = 1;
        return;
    }
    if (cls.demoseeking)
        return;
    key_dest = key_game;
    if (!strcmp(cl.players[slot].name, label) &&
        (!cl.autocam || cl.spec_track != slot || !cl.spec_locked)) {
        cl.autocam = CAM_TRACK;
        Cam_Lock(slot);
        cl.ideal_track = slot;
        cl.spec_locked = true;
    }
    if (phase == 1 && cls.demotime >= start - 0.030 && cl.spec_locked &&
        cl.spec_track == slot && !strcmp(cl.players[slot].name, label)) {
        snprintf(command, sizeof(command), "demo_capture start %.6f", (frames + 3) / 30.0);
        Cmd_ExecuteString(command);
        phase = 2;
        return;
    }
    if (phase == 2 && Movie_IsCapturing()) {
        if (strcmp(cl.players[slot].name, label) || !cl.spec_locked ||
            cl.autocam != CAM_TRACK || cl.spec_track != slot || cl.viewplayernum != slot)
            Sys_Error("Selected playback camera lost");
        fprintf(trace, "%d\t%.17g\t%d\t%d\t%s\t", shown, cls.demotime - origin,
                slot, cl.players[slot].userid, cl.worldmodel ? cl.worldmodel->name : "");
        EL_ReelGuard(trace);
        if (++shown == frames) {
            Cmd_ExecuteString("demo_capture stop");
            fclose(trace);
            Cbuf_AddTextEx(&cbuf_main, "quit\n");
            phase = 3;
        }
    }
}
