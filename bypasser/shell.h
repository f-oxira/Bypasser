// Desktop shell: application search, taskbar and Settings.
enum { TOOL_BASE=16000 };
static const char *tools[]={"Task Manager","Resource Monitor","Services Manager","Event Viewer",
    "Startup Apps Manager","Task Scheduler","Camera","Sound Recorder","Help and Support",
    "Font Manager","Gmail","Screenshot Tool","Device Manager","Disk Management","Control Panel","Password Manager","Remote Desktop","Printer Manager","VPN Manager","Calendar","Firewall Manager","Disk Cleanup","Disk Optimisation","Driver Manager","Clock",NULL};
static const char *app_names[]={"Home","Atlas","Network","System","Settings","Terminal","Quill","Brave","7-Zip","VLC","Discord","Prism","Notion"};
static const char app_keys[]="H653712890!@%";
static const int icons[]={8,2,6,5,7,3,4,6,2,3};
static const char *descriptions[]={"Home", "File explorer for files and folders", "Wired, Wi-Fi and Bluetooth",
    "Storage, drivers and security", "Personalise your desktop", "Run shell commands", "Write and save quick notes",
    "Web browser with privacy controls", "Create and extract archives", "Play music and video", "Chat with friends and communities", "Launch Minecraft with Prism", "Plan projects in a web workspace"};
static int first_match;
static const char *sections[]={"Personalise","Taskbar","Time","Input","Power","Account","System"};
static const char *keywords[]={"personalise wallpaper background desktop icons accent colour color theme",
    "taskbar pin apps alignment hide show", "time clock date calendar timezone region",
    "input pointer mouse keyboard speed left handed", "power battery charging capacity lid sleep screen auto lock shutdown",
    "account password recovery code user avatar profile sign out", "system device name hostname rename hardware resources reset manager drivers storage security updates"};

static void toggle_menu(void)
{
    clear_apps(); previous_query[0]=0; matches=0; menu=!menu; calendar=false; dragging=false; query[0]=0;
}

static void app_icon(int app,int x,int y)
{
    if (app>=BROWSER_ID) {
        brand_icon(brands+4096*(app==BROWSER_ID?5:app-ZIP_ID),32,32,x,y,20);
    } else symbol(x,y,icons[app],0xffffff);
}

