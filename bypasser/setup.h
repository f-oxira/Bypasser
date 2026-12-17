// Dialogs share the desktop's framebuffer, mouse hit testing and event loop.
static bool installed;
static char **dialog;
static char answer[65];
static bool too_long;
enum { NEXT=300, CANCEL, PICK };
static char disks[64][19],capacities[64][32];
static int disk_count,first;

static void init_dialog(char **args)
{
    dialog=args;
    disk_count=first=0;
    if (!strcmp(args[0],"account-code")) {
        static char code[33];
        int fd=atoi(args[3]);
        if (fd<3 || read(fd,code,32)!=32) _exit(1);
        close(fd);
        args[0]="account-info";
        args[3]=code;
    }
    if (!strcmp(args[0],"bluetooth") && getenv("BYPASSER_PAIRING_TEXT"))
        dialog[2]=getenv("BYPASSER_PAIRING_TEXT");
    if (strcmp(args[0],"disk")) return;
    for (char *s=strtok(args[3]," ");s && disk_count<64;s=strtok(NULL," ")) {
        char *size=strchr(s,':');
        if (size) *size++=0;
        if (!*s || strlen(s)>=sizeof disks[0]) continue;
        strcpy(disks[disk_count],s);
        capacities[disk_count][0]=0;
        if (size && *size && strlen(size)<=12 && strspn(size,"0123456789")==strlen(size)) {
            unsigned long mib=strtoul(size,NULL,10);
            if (mib<1024) snprintf(capacities[disk_count],32,"%lu MiB",mib);
            else snprintf(capacities[disk_count],32,"%lu.%lu GiB",mib/1024,mib%1024*10/1024);
        }
        disk_count++;
    }
}

#include "software.h"
static void paint_dialog(void)
{
    if (!strcmp(dialog[0],"manage") || (!strcmp(dialog[0],"wifi") || !strcmp(dialog[0],"bluetooth")) || !strcmp(dialog[0],"software")) { software_page(); return; }
    int x=(width-456)/2,y=(height-350)/2;
    if (!strcmp(dialog[0],"layout")) {
        card(x,y,456,350,true);
        logo(x+20,y+16,36); label(x+72,y+20,"Disk protection",2);
        label(x+20,y+78,"GPT   /   1.5 GiB EFI   /   remaining space: ext4",1);
        software_button(x+20,y+120,416,'e',"E   Encrypt system with LUKS2",true);
        ink(x+30,y+167,"Recommended. Requires a key at startup.",1,0xc8c8ce);
        software_button(x+20,y+209,416,'p',"P   Plain ext4 without encryption",false);
        software_button(x+20,y+285,120,27,"Cancel",false);
        return;
    }
    bool account=!strcmp(dialog[0],"account") || !strcmp(dialog[0],"account-info");
    bool system_page=!strncmp(dialog[0],"system-",7);
    bool message=!strcmp(dialog[0],"system-message") || !strcmp(dialog[0],"message") || !strcmp(dialog[0],"account-info");
    bool secret=!strcmp(dialog[0],"secret") || account;
    bool wide=!system_page && !account && width>=768 && height>=480;
    int step=dialog[1][0]>='1' && dialog[1][0]<='4'?dialog[1][0]-'1':3;
    if (wide) {
        x+=106;
        rounded(x-212,y-36,668,422,24,0x403c41);
        rounded(x-211,y-35,666,420,23,0x17171b);
        rounded(x-200,y-24,190,398,18,0x222226);
        logo(x-181,y-2,36); label(x-136,y+8,"Bypasser",1);
        ink(x-180,y+58,"INSTALLATION",1,0xbdb9c3);
        const char *stages[]={"Storage","Account","Review","Install"};
        for (int i=0;i<4;i++) {
            int t=y+94+i*52;
            if (i==step) rounded(x-190,t,170,42,12,0x52202a);
            rounded(x-178,t+9,24,24,12,i<=step?primary[theme]:0x39393f);
            label(x-171,t+12,(char[]){'1'+i,0},1);
            label(x-140,t+12,stages[i],1);
        }
        ink(x-180,y+329,"UEFI   /   x86-64",1,0xbdb9c3);
        ink(x+20,y+8,"Setup assistant",1,0xc3c0c7);
        for (int i=0;i<4;i++) rounded(x+20+i*105,y+40,100,4,2,i<=step?accents[theme]:0x35353b);
    } else {
        card(x,y,456,350,true);
        logo(x+394,y+12,40);
        label(x+20,y+20,system_page?"BYPASSER   /   SYSTEM":account?"BYPASSER   /   ACCOUNT":"BYPASSER   /   UEFI SETUP",1);
    }
    char line[52];
    snprintf(line,sizeof line,"%.25s",wide && strstr(dialog[1]," / 4   ")==dialog[1]+1?dialog[1]+8:dialog[1]);
    label(x+20,y+62,line,2);
    snprintf(line,sizeof line,"%.51s",dialog[2]);
    label(x+20,y+122,line,1);
    if (disk_count) {
        for (int i=0;i<2 && first+i<disk_count;i++) {
            int left=x+20+i*170;
            rounded(left,y+147,164,52,10,!strcmp(answer,disks[first+i])?primary[theme]:0x303036);
            label(left+8,y+153,disks[first+i],1);
            ink(left+8,y+175,capacities[first+i],1,0xdadadf);
            buttons[count++]=(struct button){left,y+147,164,PICK+i};
            buttons[count++]=(struct button){left,y+163,164,PICK+i};
        }
        if (disk_count>2) button(x+360,y+156,76,'>',"More",false);
    } else {
        snprintf(line,sizeof line,"%.51s",dialog[3]);
        label(x+20,y+162,line,1);
    }
    if (!message) {
        rounded(x+20,y+208,416,40,10,0x303036);
        size_t len=strlen(answer);
        if (secret) {
            for (size_t i=0;i<len;i++) rect(x+32+6*i,y+225,4,6,accents[theme]);
        } else label(x+32,y+218,answer+(len>48?len-48:0),1);
        label(x+20,y+258,too_long?"Too long. Backspace to correct.":"Enter continues   /   Esc cancels",1);
        button(x+20,y+300,130,'X',"Cancel",false);
        buttons[count-1].key=CANCEL;
    }
    button(x+274,y+300,162,'>',"Continue",true);
    buttons[count-1].key=NEXT;
}

