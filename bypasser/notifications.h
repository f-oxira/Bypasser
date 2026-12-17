// Ephemeral session history; never store document contents or shell output.
enum { HISTORY_PANEL=1800, HISTORY_BACK, HISTORY_NEXT, HISTORY_PREV, DISMISS_NOTICE, REVIEW_UPDATES=DISMISS_NOTICE+4, NOTICE_LIMIT=32 };
static char notices[NOTICE_LIMIT][48];
static time_t arrived[NOTICE_LIMIT],banner_until;
static int notice_count,notice_page;
static bool history_open;

static void dismiss_notice(int i)
{
    if (i<0 || i>=notice_count) return;
    if (!i) banner_until=0;
    notice_count--;
    memmove(notices+i,notices+i+1,(notice_count-i)*sizeof notices[0]);
    memmove(arrived+i,arrived+i+1,(notice_count-i)*sizeof arrived[0]);
    memset(notices[notice_count],0,sizeof notices[0]);
    arrived[notice_count]=0;
    if (notice_page && notice_page>=notice_count) notice_page-=4;
}

static void notify(const char *message)
{
    memmove(notices+1,notices,(NOTICE_LIMIT-1)*sizeof notices[0]);
    memmove(arrived+1,arrived,(NOTICE_LIMIT-1)*sizeof arrived[0]);
    snprintf(notices[0],sizeof notices[0],"%.40s",message);
    arrived[0]=monotime();
    if (notice_count<NOTICE_LIMIT) notice_count++;
    notice_page=0;
    banner_until=quiet_mode || tray_open?0:monotime()+(alert_length==2?15:alert_length==1?7:3);
}

static void history_draw(int x,int y)
{
    label(x+18,y+15,"Notifications",2);
    software_button(x+254,y+12,70,HISTORY_BACK,"Back",false);
    software_button(x+330,y+12,40,27,"X",false);
    if (!notice_count) ink(x+20,y+146,"No notifications this session",1,0xbcbcc4);
    for (int i=0;i<4 && notice_page+i<notice_count;i++) {
        int n=notice_page+i,top=y+57+i*56;
        rounded(x+16,top,356,52,8,0x242428);
        char age[48];
        long elapsed=monotime()-arrived[n];
        if (elapsed<60) strcpy(age,"Just now");
        else snprintf(age,sizeof age,"%ld %s ago",elapsed<3600?elapsed/60:elapsed/3600,elapsed<3600?"min":"hr");
        ink(x+26,top+5,age,1,0xff8896);
        char text[44]; snprintf(text,sizeof text,"%.32s%s",notices[n],strlen(notices[n])>32?"...":"");
        label(x+26,top+26,text,1);
        if (!strncmp(notices[n],"App updates available: ",23))
            software_button(x+249,top+8,70,REVIEW_UPDATES,"View",true);
        software_button(x+324,top+8,40,DISMISS_NOTICE+i,"X",false);
    }
    software_button(x+16,y+288,132,QUIET,quiet_mode?"Alerts off":"Alerts on",!quiet_mode);
    if (notice_count) software_button(x+156,y+288,108,CLEAR_ALL,"Clear all",false);
    if (notice_page) software_button(x+272,y+288,44,HISTORY_PREV,"<",false);
    if (notice_page+4<notice_count) software_button(x+324,y+288,48,HISTORY_NEXT,">",false);
}

// The checker runs as this user. Read only its short local status, never a
// URL, executable path, release description, or network-supplied markup.
static void check_notice(const char *file,char *previous)
{
    char path[4096],text[96]={0};
    const char *home=getenv("HOME");
    if (!home || snprintf(path,sizeof path,"%s/.local/share/%s",home,file)>=(int)sizeof path) return;
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0) { if (errno==ENOENT) *previous=0; return; }
    struct stat st;
    ssize_t size=-1;
    if (!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_uid==getuid() && st.st_size<(off_t)sizeof text)
        size=read(fd,text,sizeof text-1);
    close(fd);
    if (!size) *previous=0;
    if (size<=0 || !strcmp(text,previous)) return;
    for (int i=0;i<size;i++) if (text[i]<32 || text[i]>126) return;
    strcpy(previous,text);
    if (!strncmp(text,"Shield: ",8) || !strncmp(text,"App updates available: ",23)) notify(text);
    else if (*text=='v' && (strstr(text," available") || strstr(text," verified") || strstr(text," listed"))) notify(text);
    else if (!strncmp(text,"Failed: ",8)) notify(text);
}

static void update_notice(void)
{
    static char os_status[96],apps_status[96],shield_status[96];
    check_notice("bypasser-shield/notice",shield_status);
    check_notice("bypasser-updates/status",os_status);
    check_notice("bpm/.github-status",apps_status);
}
