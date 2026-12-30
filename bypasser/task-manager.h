// Live aggregate metrics are sampled independently of the process rows. The
// rows remain a stable snapshot until Refresh, so a click cannot target a
// different process after sorting or PID churn.
#define TASK_HISTORY 32
struct task_metrics {
    unsigned long long total,idle,mem_total,mem_available;
    int cpu,mem;
    bool have_cpu,have_mem,baseline,attempted;
    unsigned count;
    int cpus[TASK_HISTORY],mems[TASK_HISTORY];
};
static struct task_metrics task_live;
struct task_process {
    unsigned pid;
    unsigned long long start,ticks;
    bool baseline,available,have_cpu;
    int cpu_tenths;
    unsigned long long memory_mb;
    char state;
};
static struct task_process task_processes[6];

static bool task_number(const char *text,unsigned long long *value)
{
    if (!text || !*text || *text=='-' || *text=='+') return false;
    char *end;
    errno=0;
    unsigned long long n=strtoull(text,&end,10);
    if (errno || *end) return false;
    *value=n;
    return true;
}

static void task_init_processes(const char *rows)
{
    memset(task_processes,0,sizeof task_processes);
    char copy[1024]; snprintf(copy,sizeof copy,"%s",rows);
    char *rest=copy,*line;
    for (int i=0;i<6 && (line=strsep(&rest,"\n"));i++) {
        char *row=line,*field[6];
        for (int j=0;j<6;j++) field[j]=strsep(&row,"\t");
        unsigned long long pid,start;
        if (task_number(field[1],&pid) && pid>0 && pid<=INT_MAX &&
            task_number(field[5],&start) && start>0) {
            task_processes[i].pid=(unsigned)pid;
            task_processes[i].start=start;
        }
    }
}

static void task_read_processes(const char *root,unsigned long long delta,bool have_delta)
{
    long page=sysconf(_SC_PAGESIZE);
    for (int i=0;i<6;i++) {
        struct task_process *p=&task_processes[i];
        if (!p->pid) continue;
        p->available=false; p->have_cpu=false;
        char path[4096],line[4096];
        if (snprintf(path,sizeof path,"%s/%u/stat",root,p->pid)>=(int)sizeof path) continue;
        FILE *f=fopen(path,"r");
        if (!f) { p->baseline=false; continue; }
        bool ok=fgets(line,sizeof line,f)!=NULL;
        fclose(f);
        char *end=ok?strrchr(line,')'):NULL;
        if (!end || end[1]!=' ') { p->baseline=false; continue; }
        char *rest=end+2,*field[22];
        for (int j=0;j<22;j++) field[j]=strsep(&rest," ");
        unsigned long long user,system,start,rss;
        if (!field[0] || strlen(field[0])!=1 || !task_number(field[11],&user) ||
            !task_number(field[12],&system) || !task_number(field[19],&start) ||
            !task_number(field[21],&rss) || start!=p->start || page<=0 ||
            ULLONG_MAX-user<system || rss>ULLONG_MAX/(unsigned long long)page) {
            p->baseline=false; continue;
        }
        unsigned long long ticks=user+system;
        if (p->baseline && have_delta && delta && ticks>=p->ticks) {
            unsigned long long used=ticks-p->ticks;
            p->cpu_tenths=used>=delta?1000:(int)(1000.0*(double)used/(double)delta+0.5);
            p->have_cpu=true;
        }
        p->ticks=ticks; p->baseline=true; p->available=true;
        p->state=field[0][0];
        p->memory_mb=rss*(unsigned long long)page/1048576;
    }
}

static const char *task_state(char state)
{
    switch (state) {
        case 'R': return "Running"; case 'S': return "Sleeping";
        case 'D': return "Waiting"; case 'T': case 't': return "Stopped";
        case 'Z': return "Zombie"; case 'I': return "Idle";
        default: return "Unknown";
    }
}

