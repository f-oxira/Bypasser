#include "notifications.h"
static int levels[3]={-1,-1,-1};

// Hardware mixer controls and session defaults, not a software audio server.
static bool sound_panel;
static char audio_card[32];
static int switches[3]={-1,-1,-1};

static bool wireless_card(const char *id)
{
    if (strncmp(id,"BT:",3) || strlen(id)!=20) return false;
    for (int i=3;i<20;i++) {
        if ((i-3)%3==2) { if (id[i]!=':') return false; }
        else if (!strchr("0123456789abcdefABCDEF",id[i])) return false;
    }
    return true;
}

static bool card_present(const char *id)
{
    if (!*id || wireless_card(id)) return true;
    if (strspn(id,"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-")!=strlen(id)) return false;
    char path[80]; snprintf(path,sizeof path,"/proc/asound/%s/id",id);
    return !access(path,R_OK);
}

static void select_card(const char *id)
{
    if (!card_present(id)) id="";
    snprintf(audio_card,sizeof audio_card,"%.31s",id);
    if (wireless_card(id)) {
        unsetenv("ALSA_CARD");
        setenv("BYPASSER_A2DP",id+3,1);
        setenv("DBUS_SYSTEM_BUS_ADDRESS","unix:path=/run/bypasser-bt/bus",1);
        setenv("ALSA_CONFIG_PATH","/etc/bluetooth-alsa.conf",1);
    } else {
        if (getenv("BYPASSER_A2DP")) {
            unsetenv("BYPASSER_A2DP"); unsetenv("DBUS_SYSTEM_BUS_ADDRESS"); unsetenv("ALSA_CONFIG_PATH");
        }
        if (*id) setenv("ALSA_CARD",id,1); else unsetenv("ALSA_CARD");
    }
}

static void cycle_card(void)
{
    bool next=!*audio_card;
    for (int i=0;i<32;i++) {
        char path[64],id[32];
        snprintf(path,sizeof path,"/proc/asound/card%d/id",i);
        FILE *f=fopen(path,"r");
        if (!f) continue;
        bool ok=fscanf(f,"%31s",id)==1;
        fclose(f);
        if (!ok || !card_present(id)) continue;
        if (next) { select_card(id); return; }
        if (!strcmp(id,audio_card)) next=true;
    }
    if (!access("/run/bypasser-bt/bus",F_OK)) {
        FILE *f=popen("/bin/audio-bt list 2>/dev/null","r");
        if (f) {
            char line[32];
            while (fgets(line,sizeof line,f)) {
                line[strcspn(line,"\n")]=0;
                if (!wireless_card(line)) continue;
                if (next) { select_card(line); pclose(f); return; }
                if (!strcmp(line,audio_card)) next=true;
            }
            pclose(f);
        }
    }
    select_card("");
}

static int adjust_level(int which,int direction)
{
    static const char *names[]={"sound","light","mic"};
    const char *op=direction>0?"up":direction<0?"down":"read";
    if (direction==2) {
        if (switches[which]<0) return -1;
        if (which==2) op=switches[which]?"disable":"enable";
        else op=switches[which]?"mute":"unmute";
    }
    switches[which]=-1;
    if (access("/bin/quick-control",X_OK)) return -1;
    char command[96];
    snprintf(command,sizeof command,"/bin/quick-control %s %s 2>/dev/null",names[which],op);
    FILE *fp=popen(command,"r");
    if (!fp) return -1;
    int value=-1,state=-1;
    int fields=fscanf(fp,"%d %d",&value,&state);
    if (pclose(fp)!=0 || fields<1) return -1;
    if (state==0 || state==1) switches[which]=state;
    return value>=0 && value<=100?value:-1;
}

static void draw_level(int x,int t,int i)
{
    int v=levels[i];
    const char *names[]={"Volume","Brightness","Mic gain"};
    label(x+18,t+9,names[i],1);
    if (v<0) { ink(x+133,t+9,"Device unavailable",1,0xb8b8bf); return; }
    software_button(x+118,t,36,LEVEL+i*2,"-",false);
    rounded(x+164,t+14,104,8,4,0x424248);
    if (v) rect(x+166,t+15,v,6,accents[theme]);
    char percent[12]; snprintf(percent,sizeof percent,"%d%%",v);
    label(x+278,t+9,percent,1);
    software_button(x+334,t,36,LEVEL+i*2+1,"+",false);
}

