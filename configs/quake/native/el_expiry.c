/* SPDX-License-Identifier: GPL-2.0-or-later
 * E23. Shared gallery, a timed reading and an independent power cutoff.
 * No response of the indicator depends on the decision to inspect it.
 */
#define EL_InquiryContact UnusedContact
#define EL_GalleryFrame UnusedFrame
#include "el_exchange.c"
#undef EL_InquiryContact
#undef EL_GalleryFrame

static int late, old, brief;
static double use;

void EL_InquiryContact(gedict_t *p)
{
    int op=(int)p->s.v.impulse;
    if(!logfile || op<180 || op>184 || p->s.v.health<=0) return;
    int r=streq(p->netname,"EL-B")?1:0;
    if(p!=body[r]) return;
    p->s.v.impulse=0;
    double now=g_globalvars.time, elapsed=now-use;
    if(!epoch || closed) {record("outside",r,op,0);return;}
    if(op==182 && !r && !powered && elapsed>=-.42 && elapsed<-.10){
        powered=++stroke;
        power_until=use+(brief?.19:.68);
        record("power",0,brief,stroke);return;
    }
    if(op==180 && r && !checked && elapsed>=-.25 && elapsed<0){
        checked=1; record("check",1,setting,0); expose(1,setting);return;
    }
    if(op>=183 && r && !attempted && elapsed>=-.09 && elapsed<.59){
        int choice=op-183;
        attempted=1; record("route",1,choice,powered);
        if(!powered || now>=power_until || (checked && elapsed<.26)){
            record("unpowered",1,choice,powered);return;
        }
        if(choice==setting){travel=now+1.15;record("lift",1,choice,powered);}
        else record("miss",1,choice,powered);
        return;
    }
    record("refused",r,op,0);
}

void EL_GalleryFrame(void)
{
    if(!streq(mapname,"elinherit") || framecount<3) return;
    if(!logfile)initialize();
    gedict_t *p=world;body[0]=body[1]=NULL;
    while((p=find_plr(p))){
        if(streq(p->netname,"EL-A"))body[0]=p;
        if(streq(p->netname,"EL-B"))body[1]=p;
    }
    double t=g_globalvars.time,dt=g_globalvars.frametime;
    FILE *f=fopen(control,"r");
    if(f){
        int e,x,y,w,v,c;
        if(fscanf(f,"%d%d%d%d%d%d",&e,&x,&y,&w,&v,&c)!=6) G_Error("E23 slot");
        fclose(f);
        if(e!=epoch){
            if(e!=epoch+1 || (epoch&&!closed) || (unsigned)(x|y|w|v|c)>1)G_Error("E23 order");
            epoch=e;a=x;z=y;late=w;old=v;brief=c;
            stage=powered=attempted=checked=carried=closed=0;
            travel=power_until=0; due=t+2; use=due+(late?2.80:2.08);
            setting=-1; expose(0,-1);expose(1,-1);record("reset",-1,e,0);
        }
    }
    double age=t-due;
    if(epoch && !closed){
        if(stage==0 && age>=0){expose(0,a);expose(1,1-a);stage++;}
        if(stage==1 && age>=(old?.32:.88)){setting=a;expose(1,a);record("change",1,setting,0);stage++;}
        if(stage==2 && age>=1.36 && body[0] && body[1]){
            for(int i=0;i<2;i++)G_sprint(body[i],PRINT_CHAT,"EL-B: %c\n",late?'q':'x');
            record("announce",-1,late,0);stage++;
        }
        if(stage==3 && age>=1.52){expose(0,-1);expose(1,-1);stage++;}
        if(stage==4 && age>=2.32){
            if(late && old)setting=z;
            record("refresh",-1,setting,old);stage++;
        }
        if(stage==5 && t>=use+.20){expose(1,-1);stage++;}
        if(body[1] && travel>t && PROG_TO_EDICT(body[1]->s.v.groundentity)==plate[1] &&
           body[1]->s.v.origin[2]>=32.1 && !carried){carried=1;record("rider",1,1,powered);}
        if(stage==6 && age>=4.46){closed=1;record("end",-1,epoch,0);}
    }
    for(int r=0;r<2;r++){
        float h=plate[r]->s.v.origin[2],target=(r && t<travel)?20:0;
        if(dt>0)plate[r]->s.v.velocity[2]=max(-80,min(80,(target-h)/dt));
        plate[r]->s.v.nextthink=plate[r]->s.v.ltime+1;
    }
    record("tick",-1,0,0);
}