static int edit_dialog(int key)
{
    if (key==27 || key==CANCEL) return CANCEL;
    if (!strcmp(dialog[0],"studio")) {
        if (key=='p' || (key=='s' && strcmp(dialog[2],"Preview"))) { answer[0]=key; return NEXT; }
        return 0;
    }
    if (key>=19000 && key<19031 && !strcmp(dialog[1],"Tools: Calendar")) {
        snprintf(answer,sizeof answer,"day%d",key-18999); return NEXT;
    }
    if (!strcmp(dialog[0],"layout")) {
        if (key=='e' || key=='p') { answer[0]=key; answer[1]=0; return NEXT; }
        return 0;
    }
    if (!strcmp(dialog[0],"manage")) {
        if (key>0 && key<128 && strchr("123456<>rspnadbgmc",key)) { answer[0]=key; answer[1]=0; return NEXT; }
        return 0;
    }
    if (!strcmp(dialog[0],"wifi") || !strcmp(dialog[0],"bluetooth")) {
        if (!strcmp(dialog[1],"Network name")) {
            size_t n=strlen(answer);
            if (key==NEXT || key=='\r' || key=='\n') return n && n<=32 && !too_long?NEXT:0;
            if (key==127 || key==8) {
                if (too_long) too_long=false;
                else if (n) answer[n-1]=0;
            } else if (key>=32 && key<=126) {
                if (n<32) answer[n]=(char)key; else too_long=true;
            }
            return 0;
        }
        bool vault=!strcmp(dialog[1],"Profile password");
        bool pin=!strcmp(dialog[1],"PIN code"),passkey=!strcmp(dialog[1],"Passkey");
        if (pin || passkey) {
            size_t n=strlen(answer);
            if (key==NEXT || key=='\r' || key=='\n') return (pin?n>=1 && n<=16:n==6)?NEXT:0;
            if (key!=8 && key!=127) {
                bool digit=key>='0' && key<='9';
                bool letter=(key>='a' && key<='z') || (key>='A' && key<='Z');
                if (n<(pin?16u:6u) && (digit || (pin && letter))) answer[n]=(char)key;
                return 0;
            }
        } else if (!vault && strcmp(dialog[1],"Password")) {
            const char *keys="y",*title=dialog[1];
            if (!strcmp(title,"Security")) keys="23";
            else if (!strcmp(title,"Device")) keys="123";
            else if (!strcmp(title,"Profiles") || !strcmp(title,"Adapters")) keys="123<>";
            else if (!strcmp(title,"Save network")) keys="ea";
            else if (!strcmp(title,"Encrypted") || !strcmp(title,"Saved network")) keys="yf";
            else if (!strcmp(title,"Connection")) keys="rdsp";
            else if (!strcmp(title,"Networks")) keys=!strcmp(dialog[0],"bluetooth")?"123<>ro":"123<>rh";
            else if (!strcmp(title,"Manual only") || !strcmp(title,"Auto-connect on")) keys="yfte";
            if (key>0 && key<128 && strchr(keys,key)) { answer[0]=key; answer[1]=0; return NEXT; }
            return 0;
        }
        if ((key==NEXT || key=='\r' || key=='\n') && (strlen(answer)<(vault?12u:8u) || strlen(answer)>63)) return 0;
    }
    if (!strcmp(dialog[0],"software")) {
        if (key>0 && key<128 && strchr("123aic<>yr",key)) { answer[0]=key; answer[1]=0; return NEXT; }
        return 0;
    }
    if (key==NEXT || key=='\r' || key=='\n') return too_long?0:NEXT;
    if (!strcmp(dialog[0],"system-message") || !strcmp(dialog[0],"message") || !strcmp(dialog[0],"account-info")) return 0;
    if (disk_count && key=='>') { first=first+2>=disk_count?0:first+2; return 0; }
    if (key>=PICK && key<PICK+2 && first+key-PICK<disk_count) {
        strcpy(answer,disks[first+key-PICK]); too_long=false; return 0;
    }
    size_t len=strlen(answer);
    if (key==8 || key==127) {
        if (too_long) too_long=false;
        else if (len) answer[len-1]=0;
    } else if (key>=32 && key<=126) {
        if (len<sizeof answer-1) answer[len]=(char)key;
        else too_long=true;
    }
    return 0;
}