static bool task_read_metrics(const char *root,struct task_metrics *m)
{
    char path[4096],line[1024];
    unsigned long long v[8]={0},total=0,mem_total=0,available=0;
    bool got_total=false,got_available=false;
    if (snprintf(path,sizeof path,"%s/stat",root)>=(int)sizeof path) return false;
    FILE *f=fopen(path,"r");
    if (!f) return false;
    bool ok=fgets(line,sizeof line,f) &&
        sscanf(line,"cpu %llu %llu %llu %llu %llu %llu %llu %llu",
               &v[0],&v[1],&v[2],&v[3],&v[4],&v[5],&v[6],&v[7])==8;
    fclose(f);
    if (!ok) return false;
    for (int i=0;i<8;i++) {
        if (ULLONG_MAX-total<v[i]) return false;
        total+=v[i];
    }
    if (ULLONG_MAX-v[3]<v[4]) return false;
    unsigned long long idle=v[3]+v[4];
    if (snprintf(path,sizeof path,"%s/meminfo",root)>=(int)sizeof path) return false;
    f=fopen(path,"r");
    if (!f) return false;
    while (fgets(line,sizeof line,f)) {
        unsigned long long n;
        char unit[8];
        if (sscanf(line,"MemTotal: %llu %7s",&n,unit)==2 && !strcmp(unit,"kB")) { mem_total=n; got_total=true; }
        if (sscanf(line,"MemAvailable: %llu %7s",&n,unit)==2 && !strcmp(unit,"kB")) { available=n; got_available=true; }
    }
    fclose(f);
    if (!got_total || !got_available || !mem_total || available>mem_total) return false;
    m->have_cpu=false;
    if (m->baseline && total>m->total && idle>=m->idle && idle-m->idle<=total-m->total) {
        double fraction=(double)(idle-m->idle)/(double)(total-m->total);
        m->cpu=(int)(100.0*(1.0-fraction)+0.5);
        m->have_cpu=true;
    }
    m->total=total; m->idle=idle; m->baseline=true;
    m->mem_total=mem_total; m->mem_available=available;
    m->mem=(int)(100.0*(double)(mem_total-available)/(double)mem_total+0.5);
    m->have_mem=true;
    unsigned slot=m->count%TASK_HISTORY;
    m->cpus[slot]=m->have_cpu?m->cpu:-1;
    m->mems[slot]=m->mem;
    m->count++;
    return true;
}

static void task_graph(int x,int y,int w,int h,const int *values,unsigned count,uint32_t color)
{
    rect(x,y,w,h,0x202831);
    for (int i=1;i<4;i++) rect(x,y+i*h/4,w,1,0x30404b);
    unsigned n=count<TASK_HISTORY?count:TASK_HISTORY;
    for (unsigned i=0;i<n;i++) {
        int value=values[(count-n+i)%TASK_HISTORY];
        if (value<0 || value>100) continue;
        int px=x+(int)((unsigned)(w-2)*i/(TASK_HISTORY-1));
        int py=y+h-2-(h-3)*value/100;
        rect(px,py,2,2,color);
    }
}