#include "app-volume.h"
#include "music.h"
enum { MIX_PANEL=18500,MIX_DOWN };
static bool mix_panel;
static void draw_mixer(int x,int y)
{
    static const char *names[]={"Brave","Discord","VLC","Prism","Gmail","Notion","Remote","Terminal"};
    label(x+16,y+6,"App volume",1);
    if (music_active()) software_button(x+184,y+7,92,STOP_MUSIC,"Stop VLC",false);
    software_button(x+283,y+8,86,MIX_PANEL,"Back",false);
    ink(x+16,y+26,"Green: open  /  Grey: preset",1,0xbabac9);
    for (int i=0;i<MIX_COUNT;i++) {
        int active=0,v=mix_adjust(i,0,&active),t=y+49+36*i;
        rounded(x+17,t+13,9,9,4,active?0x53e4a3:0x787884);
        label(x+34,t+8,names[i],1);
        if (v<0) { label(x+148,t+8,"Unavailable",1); continue; }
        rounded(x+123,t+15,100,6,3,0x444450);
        if (v) rect(x+123,t+15,v,6,accents[theme]);
        char percent[16]; snprintf(percent,sizeof percent,"%d%%",v);
        ink(x+232,t+8,percent,1,0xd8d8e4);
        software_button(x+283,t,40,MIX_DOWN+i*2,"-",false);
        software_button(x+329,t,40,MIX_DOWN+i*2+1,"+",false);
    }
}
static void draw_sound(int x,int y)
{
    if (mix_panel) { draw_mixer(x,y); return; }
    label(x+18,y+14,"Sound",2);
    software_button(x+154,y+12,114,MIX_PANEL,"App volume",true);
    software_button(x+278,y+12,92,SOUND_PANEL,"Back",false);
    char text[48]; snprintf(text,sizeof text,"Sound card: %.21s",*audio_card?audio_card:"System default");
    software_button(x+18,y+61,352,CARD_NEXT,text,false);
    ink(x+18,y+106,"Click to cycle. Restart apps to apply.",1,0xbcbcc4);
    for (int i=0;i<=2;i+=2) {
        int t=y+135+i*49;
        draw_level(x,t,i);
        if (switches[i]<0) ink(x+18,t+50,"Mute switch unavailable",1,0xbabac0);
        else {
            const char *status=i?(switches[i]?"Capture enabled":"Capture muted"):(switches[i]?"Output enabled":"Output muted");
            ink(x+18,t+50,status,1,switches[i]?0x88e9bb:0xff8491);
            software_button(x+242,t+42,128,i?MIC_SWITCH:SPEAKER_SWITCH,switches[i]?"Mute":"Unmute",false);
        }
    }
}

#include "battery.h"
static void quick_draw(void)
{
    int x=width-400,y=height-bar_height()-348;
    count=0;
    card(x,y,388,340,true);
    if (history_open) { history_draw(x,y); return; }
    if (battery_panel) { draw_battery(x,y); return; }
    if (sound_panel) { draw_sound(x,y); return; }
    label(x+18,y+14,"Quick panel",2);
    software_button(x+242,y+12,80,SOUND_PANEL,"Sound",false);
    software_button(x+330,y+12,40,27,"X",false);
    enum link_kind link=network_kind();
    if (installed && !gated) software_button(x+18,y+60,352,'5',"Network status",false);
    else {
        software_button(x+18,y+60,100,'F',"Wi-Fi",link==LINK_WIRELESS);
        software_button(x+126,y+60,122,'Y',"Bluetooth",false);
        software_button(x+256,y+60,114,'5',"Network",link==LINK_WIRED);
    }
    for (int i=0;i<2;i++) draw_level(x,y+108+i*50,i);
    rect(x+18,y+211,352,1,0x39393f);
    char history[24]; snprintf(history,sizeof history,"Inbox (%d)",notice_count);
    software_button(x+18,y+217,110,HISTORY_PANEL,history,false);
    software_button(x+136,y+217,144,QUIET,quiet_mode?"Do not disturb":"Silence alerts",quiet_mode);
    if (notice_count) software_button(x+288,y+217,82,CLEAR_ALL,"Clear",false);
    if (!notice_count) ink(x+18,y+266,"Nothing new",1,0xbabac0);
    for (int i=0;i<4 && i<notice_count;i++) ink(x+18,y+254+19*i,notices[i],1,0xcacacf);
}
