/* SPDX-License-Identifier: GPL-2.0-or-later
 * Native KTX gallery apparatus. The mechanism has no access to public marks.
 * Tick fields are fixed-width little-endian on the commissioned x86-64 host.
 */
#include "g_local.h"

enum { LIVE, PLAYBACK, HOLD };
enum { HISTORY = 2048, DONOR_MAX = 8192 };
typedef struct {
    int32_t player, ground, pointer, brush, body, onground;
    float angles[2], position[3], bearing[3], tip[3];
    float delayed, target, height, previous_speed, command_speed;
    float player_velocity[3];
    uint32_t obstruction, obstruction_count;
} lane_record;
typedef struct {
    uint32_t tick, instruction, mode, author_lane;
    double time, arrival;
    lane_record lane[2];
} gallery_record;
_Static_assert(sizeof(gallery_record) == 248, "gallery record layout");

static gedict_t *floor_ed[2], *tip_ed[2];
static vec3_t pivot[2], previous_u[2];
static float history[HISTORY][2], times[HISTORY], playback_t[DONOR_MAX], playback_d[DONOR_MAX];
static unsigned nframe, latest, oldest, mode, instruction, count, cursor;
static int author_lane;
static float start, base, held, flushed, previous_target[2];
static float previous_height[2], previous_time;
static uint32_t obstruction[2], obstruction_count[2];
static char command_path[1024];
static FILE *ticks;

static void gallery_blocked(void)
{
    int i = self == floor_ed[1];
    obstruction[i] = NUM_FOR_EDICT(other);
    obstruction_count[i]++;
}

void SP_el_pointer(void)
{
    trap_precache_model("progs/s_light.spr");
    setmodel(self, "progs/s_light.spr");
    self->s.v.movetype = MOVETYPE_NONE;
    self->s.v.solid = SOLID_NOT;
    setorigin(self, PASSVEC3(self->s.v.origin));
}

static int side(void)
{
    const char *s = getenv("EL_GALLERY_AUTHOR_LANE");
    if (!s || (strcmp(s,"0") && strcmp(s,"1"))) G_Error("invalid gallery side");
    return s[0]-'0';
}

gedict_t *EL_GallerySpawn(gedict_t *player, gedict_t *otherwise)
{
    if (!streq(mapname, "elgallery")) return otherwise;
    int lane = streq(player->netname, "EL-B") ? 1-side() : side();
    gedict_t *spot = find(world, FOFS(targetname), lane ? "el_spawn1" : "el_spawn0");
    /* KTX drops deathmatch starts to the neutral brush during map loading.
     * Spawn above the entire later travel so a player never starts embedded. */
    if (spot) setorigin(spot, lane ? 128 : -128, 0, 80);
    return spot ? spot : otherwise;
}

static void initialize_gallery(void)
{
    const char *dir = getenv("EL_GALLERY_PRIVATE");
    char path[1024];
    author_lane = side();
    if (!dir || snprintf(path,sizeof(path),"%s/ticks.bin",dir) >= (int)sizeof(path) ||
        snprintf(command_path,sizeof(command_path),"%s/drive",dir) >= (int)sizeof(command_path))
        G_Error("invalid gallery storage");
    ticks = fopen(path,"wbx");
    if (!ticks) G_Error("gallery tick stream already exists or cannot be created");
    snprintf(path,sizeof(path),"%s/tick-format",dir);
    FILE *format = fopen(path,"wx");
    if (!format || fprintf(format,"gallery-le-248-v1\n")<0 || fclose(format))
        G_Error("cannot bind gallery tick layout");
    /* The compiled clip hull separates living players. This invisible solid
     * also intercepts point traces and projectiles without splitting the PVS. */
    gedict_t *divider = spawn();
    divider->s.v.movetype = MOVETYPE_NONE;
    divider->s.v.solid = SOLID_BBOX;
    setsize(divider,-4,-128,-80,4,128,208);
    setorigin(divider,0,0,0);
    for (int i=0;i<2;i++) {
        floor_ed[i] = find(world, FOFS(targetname), i ? "el_floor1" : "el_floor0");
        tip_ed[i] = find(world, FOFS(targetname), i ? "el_tip1" : "el_tip0");
        if (!floor_ed[i] || !tip_ed[i]) G_Error("incomplete gallery");
        floor_ed[i]->blocked=(func_t)gallery_blocked;
        VectorCopy(tip_ed[i]->s.v.origin,pivot[i]);
        previous_u[i][0] = i ? -1 : 1;
    }
}

static void release_drive(float now)
{
    mode = LIVE;
    flushed = now;
    held = floor_ed[author_lane]->s.v.origin[2];
}

