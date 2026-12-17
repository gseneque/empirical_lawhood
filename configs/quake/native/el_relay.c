/* SPDX-License-Identifier: GPL-2.0-or-later
 * E22. Keep the E21 gallery and its power circuit. A separate contact drives
 * an overdamped stage. Native assignments are never exported to the clients.
 */
#define EL_InquiryContact ExchangeContact
#define EL_GalleryFrame ExchangeFrame
#include "el_exchange.c"
#undef EL_InquiryContact
#undef EL_GalleryFrame

static int assigned, first, second, next_gain, part, latched;
static double spent, duration, displacement, stable_since, previous;
static int drive, mobility;

static int grounded(gedict_t *p)
{
    return p && p==body[1] && p->s.v.health>0 &&
        PROG_TO_EDICT(p->s.v.groundentity)==plate[1];
}

void EL_InquiryContact(gedict_t *p)
{
    int op=(int)p->s.v.impulse;
    if(op<185 || op>188) { ExchangeContact(p); return; }
    p->s.v.impulse=0;
    if(!epoch || closed || !grounded(p) || !carried || !travel) return;
    double age=g_globalvars.time-due;
    double y=plate[1]->s.v.origin[2]-20;
    int level=0, gain=0;
    if(op==185 && !part && age>=5.68 && age<6.00 && fabs(y)<.25) {
        part=1; level=1; gain=first;
    } else if((op==186 || op==187) && part<2 && age>=6.62 && age<6.96 && fabs(y)<.25) {
        part=2; level=(op==186?2:4); gain=next_gain;
    } else if(op==188 && part==2 && latched && age>=7.28 && age<7.65 && y>=7 && y<=9) {
        part=3; level=1; gain=second;
    } else { record("drive_refused",1,op,part); return; }
    spent=0; drive=level; mobility=2+2*gain; duration=part==2?.32:.16;
    displacement=(part==3?y:0);
    record("drive",1,level,part);
}

void EL_GalleryFrame(void)
{
    ExchangeFrame();
    if(!logfile || !epoch) return;
    if(assigned!=epoch) {
        char path[1024];
        snprintf(path,sizeof(path),"%s/relay22",getenv("EL_PRACTICE_DIR"));
        FILE *f=fopen(path,"r");
        if(!f || fscanf(f,"%d%d%d%d",&assigned,&first,&next_gain,&second)!=4 ||
           assigned!=epoch || (unsigned)first>1 || (unsigned)next_gain>1 ||
           (unsigned)second>1) G_Error("E22 invalid physical assignment");
        fclose(f);
        part=latched=drive=0; displacement=spent=0; stable_since=-1; previous=0;
    }
    double now=g_globalvars.time, age=now-due, dt=g_globalvars.frametime;
    if(travel<=0 || closed || age>=8.12) return;
    /* Retain the actual powered stroke on either route through both measurements. */
    travel=due+8.12;
    if(dt<=0 || !carried || age<5.60) return;
    double h=plate[1]->s.v.origin[2], speed=fabs(h-previous)/dt;
    previous=h;
    if(drive && spent<duration) {
        double step=min(dt,duration-spent);
        double effort=step*drive/duration;
        spent+=step;
        displacement+=mobility*effort;
        record("effort_micro",1,(int)(effort*1000000+.5),part);
        if(spent>=duration-1e-8) {drive=0;record("drive_end",1,part,part);}
    }
    if(part==1 && age>=6.30) displacement=0;
    if(part==2 && !drive && h>=27 && h<=29 && speed<.5 && grounded(body[1])) {
        if(stable_since<0)stable_since=now;
        if(!latched && now-stable_since>=.12){
            latched=1;record("dock",1,1,2);
        }
    } else stable_since=-1;
    double speed_request=(20+displacement-h)/dt;
    plate[1]->s.v.velocity[2]=max(-80,min(80,speed_request));
}