static void draw_menu(void)
{
    int w=clamp(width-24,452,684),slot=(w-36)/3;
    int x=(width-w)/2,y=height-bar_height()-350;
    count=0;
    card(x,y,w,344,true);
    logo(x+18,y+16,32);
    if (w>=510 || *query) label(x+62,y+24,"Bypasser",1);
    if (!*query) for (int app=DISCORD_ID;app<=NOTION_ID;app++) {
        bool compact=w<666;
        int size=compact?60:116,left=x+w-146-(NOTION_ID+1-app)*(size+6);
        rounded(left,y+12,size,36,18,0x29292e);
        app_icon(app,left+9,y+20);
        if (!compact) label(left+34,y+21,app_names[app],1);
        buttons[count++]=(struct button){left,y+12,size-30,LAUNCH+app};
        label(left+size-24,y+21,(pins&(1u<<app))?"-":"+",1);
        buttons[count++]=(struct button){left+size-30,y+12,30,PIN+app};
    }
    rounded(x+w-146,y+12,126,36,18,capturing()?0x841225:0x29292e);
    label(x+w-140,y+21,"Dragon",1); label(x+w-80,y+21,shortcuts[quick],1);
    buttons[count++]=(struct button){x+w-146,y+12,126,CLIPS};
    rounded(x+18,y+60,w-36,38,8,0x27272b);
    ink(x+30,y+70,*query?query:"Search apps, files and settings",1,*query?0xffffff:0xb9b8bf);
    rect(x+23,y+96,w-46,2,accents[theme]);
    first_match=0;
    if (!strcasecmp(query,"clipboard") || !strcasecmp(query,"clipboard manager")) {
        first_match=16100;
        software_button(x+18,y+109,w-36,16100,remember_copies?"Disable and clear history":"Enable clipboard history this session",true);
        for (int i=0;i<4 && *clip_recent[i];i++) {
            char preview[39];
            snprintf(preview,sizeof preview,"%.38s",clip_recent[i]);
            for (char *p=preview;*p;p++) if (*p<' ' || *p>126) *p=' ';
            software_button(x+18,y+151+44*i,w-36,16101+i,preview,false);
        }
        return;
    }
    search_home();
    int row=0,limit=matches?2:3;
    if (strlen(query)>=3 && installed && strcasestr("shield antivirus anti virus anti-virus malware security scan",query)) {
        first_match=SHIELD_APP;
        rounded(x+18,y+110,w-42,44,8,0x202023);
        symbol(x+30,y+122,8,0xff8491);
        label(x+62,y+113,"Shield Antivirus",1);
        ink(x+62,y+133,"Scan files with ClamAV",1,0xbdbbc4);
        buttons[count++]=(struct button){x+18,y+114,w-42,SHIELD_APP}; row++;
    } else if (strlen(query)>=3 && installed && strcasestr("update manager github updates",query)) {
        first_match=UPDATE_CENTER;
        rounded(x+18,y+110,w-42,44,8,0x202023);
        symbol(x+30,y+122,8,0xff8491);
        label(x+62,y+113,"Update Manager",1);
        ink(x+62,y+133,"Check GitHub and install app updates",1,0xbdbbc4);
        buttons[count++]=(struct button){x+18,y+114,w-42,UPDATE_CENTER}; row++;
    } else if (strlen(query)>=3 && installed && strcasestr("package manager bpm software install apps",query)) {
        first_match=PACKAGES;
        rounded(x+18,y+110,w-42,44,8,0x202023);
        symbol(x+30,y+122,8,0xff8491);
        label(x+62,y+113,"Software",1);
        ink(x+62,y+133,"Package manager for local apps",1,0xbdbbc4);
        buttons[count++]=(struct button){x+18,y+114,w-42,PACKAGES}; row++;
    }
    if (!row && strlen(query)>=3) for (int i=0;tools[i];i++) {
        if (!strcasestr(tools[i],query) && !(i==10 && strcasestr("email google mail",query))) continue;
        first_match=TOOL_BASE+i;
        rounded(x+18,y+110,w-42,44,8,0x202023);
        symbol(x+30,y+122,8,0xff8491);
        label(x+62,y+113,tools[i],1);
        ink(x+62,y+133,i==10?"Google Mail / Brave web app":"System tools",1,0xbdbbc4);
        buttons[count++]=(struct button){x+18,y+114,w-42,first_match}; row++;
        break;
    }
    if (*query) {
        // Prefer names over descriptive matches. One full-width result per row.
        for (int pass=0;pass<2;pass++) for (int app=FILES;app<=LAST_APP+1+extras && row<limit;app++) {
            bool dragon=app==LAST_APP+1;
            int id=app-LAST_APP-2;
            struct entry *e=id>=0?&extra[id]:NULL;
            const char *name=e?e->name:dragon?"Dragon":app_names[app];
            const char *description=e?(*e->comment?e->comment:"Installed application"):dragon?"Capture clips and screen recordings":descriptions[app];
            bool title=strcasestr(name,query)!=NULL;
            if (pass==0?!title:title || (!strcasestr(description,query) &&
                !(app==NETWORK && strcasestr("wifi wireless adapter ethernet wpa2 wpa3 bluetooth pairing",query)) &&
                !(dragon && strcasestr("replay",query)) && !(app==ZIP_ID && strcasestr("7zip",query)) &&
                !(app==BROWSER_ID && strcasestr("internet",query)) && !(app==VLC_ID && strcasestr("media player",query)) &&
                !(app==PRISM_ID && strcasestr("prism launcher",query)))) continue;
            int key=e?EXTERNAL+id:dragon?CLIPS:LAUNCH+app;
            if (!row) first_match=key;
            int left=x+18,top=y+110+48*row;
            rounded(left,top,w-42,44,8,0x202023);
            if (e && e->image) brand_icon(e->image,e->w,e->h,left+12,top+12,20);
            else if (e || dragon) symbol(left+12,top+12,dragon?5:8,0xff8491);
            else app_icon(app,left+12,top+12);
            char text[70];
            snprintf(text,sizeof text,"%.*s",w>560?40:23,name); label(left+44,top+3,text,1);
            snprintf(text,sizeof text,"%.*s",w>560?48:34,description); ink(left+44,top+23,text,1,0xbdbbc4);
            buttons[count++]=(struct button){left,top+4,w-112,key};
            if (!e && !dragon) {
                bool pinned=pins&(1u<<app);
                rounded(x+w-90,top+6,56,32,8,pinned?0x571722:0x303035);
                label(x+w-(pinned?83:75),top+13,pinned?"Unpin":"Pin",1);
                buttons[count++]=(struct button){x+w-90,top+4,56,PIN+app};
            }
            row++;
        }
    }
    if (!*query) for (int app=FILES;app<=VLC_ID;app++) {
        if (!row) first_match=LAUNCH+app;
        int left=x+18+(row%3)*slot,top=y+112+(row/3)*48;
        rounded(left,top,slot-6,40,7,0x202023);
        bool compact=slot<200;
        int split=slot-(compact?36:66);
        app_icon(app,left+8,top+10);
        label(left+32,top+11,app_names[app],1);
        buttons[count++]=(struct button){left,top+2,split,LAUNCH+app};
        bool pinned=pins&(1u<<app);
        rounded(left+split,top+4,slot-split-10,32,6,pinned?0x571722:0x303035);
        label(left+split+(compact?7:pinned?7:15),top+11,
              compact?(pinned?"-":"+"):(pinned?"Unpin":"Pin"),1);
        buttons[count++]=(struct button){left+split,top+2,slot-split-6,PIN+app};
        row++;
    }
    if (strlen(query)>=3 && row<limit && strcasestr("default apps file associations open with",query)) {
        int t=y+112+48*row;
        if (!row) first_match=DEFAULT_APPS;
        rounded(x+18,t,w-42,40,8,0x222226);
        symbol(x+28,t+10,7,accents[theme]);
        label(x+62,t+11,"Default apps",1);
        buttons[count++]=(struct button){x+18,t+2,w-42,DEFAULT_APPS};
        row++;
    }
    if (strlen(query)>=2 && row<limit && strcasestr("display screen resolution scaling scale night light accessibility high contrast pointer banner",query)) {
        int t=y+112+48*row;
        if (!row) first_match=DISPLAY_PANEL;
        rounded(x+18,t,w-42,40,8,0x222226);
        symbol(x+28,t+10,7,accents[theme]);
        label(x+62,t+11,"Display",1);
        ink(x+w-220,t+11,"Scaling and night light",1,0xbbb9c0);
        buttons[count++]=(struct button){x+18,t+2,w-42,DISPLAY_PANEL};
        row++;
    }
    if (strlen(query)>=2 && row<limit && strcasestr("sound audio volume mixer speaker microphone mute gain",query)) {
        int t=y+112+48*row;
        if (!row) first_match=SOUND_PANEL;
        rounded(x+18,t,w-42,40,8,0x222226);
        symbol(x+28,t+10,7,accents[theme]);
        label(x+62,t+11,"Sound",1);
        ink(x+w-210,t+11,"Output and microphone",1,0xbbb9c0);
        buttons[count++]=(struct button){x+18,t+2,w-42,SOUND_PANEL}; row++;
    }
    if (*query) for (int i=0;i<7 && row<limit;i++) {
        if (!strcasestr(keywords[i],query)) continue;
        if (!row) first_match=TAB+i;
        int left=x+18,top=y+112+row*48;
        rounded(left,top,w-42,40,7,0x202023);
        symbol(left+10,top+10,7,accents[theme]);
        label(left+44,top+11,sections[i],1);
        ink(x+w-120,top+11,"Settings",1,0xbbb9c0);
        buttons[count++]=(struct button){left,top+2,w-42,TAB+i};
        row++;
    }
    if (matches) {
        int start=row;
        for (int i=0;i<matches && i+start<3;i++) {
            int t=y+112+(start+i)*48;
            if (!row && !i) first_match=RESULT+i;
            rounded(x+18,t,w-42,40,8,0x222226);
            symbol(x+28,t+10,4,0xff8491);
            char title[64];
            const char *name=strrchr(hits[i],'/')+1;
            snprintf(title,sizeof title,"%.*s",w>600?32:21,name);
            label(x+62,t+11,title,1);
            const char *relative=hits[i]+strlen(getenv("HOME"))+1;
            int len=(int)(name-relative);
            snprintf(title,sizeof title,"%.*s",len>13?13:len,relative);
            ink(x+w-155,t+11,len?title:"Home",1,0xbbb9c0);
            buttons[count++]=(struct button){x+18,t+2,w-42,RESULT+i};
        }
    } else if (!row) label(x+26,y+136,"No matching apps or files",1);
    rect(x+18,y+262,w-36,1,0x38383c);
    portrait(x+20,y+280);
    char name[26]; snprintf(name,sizeof name,"%.20s",installed?(getenv("USER")?:"User"):"Live session");
    label(x+70,y+290,name,1);
    button(x+w-222,y+282,90,'H',"Home",false);
    button(x+w-126,y+282,108,'4',installed?"Sign out":"Power",false);
    buttons[count-2].key=LAUNCH; buttons[count-1].key=LAUNCH+LAST_APP+1;
}

