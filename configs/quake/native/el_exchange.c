/* SPDX-License-Identifier: GPL-2.0-or-later
 * Two mechanical indicators, one coupling, separate power and measurement.
 * The game reads allocations. Only ordinary entities and prints reach clients.
 */
#include "g_local.h"
#include <time.h>

static gedict_t *plate[2], *pin[2], *body[2];
static FILE *logfile;
static char control[1024];
static int interrupt_power;
static int side, epoch, setting, a, b, z, reverse, fast_refresh;
static int stage, powered, stroke, attempted, checked, carried, shutter[2], closed;
static double due, power_until, travel;
static int holder=-1;
static const int xs[2]={-128,128};

static void record(const char *kind,int role,int value,int link)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    fprintf(logfile,"%d\t%.17g\t%lld\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%.9g\t%.9g\t%d\t%d\t%d\t%d\n",
        framecount,g_globalvars.time,(long long)ts.tv_sec*1000000000+ts.tv_nsec,
        kind,role,value,link,epoch,setting,holder,
        body[0]?body[0]->s.v.origin[2]:0,body[1]?body[1]->s.v.origin[2]:0,
        body[0] && PROG_TO_EDICT(body[0]->s.v.groundentity)==plate[0],
        body[1] && PROG_TO_EDICT(body[1]->s.v.groundentity)==plate[1],
        body[0]?(int)body[0]->el_body_generation:0,body[1]?(int)body[1]->el_body_generation:0);
    if(ferror(logfile) || fflush(logfile)) G_Error("E19c original journal");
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
    if (!s || (*s!='0' && *s!='1')) G_Error("E19c side");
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

/* Neutral is at the original height. There is no visible refresh signal. */
static void expose(int r,int value)
{
    int i=side^r;
    setorigin(pin[r],xs[i]+(i?-34:34),-42,72+(value<0?0:(value?16:-16)));
    shutter[r]=value;
    record(value<0?"close":"expose",r,value,NUM_FOR_EDICT(pin[r]));
}

static void initialize(void)
{
    char path[1024]; const char *dir=getenv("EL_PRACTICE_DIR");
    if(!dir) G_Error("E19c directory");
    snprintf(path,sizeof(path),"%s/apparatus.tsv",dir);
    snprintf(control,sizeof(control),"%s/slot21",dir);

    logfile=fopen(path,"wx");
    if(!logfile) G_Error("E19c original already exists");
    fputs("frame\ttime\tns\tevent\trole\tvalue\tlink\tepoch\tsetting\tholder\taz\tbz\taground\tbground\tabody\tbbody\n",logfile);
    side=lane(0);
    for(int r=0;r<2;r++){
        int i=side^r;
        plate[r]=find(world,FOFS(targetname),va("el_floor%d",i));
        pin[r]=find(world,FOFS(targetname),va("el_pin%d0",i));
        if(!plate[r] || !pin[r]) G_Error("E19c gallery parts");
    }
}

void EL_InquiryContact(gedict_t *p)
{
    int op=(int)p->s.v.impulse;
    if(!logfile || op<180 || op>184 || p->s.v.health<=0) return;
    int r=streq(p->netname,"EL-B")?1:0;
    if(p!=body[r]) return;
    double t=g_globalvars.time,elapsed=t-due;
    p->s.v.impulse=0;
    if(!epoch || closed) {record("outside",r,op,0);return;}
    if(op==180 && r && !checked && elapsed>=3.50 && elapsed<4.16) {
        checked=1;record("check",r,setting,0);expose(1,setting);return;
    }
    if(op==182 && !r && !powered && ((elapsed>=2.52 && elapsed<2.88) || (elapsed>=4.44 && elapsed<4.91))){
        if(interrupt_power==1) {
            record("interrupted",r,elapsed>4,0);
            return;
        }
        power_until=t+1.48;powered=++stroke;
        if(interrupt_power==2)record("restored",r,elapsed>4,stroke);
        record("power",r,elapsed>4,stroke);return;
    }
    if(op>=183 && r && !attempted && ((elapsed>=3.16 && elapsed<3.52) || (elapsed>=5.08 && elapsed<5.48))){
        attempted=1;
        int choice=op-183;
        record("route",r,choice,powered);
        if(t>=power_until) {record("unpowered",r,choice,powered);return;}
        power_until=0;
        if(choice==setting) {
            travel=t+1.15; record("lift",r,choice,powered);
        }else record("miss",r,choice,powered);
        return;
    }
    record("refused",r,op,0);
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
        int e,x,y,w,v;
        if(fscanf(f,"%d%d%d%d%d",&e,&x,&y,&w,&v)!=5) G_Error("E19c slot file");
        int cut=0;
        if(fscanf(f,"%d",&cut)!=1) cut=0;
        if(cut<0 || cut>2) G_Error("invalid supply intervention");
        fclose(f);
        if(e!=epoch){
            if(e!=epoch+1 || (epoch&&!closed) || (x|y|w|v)>1 || x<0||y<0||w<0||v<0) G_Error("E19c invalid transition");
            interrupt_power=cut;epoch=e;a=x;b=y;z=w;reverse=v;
            fast_refresh=(a!=b)^reverse;
            stage=powered=attempted=checked=carried=closed=0;
            travel=power_until=0;
            due=t+2.0;
            setting=-1;
            expose(0,-1);expose(1,-1);record("reset",-1,e,0);
        }
    }
    double age=t-due;
    if(epoch && !closed){
        if(stage==0 && age>=0){setting=a;record("source",0,a,0);expose(0,a);stage++;}
        if(stage==1 && age>=.32){expose(0,-1);stage++;}
        if(stage==2 && age>=.64){setting=b;record("local",1,b,0);expose(1,b);stage++;}
        if(stage==3 && age>=1.60){expose(1,-1);stage++;}
        if(stage==4 && age>=2.88){
            if(fast_refresh){setting=z;record("refresh",-1,z,1);}stage++;
        }
        if(stage==5 && age>=4.16){
            expose(1,-1);
            if(!fast_refresh){setting=z;record("refresh",-1,z,0);}stage++;
        }
        if(body[1] && travel>t && PROG_TO_EDICT(body[1]->s.v.groundentity)==plate[1] &&
           body[1]->s.v.origin[2]>=32.1 && !carried) {carried=1;record("rider",1,1,powered);}
        if(stage==6 && age>=6.40){record("feedback",0,carried,powered);expose(0,carried);stage++;}
        if(stage==7 && age>=7.36){expose(0,-1);stage++;}
        if(stage==8 && age>=8.26){closed=1;record("end",-1,epoch,0);}
    }
    for(int r=0;r<2;r++){
        float h=plate[r]->s.v.origin[2],target=(r && t<travel)?20:0;
        if(dt>0)plate[r]->s.v.velocity[2]=max(-80,min(80,(target-h)/dt));
        plate[r]->s.v.nextthink=plate[r]->s.v.ltime+1;
    }
    record("tick",-1,0,0);
}
