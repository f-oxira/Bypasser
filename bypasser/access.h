// Password UI for the installed seat. The separate gate process validates
// the current account and enforces cooldowns using a monotonic clock.
#include <sys/socket.h>
static bool gated,signin,locked;
static time_t retry_at;
static int auth_fd=3;
enum { ACCEPT=500, OFF, BROKEN, RECOVER, SWITCH_USER };

static time_t monotime(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec;
}

static void clear_secret(void)
{
    explicit_bzero(answer,sizeof answer);
    too_long=false;
}

static void centered_text(int cx,int y,const char *s,int scale,uint32_t color)
{
    int w=0;
    for (const char *p=s;*p;p++) {
        int c=(*p>=32 && *p<=126)?*p:'?';
        w+=scale==1?atlas[(c-32)*SMALL]:atlas[95*SMALL+(c-32)*LARGE];
    }
    ink(cx-w/2,y,s,scale,color);
}

static int recovery_stage;
static char recovery_secret[65],replacement[65];
static const char *recovery_notice;

static void clear_recovery(void)
{
    clear_secret();
    explicit_bzero(recovery_secret,sizeof recovery_secret);
    explicit_bzero(replacement,sizeof replacement);
    recovery_stage=0;
}

static int recovery_submit(void)
{
    if (recovery_stage==1) {
        if (strlen(answer)!=32) return 0;
        strcpy(recovery_secret,answer);
    } else if (recovery_stage==2) {
        if (strlen(answer)<12 || strchr(answer,':')) return 0;
        strcpy(replacement,answer);
    } else {
        if (strcmp(answer,replacement)) {
            clear_recovery(); recovery_notice="Passwords did not match"; return 0;
        }
        char packet[132]={0,'Q'};
        strcpy(packet+2,recovery_secret);
        strcpy(packet+35,replacement);
        size_t n=36+strlen(replacement);
        ssize_t sent=send(auth_fd,packet,n,MSG_NOSIGNAL);
        explicit_bzero(packet,sizeof packet);
        clear_recovery();
        unsigned char status;
        if (sent!=(ssize_t)n || recv(auth_fd,&status,1,0)!=1) return BROKEN;
        retry_at=monotime()+status;
        recovery_notice=status?"Reset failed":"Changed. Sign in again";
        return 0;
    }
    recovery_stage++;
    clear_secret();
    return 0;
}