static void taskbar(void)
{
    if (no_bar) return;
    int top=height-41;
    rounded(4,height-46,52,44,18,0x19191e);
    int tray=52+(no_clock?0:width>=760 && show_date?138:76);
    if (pack_count && width>=760) tray+=78;
    rounded(width-tray-4,height-46,tray,44,18,0x19191e);
    bool wide=width>=760;
    int start=44,x=start+14;
    rounded(8,top,start,36,16,menu?0x601522:0x222226);
    logo(16,top+4,28);

    buttons[count++]=(struct button){8,top,start,START};
    int right=width-8;
    if (!no_clock) {
        int cw=wide && show_date?138:76;
        right-=cw;
        char text[48]; time_t now=time(NULL); struct tm tm; localtime_r(&now,&tm);
        const char *format=clock12?"%I:%M %p":"%H:%M";
        if (wide && show_date) format=month_first?
            (clock12?"%m/%d   %I:%M %p":"%m/%d   %H:%M"):
            (clock12?"%d/%m   %I:%M %p":"%d/%m   %H:%M");
        strftime(text,sizeof text,format,&tm);
        label(right+8,top+9,text,1);
        buttons[count++]=(struct button){right,top,cw,'T'};
    }
    if (pack_count && wide) {
        right-=78;
        char charge[16]; battery_label(charge,sizeof charge);
        int amount=packs[pack_index].percent;
        rounded(right+2,top+11,24,14,3,0xdddddf);
        rect(right+26,top+15,2,6,0xdddddf);
        rect(right+4,top+13,20,10,0x202024);
        if (amount>=0) {
            rect(right+4,top+13,amount/5,10,!strcmp(packs[pack_index].state,"Charging")?0x66edb3:amount<=20?0xff4257:0xdddddf);
            label(right+32,top+9,charge,1);
        } else label(right+36,top+9,"?",1);
        buttons[count++]=(struct button){right,top,76,BATTERY_PANEL};
    }
    int nw=40; right-=nw+4;
    enum link_kind link=network_kind();
    rounded(right,top,nw,36,7,tray_open || view==NETWORK?primary[theme]:0x202024);
    if (link==LINK_WIRELESS) {
        // Wi-Fi glyph, not a claim about the current signal strength.
        int cx=right+20,cy=top+25;
        for (int radius=7;radius<=13;radius+=6)
            for (int j=1;j<=radius;j++) for (int i=-j;i<=j;i++) {
                int d=i*i+j*j;
                if (d<=radius*radius && d>=(radius-2)*(radius-2)) rect(cx+i,cy-j,1,1,0x66edb3);
            }
        rounded(cx-2,cy-2,5,5,2,0x66edb3);
    } else symbol(right+9,top+8,6,link==LINK_WIRED?0x66edb3:0xdfdce0);

    buttons[count++]=(struct button){right,top,nw,QUICK};
    int n=0;
    for (int i=FILES;i<=LAST_APP;i++) if ((pins&(1u<<i)) || (i<=NOTES_ID && windows[i].open)) n++;
    int slot=clamp((right-x-4)/(n?n:1),24,48);
    if (centered && width>=760) x=clamp((width-slot*n)/2,x+6,right-slot*n-6);
    if (n) rounded(x-4,height-46,slot*n+4,44,18,0x19191e);
    for (int pass=1;pass>=0;pass--) for (int i=FILES;i<=LAST_APP;i++) {
        bool pinned=pins&(1u<<i),open=i<=NOTES_ID && windows[i].open;
        if (pass!=pinned || (!open && !pinned)) continue;
        int w=slot-4;
        bool active=open && (int)view==i;
        rounded(x,top,w,36,14,active?0x581523:open?0x29292c:0x18181b);

        int size=clamp(icon_px[dock_size],15,w);
        if (i<=NOTES_ID) scaled_symbol(x+(w-size)/2,top+(36-size)/2,icons[i],0xffffff,size);
        else brand_icon(brands+(i==BROWSER_ID?5:i-ZIP_ID)*4096,32,32,x+(w-size)/2,top+(36-size)/2,size);


        if (open) {
            int line=active?w-12:windows[i].hidden?10:22;
            rounded(x+(w-line)/2,top+34,line,3,1,active?accents[theme]:0xeeeeee);
        }
        buttons[count++]=(struct button){x,top,w,TASK+i};
        x+=slot;
    }
}


