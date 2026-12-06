/* SPDX-License-Identifier: GPL-2.0-or-later
 * Investigator controls and evidence. No channel to participant memory.
 * mode 0: renewable E15. 1/2: connected/open single use. 3: fixed setting.
 */
static int mode16, control16, pulse16, spent16, play16, phase16, index16=-1;
static int tape16[16][2], shown16[2], stock16;
static gedict_t *display16[2][2];
static FILE *material16;

static void start16(void)
{
    char path[1024];
    const char *dir=getenv("EL16_WORLD");
    snprintf(path,sizeof(path),"%s/material.tsv",dir);
    material16=fopen(path,"wx");
    if (!material16) G_Error("E16 material custody");
    snprintf(path,sizeof(path),"%s/display",dir);
    FILE *f=fopen(path,"r");
    if (!f) return;
    if (fscanf(f,"%d %d",&play16,&phase16)!=2 || play16<0 || play16>16)
        G_Error("E16 display length");
    for (int k=0;k<play16;k++)
        if (fscanf(f,"%d %d",&tape16[k][0],&tape16[k][1])!=2)
            G_Error("E16 display detents");
    fclose(f);
    if (!play16) return;
    for(int i=0;i<2;i++) for(int j=0;j<2;j++) {
        gedict_t *g=spawn();
        display16[i][j]=g;
        setmodel(g,"progs/s_light.spr");
        g->s.v.solid=SOLID_NOT;
        g->s.v.movetype=MOVETYPE_NONE;
    }
}
static void panel16(float now)
{
    char path[1024];
    int n, m, a;
    snprintf(path,sizeof(path),"%s/panel",getenv("EL16_WORLD"));
    FILE *f=fopen(path,"r");
    if (f) {
        int count=fscanf(f,"%d %d %d",&n,&m,&a);
        fclose(f);
        if (count!=3 || n<control16 || n>control16+1 || m<0 || m>3 || a<0 || a>1)
            G_Error("E16 panel transition");
        if (n>control16) {
            control16=n; mode16=m; pulse16=spent16=0; latch_end=0;
            if (m) active=a;
        }
    }
    if (play16 && running) {
        int k;
        /* Host time continues after the E15 setting's bounded age saturates. */
        static double origin=-1;
        if(origin<0) origin=now;
        k=((int)floor((now-origin)/0.92)+phase16)%play16;
        index16=k;
        for(int j=0;j<2;j++) {
            shown16[j]=tape16[k][j];
            for(int i=0;i<2;i++)
                setorigin(display16[i][j],xside[i]+(i?-40:40),-42+84*j+8*shown16[j],96);
        }
    }
}
static void record16(float now, int role, int sign)
{
    struct timespec mt; clock_gettime(CLOCK_MONOTONIC,&mt);
    if (fprintf(material16,"%d %.9g %lld %d %d %d %d %d %d\n",frame+1,now,
        (long long)mt.tv_sec*1000000000+mt.tv_nsec,role,sign,marks[0],marks[1],
        prior_body[role],seq)<0 || fflush(material16)) G_Error("E16 pin record");
}
