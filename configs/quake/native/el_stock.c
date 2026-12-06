/* SPDX-License-Identifier: GPL-2.0-or-later
 * Stock-game observer. Roster and match start are administrative operations.
 * No game event from this file is sent to a participant.
 */
#include "g_local.h"
#include <time.h>
#include <unistd.h>

static FILE *ledger;
static int started;
extern void FrogbotsAddbot(int skill_level, const char *team, qbool errors);


void SP_el_pointer(void) {}
gedict_t *EL_GallerySpawn(gedict_t *p, gedict_t *ordinary) { return ordinary; }

static int id(gedict_t *p) { return p ? NUM_FOR_EDICT(p) : 0; }

void EL_StockEvent(const char *event, gedict_t *object, gedict_t *cause)
{
    struct timespec ts;
    if (!ledger || !object) return;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    fprintf(ledger,"%d\t%.17g\t%lld\t%s\t%d\t%d\t%d\t%.9g\t%.9g\t%.9g\t%s\n",
        framecount,g_globalvars.time,(long long)ts.tv_sec*1000000000+ts.tv_nsec,event,
        id(object),id(cause),object->target ? id(find(world,FOFS(targetname),object->target)) : 0,
        object->s.v.origin[0],object->s.v.origin[1],object->s.v.origin[2],object->classname);
}

void EL_GalleryFrame(void)
{
    const char *dir=getenv("EL_STOCK_DIR"), *mode=getenv("EL_STOCK_MODE");
    if (!dir || !mode || framecount<3) return;
    if (!ledger) {
        char path[1024];
        snprintf(path,sizeof(path),"%s/apparatus.tsv",dir);
        ledger=fopen(path,"wx");
        if (!ledger) G_Error("E18 observer journal exists or cannot be created");
        fprintf(ledger,"frame\ttime\tmono_ns\tevent\tentity\tcause\tlink\tx\ty\tz\tdetail\n");
    }
    if (framecount==3 && streq(mode,"coop")) {
        gedict_t *e=world;
        while ((e=nextent(e)) && e!=world) {
            if (!e->classname) continue;
            if (!strncmp(e->classname,"monster_",8)) EL_StockEvent("inhabitant",e,NULL);
            if (streq(e->classname,"func_button") && e->target) {
                gedict_t *m=find(world,FOFS(targetname),e->target);
                if (m && m!=world && streq(m->classname,"door") &&
                    fabs(m->pos2[2]-m->pos1[2])>4) {
                    struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
                    fprintf(ledger,"%d\t%.17g\t%lld\tsite\t%d\t0\t%d\t%.9g\t%.9g\t%.9g\tbutton\n",
                        framecount,g_globalvars.time,(long long)t.tv_sec*1000000000+t.tv_nsec,id(e),id(m),
                        (e->s.v.absmin[0]+e->s.v.absmax[0])/2,(e->s.v.absmin[1]+e->s.v.absmax[1])/2,
                        (e->s.v.absmin[2]+e->s.v.absmax[2])/2);
                }
            }
        }
    }
    int humans=0,bots=0,red=0,blue=0;
    gedict_t *p=world;
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    long long ns=(long long)ts.tv_sec*1000000000+ts.tv_nsec;
    while ((p=find_plr(p))) {
        int bot=p->isBot;
        const char *team=getteam(p);
        if (bot) { bots++; if(streq(team,"blue")) blue++; }
        else { humans++; if(streq(team,"red")) red++; }
        fprintf(ledger,"%d\t%.17g\t%lld\tbody\t%d\t%d\t%d\t%.9g\t%.9g\t%.9g\t%u,%d,%d,%d,%d,%s,%s\n",
            framecount,g_globalvars.time,ns,id(p),GetUserID(p),id(PROG_TO_EDICT(p->s.v.groundentity)),
            p->s.v.origin[0],p->s.v.origin[1],p->s.v.origin[2],(unsigned)p->el_body_generation,
            (int)p->s.v.health,(int)p->s.v.armorvalue,!!((int)p->s.v.flags&FL_ONGROUND),bot,team,p->netname);
    }
    fprintf(ledger,"%d\t%.17g\t%lld\troster\t%d\t%d\t%d\t%d\t%d\t%d\t%d,%d,%s\n",
        framecount,g_globalvars.time,ns,humans,bots,(int)match_in_progress,red,blue,(int)teamplay,(int)deathmatch,(int)coop,mapname);
    if (ferror(ledger) || fflush(ledger)) G_Error("E18 journal write failure");
    if (!streq(mode,"coop") && humans==2 && bots<2 && framecount%15==0) {
        FrogbotsAddbot(10,streq(mode,"tdm") ? "blue" : "",false);
    } else if (streq(mode,"tdm") && humans==2 && bots==2 && red==2 && blue==2 && !started && !match_in_progress) {
        started=1;
        for(p=world;(p=find_plr(p));) p->ready=1;
        StartTimer();
    }
}
