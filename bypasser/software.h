// A single page of the unprivileged BPM frontend. Only action codes are
// returned; catalogue strings never become input events or shell commands.
static void software_button(int x,int y,int w,int key,const char *text,bool active)
{
    uint32_t fill=active?primary[theme]:0x303138;
    rounded(x,y,w,36,8,contrast?0xffffff:mix(fill,0xffffff,30));
    rounded(x+1,y+1,w-2,34,7,fill);
    int offset=(w-text_width(text))/2;
    label(x+(offset<3?3:offset),y+8,text,1);
    buttons[count++]=(struct button){x,y,w,key};
}

#include "task-manager.h"
#include "tool-page.h"
static void software_page(void)
{
    if (!strcmp(dialog[0],"manage") && !strcmp(dialog[1],"Tools: Task Manager")) { task_page(); return; }
    if (!strcmp(dialog[0],"manage") && !strncmp(dialog[1],"Tools: ",7) && tool_page()) return;
    int w=width>=700?660:456,x=(width-w)/2,y=(height-374)/2;
    bool bt=!strcmp(dialog[0],"bluetooth");
    bool wifi=bt || !strcmp(dialog[0],"wifi");
    bool manage_pkg=!strcmp(dialog[0],"software") && !strcmp(dialog[1],"Manage");
    bool review=manage_pkg || !strcmp(dialog[1],"Restore") || !strcmp(dialog[1],"Install") || !strcmp(dialog[1],"Remove");
    bool info=!strcmp(dialog[1],"Message");
    bool wide=w>456;
    char body[1024]; snprintf(body,sizeof body,"%s",dialog[3]);
    card(x,y,w,374,true);
    rounded(x+1,y+1,w-2,52,13,0x23242a);
    rect(x+1,y+40,w-2,14,0x23242a);
    rect(x+1,y+54,w-2,1,0x37383f);
    logo(x+18,y+15,32); label(x+61,y+16,!strcmp(dialog[0],"manage")?"System Manager":bt?"Bluetooth":wifi?"Wi-Fi":"Software",2);
    if (!strcmp(dialog[0],"manage") && !strcmp(dialog[1],"Updating")) {
        label(x+20,y+90,strstr(dialog[2],"factory")?"Factory reset":"Update Manager",2);
        ink(x+20,y+160,dialog[2],1,0xff94a3);
        label(x+20,y+220,"Please wait. Keep your device powered on.",1);
        return;
    }
    software_button(x+w-62,y+14,40,27,"X",false);
    if (!strcmp(dialog[0],"manage") && !strcmp(dialog[1],"Tools: Device Manager"))
        software_button(x+w-184,y+14,112,'d',"Devices",false);
    if (!strcmp(dialog[0],"manage") && !strcmp(dialog[1],"Tools: Services Manager"))
        software_button(x+w-184,y+14,112,'d',"Details",false);
    if (!strcmp(dialog[0],"manage") && !strcmp(dialog[1],"Tools: Device properties") && dialog[2][0]=='@')
        software_button(x+w-184,y+14,112,'g',"Access",false);
    if (!strcmp(dialog[0],"manage")) {
        if (!strncmp(dialog[1],"Tools: ",7)) {
            label(x+20,y+60,dialog[1]+7,2);
            char *data=body,*line;
            if (!strcmp(dialog[1],"Tools: Calendar")) strsep(&data,"\n");
            for (int i=0;i<5 && (line=strsep(&data,"\n"));i++) {
                rounded(x+16,y+102+i*39,w-32,36,8,0x232328);
                ink(x+30,y+110+i*39,line,1,i?0xe1dfe1:0xff94a3);
            }
            software_button(x+16,y+315,70,'<',"Prev",false);
            software_button(x+92,y+315,70,'>',"Next",false);
            software_button(x+168,y+315,96,'r',"Refresh",false);
            if (*dialog[2]) software_button(x+270,y+315,166,'s',dialog[2]+(dialog[2][0]=='@'),true);
            return;
        }
        if (!strcmp(dialog[1],"Shield")) {
            bool vault=strstr(dialog[2]," / Vault")!=NULL;
            software_button(x+w-226,y+12,150,'4',"Auto isolate",strstr(dialog[2]," / Q")!=NULL);
            software_button(x+w-124,y+61,104,'b',vault?"Results":"Vault",vault);
            bool ready=!strncmp(dialog[2],"Present",7);
            label(x+20,y+61,"Shield Antivirus",2);
            if (!access("/run/shield-media-incomplete",F_OK)) ink(x+20,y+81,"Drive checks incomplete",1,0xffad75);
            else if (!access("/run/shield-guard",F_OK)) ink(x+20,y+81,"Exec guard running",1,0x85dfb1);
            else if (!access("/etc/shield-guard",F_OK)) ink(x+20,y+81,"Exec guard not running",1,0xffad75);
            char status[80]; snprintf(status,sizeof status,"Definitions: %.25s",dialog[2]);
            ink(x+20,y+100,status,1,ready?0x85dfb1:0xffad75);
            int step=(w-32)/3;
            software_button(x+16,y+131,step-6,'1',"Downloads",ready);
            software_button(x+16+step,y+131,step-6,'2',"Scan home",false);
            software_button(x+16+2*step,y+131,step-6,'3',"Update",!ready);
            rounded(x+16,y+178,w-32,126,12,0x202024);
            char *data=body,*line;
            int n=0;
            while (n<6 && (line=strsep(&data,"\n"))) {
                ink(x+28,y+182+n*20,line,1,n==2?0xff8596:!n?0xffffff:0xc2c2ca);
                n++;
            }
            if (n<=2) {
                ink(x+28,y+240,"On-demand scans powered by ClamAV.",1,0xc2c2ca);
                ink(x+28,y+266,"Auto isolate applies to Downloads.",1,0xc2c2ca);
            } else {
                software_button(x+w-122,y+230,102,'m',vault?"Restore":"Isolate",true);
                software_button(x+w-114,y+315,42,'<',"<",false);
                software_button(x+w-64,y+315,42,'>',">",false);
            }
            software_button(x+16,y+315,94,'r',"Refresh",false);
            software_button(x+116,y+315,90,'n',"Daily",strstr(dialog[2]," / Auto")!=NULL);
            software_button(x+212,y+315,108,'g',"Watch",strstr(dialog[2]," / Watch")!=NULL);
            return;
        }
        bool restore=!strcmp(dialog[1],"App restore") || !strcmp(dialog[1],"Confirm restore");
        if (restore || !strcmp(dialog[1],"Update Manager") || !strcmp(dialog[1],"Confirm updates")) {
            bool confirm=!strncmp(dialog[1],"Confirm ",8);
            label(x+20,y+59,dialog[1],2);
            ink(x+20,y+95,dialog[2],1,0xff94a3);
            char *data=body,*line=strsep(&data,"\n");
            label(x+20,y+117,line,1);
            if (confirm) {
                for (int i=0;i<4 && (line=strsep(&data,"\n"));i++)
                    label(x+20,y+151+i*25,line,1);
                ink(x+20,y+269,"Close open apps before updating.",1,0xff94a3);
                software_button(x+18,y+315,110,'b',"Cancel",false);
                software_button(x+w-150,y+315,132,'s',restore?"Restore":"Install",true);
                return;
            }
            if (!restore) software_button(x+w-130,y+56,112,'n',"App alerts",strstr(dialog[2],"Alerts: on")!=NULL);
            int rows=0;
            while (rows<4 && (line=strsep(&data,"\n"))) {
                int top=y+144+rows*41;
                rounded(x+16,top,w-32,36,8,0x262629);
                label(x+24,top+9,line,1);
                software_button(x+w-116,top,100,'1'+rows,restore?"Restore":"Install",false);
                rows++;
            }
            if (!rows) {
                rounded(x+16,y+158,w-32,124,12,0x202024);
                label(x+32,y+178,restore?"No saved versions": "Signed app updates",1);
                ink(x+32,y+209,restore?"Restore points appear after an update.":"Choose Check now to refresh the list.",1,0xcdcdd4);
                ink(x+32,y+237,restore?"Each app keeps one previous version.":"Nothing installs without your approval.",1,0xcdcdd4);
            }
            if (restore) {
                software_button(x+16,y+315,100,'b',"Back",false);
                software_button(x+w-182,y+315,76,'<',"Prev",false);
                software_button(x+w-98,y+315,82,'>',"Next",false);
                return;
            }
            software_button(x+w-130,y+102,112,'p',"Restore",false);
            if (rows) {
                software_button(x+w-142,y+315,126,'a',"Install all",true);
                software_button(x+226,y+315,38,'<',"<",false);
                software_button(x+270,y+315,38,'>',">",false);
            }
            software_button(x+16,y+315,100,'r',"Check now",true);
            software_button(x+122,y+315,98,'g',"OS image",false);
            return;
        }
        if (!strcmp(dialog[1],"GitHub updates")) {
            label(x+20,y+66,"GitHub updates",2);
            char *details=body,*status=strsep(&details,"\n");
            label(x+20,y+105,dialog[2],1);
            ink(x+20,y+129,status,1,0xff94a3);
            if (details) ink(x+20,y+151,details,1,0xc2c2ca);
            const char *choices[]={"Off","Notify","Download"};
            const char *modes[]={"off","notify","download"};
            int step=(w-32)/3;
            for (int i=0;i<3;i++) software_button(x+16+i*step,y+181,step-6,'1'+i,choices[i],strstr(dialog[2],modes[i])!=NULL);
            label(x+20,y+239,"Daily at sign-in. Never installs automatically.",1);
            if (strstr(dialog[2]," / Owner"))
                software_button(x+16,y+266,w-38,'m',"Review saved system for installation",false);
            else label(x+20,y+269,"Downloads require a trusted release key.",1);
            software_button(x+16,y+316,step-6,'r',"Check now",false);
            software_button(x+16+step,y+316,step-6,'c',"Verify saved",false);
            software_button(x+16+step*2,y+316,step-6,'s',"Stage update",true);
            return;
        }
        if (!strcmp(dialog[1],"Local users")) {
            label(x+20,y+59,"Local users",2);
            ink(x+20,y+102,dialog[2],1,0xff94a3);
            char *data=body,*line;
            for (int i=0;i<4 && (line=strsep(&data,"\n")) && *line;i++) {
                char *name=strsep(&line,"\t");
                int top=y+134+i*43;
                rounded(x+18,top,w-36,38,10,0x242428);
                label(x+30,top+9,name,1);
                if (line) ink(x+w-128,top+9,line,1,!strcmp(line,"Owner")?0xff94a3:0xc2c2ca);
            }
            if (strncmp(dialog[2],"16 ",3)) software_button(x+18,y+315,190,'n',"Add standard user",true);
            software_button(x+w-154,y+315,62,'<',"Prev",false);
            software_button(x+w-84,y+315,62,'>',"Next",false);
            return;
        }
        if (!strcmp(dialog[1],"System versions")) {
            label(x+20,y+59,"System versions",2);
            char *data=body,*current=strsep(&data,"\n");
            rounded(x+18,y+114,w-36,91,12,0x242428);
            ink(x+32,y+130,current,1,0x85dfb1);
            if (data) ink(x+32,y+167,data,1,0xff94a3);
            label(x+20,y+230,"Your files stay in your home folder.",1);
            label(x+20,y+260,"Changes apply at the next restart.",1);
            software_button(x+18,y+315,90,27,"Back",false);
            if (strcmp(dialog[2],"none")) {
                if (!strcmp(dialog[2],"cancel")) {
                    software_button(x+w-204,y+315,186,'1',"Cancel change",true);
                } else {
                    bool restore=!strcmp(dialog[2],"restore");
                    software_button(x+116,y+315,w-338,'1',wide?(restore?"Restore later":"Install later"):"Schedule",false);
                    software_button(x+w-214,y+315,196,'2',restore?"Restore and restart":"Install and restart",true);
                }
            }
            return;
        }
        if (!strcmp(dialog[1],"Profile recovery")) {
            label(x+20,y+62,dialog[1],2);
            ink(x+20,y+110,dialog[2],1,0xff94a3);
            char *data=body,*line;
            for (int i=0;i<4 && (line=strsep(&data,"\n"));i++)
                label(x+20,y+154+30*i,line,1);
            if (!strncmp(dialog[2],"Factory reset available.",24)) {
                software_button(x+16,y+266,204,'4',"Factory reset...",false);
                software_button(x+226,y+266,206,'b',"Cancel factory reset",false);
            }
            software_button(x+16,y+314,116,'1',"Reset...",false);
            software_button(x+140,y+314,118,'2',"Switch...",false);
            software_button(x+266,y+314,166,'3',"Cancel pending",false);
            return;
        }
        bool backups=!strcmp(dialog[1],"Desktop backups");
        if (backups || !strcmp(dialog[1],"Recycle Bin") || !strcmp(dialog[1],"Restore item")) {
            label(x+20,y+62,dialog[1],2);
            ink(x+20,y+111,dialog[2],1,0xff94a3);
            char *data=body,*line;
            if (!strcmp(dialog[1],"Restore item")) {
                for (int i=0;i<4 && (line=strsep(&data,"\n"));i++)
                    label(x+20,y+151+28*i,line,1);
                ink(x+20,y+277,"Only files and empty folders can be deleted.",1,0xbdbdc6);
                software_button(x+18,y+315,94,27,"Back",false);
                software_button(x+120,y+315,150,'d',"Delete...",false);
                software_button(x+w-154,y+315,136,'r',"Restore",true);
            } else {
                if (!*body) label(x+20,y+190,backups?"No desktop backups yet":"No visible items in Home trash",1);
                for (int i=0;i<3 && (line=strsep(&data,"\n")) && *line;i++) {
                    int top=y+143+i*55;
                    char *name=strsep(&line,"\t");
                    rounded(x+18,top,w-36,50,9,0x242428);
                    char title[48]; snprintf(title,sizeof title,"%d   %.30s",i+1,name);
                    label(x+30,top+4,title,1);
                    if (line) ink(x+30,top+26,line,1,0xbdbdc6);
                    software_button(x+w-100,top+7,72,'1'+i,"Open",false);
                }
                if (backups) {
                    software_button(x+w-156,y+12,84,'s',"System",false);
                    software_button(x+w-156,y+59,136,'p',"Profiles",false);
                    software_button(x+18,y+319,124,'b',"Back up now",true);
                    software_button(x+150,y+319,104,'d',"Reset...",false);
                } else software_button(x+18,y+319,104,'r',"Refresh",false);
                software_button(x+w-154,y+319,62,'<',"Prev",false);
                software_button(x+w-84,y+319,62,'>',"Next",false);
            }
            return;
        }
        if (!strcmp(dialog[1],"Permissions")) {
            const char *apps[]={"brave","notion","discord","prism","gmail","remote"};
            const char *titles[]={"Brave","Notion","Discord","Prism","Gmail","Remote"};
            int step=(w-24)/6;
            for (int i=0;i<6;i++) software_button(x+12+i*step,y+67,step-2,'1'+i,titles[i],!strcmp(dialog[2],apps[i]));
            const char *names[]={"Network access","Sound playback","Downloads folder","Microphone","Camera"};
            for (int i=0;i<5;i++) {
                int top=y+108+44*i;
                bool on=strlen(body)==5 && body[i]=='1';
                rounded(x+16,top,w-38,41,10,0x222226);
                label(x+32,top+11,names[i],1);
                software_button(x+w-102,top+2,70,"nadmc"[i],on?"On":"Off",on);
            }
            ink(x+20,y+339,"Device access applies on next launch.",1,0xcdcdd4);
            return;
        }
        const char *tabs[]={"Storage","Drivers","Security","Updates"};
        int step=(w-32)/4;
        for (int i=0;i<4;i++) software_button(x+16+i*step,y+67,step-6,'1'+i,tabs[i],!strcmp(dialog[1],tabs[i]));
        rounded(x+16,y+116,w-38,181,12,0x202024);
        char *data=body,*line;
        for (int i=0;i<6 && (line=strsep(&data,"\n"));i++)
            ink(x+30,y+130+26*i,line,1,i?0xdadadf:0xff94a3);
        software_button(x+16,y+315,104,'r',"Refresh",false);
        if (!strcmp(dialog[1],"Drivers") || !strcmp(dialog[1],"Hardware"))
            software_button(x+126,y+315,98,'d',!strcmp(dialog[1],"Drivers")?"Hardware":"Drivers",true);
        if (!strcmp(dialog[1],"Storage") && getuid()!=0)
            software_button(x+126,y+315,98,'b',"Recycle",true);
        if (!strcmp(dialog[1],"Security") && getuid()!=0) {
            software_button(x+126,y+315,98,'p',"App rules",false);
            software_button(x+230,y+315,106,'s',"Shield",true);
            return;
        }
        if (!strcmp(dialog[1],"Updates") && getuid()!=0) {
            software_button(x+126,y+315,64,'s',"Sync",false);
            software_button(x+196,y+315,72,'g',"ISO",false);
            software_button(x+274,y+315,164,'m',"Update Manager",true);
            return;
        }
        if (!strcmp(dialog[1],"Hardware") && getuid()!=0) {
            software_button(x+230,y+315,68,'s',"Save",true);
            if (w>=660) label(x+w-228,y+324,dialog[2],1);
        } else label(x+w-228,y+324,dialog[2],1);
        software_button(x+w-154,y+315,62,'<',"Prev",false);
        software_button(x+w-84,y+315,62,'>',"Next",false);
        return;
    }
    bool device=bt && !strcmp(dialog[1],"Device");
    bool profiles=wifi && !strcmp(dialog[1],"Profiles");
    bool adapters=wifi && !strcmp(dialog[1],"Adapters");
    if (wifi && !strcmp(dialog[1],"Hardware")) {
        label(x+20,y+70,"Radio hardware",2);
        char *data=body,*line;
        for (int i=0;i<6 && (line=strsep(&data,"\n"));i++)
            ink(x+20,y+125+29*i,line,1,i==0 || i==2?0xff94a3:0xdadadf);
        software_button(x+20,y+320,112,27,"Close",false);
        return;
    }
    if (wifi && !strcmp(dialog[1],"Connection")) {
        rounded(x+20,y+78,w-40,194,16,0x222226);
        bool pending=!*body || strstr(body,"Waiting for access point") || strstr(body,"Disconnect to clear");
        rounded(x+40,y+103,12,12,6,pending?0xffbc60:0x71e7b5);
        label(x+64,y+100,dialog[2],1);
        char *data=body,*line;
        for (int i=0;i<3 && (line=strsep(&data,"\n"));i++)
            ink(x+40,y+146+i*34,line,1,0xcac9d0);
        software_button(x+20,y+310,88,'r',"Refresh",false);
        software_button(x+116,y+310,78,'s',"Saved",false);
        software_button(x+202,y+310,84,'p',"Repair",false);
        software_button(x+w-154,y+310,134,'d',"Disconnect",true);
        return;
    }
    if (wifi && !strcmp(dialog[1],"Save network")) {
        label(x+20,y+78,"Save this network?",2);
        software_button(x+20,y+137,w-40,'e',"Encrypt with a profile password",true);
        ink(x+24,y+181,"Unlock manually each time you connect.",1,0xcac9d0);
        software_button(x+20,y+218,w-40,'a',"Auto-connect at startup",false);
        ink(x+24,y+262,"Stores an unencrypted key restricted to root.",1,0xff94a3);
        software_button(x+20,y+314,192,27,"Use just this once",false);
        return;
    }
    if (wifi && !strcmp(dialog[1],"Network name")) {
        label(x+20,y+78,"Hidden network",2);
        label(x+20,y+138,dialog[2],1);
        rounded(x+20,y+180,w-40,42,10,0x303036);
        label(x+32,y+191,answer,1);
        ink(x+20,y+241,too_long?"Maximum 32 characters. Backspace to correct.":"The adapter will probe for this name.",1,0xcac9d0);
        software_button(x+20,y+310,112,27,"Cancel",false);
        software_button(x+w-132,y+310,112,NEXT,"Next",true);
        return;
    }
    if (wifi && !strcmp(dialog[1],"Security")) {
        label(x+20,y+78,"Choose security",2);
        ink(x+20,y+134,dialog[2],1,0xff94a3);
        software_button(x+20,y+184,w-40,'3',"WPA3 Personal (SAE)",true);
        software_button(x+20,y+238,w-40,'2',"WPA2 Personal (PSK)",false);
        software_button(x+20,y+310,112,27,"Cancel",false);
        return;
    }
    if (wifi && !device && !adapters && !profiles && strcmp(dialog[1],"Networks")) {
        bool pin=!strcmp(dialog[1],"PIN code"),passkey=!strcmp(dialog[1],"Passkey");
        bool vault=!strcmp(dialog[1],"Profile password");
        bool password=vault || pin || passkey || !strcmp(dialog[1],"Password");
        label(x+20,y+88,dialog[1],2);
        ink(x+20,y+144,dialog[2],1,0xff94a3);
        if (password) {
            rounded(x+20,y+190,w-40,44,10,0x303036);
            for (size_t i=0;i<strlen(answer);i++) rect(x+32+6*i,y+209,4,6,accents[theme]);
            label(x+20,y+250,pin?"1 to 16 letters or digits":passkey?"Six digits, including leading zeroes":strlen(answer)>63?"Too long. Backspace to correct.":vault?"12 to 63 printable ASCII characters":"8 to 63 printable ASCII characters",1);
        }
        if (*dialog[3]) software_button(x+w-178,y+320,158,password?NEXT:'y',dialog[3],true);
        bool manual=!strcmp(dialog[1],"Manual only"),automatic=!strcmp(dialog[1],"Auto-connect on");
        if (manual || automatic)
            software_button(x+20,y+205,246,'t',manual?"Enable auto-connect":"Disable auto-connect",false);
        if (manual || automatic) software_button(x+20,y+252,246,'e',"Encrypt profile",false);
        if (manual || automatic || !strcmp(dialog[1],"Encrypted") || !strcmp(dialog[1],"Saved network"))
            software_button(x+20,y+320,158,'f',"Forget",false);
        else
            software_button(x+20,y+320,158,27,info?"Close":password?"Cancel":"No",false);
        return;
    }
    if (review || info) {
        label(x+20,y+77,info?"Package Manager":dialog[1],2);
        ink(x+20,y+126,dialog[2],1,0xff94a3);
        int row=0; char *data=body,*s;
        while (row<6 && (s=strsep(&data,"\n"))) label(x+20,y+160+row++*24,s,1);
        software_button(x+20,y+320,108,27,"Back",false);
        if (manage_pkg) {
            software_button(x+138,y+320,128,'y',"Remove...",false);
            software_button(x+w-154,y+320,134,'r',"Restore...",true);
        } else if (review) software_button(x+w-154,y+320,134,'y',dialog[1],true);
        return;
    }
    const char *tabs[]={"Available","Installed","Catalogues"};
    if (wifi) {
        label(x+20,y+75,device?"Device controls":bt?"Bluetooth devices":profiles?"Saved networks":adapters?"Wireless adapters":"Wi-Fi networks",1);
        if (!bt && !adapters && !profiles) software_button(x+w-254,y+64,116,'h',"+ Hidden",false);
        if (bt && !device) software_button(x+w-254,y+64,116,'o',"Turn off",false);
        if (!device && !adapters && !profiles) software_button(x+w-130,y+64,110,'r',"Refresh",false);
    } else for (int i=0;i<3;i++) software_button(x+18+i*130,y+62,124,"aic"[i],tabs[i],!strcmp(dialog[1],tabs[i]));
    ink(x+20,y+111,dialog[2],1,0xbfbec7);
    char *data=body,*s; int row=0;
    while (row<3 && (s=strsep(&data,"\n")) && *s) {
        char *title=strsep(&s,"\t"),*description=strsep(&s,"\t");
        int t=y+142+row*57;
        rounded(x+18,t,w-36,51,12,0x242428);
        char num[]={(char)('1'+row),0};
        ink(x+31,t+16,num,1,0xff8491);
        char text[64];
        snprintf(text,sizeof text,"%.*s",wide?38:wifi?32:21,title);
        label(x+58,t+5,text,1);
        snprintf(text,sizeof text,"%.*s",wide?49:26,description?:"");
        ink(x+58,t+26,text,1,0xbfbec7);
        software_button(x+w-130,t+7,100,*num,s?:"Open",true);
        row++;
    }
    if (!row) label(x+20,y+184,wifi?"Nothing found. Try refreshing.":"No packages here yet.",1);
    if (device) { software_button(x+18,y+322,112,27,"Back",false); return; }
    software_button(x+18,y+322,112,'<',"< Previous",false);
    software_button(x+w-122,y+322,104,'>',"Next >",false);
}
