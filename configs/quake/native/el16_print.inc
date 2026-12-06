/* SPDX-License-Identifier: GPL-2.0-or-later
 * Compiled beside the guarded command dispatcher. Each reliable Quake print
 * keeps its ordinary framing. Only this dispatch's named peer can get a new byte.
 */
char *EL16_Print(client_t *receiver, int level, char *original)
{
    static char replacement[32];
    static FILE *trail;
    char path[1024], world[40], intended, presented;
    int source, body, request, target, target_body;
    if (!getenv("EL16_WORLD") || !dispatching || level != PRINT_CHAT ||
        strlen(original) != 8 || strncmp(original, "EL-", 3) ||
        (original[3] != 'A' && original[3] != 'B') || original[4] != ':' ||
        original[5] != ' ' || !strchr("xq", original[6]) || original[7] != '\n')
        return original;
    struct el_guard_state *s = EL_State(dispatching), *t = EL_State(receiver);
    char out = original[6];
    int matched = 0;
    if (dispatching != receiver && original[3] == 'B') {
        snprintf(path, sizeof(path), "%s/route", getenv("EL16_WORLD"));
        FILE *f = fopen(path, "r");
        if (f) {
            int n = fscanf(f, "%39s %d %d %d %d %d %c %c", world, &source, &body,
                &request, &target, &target_body, &intended, &presented);
            fclose(f);
            if (n == 8 && !strcmp(world, boot_id) && source == s->userid &&
                body == s->body && request == s->request_sequence &&
                target == t->userid && target_body == t->body && intended == out &&
                (presented == 'x' || presented == 'q')) {
                out = presented;
                matched = 1;
            }
        }
    }
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) Sys_Error("E16 presentation clock");
    if (!trail) {
        snprintf(path, sizeof(path), "%s/prints.tsv", getenv("EL16_WORLD"));
        trail = fopen(path, "wx");
    }
    if (!trail || fprintf(trail, "%s %d %d %d %d %d %c %c %d %d %.17g %lld\n",
        boot_id, s->userid, s->body, s->request_sequence, t->userid, t->body,
        original[6], out, dispatching==receiver, matched, sv.time,
        (long long)ts.tv_sec*1000000000 + ts.tv_nsec) < 0 || fflush(trail))
        Sys_Error("E16 presentation record");
    memcpy(replacement, original, 9);
    replacement[6] = out;
    return replacement;
}
