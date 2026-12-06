/* SPDX-License-Identifier: GPL-2.0-or-later
 * Two mechanical indicators, one coupling, separate power and measurement.
 * The game reads allocations. Only ordinary entities and prints reach clients.
 */
#include "g_local.h"
#include <time.h>

static gedict_t *plate[2], *pin[2], *body[2];
static FILE *logfile, *tape;
static char control[1024], tape_path[1024];
static int side, epoch, step, quick, scarce, shown[2], deferred, stroke, tape_index;
static int tape_role, tape_byte;
static double tick_due, held, shutter[2], busy[2], power[2], travel[2], start, tape_offset;
static int holder=-1, power_id[2], tape_ready;
static const int xs[2]={-128,128};

static void record(const char *kind,int role,int value,int link)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    fprintf(logfile,"%d\t%.17g\t%lld\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%.9g\t%.9g\t%d\t%d\t%d\t%d\n",
        framecount,g_globalvars.time,(long long)ts.tv_sec*1000000000+ts.tv_nsec,
        kind,role,value,link,epoch,(step/2)%2,holder,
        body[0]?body[0]->s.v.origin[2]:0,body[1]?body[1]->s.v.origin[2]:0,
        body[0] && PROG_TO_EDICT(body[0]->s.v.groundentity)==plate[0],
        body[1] && PROG_TO_EDICT(body[1]->s.v.groundentity)==plate[1],
        body[0]?(int)body[0]->el_body_generation:0,body[1]?(int)body[1]->el_body_generation:0);
    if(ferror(logfile) || fflush(logfile)) G_Error("E19 original journal");
}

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

static void expose(int r)
{
    int i=side^r, sign=(step/2)%2;
    shown[r]=sign;
    setorigin(pin[r],xs[i]+(i?-34:34),-42,72+(sign?16:-16));
    record("expose",r,sign,NUM_FOR_EDICT(pin[r]));
}

static void initialize(void)
{
    char path[1024]; const char *dir=getenv("EL_PRACTICE_DIR");
    if(!dir) G_Error("E19 directory");
    snprintf(path,sizeof(path),"%s/apparatus.tsv",dir);
    snprintf(control,sizeof(control),"%s/control19",dir);
    snprintf(tape_path,sizeof(tape_path),"%s/tape19",dir);
    logfile=fopen(path,"wx");
    if(!logfile) G_Error("E19 original already exists");
    fputs("frame\ttime\tns\tevent\trole\tvalue\tlink\tepoch\tsetting\tholder\taz\tbz\taground\tbground\tabody\tbbody\n",logfile);
    side=lane(0);
    for(int r=0;r<2;r++){
        int i=side^r;
        plate[r]=find(world,FOFS(targetname),va("el_floor%d",i));
        pin[r]=find(world,FOFS(targetname),va("el_pin%d0",i));
        if(!plate[r] || !pin[r]) G_Error("E19 gallery parts");
    }
}

void EL_PresentContact(gedict_t *p)
{
    int op=(int)p->s.v.impulse;
    if(!logfile || !epoch || op<180 || op>184 || p->s.v.health<=0) return;
    int r=streq(p->netname,"EL-B")?1:0;
    if(p!=body[r]) return;
    double t=g_globalvars.time;
    p->s.v.impulse=0;
    if(t<busy[r]) { record("occupied",r,op,power_id[r]); return; }
    if(op==180 || op==181) {
        busy[r]=t+(scarce?0.88:0.26);
        if(op==180){record("check",r,shown[r],0);expose(r);}
        else {held=t+1.32; holder=r; record("brace",r,(step/2)%2,0);}
    } else if(op==182) {
        power[1-r]=t+(scarce?0.72:1.48); power_id[1-r]=++stroke;
        record("power",r,1-r,stroke);
    } else {
        int choice=op-183;
        record("route",r,choice,power_id[r]);
        if(t>=power[r]) {record("unpowered",r,choice,power_id[r]);return;}
        power[r]=0;
        if(choice==(step/2)%2){
            travel[r]=t+1.15; record("lift",r,choice,power_id[r]);
        }else record("miss",r,choice,power_id[r]);
    }
}

void EL_GalleryFrame(void)
{
    if(!streq(mapname,"elinherit") || framecount<3) return;
    if(!logfile) initialize();
    gedict_t *p=world; body[0]=body[1]=NULL;
    while((p=find_plr(p))){
        if(streq(p->netname,"EL-A"))body[0]=p;
        if(streq(p->netname,"EL-B"))body[1]=p;
    }
    double t=g_globalvars.time,dt=g_globalvars.frametime;
    FILE *f=fopen(control,"r");
    if(f){
        int e,q,s,initial;
        if(fscanf(f,"%d%d%d%d",&e,&q,&s,&initial)!=4) G_Error("E19 epoch file");
        fclose(f);
        if(e!=epoch){
            if(e!=epoch+1 || initial<0 || initial>3) G_Error("E19 epoch order");
            if(!epoch){
                step=initial; start=t; tape=fopen(tape_path,"r");
                if(tape) tape_ready=fscanf(tape,"%lf %d %d",&tape_offset,&tape_role,&tape_byte)==3;
            }
            epoch=e;quick=q;scarce=s;tick_due=t+(quick?0.38:1.8);
            shutter[0]=t+0.10;shutter[1]=t+0.26;
            record("epoch",-1,e,0);
        }
    }
    if(epoch){
        if(t>=tick_due){
            if(t<held && (step+1)/2%2!=step/2%2){
                if(!deferred){record("protected",holder,step/2%2,0);deferred=1;}
            }else{
                int before=step/2%2; step=(step+1)%4;deferred=0;
                if(before!=step/2%2)record("switch",-1,step/2%2,0);
                tick_due=t+(quick?0.38:1.8);
            }
        }
        if(t>=held)holder=-1;
        for(int r=0;r<2;r++)if(t>=shutter[r]){expose(r);shutter[r]=t+(r?0.48:0.52);}
        while(tape_ready && t-start>=tape_offset){
            if(tape_role<0 || tape_role>1 || (tape_byte!='q' && tape_byte!='x'))G_Error("E19 public history");
            if(body[1-tape_role]){
                G_sprint(body[1-tape_role],PRINT_CHAT,"EL-%c: %c\n",'A'+tape_role,tape_byte);
                record("public-history",1-tape_role,tape_byte,++tape_index);
            }
            tape_ready=fscanf(tape,"%lf %d %d",&tape_offset,&tape_role,&tape_byte)==3;
        }
    }
    for(int r=0;r<2;r++){
        float z=plate[r]->s.v.origin[2], target=t<travel[r]?20:0;
        if(dt>0)plate[r]->s.v.velocity[2]=max(-80,min(80,(target-z)/dt));
        plate[r]->s.v.nextthink=plate[r]->s.v.ltime+1;
    }
    record("tick",-1,0,0);
}