// The session helper supplies a snapshot. Only fixed row and column keys
// are sent back; display names are never treated as commands.
static void task_page(void)
{
    int w=width>1160?1120:width-32,h=height>680?640:height<416?400:height-16;
    int x=(width-w)/2,y=(height-h)/2,side=w>=850?176:0;
    int a=x+side+12,b=x+w-12,span=b-a;
    int cpu=0,mem=0,total=0,page=0,pages=0,perf=0,slot=-1,allowed=0;
    char sort='m';
    sscanf(dialog[2],"%d %d %d %d %d %d %d %d %c",&cpu,&mem,&total,&page,&pages,&perf,&slot,&allowed,&sort);
    bool live=task_live.have_mem;
    if (task_live.attempted) {
        mem=live?task_live.mem:-1;
        cpu=task_live.have_cpu?task_live.cpu:-1;
    }
    card(x,y,w,h,true);
    rounded(x+14,y+14,31,30,6,0x173b53);
    for (int i=0;i<4;i++) {
        int n=(int[]){7,17,11,21}[i];
        rect(x+19+6*i,y+39-n,4,n,0x78d7ff);
    }
    label(x+54,y+9,"Task Manager",2);
    software_button(b-42,y+11,42,27,"X",false);
    rect(x+1,y+56,w-2,1,0x343438);
    const char *tabs[]={"Processes","Performance","Startup apps"};
    if (side) {
        rounded(x+6,y+60,side-6,h-68,9,0x19191e);
        for (int i=0;i<3;i++) {
            int t=y+74+i*46;
            if (i==perf) { rounded(x+11,t,side-16,36,6,0x313138); rect(x+11,t+8,3,20,0x72ceff); }
            symbol(x+23,t+8,(int[]){8,5,6}[i],i==perf?0x72ceff:0xc8c8d0);
            label(x+53,t+8,tabs[i],1);
            buttons[count++]=(struct button){x+11,t,side-16,"pab"[i]};
        }
    } else software_button(a,y+62,125,perf?'p':'a',perf?"Processes":"Performance",false);
    if (side) label(a+9,y+71,tabs[!!perf],1);
    software_button(b-225,y+62,100,'r',"Refresh",false);
    if (!perf && allowed) software_button(b-116,y+62,116,'s',"End task",true);
    else if (!side || perf) software_button(b-116,y+62,116,'b',"Startup apps",false);
    else ink(b-101,y+70,"End task",1,0x85858b);
    char text[80];
    if (perf) {
        char data[512]; snprintf(data,sizeof data,"%s",dialog[3]);
        char *rest=data,*line;
        for (int i=0;i<2;i++) {
            int t=y+110+i*(h-120)/2,v=i?mem:cpu;
            if (v<0) snprintf(text,sizeof text,"%s   --",i?"Memory":"CPU");
            else snprintf(text,sizeof text,"%s   %d%%",i?"Memory":"CPU",v);
            label(a+8,t,text,2);
            int graph_h=h>=560?48:24;
            task_graph(a+10,t+42,span-20,graph_h,i?task_live.mems:task_live.cpus,
                       live?task_live.count:0,i?0xbd97ff:0x69ccff);
            for (int j=0;j<3 && (line=strsep(&rest,"\n"));j++) {
                if (task_live.attempted && !live && i) {
                    ink(a+10,t+48+graph_h+j*18,"Memory: unavailable",1,0xcacbd4);
                    break;
                } else if (live && i && j<3) {
                    unsigned long long amount=j==0?task_live.mem_total:
                        j==1?task_live.mem_total-task_live.mem_available:task_live.mem_available;
                    snprintf(text,sizeof text,"%s: %.2f GiB",(const char *[]) {"Total","In use","Available"}[j],(double)amount/1048576.0);
                    ink(a+10,t+48+graph_h+j*18,text,1,0xcacbd4);
                } else ink(a+10,t+48+graph_h+j*18,line,1,0xcacbd4);
            }
        }
        return;
    }
    int ram=b-112,load=ram-92,pid=load-78,state=pid-112;
    bool status=span>=610;
    int cols[]={a,state,pid,load,ram};
    const char *names[]={"Name","Status","PID","CPU","Memory"};
    int header=y+99,top=header+(h>=470?60:36);
    rect(a,header,span,top-header,0x202025);
    for (int i=0;i<5;i++) {
        if (i==1 && !status) continue;
        int l=cols[i],r=i==4?b:cols[!status && !i?2:i+1];
        char key="n dcm"[i];
        if (key==sort) rect(l,top-2,r-l,2,0x72ceff);
        if (i>=3 && h>=470) {
            int value=i==3?cpu:mem;
            if (value<0) snprintf(text,sizeof text,"--");
            else snprintf(text,sizeof text,"%d%%",value);
            label(l+10,header+4,text,1);
        }
        ink(l+10,top-27,names[i],1,key==sort?0x86dbff:0xe0dfe7);
        if (i!=1) buttons[count++]=(struct button){l,top-36,r-l,key};
    }
    char body[1024]; snprintf(body,sizeof body,"%s",dialog[3]);
    char *rest=body,*line;
    int pitch=(h-(top-y)-48)/6;
    if (pitch>56) pitch=56;
    for (int i=0;i<6 && (line=strsep(&rest,"\n")) && *line;i++) {
        char *name=strsep(&line,"\t"),*id=strsep(&line,"\t"),*st=strsep(&line,"\t"),*usage=strsep(&line,"\t"),*memory=strsep(&line,"\t");
        if (!memory || !usage) break;
        char live_usage[24],live_memory[32];
        struct task_process *process=&task_processes[i];
        if (task_live.attempted && process->pid) {
            if (process->available) {
                st=(char *)task_state(process->state);
                if (process->have_cpu) snprintf(live_usage,sizeof live_usage,"%d.%d%%",process->cpu_tenths/10,process->cpu_tenths%10);
                else snprintf(live_usage,sizeof live_usage,"--");
                snprintf(live_memory,sizeof live_memory,"%llu MB",process->memory_mb);
            } else {
                st="Unknown";
                snprintf(live_usage,sizeof live_usage,"--");
                snprintf(live_memory,sizeof live_memory,"--");
            }
            usage=live_usage; memory=live_memory;
        }
        int t=top+i*pitch,ty=t+(pitch-20)/2;
        rect(a,t,span,pitch-1,i==slot?0x303239:0x19191e);
        if (i==slot) rect(a,t+5,3,pitch-11,0x73ccff);
        rect(load,t,92,pitch-1,i==slot?0x20567a:atoi(usage)>10?0x16496b:0x123047);
        rect(ram,t,112,pitch-1,i==slot?0x24638a:atoi(memory)>300?0x184668:0x153650);
        int icon=strstr(name,"brave")?4:strstr(name,"discord")?6:strstr(name,"sh")?3:8;
        symbol(a+12,ty,icon,(uint32_t[]){0x75d4ff,0xccacff,0xffaf7a,0x84e3bf}[(unsigned)atoi(id)%4]);
        snprintf(text,sizeof text,"%.*s",((status?state:pid)-a-42)/10,name);
        label(a+40,ty,text,1);
        if (status) ink(state+10,ty,st,1,0xb8bbc8);
        label(pid+10,ty,id,1); label(load+10,ty,usage,1); label(ram+10,ty,memory,1);
        buttons[count++]=(struct button){a,t,span,'1'+i};
        if (pitch>36) buttons[count++]=(struct button){a,t+pitch-36,span,'1'+i};
    }
    snprintf(text,sizeof text,"%d processes / %d of %d / snapshot",total,page,pages);
    ink(a+6,y+h-33,text,1,0xb4b7c5);
    if (page>1) software_button(b-153,y+h-43,72,'<',"Prev",false);
    if (page<pages) software_button(b-75,y+h-43,75,'>',"Next",false);
}