static void update_drive(float now)
{
    FILE *f = fopen(command_path,"r");
    unsigned seq, requested, points;
    if (f) {
        if (fscanf(f,"%u %u %u",&seq,&requested,&points)!=3) G_Error("invalid gallery instruction");
        if (seq>instruction) {
            if (seq!=instruction+1 || requested>HOLD || points>DONOR_MAX ||
                ((requested==PLAYBACK) != (points>=2))) G_Error("invalid gallery drive sequence");
            for (unsigned j=0;j<points;j++) {
                if (fscanf(f,"%f %f",&playback_t[j],&playback_d[j])!=2 ||
                    !isfinite(playback_t[j]) || !isfinite(playback_d[j]) ||
                    (j && playback_t[j]<=playback_t[j-1])) G_Error("invalid gallery donor");
            }
            if (points && (playback_t[0]!=0 || playback_d[0]!=0 || playback_t[points-1]<8))
                G_Error("incomplete gallery donor");
            instruction=seq; mode=requested; count=points; cursor=0; start=now;
            held=floor_ed[author_lane]->s.v.origin[2];
            base=previous_target[author_lane];
            if (requested==LIVE) release_drive(now);
        }
        fclose(f);
    }
    if ((mode==PLAYBACK && now-start>=8) || (mode==HOLD && now-start>=120))
        release_drive(now);
}

void EL_GalleryFrame(void)
{
    if (!streq(mapname,"elgallery") || framecount < 3) return;
    if (!ticks) initialize_gallery();
    float now=g_globalvars.time, dt=g_globalvars.frametime;
    if (!(dt>0)) return;
    update_drive(now);
    gallery_record r={0};
    struct timespec clock;
    clock_gettime(CLOCK_MONOTONIC,&clock);
    r.tick=++nframe; r.instruction=instruction; r.mode=mode; r.author_lane=author_lane;
    r.time=now; r.arrival=clock.tv_sec+clock.tv_nsec*1e-9;
    latest=(latest+1)%HISTORY;
    times[latest]=now;
    if (nframe==1) oldest=latest;
    if (latest==oldest && nframe>1) G_Error("gallery delay buffer exhausted");
    for (int i=0;i<2;i++) {
        lane_record *v=&r.lane[i];
        gedict_t *p=world;
        while ((p=find_plr(p))) if (streq(p->netname, i==author_lane ? "EL-A" : "EL-B")) break;
        v->pointer=NUM_FOR_EDICT(tip_ed[i]); v->brush=NUM_FOR_EDICT(floor_ed[i]);
        for (int k=0;k<3;k++) v->tip[k]=pivot[i][k]+32*previous_u[i][k];
        setorigin(tip_ed[i],PASSVEC3(v->tip));
        if (p) {
            v->player=NUM_FOR_EDICT(p); v->body=(int)p->el_body_generation*2+(p->s.v.health<=0);
            v->ground=NUM_FOR_EDICT(PROG_TO_EDICT(p->s.v.groundentity));
            v->onground=!!((int)p->s.v.flags & FL_ONGROUND);
            VectorCopy(p->s.v.origin,v->position);
            VectorCopy(p->s.v.velocity,v->player_velocity);
            v->angles[0]=p->s.v.v_angle[0]; v->angles[1]=p->s.v.v_angle[1];
            double pitch=v->angles[0]*0.017453292519943295, yaw=v->angles[1]*0.017453292519943295;
            previous_u[i][0]=cos(pitch)*cos(yaw);
            previous_u[i][1]=cos(pitch)*sin(yaw);
            previous_u[i][2]=-sin(pitch);
        }
        VectorCopy(previous_u[i],v->bearing);
        history[latest][1-i]=(float)(48/sqrt(3.0)*((i?-1:1)*(v->bearing[0]+v->bearing[1])+v->bearing[2]));
    }
    while (oldest!=latest && times[(oldest+1)%HISTORY]<=now-.75f) oldest=(oldest+1)%HISTORY;
    for (int i=0;i<2;i++) {
        lane_record *v=&r.lane[i];
        v->delayed=times[oldest]<=now-.75f ? history[oldest][i] : 0;
        v->target=v->delayed;
        if (i==author_lane) {
            if (mode==HOLD || (flushed>0 && now-flushed<.75f)) v->target=held;
            if (mode==PLAYBACK) {
                while (cursor+1<count && playback_t[cursor+1]<=now-start) cursor++;
                v->target=fmax(-48,fmin(48,base+playback_d[cursor]));
            }
        }
        v->height=floor_ed[i]->s.v.origin[2];
        v->previous_speed=previous_time>0 && now>previous_time ? (v->height-previous_height[i])/(now-previous_time) : 0;
        v->obstruction=obstruction[i]; v->obstruction_count=obstruction_count[i];
        v->command_speed=fmax(-96,fmin(96,(v->target-v->height)/dt));
        floor_ed[i]->s.v.velocity[2]=v->command_speed;
        /* MVDSV integrates a pusher only up to its next local think. A static
         * func_wall otherwise retains a zero-length interval at every frame. */
        floor_ed[i]->s.v.nextthink=floor_ed[i]->s.v.ltime+1;
        previous_target[i]=v->target;
        previous_height[i]=v->height;
    }
    previous_time=now;
    if (fwrite(&r,sizeof(r),1,ticks)!=1 || fflush(ticks)) G_Error("gallery tick write failed");
}
