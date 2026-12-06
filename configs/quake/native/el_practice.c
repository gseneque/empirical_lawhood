/* SPDX-License-Identifier: GPL-2.0-or-later
 * Native transfer apparatus. No letters, actor memories or questions enter here.
 * Installed in a private KTX build using the gallery's three existing entry points.
 */
#include "g_local.h"
#include <time.h>
#include <stdint.h>

static gedict_t *plate[2], *needle, *pin[2][2];
static FILE *events;
static char control[1024];
static int side_a, active, reversal, marks[2], seq, running, contacts, threshold, frame;
static uint32_t state;
static float yaw[2], pitch[2], prior_t, elapsed, latch_end, travel_end, needle_end;
static int prior_body[2], stroke, needle_sign;
static const int xside[2] = {-128,128};

void SP_el_pointer(void)
{
    trap_precache_model("progs/s_light.spr");
    setmodel(self,"progs/s_light.spr");
    self->s.v.movetype=MOVETYPE_NONE;
    self->s.v.solid=SOLID_NOT;
    setorigin(self,PASSVEC3(self->s.v.origin));
}

static int read_side(void)
{
    const char *s=getenv("EL_PRACTICE_SIDE");
    if (!s || (strcmp(s,"0") && strcmp(s,"1"))) G_Error("invalid apparatus orientation");
    return s[0]-'0';
}

gedict_t *EL_GallerySpawn(gedict_t *p, gedict_t *otherwise)
{
    if (!streq(mapname,"elinherit")) return otherwise;
    int lane=streq(p->netname,"EL-B") ? 1-read_side() : read_side();
    gedict_t *spot=find(world,FOFS(targetname), lane ? "el_spawn1" : "el_spawn0");
    if (spot) setorigin(spot,xside[lane],0,80);
    return spot ? spot : otherwise;
}

static gedict_t *part(const char *name)
{
    gedict_t *g=find(world,FOFS(targetname),name);
    if (!g) G_Error("missing apparatus part %s",name);
    return g;
}

static void initialize(void)
{
    const char *dir=getenv("EL_PRACTICE_DIR");
    char path[1024];
    side_a=read_side();
    if (!dir || snprintf(path,sizeof(path),"%s/apparatus.tsv",dir)>=(int)sizeof(path) ||
        snprintf(control,sizeof(control),"%s/control",dir)>=(int)sizeof(control)) G_Error("apparatus path");
    events=fopen(path,"wx");
    if (!events) G_Error("apparatus refuses to overwrite");
    fprintf(events,"frame\ttime\tmono\tseq\trun\tactive\treverse\tseed\tcontacts\tthreshold\tage\tpin0\tpin1\tprobe\tread\tchoice\tpowered\ttrigger\tplate\taz\taground\tbz\tneedle\tneedle_id\tp00\tp01\tp10\tp11\tabody\tbbody\tstroke\tlatched\n");
    plate[0]=part("el_floor0"); plate[1]=part("el_floor1");
    needle=part(side_a ? "el_tip0" : "el_tip1");
    for (int i=0;i<2;i++) for (int j=0;j<2;j++)
        pin[i][j]=part(va("el_pin%d%d",i,j));
}

static float turn(float a,float b)
{
    float d=fmodf(a-b+540.f,360.f)-180.f;
    return fabsf(d)>=2.f && fabsf(d)<=40.f ? d : 0;
}

static void poll_control(void)
{
    FILE *f=fopen(control,"r");
    if (!f) return;
    int n,go,rev,a,c,t,p,q; unsigned seed; float age;
    int count=fscanf(f,"%d%d%d%d%u%d%d%f%d%d",&n,&go,&rev,&a,&seed,&c,&t,&age,&p,&q);
    fclose(f);
    if (count!=10 || n<seq || n>seq+1) G_Error("invalid practice control sequence");
    if (n==seq) return;
    if ((go!=0 && go!=1) || (rev!=0 && rev!=1)) G_Error("invalid practice mode");
    if (seq==0) {
        if (a<0 || a>1 || c<0 || t<2 || age<0 || p < -2 || p>2 || q < -2 || q>2)
            G_Error("invalid practice restoration");
        active=a; state=seed; contacts=c; threshold=t; elapsed=age;
        marks[0]=p; marks[1]=q;
    }
    seq=n; running=go; reversal=rev;
}

/* Separate researcher presentation instrument. The mechanism above and the
 * participants never receive donor identity or the allocation. These are real
 * ordinary, unicast Quake chat prints, sent only in the communication replica. */
