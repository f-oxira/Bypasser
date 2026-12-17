// Linux power_supply attributes are optional. Ignore peripheral batteries.
enum { BATTERY_PANEL=1170, WARN_LEVEL, NEXT_PACK };
struct pack { char id[24],state[32]; int percent,seconds,health; };
static struct pack packs[8];
static int pack_count,pack_index,warning=1;
static const int thresholds[]={10,15,20,25,0};
static bool battery_panel,low_announced;

static bool attribute(int dir,const char *key,char *value,size_t size)
{
    int fd=openat(dir,key,O_RDONLY|O_CLOEXEC);
    if (fd<0) return false;
    ssize_t n=read(fd,value,size-1);
    close(fd);
    if (n<=0) return false;
    value[n]=0; value[strcspn(value,"\r\n")]=0;
    return *value!=0;
}

static long measurement(int dir,const char *key)
{
    char raw[40],*end;
    if (!attribute(dir,key,raw,sizeof raw)) return -1;
    errno=0;
    long n=strtol(raw,&end,10);
    return errno || *end || n<0 || n>2147483647L?-1:n;
}

static void read_power(const char *path)
{
    char old[24]={0};
    if (pack_index<pack_count) strcpy(old,packs[pack_index].id);
    pack_index=pack_count=0;
    DIR *d=opendir(path);
    if (!d) return;
    struct dirent *e;
    while (pack_count<8 && (e=readdir(d))) {
        if (*e->d_name=='.') continue;
        int fd=openat(dirfd(d),e->d_name,O_DIRECTORY|O_RDONLY|O_CLOEXEC);
        if (fd<0) continue;
        char type[32];
        if (!attribute(fd,"type",type,sizeof type) || strcmp(type,"Battery") ||
            (attribute(fd,"scope",type,sizeof type) && !strcmp(type,"Device")) || measurement(fd,"present")==0) {
            close(fd); continue;
        }
        struct pack *p=&packs[pack_count];
        snprintf(p->id,sizeof p->id,"%.23s",e->d_name);
        if (!strcmp(old,p->id)) pack_index=pack_count;
        if (!attribute(fd,"status",p->state,sizeof p->state)) strcpy(p->state,"Unknown");
        long full=measurement(fd,"energy_full"),design=measurement(fd,"energy_full_design"),now=measurement(fd,"energy_now");
        if (full<=0) {
            full=measurement(fd,"charge_full"); design=measurement(fd,"charge_full_design"); now=measurement(fd,"charge_now");
        }
        p->health=full>0 && design>0?(int)(full>=design?100:full*100/design):-1;
        p->percent=measurement(fd,"capacity");
        if (p->percent>100) p->percent=-1;
        if (p->percent<0 && now>=0 && full>0) p->percent=now>=full?100:now*100/full;
        p->seconds=!strcmp(p->state,"Charging")?measurement(fd,"time_to_full_now"):
            !strcmp(p->state,"Discharging")?measurement(fd,"time_to_empty_now"):-1;
        close(fd); pack_count++;
    }
    closedir(d);
    bool low=false;
    for (int i=0;i<pack_count;i++) {
        if (thresholds[warning] && packs[i].percent>=0 && packs[i].percent<=thresholds[warning] &&
            !strcmp(packs[i].state,"Discharging")) low=true;
    }
    if (low && !low_announced) notify("Low battery: connect power");
    low_announced=low;
}

static void battery_label(char *s,size_t n)
{
    if (!pack_count) snprintf(s,n,"Not detected");
    else if (packs[pack_index].percent<0) snprintf(s,n,"Unknown");
    else snprintf(s,n,"%d%%",packs[pack_index].percent);
}

static void draw_battery(int x,int y)
{
    label(x+18,y+14,"Battery",2);
    software_button(x+278,y+12,92,BATTERY_PANEL,"Back",false);
    char text[64];
    if (pack_count) {
        struct pack *p=&packs[pack_index];
        snprintf(text,sizeof text,"%.16s   /   %.18s",p->id,p->state);
        software_button(x+18,y+63,352,NEXT_PACK,text,false);
        battery_label(text,sizeof text);
        label(x+18,y+115,text,2);
        rounded(x+160,y+127,208,12,6,0x424248);
        if (p->percent>0) rect(x+164,y+129,2*p->percent,8,!strcmp(p->state,"Charging")?0x66edb3:accents[theme]);
        if (p->seconds>0) snprintf(text,sizeof text,"%dh %02dm %s",p->seconds/3600,p->seconds/60%60,
            !strcmp(p->state,"Charging")?"until full":"remaining");
        else strcpy(text,"Time estimate unavailable");
        label(x+18,y+169,text,1);
        if (p->health>=0) snprintf(text,sizeof text,"Full capacity: %d%% of design",p->health);
        else strcpy(text,"Design capacity unavailable");
        ink(x+18,y+201,text,1,0xbabac0);
    } else label(x+18,y+111,"No system battery detected",1);
    if (thresholds[warning]) snprintf(text,sizeof text,"Low battery alert: %d%%",thresholds[warning]);
    else strcpy(text,"Low battery alert: Off");
    software_button(x+18,y+247,352,WARN_LEVEL,text,false);
    ink(x+18,y+296,pack_count>1?"Click the device name to switch batteries.":"Alerts never suspend or shut down the PC.",1,0xbabac0);
}
