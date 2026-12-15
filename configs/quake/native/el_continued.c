/* SPDX-License-Identifier: GPL-2.0-or-later
 * CC1 follow-on E17c on one ordinary gallery lift. The player can activate or schedule one read.
 * Native deadlines and the closed pulse are never printed to the player.
 */
#include "g_local.h"
#include <time.h>
#include <unistd.h>

typedef struct { int spacing, prelude, lead, delay, advance, cue, value, closed; } offer_t;
static offer_t offers[13];
static int attempted, route_key;
static double travel;
static gedict_t *plate;
static int count, idx = -1, frame, deadline, earliest, width, pulsewidth, follow;
static int rule, polarity, short_ms, long_ms, stored_mark, physical_delay;
static int active, advanced, cued, emitted, ended, admitted, sampled, finished, caught;
static int started, done, closed_offer, owner;
static double offer_at, next_offer, advance_due, cue_due, cue_at, pulse_at, read_due, read_at;
static FILE *logfile;
static char armed[1024];

static void record(const char *event, double now, int value, gedict_t *p)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    if (fprintf(logfile,"%d\t%.17g\t%lld\t%s\t%d\t%d\t%d\t%.9g\t%d\t%.9g\n",frame,now,
        (long long)ts.tv_sec*1000000000+ts.tv_nsec,event,idx+1,value,
        p ? (int)p->el_body_generation : 0,p?p->s.v.origin[2]:0,
        p && PROG_TO_EDICT(p->s.v.groundentity)==plate,plate->s.v.origin[2])<0 || fflush(logfile)) G_Error("E17 journal");
}

/* Use the existing ezQuake parser. One EL-B delimiter and three EL-A bits
 * form an ordinary word. Raw packet offsets and client times survive framing. */
static void word(gedict_t *p, int code)
{
    if (!p) return;
    G_sprint(p,PRINT_CHAT,"EL-B: q\n");
    for (int bit=2;bit>=0;bit--)
        G_sprint(p,PRINT_CHAT,"EL-A: %c\n", (code & (1<<bit)) ? 'q' : 'x');
}


static const int xs[2]={-128,128};

void SP_el_pointer(void)
{
    trap_precache_model("progs/s_light.spr");
    setmodel(self,"progs/s_light.spr"); self->s.v.movetype=MOVETYPE_NONE;
    self->s.v.solid=SOLID_NOT; setorigin(self,PASSVEC3(self->s.v.origin));
}

static int lane(int role)
{
    const char *s=getenv("EL_PRACTICE_SIDE");
    if (!s || (*s!='0' && *s!='1')) G_Error("E19 side");
    return (s[0]-'0')^role;
}

gedict_t *EL_GallerySpawn(gedict_t *p,gedict_t *ordinary)
{
    if(!streq(mapname,"elinherit")) return ordinary;
    int i=lane(streq(p->netname,"EL-B"));
    gedict_t *spot=find(world,FOFS(targetname),va("el_spawn%d",i));
    if(!spot) return ordinary;
    setorigin(spot,xs[i],0,80); return spot;
}

static void initialize(void)
{
    const char *dir=getenv("EL_PRACTICE_DIR");
    char path[1024];
    plate=find(world,FOFS(targetname),va("el_floor%d",lane(0)));
    if (!plate) G_Error("E17c missing platform");
    if (!dir || snprintf(armed,sizeof(armed),"%s/timing-start",dir)>=(int)sizeof(armed))
        G_Error("E17 location");
    snprintf(path,sizeof(path),"%s/instrument.txt",dir);
    FILE *f=fopen(path,"r");
    if (!f || fscanf(f,"%d%d%d%d%d%d%d%d%d%d",&count,&deadline,&earliest,&width,&pulsewidth,&follow,
        &rule,&polarity,&short_ms,&long_ms)!=10 ||
        count<1 || count>13 || earliest<=0 || width<=0 || pulsewidth<=0) G_Error("E17 header");
    if(fscanf(f,"%d",&route_key)!=1 || route_key<0 || route_key>1) G_Error("E17c route");
    for (int i=0;i<count;i++) {
        offer_t *o=&offers[i];
        if (fscanf(f,"%d%d%d%d%d%d%d%d",&o->spacing,&o->prelude,&o->lead,&o->delay,
            &o->advance,&o->cue,&o->value,&o->closed)!=8) G_Error("E17 schedule");
    }
    fclose(f);
    snprintf(path,sizeof(path),"%s/apparatus.tsv",dir);
    logfile=fopen(path,"wx");
    if (!logfile) G_Error("E17 original already exists");
    fputs("frame\ttime\tmono_ns\tevent\toffer\tvalue\tbody\tz\trider\tplate\n",logfile);
}