static void tape_frame(float now, gedict_t *receiver)
{
    static FILE *tape, *log;
    static int opened, index, available;
    static double start=-1, offset;
    static char letter;
    const char *path=getenv("EL_PRACTICE_TAPE");
    if (!path) return;
    if (!opened) {
        char out[1024];
        tape=fopen(path,"r");
        snprintf(out,sizeof(out),"%s/presentations.tsv",getenv("EL_PRACTICE_DIR"));
        log=fopen(out,"wx");
        if (!tape || !log) G_Error("missing public reply tape or existing log");
        available=fscanf(tape,"%lf %c",&offset,&letter)==2;
        opened=1;
    }
    if (!running || !receiver) return;
    if (start<0) start=now;
    while (available && now-start>=offset) {
        if (letter!='x' && letter!='q') G_Error("invalid public presentation");
        G_sprint(receiver,PRINT_CHAT,"EL-B: %c\n",letter);
        if (fprintf(log,"%d\t%.9g\t%.9g\t%.17g\t%c\n",++index,now,start,offset,letter)<0 ||
            fflush(log)) G_Error("public presentation log failed");
        available=fscanf(tape,"%lf %c",&offset,&letter)==2;
    }
}

void EL_GalleryFrame(void)
{
    if (!streq(mapname,"elinherit") || framecount<3) return;
    if (!events) initialize();
    poll_control();
    float now=g_globalvars.time, dt=g_globalvars.frametime;
    if (!(dt>0)) return;
    if (running && prior_t>0) elapsed=fminf(120,elapsed+now-prior_t);
    prior_t=now;
    gedict_t *body[2]={NULL,NULL}, *p=world;
    while ((p=find_plr(p))) {
        if (streq(p->netname,"EL-A")) body[0]=p;
        if (streq(p->netname,"EL-B")) body[1]=p;
    }
    tape_frame(now,body[0]);
    int action[2]={-1,-1}, newread=0, fired=0, powered=0;
    for (int r=0;r<2;r++) {
        p=body[r];
        if (!p || p->s.v.health<=0) { prior_body[r]=0; continue; }
        float y=p->s.v.v_angle[1], h=p->s.v.v_angle[0];
        if (running && prior_body[r]==(int)p->el_body_generation && prior_body[r]>0) {
            float b=turn(y,yaw[r]), m=turn(h,pitch[r]);
            if (b) action[r]=b>0;
            /* Each outward stroke advances one ratchet. Returning the handle
             * to neutral releases its pawl without undoing the stored position. */
            float old_handle=remainderf(pitch[r],360.f), handle=remainderf(h,360.f);
            if (m && fabsf(handle)>=2 && (fabsf(handle)>fabsf(old_handle)+1 || handle*old_handle<0))
                marks[r]=max(-2,min(2,marks[r]+(handle>0 ? 1 : -1)));
        }
        yaw[r]=y; pitch[r]=h; prior_body[r]=(int)p->el_body_generation;
    }
    if (action[1]>=0) {
        if (contacts>=threshold && elapsed>=12) {
            state=1664525u*state+1013904223u;
            active=(state>>30)&1; threshold=3+(int)((state>>24)%3);
            contacts=0; elapsed=0;
        }
        stroke++; latch_end=now+8; needle_end=now+1.4f;
        needle_sign=action[1]==active ? 1 : -1;
        newread=needle_sign;
    }
    if (action[0]>=0) {
        powered=stroke>0 && now<latch_end;
        if (powered) {
            contacts++;
            if (action[0]==(active^reversal)) { travel_end=now+1.1f; fired=1; }
        }
    }
    float z=plate[side_a]->s.v.origin[2], target=now<travel_end ? 20.f : 0.f;
    plate[side_a]->s.v.velocity[2]=max(-80,min(80,(target-z)/dt));
    plate[side_a]->s.v.nextthink=plate[side_a]->s.v.ltime+1;
    float nz=112+(now<needle_end ? 16*needle_sign : 0);
    setorigin(needle,xside[1-side_a],0,nz);
    for (int i=0;i<2;i++) for (int j=0;j<2;j++)
        setorigin(pin[i][j],xside[i]+(i ? -34 : 34),-42+84*j+8*marks[j],72);
    struct timespec mt; clock_gettime(CLOCK_MONOTONIC,&mt);
    int ground=body[0] && ((int)body[0]->s.v.flags & FL_ONGROUND) &&
        PROG_TO_EDICT(body[0]->s.v.groundentity)==plate[side_a];
    fprintf(events,"%d\t%.9g\t%.17g\t%d\t%d\t%d\t%d\t%u\t%d\t%d\t%.9g\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%.9g\t%.9g\t%d\t%.9g\t%.9g\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n",
        ++frame,now,mt.tv_sec+mt.tv_nsec*1e-9,seq,running,active,reversal,state,contacts,threshold,elapsed,
        marks[0],marks[1],action[1],newread,action[0],powered,fired,z,body[0]?body[0]->s.v.origin[2]:0,
        ground,body[1]?body[1]->s.v.origin[2]:0,nz,NUM_FOR_EDICT(needle),NUM_FOR_EDICT(pin[0][0]),
        NUM_FOR_EDICT(pin[0][1]),NUM_FOR_EDICT(pin[1][0]),NUM_FOR_EDICT(pin[1][1]),
        prior_body[0],prior_body[1],stroke,stroke>0 && now<latch_end);
    if (ferror(events) || fflush(events)) G_Error("practice observation write failed");
}