static void draw_access(void)
{
    int cx=width/2,x=cx-192,y=(height-346)/2;
    char text[64];
    time_t now=time(NULL); struct tm tm; localtime_r(&now,&tm);
    bool tall=height>=530;
    if (tall) {
        logo(24,20,32); label(66,28,"Bypasser",1);
        rounded(width-126,20,106,32,16,0x212125);
        centered_text(width-73,27,locked?"Locked":"Sign in",1,0xffffff);
        y+=36;
        strftime(text,sizeof text,"%H:%M",&tm);
        int left=cx;
        for (int i=0;i<5;i++) left-=atlas[95*SMALL+(text[i]-32)*LARGE];
        for (int i=0;i<5;i++) {
            const unsigned char *g=atlas+95*SMALL+(text[i]-32)*LARGE;
            int advance=g[0]*2;
            unsigned char glyph[64*80];
            for (int j=0;j<80;j++) for (int k=0;k<64;k++) glyph[j*64+k]=g[1+j/2*32+k/2];
            mask(left,y-110,64,80,glyph,64,0xffffff); left+=advance;
        }
        strftime(text,sizeof text,"%A, %d %B   /   %Z",&tm);
        centered_text(cx,y-28,text,1,0xe0dce2);
    }
    rounded(x,y+12,384,332,26,0x39363d);
    rounded(x+1,y+13,382,330,25,0x151518);
    rounded(cx-33,y+26,66,66,33,0x352128);
    portrait(cx-20,y+39);
    snprintf(text,sizeof text,"%.24s",getenv("USER")?:"User");
    centered_text(cx,y+98,text,strlen(text)>14?1:2,0xffffff);
    if (signin && getenv("BYPASSER_MULTI") && !recovery_stage) {
        rounded(x+248,y+42,112,34,14,0x39363d);
        centered_text(x+304,y+50,"Next user",1,0xffffff);
        buttons[count++]=(struct button){x+248,y+42,112,SWITCH_USER};
    }
    rounded(x+24,y+148,336,44,14,accents[theme]);
    rounded(x+26,y+150,332,40,12,0x28282e);
    const char *fields[]={"Password","32-character recovery code","New password (12-64, no colon)","Repeat the new password"};
    if (!*answer) ink(x+42,y+161,fields[recovery_stage],1,0xbab8c0);
    for (size_t i=0;i<strlen(answer);i++) rounded(x+34+i*5,y+168,4,4,2,0xffffff);
    time_t remaining=retry_at-monotime();
    if (remaining>0) snprintf(text,sizeof text,"Not accepted. Retry in %lds",(long)remaining);
    else if (recovery_notice) strcpy(text,recovery_notice);
    else strcpy(text,too_long?"Too long. Use Backspace.":"Enter to continue");
    centered_text(cx,y+205,text,1,remaining>0?0xff8796:0xbab8c0);
    rounded(x+24,y+244,336,38,19,remaining>0?0x3a383c:primary[theme]);
    centered_text(cx,y+254,recovery_stage?"Continue":locked?"Unlock":"Sign in",1,0xffffff);
    buttons[count++]=(struct button){x+24,y+244,336,ACCEPT};
    if (locked) {
        strftime(text,sizeof text,tall?"Session locked":"%a %d %b   /   %H:%M %Z",&tm);
        centered_text(cx,y+302,text,1,0xbab8c0);
    } else {
        centered_text(cx-80,y+303,recovery_stage?"Cancel":"Recover account",1,0xe2dfe5);
        buttons[count++]=(struct button){x+26,y+294,170,RECOVER};
        centered_text(cx+85,y+303,"Power off",1,0xe2dfe5);
        buttons[count++]=(struct button){x+212,y+294,132,OFF};
    }
}

static int access_key(int key)
{
    if (key==OFF && signin) return OFF;
    if (monotime()<retry_at) return 0;
    recovery_notice=NULL;
    if (signin && !recovery_stage && getenv("BYPASSER_MULTI") && (key==SWITCH_USER || key=='\t')) {
        char name[25],request[]={0,'A'};
        clear_recovery();
        if (send(auth_fd,request,sizeof request,MSG_NOSIGNAL)!=sizeof request) return BROKEN;
        ssize_t len=recv(auth_fd,name,sizeof name,MSG_TRUNC);
        if (len<2 || len>25 || name[len-1] || setenv("USER",name,1)) return BROKEN;
        return 0;
    }
    if (signin && key==RECOVER) {
        bool start=!recovery_stage;
        clear_recovery(); recovery_stage=start; return 0;
    }
    size_t n=strlen(answer);
    if (key==21) clear_secret();
    else if (key==ACCEPT || key=='\r' || key=='\n') {
        if (!n || too_long) return 0;
        if (signin && recovery_stage) return recovery_submit();
        ssize_t sent=send(auth_fd,answer,n+1,MSG_NOSIGNAL);
        clear_secret();
        unsigned char delay;
        if (sent!=(ssize_t)n+1 || recv(auth_fd,&delay,1,0)!=1) return BROKEN;
        retry_at=monotime()+delay;
        if (!delay) {
            if (signin) return ACCEPT;
            locked=false;
        }
    } else if ((key==127 || key==8) && n) { answer[n-1]=0; too_long=false; }
    else if (key>=32 && key<127) {
        if (n<64) answer[n]=(char)key;
        else too_long=true;
    }
    return 0;
}