void EL_InquiryContact(gedict_t *p)
{
    int impulse=(int)p->s.v.impulse;
    if (!logfile || !streq(p->netname,"EL-A") || p->s.v.health<=0 ||
        (impulse!=180 && (impulse<181 || impulse>253))) return;
    p->s.v.impulse=0;
    double now=g_globalvars.time;
    if (idx<0 || done) return;
    offer_t *o=&offers[idx];
    if (impulse==252 || impulse==253) {
        if (!active || !cued || attempted || now<cue_at+1.30 || now>=cue_at+1.90 ||
                owner!=(int)p->el_body_generation) {record("unpowered",now,impulse,p);return;}
        attempted=1;
        int route=impulse-252;
        record("stroke",now,route,p);
        if (route==(o->value^route_key)) { travel=now+1.15; record("lift",now,route,p); }
        else record("miss",now,route,p);
        return;
    }
    if (impulse==180) {
        if (active || now>offer_at+deadline/1000.0) { record("contact_refused",now,0,p); return; }
        active=1;
        owner=(int)p->el_body_generation;
        advance_due=now+o->prelude/1000.0;
        cue_due=advance_due+o->lead/1000.0;
        record("contact",now,impulse,p);
    } else {
        int wait=(impulse-181)*20;
        if (!active || !o->closed || admitted || now>=cue_due+earliest/1000.0 ||
            owner!=(int)p->el_body_generation) {record("read_refused",now,wait,p); return;}
        admitted=1; read_due=now+wait/1000.0;
        record("admit",now,wait,p);
    }
}

void EL_GalleryFrame(void)
{
    if (!streq(mapname,"elinherit") || framecount<3) return;
    if (!logfile) initialize();
    double now=g_globalvars.time;
    gedict_t *p=world;
    while ((p=find_plr(p)) && !streq(p->netname,"EL-A")) {}
    if (p && p->s.v.health<=0) p=NULL;
    frame++;
    double dt=g_globalvars.frametime;
    float z=plate->s.v.origin[2],target=now<travel?20:0;
    if (dt>0) plate->s.v.velocity[2]=max(-80,min(80,(target-z)/dt));
    plate->s.v.nextthink=plate->s.v.ltime+1;
    record("tick",now,0,p);
    if (!started && p && access(armed,F_OK)==0) {
        started=1; next_offer=now+2.0; record("start",now,0,p);
    }
    if (!started || done) return;
    if (idx+1<count && now>=next_offer) {
        idx++; offer_at=now; next_offer=now+offers[idx].spacing/1000.0;
        attempted=active=advanced=cued=emitted=ended=admitted=sampled=finished=caught=closed_offer=0;
        record("offer",now,offers[idx].closed,p); word(p,offers[idx].closed);
    }
    if (idx<0) return;
    offer_t *o=&offers[idx];
    if (!closed_offer && now>=offer_at+deadline/1000.0) {
        closed_offer=1; record("offer_end",now,active,p);
    }
    if (active && p && (int)p->el_body_generation==owner) {
        if (!advanced && now>=advance_due) {
            advanced=1; stored_mark=o->advance; record("advance",now,stored_mark,p); word(p,2+stored_mark);
        }
        if (!cued && now>=cue_due) {
            cued=1; cue_at=now; record("cue",now,o->cue,p); word(p,4+o->cue);
            physical_delay=o->delay;
            if (rule) {
                int selector=(rule==1 ? o->cue : (stored_mark==o->cue));
                physical_delay=(selector^polarity) ? long_ms : short_ms;
            }
        }
        if (cued && !emitted && now>=cue_at+physical_delay/1000.0) {
            emitted=1; pulse_at=now; record("pulse",now,o->value,p);
            if (!o->closed) { record("open_value",now,o->value,p); word(p,6+o->value); }
        }
        if (emitted && !ended && now>=pulse_at+pulsewidth/1000.0) {
            ended=1; record("pulse_end",now,0,p);
        }
        if (admitted && !sampled && now>=read_due) {
            sampled=1; read_at=now; record("read",now,0,p);
        }
        if (sampled && !finished && now>=read_at+width/1000.0) {
            finished=1; record("read_end",now,caught,p);
        }
        if (sampled && !finished && emitted && !ended && !caught) {
            caught=1; record("sample_value",now,o->value,p); word(p,6+o->value);
        }
    }
    if (idx==count-1 && now>=next_offer+follow/1000.0) {
        done=1; record("end",now,0,p);
    }
}