static void setting_row(int x,int y,int w,const char *name,const char *value,int key)
{
    rounded(x,y,w,38,7,0x232326);
    label(x+10,y+10,name,1);
    bool on=!strcmp(value,"On"),off=!strcmp(value,"Off");
    if (on || off) {
        rounded(x+w-54,y+8,44,22,11,on?primary[theme]:0x515158);
        rounded(x+w-(on?30:50),y+11,16,16,8,0xffffff);
    } else {
        int size=0;
        for (const char *s=value;*s;s++) size+=atlas[((*s>=32 && *s<=126?*s:'?')-32)*SMALL];
        ink(x+w-size-10,y+10,value,1,key?0xff8491:0xc3c0c6);
    }
    if (key) buttons[count++]=(struct button){x,y+1,w,key};
}

static void draw_settings(int x,int y,int w,int h)
{
    int side=w>=480?152:105;
    rounded(x+8,y+61,side-8,h-70,9,0x19191c);
    bool roomy=h>=422 && side>=152;
    int extra=roomy?64:0;
    if (roomy) {
        portrait(x+18,y+75);
        char account[14];
        snprintf(account,sizeof account,"%.9s",installed?(getenv("USER")?:"User"):"Live");
        label(x+66,y+76,account,1);
        ink(x+66,y+97,installed?"Local":"Session",1,0xaaaab3);
        buttons[count++]=(struct button){x+14,y+76,side-20,TAB+5};
    }
    int gap=clamp((h-76-extra)/7,36,46);
    for (int i=0;i<7;i++) {
        int top=y+65+extra+i*gap;
        if (category==i) {
            rounded(x+12,top,side-16,36,7,0x3c2128);
            rounded(x+12,top+6,3,24,1,accents[theme]);
        }
        if (roomy) symbol(x+21,top+8,(int[]){4,5,8,3,9,1,6}[i],category==i?0xff96a4:0xb4bac9);
        label(x+(roomy?48:19),top+9,sections[i],1);
        buttons[count++]=(struct button){x+12,top,side-16,TAB+i};
    }
    x+=side+12; w-=side+24; y+=68;
    label(x,y,sections[category],w>300?2:1);
    if (category==5 && w>260) portrait(x+w-48,y);
    if (roomy) {
        static const char *tips[]={"Set the look of your workspace.","Choose how apps appear on your desktop.",
            "Choose local time and clock format.","Typing layout excludes passwords.","Choose how your session handles hardware events.",
            "Manage your local session.","Device information and preferences."};
        ink(x,y+40,tips[category],1,0xbcb9c4);
    }
    y+=roomy?78:46;
    char value[36];
    const char *colors[]={"Crimson","Ember","Rose"};
    const char *speeds[]={"Slow","Normal","Fast"};
    const char *avatars[]={"Profile","Logo","Shell"};
    #define ROW(title,val,key) do { setting_row(x,y,w,title,val,key); y+=roomy?52:44; } while (0)
    #define TOGGLE(title,val,key) ROW(title,(val)?"On":"Off",key)
    switch (category) {
    case 0:
        {
            const char *names[]={"Accent","Wallpaper","Desktop icons","Avatar"};
            const char *values[]={colors[theme],custom[0]?"Custom":plain?"Black":"Waves",
                no_icons?"Hidden":"Visible",custom[1]?"Custom":avatars[avatar]};
            const int keys[]={'P','B',DESKTOP,'A'};
            for (int i=0;i<4;i++) {
                bool import=i==1 || i==3;
                int rw=w-(import?(w>=320?102:42):0);
                rounded(x,y,rw,40,8,0x232326);
                int px=x+8;
                if (!i) rounded(px,y+6,44,28,7,accents[theme]);
                if (i==1 || i==2) {
                    if (contrast) rect(px,y+6,44,28,0);
                    else if (custom[0]) blit_photo(photos[0],px,y+6,44,28,false);
                    else if (!plain && cache) blit_photo((struct picture){width,height,cache},px,y+6,44,28,false);
                    else rect(px,y+6,44,28,0);
                    if (i==2 && !no_icons) for (int j=0;j<3;j++) rect(px+3,y+9+j*8,7,5,0xeeeeee);
                }
                if (i==3) portrait(px+2,y);
                label(x+62,y+11,names[i],1);
                if (rw>=246) ink(x+rw-82,y+11,values[i],1,0xff8491);
                buttons[count++]=(struct button){x,y+2,rw,keys[i]};
                if (import) {
                    rounded(x+rw+6,y,w-rw-6,40,8,0x501823);
                    label(x+rw+16,y+11,w>=320?"+ Import":"+",1);
                    buttons[count++]=(struct button){x+rw+6,y+2,w-rw-6,i==1?WALL_FILE:FACE_FILE};
                }
                y+=roomy?52:44;
            }
        }
        ROW("Icon size",sizes[desk_size],DESKSIZE);
        break;
    case 1:
        ROW("Icon size",sizes[dock_size],DOCKSIZE);
        TOGGLE("Show taskbar",!no_bar,BAR);

        TOGGLE("Show clock",!no_clock,CLOCK);
        TOGGLE("Centre apps",centered,ALIGN);

        ROW("Dragon",capturing()?"Recording":"Open",CLIPS);
        break;
    case 2:
        ROW("Time zone",zones[zone].city,ZONE);
        ROW("Clock format",clock12?"12 hour":"24 hour",CLOCK12);
        TOGGLE("Date if space",show_date,DATE);
        ROW("Date order",month_first?"MM/DD":"DD/MM",REGION);
        if (gated && getuid()!=1000) { ROW("Auto time",access("/etc/bypasser-clock",F_OK)?"Off (owner only)":"On (owner only)",0); }
        else if (gated) { TOGGLE("Auto time",!access("/etc/bypasser-clock",F_OK),AUTO_TIME); }
        else { ROW("Calendar","Open",'T'); }
        break;
    case 3:
        ROW("Pointer speed",speeds[speed],SPEED);
        TOGGLE("Large pointer",big_cursor,POINTER);
        TOGGLE("Left handed",reverse_mouse,REVERSE);
        ROW("Typing",layouts[layout],LAYOUT);
        ROW("Sound","Open",SOUND_PANEL);
        break;
    case 4:
        battery_label(value,sizeof value); ROW("Battery",value,BATTERY_PANEL);
        ROW("Lid close",lid_lock?"Lock":"Do nothing",gated?LID:0);
        ROW("Power key",power_lock?"Lock":"Do nothing",gated?POWERKEY:0);
        snprintf(value,sizeof value,"%d min",minutes[idle]);
        ROW("Auto lock",gated?value:"Installed only",gated?IDLE:0);
        ROW("Session",installed?"Sign out":"Power off",'4');
        break;
    case 5:
        snprintf(value,sizeof value,"%.12s",installed?(getenv("USER")?:"User"):"Live");
        if (gated && getuid()!=1000) { ROW("Role","Standard",0); }
        else if (gated) { TOGGLE("Shield exec",!access("/etc/shield-guard",F_OK),EXEC_GUARD); }
        else { ROW("User",value,0); }
        ROW("Avatar",custom[1]?"Custom":avatars[avatar],'A');
        if (gated) {
            ROW("Password","Change",CHANGE_PASS);
            if (getuid()==1000) { ROW("Local users","Manage",LOCAL_USERS); }
            else { ROW("Screen","Lock now",'L'); }
        }
        if (gated) ROW("Recovery code","Create",RECOVERY_CODE);
        else ROW("Session",installed?"Sign out":"Power off",'4');
        break;
    case 6: {
        char host[65]={0};
        if (gethostname(host,sizeof host)) strcpy(host,"Unknown");
        snprintf(value,sizeof value,"%.*s",w>=350?18:8,host);
        ROW(w>=350?"Device name":"Device",value,(!installed || (gated && getuid()==1000))?DEVICE:0);
        snprintf(value,sizeof value,"%d x %d",width,height);
        ROW("Display",value,DISPLAY_PANEL); ROW("Manager","Open",OPEN_MANAGER);
        ROW("Default apps","Open",DEFAULT_APPS); ROW("Preferences",gated?"Backups":"Reset",gated?BACKUPS:RESET);
        break;
    }
    if (roomy && h>=444 && category==1) ink(x,y+2,"Right-click a taskbar icon to pin or unpin it.",1,0xbcb9c4);
    }
    #undef TOGGLE
    #undef ROW
}
