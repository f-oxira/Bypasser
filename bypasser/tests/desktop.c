#define main desktop_main
#include "../desk.c"
#undef main
#include <assert.h>
#include "../hotkeys.h"

static void canvas(int w,int h)
{
    free(screen);
    width=w; height=h; stride=4*w;
    screen=calloc(h,stride);
    assert(screen);
}

static void supply(const char *file,const char *value)
{
    FILE *f=fopen(file,"w"); assert(f); fprintf(f,"%s\n",value); assert(!fclose(f));
}

int main(int argc,char **argv)
{
    if (argc==2) {
        canvas(960,600);
        char names[]="vda1:1536 vda2:5120";
        char *prompt[]={"disk","1 / 4   System","Empty ext4 or LUKS2 with empty ext4",names};
        char *software[]={"software","Available","Bypasser   /   8 items   /   Page 1",
            "Calculator\tAdd, subtract, multiply and divide\tInstall\nContrast\tCheck text and background accessibility\tInstall\nConverter\tConvert distance, weight and temperature\tInstall"};
        char *wifi[]={"wifi","Networks","wlan0   /   Page 1 of 2","Studio\t-41 dBm   WPA3   Saved\tSelect\nHome 5G\t-55 dBm   WPA2\tSelect\nGuest\tOut of range   Saved\tSelect"};
        char *bt[]={"bluetooth","Networks","Bluetooth on   /   Page 1 of 2","Studio Mouse\t02:00:00:00:00:01  Connected\tSelect\nTravel Keyboard\t02:00:00:00:00:02  Paired\tSelect\nDesk Speaker\t02:00:00:00:00:03  Nearby\tSelect"};
        char *link_info[]={"wifi","Connection","Studio","wlan0    /    WPA3 Personal\nIPv4    192.0.2.20\n-41 dBm    /    5180 MHz"};
        char *save[]={"wifi","Save network","Choose how to store the Wi-Fi key.",""};
        char *controls[]={"bluetooth","Device","Connected   /   Trusted   /   Battery 84%",
            "Disconnect\t02:00:00:00:00:01\tSelect\nUntrust\t02:00:00:00:00:01\tSelect\nRemove\t02:00:00:00:00:01\tSelect"};
        char *manager[]={"manage","Security","1 / 1","Firewall startup: Loaded\nUEFI Secure Boot: Enabled\nRoot mapping: dm-crypt\nApp sandbox: Installed\nCore dumps: Disabled\nSession: Standard user"};
        char *rules[]={"manage","Permissions","discord","11000"};
        char *protection[]={"layout","Disk protection","vda",""};
        char *fixture[]={"manage",getenv("TOOL_TITLE"),getenv("TOOL_ACTION"),getenv("TOOL_ROWS")};
        if (!strcmp(argv[1],"tool") && fixture[1] && fixture[2] && fixture[3]) init_dialog(fixture);
        else if (!strcmp(argv[1],"launcher")) {
            installed=true; action(START); snprintf(query,sizeof query,"%.30s",getenv("TOOL_TITLE"));
        } else if (!strcmp(argv[1],"clipboard")) {
            remember_copies=true; clipboard_set("Project notes",13); clipboard_set("Meeting at 10:30",16);
            action(START); strcpy(query,"clipboard");
        } else if (!strcmp(argv[1],"users")) {
            static char *users[]={"manage","Local users","3 users / Page 1","alex\tOwner\nsam\tStandard\ncharlie\tStandard"};
            init_dialog(users);
        } else if (!strcmp(argv[1],"shot")) {
            assert(!chdir(getenv("HOME"))); action('6'); notify("Screenshot saved in Pictures");
        } else if (!strcmp(argv[1],"protection")) init_dialog(protection);
        else if (!strcmp(argv[1],"permissions")) init_dialog(rules);
        else if (!strcmp(argv[1],"shield")) {
            static char *shield[]={"manage","Shield","Present","No alerts in 148 scanned files\n2026-12-15 14:32"};
            init_dialog(shield);
        }
        else if (!strcmp(argv[1],"manager")) init_dialog(manager);
        else if (!strcmp(argv[1],"recovery")) {
            setenv("USER","alex",1); installed=gated=signin=true; action(RECOVER);
        } else if (!strcmp(argv[1],"account")) {
            setenv("USER","alex",1); installed=gated=true; action('7'); action(TAB+5);
        }
        else if (!strcmp(argv[1],"bt-device")) init_dialog(controls);
        else if (!strcmp(argv[1],"profiles")) init_dialog(save);
        else if (!strcmp(argv[1],"connection")) init_dialog(link_info);
        else if (!strcmp(argv[1],"bluetooth")) init_dialog(bt);
        else if (!strcmp(argv[1],"wifi")) init_dialog(wifi);
        else if (!strcmp(argv[1],"studio")) {
            static char *studio[]={"studio",NULL,"Recording",NULL};
            studio[1]=getenv("TOOL_TITLE"); studio[3]=getenv("TOOL_FRAME");
            assert(studio[1] && studio[3]); init_dialog(studio);
        }
        else if (!strcmp(argv[1],"pdf")) {
            static char *page_dialog[]={"pdf","1","",""};
            snprintf(selection,sizeof selection,"%s/page.png",getenv("HOME"));
            assert(!open_document() && editing==GALLERY);
            init_dialog(page_dialog); pdf_page=true;
        }
        else if (!strcmp(argv[1],"gallery")) {
            strcpy(selection,"previews/desktop/start-menu.png"); assert(!open_document() && editing==GALLERY);
        } else if (!strcmp(argv[1],"display")) {
            native_w=width; native_h=height; physical=screen; pitch=stride;
            action(DISPLAY_PANEL);
        } else if (!strcmp(argv[1],"atlas")) {
            assert(!chdir(getenv("HOME"))); action('6');
        } else if (!strcmp(argv[1],"battery")) {
            pack_count=1; packs[0]=(struct pack){"BAT0","Charging",78,2280,94};
            tray_open=battery_panel=true;
        } else if (!strcmp(argv[1],"mixer")) {
            tray_open=sound_panel=mix_panel=true;
            int gains[]={65,80,40,95,30,55,90,75};
            for (int i=0;i<MIX_COUNT;i++) {
                mix_adjust(i,-100,NULL); mix_adjust(i,gains[i],NULL);
                if (i==0 || i==7) assert(!flock(mix_open(i),LOCK_SH));
            }
        } else if (!strcmp(argv[1],"sound")) {
            tray_open=sound_panel=true; levels[0]=65; levels[2]=50;
            switches[0]=1; switches[2]=0; strcpy(audio_card,"PCH");
        } else if (!strcmp(argv[1],"quick")) {
            notify("Quill: note saved"); notify("Wired network connected");
            tray_open=true; levels[0]=65; levels[1]=80;
        } else if (!strcmp(argv[1],"software")) init_dialog(software);
        else if (!strcmp(argv[1],"login") || !strcmp(argv[1],"lock")) {
            setenv("USER","alex",1);
            installed=gated=true;
            signin=!strcmp(argv[1],"login"); locked=!signin;
            if (locked) strcpy(answer,"sample");
        } else if (!strcmp(argv[1],"clips") || !strncmp(argv[1],"dragon-",7)) {
            if (!strcmp(argv[1],"dragon-sample")) {
                int i=atoi(getenv("DRAGON_SCENE"));
                const char *names[]={"Atlas tour","Desktop setup","Night shift","Quick settings","Split workspace","Window controls"};
                assert(i>=0 && i<6); theme=i%3;
                if (i==0) action('6');
                if (i==1) action('7');
                if (i==2) action(START);
                if (i==3) action(QUICK);
                if (i>=4) { action('2'); strcpy(note,"Dragon / Session notes\n\nNew recording layout\n\n  01   Capture source\n  02   Hotkeys\n  03   Overlays"); used=caret=strlen(note); action('['); action('3'); action(']'); }
                if (i==5) { action('7'); move_window(&windows[SETTINGS],220,64); }
                paint();
                char path[4096]; snprintf(path,sizeof path,"%s/Videos/%s.gif",getenv("HOME"),names[i]);
                FILE *f=fopen(path,"wbx"); assert(f); clip_h=200;
                FILE *tmp=output(false); assert(tmp); rewind(tmp);
                for (int j=0;j<416;j++) fputc(fgetc(tmp),f);
                fclose(tmp);
                for (int j=0;j<200;j++) for (int col=0;col<CW;col++) {
                    uint32_t c=((uint32_t *)(screen+3*j*stride))[3*col];
                    pixels[j*CW+col]=((c>>17)&112)|((c>>12)&12)|((c>>6)&3);
                }
                for (int j=0;j<12;j++) append_frame(f);
                assert(finish_movie(f)); return 0;
            }
            if (strcmp(argv[1],"dragon-position") && strcmp(argv[1],"dragon-separate")) {
                action('2'); action('3'); action('7');
            } else installed=true;
            action(CLIPS);
            if (!strcmp(argv[1],"dragon-source")) { studio_page=2; target=SETTINGS; choose_app=true; }
            if (!strcmp(argv[1],"dragon-capture")) studio_page=1;
            if (!strcmp(argv[1],"dragon-recording")) { studio_page=3; output_mode=1; }
            if (!strcmp(argv[1],"dragon-hotkeys")) studio_page=4;
            if (!strcmp(argv[1],"dragon-overlays")) { studio_page=5; show_keys=show_mouse=true; }
            if (!strcmp(argv[1],"dragon-half")) { studio_page=5; show_mouse=show_keys=half_keys=azerty=true; hud_x=1000; }
            if (!strcmp(argv[1],"dragon-position")) { studio_page=5; show_keys=show_mouse=hud_edit=true; hud_x=650; hud_y=350; }
            if (!strcmp(argv[1],"dragon-separate")) { studio_page=5; separate=show_keys=show_mouse=hud_edit=true; hud_x=100; hud_y=720; mouse_x=830; mouse_y=330; }
            if (studio_page==5) {
                mouse_scan_due=monotime()+60; mouse_buttons=31; mouse_lights=8;
                strcpy(mouse_model,"Example USB gaming mouse");
            }
            if (!strcmp(argv[1],"dragon-player")) { paint(); action(D_PLAY); assert(playing_clip==0); action(' '); }
        } else if (!strcmp(argv[1],"hardware")) {
            static char *hardware[]={"manage","Hardware","1 / 2","Logical CPUs: 8\nRAM: 5.1 of 8.0 GiB available\nLoad 1/5/15 min: 0.21 / 0.30 / 0.42\nDRM render nodes: 1\nConnected outputs: 2\nVideo input nodes: 1"};
            init_dialog(hardware);
        } else if (!strcmp(argv[1],"update-review")) {
            static char *updates[]={"manage","Confirm updates","timer","GitHub v0.3.0 | 4 KiB\nVersion 1 to 2\nPause, resume or restart the countdown.\nReset returns to the chosen duration."};
            init_dialog(updates);
        } else if (!strcmp(argv[1],"update-list")) {
            static char *updates[]={"manage","Update Manager","4 available  |  1/1 | Alerts: off","Verified catalogue: v0.3.0\ncalculator  1 > 2\ncontrast  1 > 2\nconverter  1 > 2\ntimer  1 > 2"};
            init_dialog(updates);
        } else if (!strcmp(argv[1],"updates")) {
            static char *updates[]={"manage","GitHub updates","GitHub: notify / Owner","v0.2.1 verified offline\nBuild 311bdc8e05c2 / 1106 MiB"};
            init_dialog(updates);
        } else if (!strcmp(argv[1],"factory")) {
            static char *recovery[]={"manage","Profile recovery","Factory reset available. Restart manually.",
                "Profile reset starts a blank home.\nSwitch exchanges both homes.\nDisable Shield exec for profile changes.\nFactory reset starts a clean OS. No wipe."};
            init_dialog(recovery);
        } else if (!strcmp(argv[1],"versions")) {
            static char *versions[]={"manage","System versions","install","Running: c775b6eb3543\nReady to try: c01764e766b7"};
            init_dialog(versions);
        } else if (!strcmp(argv[1],"backups")) {
            static char *backups[]={"manage","Desktop backups","Appearance and preferences only","saved-n4sv2cm1\t2026-12-15  12:05\nsaved-5j1qfa3m\t2026-12-14  17:22"};
            init_dialog(backups);
        } else if (!strcmp(argv[1],"recycle")) {
            static char *recycle[]={"manage","Recycle Bin","3 items  /  Page 1","Draft.txt\t1,428 B  /  Documents\nTravel photos\tFolder  /  Pictures\nSession.gif\t105,000 B  /  Videos"};
            init_dialog(recycle);
        } else if (!strcmp(argv[1],"defaults")) {
            action(DEFAULT_APPS);
        } else if (!strcmp(argv[1],"accessible")) {
            action(DISPLAY_PANEL); action(ACCESSIBILITY); cursor_color=1; big_cursor=contrast=true;
        } else if (!strcmp(argv[1],"context")) {
            paint(); action(pin_at(680,195));
        } else if (!strcmp(argv[1],"inbox")) {
            notify("Wired network connected"); notify("Atlas: file restored");
            notify("Quill: note saved"); notify("Recording saved");
            action(QUICK); action(HISTORY_PANEL);
        } else if (!strcmp(argv[1],"notes")) {
            focus(NOTES_ID); note_status="Saved";
            strcpy(note,"Weekend plans\n\n1. Sort the holiday photos\n2. Back up the laptop\n3. Try desktop replay\n");
            caret=used=strlen(note);
        } else if (!strcmp(argv[1],"search")) {
            action(START); strcpy(query,"notes");
        } else if (!strcmp(argv[1],"start")) {
            action(START);
        } else if (!strcmp(argv[1],"settings")) {
            action('7'); action(TAB+1);
        } else if (!strcmp(argv[1],"snap")) {
            action('2'); strcpy(note,"Launch checklist\n\n1. Check the network\n2. Review storage\n3. Back up documents\n\nNext: test the new build");
            used=caret=strlen(note); note_status="Saved"; action('[');
            action('3'); action(']');
        } else if (!strcmp(argv[1],"windows")) {
            action('3'); move_window(&windows[SYSTEM],162,64);
            action('7'); move_window(&windows[SETTINGS],300,80);
        } else if (argv[1][0]=='J') { init_dialog(prompt); action(PICK+1); }
        else action(argv[1][0]);
        paint();
        fwrite(screen,stride,height,stdout);
        return 0;
    }
    char cwd[4096]; assert(getcwd(cwd,sizeof cwd));
    assert(!setenv("HOME",cwd,1));
    canvas(960,800); physical=screen; pitch=stride; native_w=width; native_h=height;
    action('7'); action(START); strcpy(query,"scaling"); paint(); action('\r');
    assert(editing==DISPLAY_PANEL && !menu);
    action(ACCESSIBILITY); action(CONTRAST); action(CURSOR_COLOR); action(ALERT_LENGTH); paint();
    contrast=false; cursor_color=alert_length=0; settings(false);
    assert(contrast && cursor_color==1 && alert_length==1);
    action(CONTRAST); action(CURSOR_COLOR); action(CURSOR_COLOR);
    action(ALERT_LENGTH); action(ALERT_LENGTH); action(ACCESSIBILITY);
    for (int i=1;i<=4;i++) {action('+'); paint(); present_display(); assert(scale_index==i);}
    action('+'); assert(width==480 && height==400);
    assert(windows[SETTINGS].x+normal_width(&windows[SETTINGS])<=width);
    action('n'); rect(0,0,width,height,0xffffff); present_display();
    assert(((uint32_t *)physical)[0]==0xfff3d9);
    set_display(0,0); settings(false); assert(warmth==1 && scale_index==4);
    action('0'); action(27); action('Q'); assert(screen==physical && width==960 && !warmth);
    physical=NULL;
    paint(); assert(pin_at(945,640)==DESKTOP_MENU);
    action(DESKTOP_MENU); paint(); assert(editing==DESKTOP_MENU);
    assert(popup_x+236<=width && popup_y+276<=height-bar_height());
    action(DESKTOP_INBOX); paint(); assert(tray_open && history_open); action(27);
    action(DESKTOP_MENU); action(PERSONALISE); assert(view==SETTINGS && category==0);
    action('Q');
    assert(!mkdir("Documents",0700));
    int example=creat("Documents/hello world",0600);
    assert(example>=0 && write(example,"hello",5)==5 && !close(example));
    char *agenda[]={"manage","Tools: Calendar","Set event","1 31 18\nFriday 18 December 2026\nMeeting\n\n"};
    canvas(960,600); init_dialog(agenda); paint();
    assert(hit(240,185)==19000 && action(19017)==NEXT && !strcmp(answer,"day18"));
    memset(answer,0,sizeof answer);
    char *panel_fixture[]={"manage","Tools: Control Panel","Open","> System Manager\n  Device Manager"};
    init_dialog(panel_fixture); paint(); assert(hit(150,240)=='2');
    char *device_fixture[]={"manage","Tools: Device Manager","@Export report","Page 1 / 1\nWi-Fi: Detected"};
    char *service_fixture[]={"manage","Tools: Services Manager","@Pause / allow","> Hardware reports: Allowed / Off"};
    for (int compact=0;compact<2;compact++) for (int service=0;service<2;service++) {
        canvas(compact?480:960,compact?400:600);
        init_dialog(service?service_fixture:device_fixture); paint();
        int details_button=0;
        for (int i=0;i<count;i++) if (buttons[i].key=='d') {
            assert(hit(buttons[i].x+4,buttons[i].y+4)=='d'); details_button++;
        }
        assert(details_button==1 && action('d')==NEXT && !strcmp(answer,"d"));
        memset(answer,0,sizeof answer);
    }
    char *video_fixture[]={"manage","Tools: Device properties","@Troubleshoot","USB / 1-2:1.0\nUSB video: Allowed"};
    for (int compact=0;compact<2;compact++) {
        canvas(compact?480:960,compact?400:600);
        init_dialog(video_fixture); paint();
        int video_button=0;
        for (int i=0;i<count;i++) if (buttons[i].key=='g') {
            assert(hit(buttons[i].x+4,buttons[i].y+4)=='g'); video_button++;
        }
        assert(video_button==1 && action('g')==NEXT && !strcmp(answer,"g"));
        memset(answer,0,sizeof answer);
        video_fixture[2]="Troubleshoot"; paint();
        for (int i=0;i<count;i++) assert(buttons[i].key!='g');
        video_fixture[2]="@Troubleshoot";
    }
    canvas(480,400); init_dialog(agenda); paint(); assert(action(27)==CANCEL);
    dialog=NULL;
    assert(!mkdir(".local",0700) && !mkdir(".local/share",0700) && !mkdir(".local/share/applications",0700));
    FILE *entry=fopen(".local/share/applications/example.desktop","w"); assert(entry);
    fprintf(entry,"[Desktop Entry]\nName=Example\nComment=uniqueentry\nIcon=%s/.sample.png\nType=Application\nExec=/bin/true --new-window --mode=fast %%U\n",cwd);
    fclose(entry);
    installed=true; action(START); strcpy(query,"package manager"); paint(); assert(action('\r')=='K');
    action(START); strcpy(query,"antivirus"); paint(); assert(action('\r')=='T');
    action(START); strcpy(query,"update manager"); paint(); assert(action('\r')=='Z');
    for (int i=0;tools[i];i++) {
        if (!strcmp(tools[i],"Screenshot Tool")) continue;
        action(START); strcpy(query,tools[i]); paint();
        assert(first_match==TOOL_BASE+i);
        int launch=action('\r');
        assert((launch=='^' || launch=='~') && !strcmp(selection,tools[i]));
    }
    assert(!mkdir("Pictures",0700));
    screenshot();
    DIR *photos_dir=opendir("Pictures"); assert(photos_dir);
    bool screenshot_ok=false;
    for (struct dirent *ent;(ent=readdir(photos_dir));) {
        if (strncmp(ent->d_name,"Screen-",7)) continue;
        int shot=openat(dirfd(photos_dir),ent->d_name,O_RDONLY);
        FILE *bmp=fdopen(shot,"rb"); assert(bmp);
        int sw,sh,nc;
        unsigned char *pixels=stbi_load_from_file(bmp,&sw,&sh,&nc,3);
        if (!pixels) fprintf(stderr,"BMP: %s\n",stbi_failure_reason());
        screenshot_ok=pixels && sw==width && sh==height;
        stbi_image_free(pixels); fclose(bmp);
        assert(!unlinkat(dirfd(photos_dir),ent->d_name,0));
    }
    closedir(photos_dir); assert(screenshot_ok && !rmdir("Pictures"));
    notice_count=0; banner_until=0;
    action(START); strcpy(query,"uniqueentry"); paint();
    assert(extras==1 && extra[0].image && first_match==EXTERNAL);
    assert(action('\r')=='G' && !strcmp(selection,"/bin/true")); installed=false;
    assert(!strcmp(launch_flags,"--new-window --mode=fast"));
    char unsafe[]="[Desktop Entry]\nName=Unsafe\nType=Application\nExec=/bin/true --arg=$(false)\n";
    FILE *bad_entry=fmemopen(unsafe,strlen(unsafe),"r"); struct entry bad={0};
    assert(bad_entry && !read_entry(bad_entry,&bad)); fclose(bad_entry);
    action(START); strcpy(query,"file explorer"); paint(); assert(first_match==LAUNCH+FILES); action(27);
    action(START); strcpy(query,"notes"); paint(); assert(first_match==LAUNCH+NOTES_ID); action(27);
    action(START); strcpy(query,"clips"); paint(); assert(first_match==CLIPS); action(27);
    paint(); action(pointer_down(width-100,height-25)); assert(tray_open);
    paint(); assert(action(hit(111,80))=='F' && !tray_open);
    action(QUICK); paint(); assert(action(hit(231,80))=='Y' && !tray_open);
    action(QUICK);
    assert(!wireless_card("BT:bad") && !wireless_card("BT:00:11:22:33:44:zz"));
    select_card("BT:01:23:45:67:89:AB");
    assert(!strcmp(getenv("BYPASSER_A2DP"),"01:23:45:67:89:AB"));
    assert(!strcmp(getenv("ALSA_CONFIG_PATH"),"/etc/bluetooth-alsa.conf"));
    select_card(""); assert(!getenv("BYPASSER_A2DP") && !getenv("ALSA_CONFIG_PATH"));
    action(SOUND_PANEL); paint(); assert(sound_panel && !card_present("../bad"));
    action(MIX_PANEL); paint(); assert(mix_panel);
    action(MIX_DOWN); assert(mix_adjust(0,0,NULL)==95 && mix_adjust(1,0,NULL)==100);
    action(MIX_DOWN+1); assert(mix_adjust(0,0,NULL)==100);
    int stream=mix_open(1),active=0; assert(stream>=0 && !flock(stream,LOCK_SH));
    assert(mix_adjust(1,-120,&active)==0 && active);
    close(stream); assert(mix_adjust(1,110,&active)==100 && !active);
    action(MIX_PANEL); assert(!mix_panel);
    char *mixer_dialog[]={"mixer","","",""};
    init_dialog(mixer_dialog); paint(); action(MIX_DOWN+2);
    assert(mix_adjust(1,0,NULL)==95 && action(MIX_PANEL)==CANCEL);
    dialog=NULL;
    action(SOUND_PANEL); assert(!sound_panel && tray_open);
    notify("Test"); paint(); action(QUIET); assert(quiet_mode);
    notify("Silent"); assert(!banner_until && notice_count==2);
    for (int i=0;i<40;i++) notify("Background test");
    assert(notice_count==32 && !banner_until);
    action(HISTORY_PANEL); paint(); assert(history_open);
    for (int i=0;i<7;i++) action(HISTORY_NEXT);
    assert(notice_page==28); paint();
    for (int i=0;i<4;i++) action(DISMISS_NOTICE);
    assert(notice_page==24 && notice_count==28);
    action(HISTORY_PREV); assert(notice_page==20);
    notify("New"); assert(!notice_page); action(DISMISS_NOTICE);
    assert(!strcmp(notices[0],"Background test"));
    action(HISTORY_BACK); assert(!history_open && tray_open);
    action(CLEAR_ALL); assert(!notice_count); action(QUIET); action(27); assert(!tray_open);
    assert(!mkdir(".local/share/bpm",0700));
    installed=true;
    supply(".local/share/bpm/.github-status","App updates available: 3");
    assert(!truncate(".local/share/bpm/.github-status",strlen("App updates available: 3")));
    update_notice(); update_notice(); assert(notice_count==1);
    action(QUICK); action(HISTORY_PANEL); paint();
    int review=0;
    for (int i=0;i<count;i++) if (buttons[i].key==REVIEW_UPDATES)
        review=hit(buttons[i].x+8,buttons[i].y+10);
    assert(review && action(review)=='Z' && !history_open && !tray_open);
    assert(!unlink(".local/share/bpm/.github-status")); update_notice();
    supply(".local/share/bpm/.github-status","App updates available: 3");
    assert(!truncate(".local/share/bpm/.github-status",strlen("App updates available: 3")));
    update_notice(); assert(notice_count==2); installed=false;
    dismiss_notice(0); dismiss_notice(0);
    assert(!mkdir(".power",0700) && !mkdir(".power/BAT0",0700) && !mkdir(".power/mouse",0700));
    supply(".power/mouse/type","Battery"); supply(".power/mouse/scope","Device");
    supply(".power/BAT0/type","Battery"); supply(".power/BAT0/status","Discharging");
    supply(".power/BAT0/energy_full","8000"); supply(".power/BAT0/energy_now","800");
    supply(".power/BAT0/energy_full_design","10000"); supply(".power/BAT0/time_to_empty_now","600");
    read_power(".power"); read_power(".power");
    assert(pack_count==1 && packs[0].percent==10 && packs[0].health==80 && packs[0].seconds==600);
    assert(notice_count==1); action(BATTERY_PANEL); paint(); assert(battery_panel);
    action(WARN_LEVEL); warning=0; settings(false); assert(warning==2);
    action(27); assert(!tray_open && !battery_panel);
    supply(".power/BAT0/status","Charging"); supply(".power/BAT0/capacity","56");
    read_power(".power"); assert(!low_announced && packs[0].percent==56 && packs[0].seconds<0);
    supply(".power/BAT0/present","0"); read_power(".power"); assert(!pack_count);
    action(START); strcpy(query,"microphone"); paint(); action('\r');
    assert(tray_open && sound_panel && !menu); action(27);
    action(START); strcpy(query,"HELLO"); paint();
    assert(matches==1 && action('\r')=='E' && strstr(selection,"Documents/hello world"));
    action('7'); action(DEVICE); paint(); action('-'); action('\r');
    assert(editing && problem && valid_device("lab-23",6) && !valid_device("ab/c",4));
    action(27);
    assert(!rename(".sample.png","photo.png"));
    strcpy(selection,"photo.png"); assert(!open_document() && editing==GALLERY); paint();
    for (int i=0;i<4;i++) { action('r'); action('+'); paint(); }
    assert(turn==0 && zoom==3); action(27); assert(!image_data && !editing);
    action(WALL_FILE); action(BROWSE); paint(); action('B'); action('\r');
    assert(!editing && custom[0]);
    action(FACE_FILE); strcpy(field,"Documents/hello world"); action('\r'); assert(problem && editing);
    strcpy(field,"photo.png"); action('\r'); assert(custom[1]);
    assert(!unlink("photo.png"));
    custom[0]=custom[1]=false; settings(false); paint();
    assert(custom[0] && custom[1] && photos[1].w==256 && photos[0].w==960);
    action(RESET); action('Q');
    for (int app=BROWSER_ID;app<=LAST_APP;app++) {
        action(START); paint();
        assert(action(LAUNCH+app)==app_keys[app] && !menu);
        if (DEFAULT_PINS & (1u<<app)) {
            assert(pins&(1u<<app)); action(PIN+app); assert(!(pins&(1u<<app)));
        }
        action(PIN+app);
        pins=0; settings(false); paint();
        assert((pins&(1u<<app)) && action(TASK+app)==app_keys[app]);
    }
    action(START); strcpy(query,"minecraft"); paint(); assert(action('\r')=='@');
    action(START); action('v'); action('l'); action('c'); paint();
    assert(action('\r')=='0' && !menu);
    action(RESET);
    struct input_event e={.type=EV_KEY,.code=KEY_LEFTMETA,.value=1};
    assert(hotkey(&e)=='S');
    e.code=KEY_RIGHTMETA; assert(hotkey(&e)=='S');
    e.code=KEY_SEARCH; assert(hotkey(&e)=='S');
    e.value=2; assert(!hotkey(&e));
    e.code=KEY_POWER; assert(!hotkey(&e));
    e.value=1; assert(hotkey(&e)=='P' && !hardware('P'));
    e.type=EV_SW; e.code=SW_LID; assert(hotkey(&e)=='L' && !hardware('L'));
    e.value=0; assert(!hotkey(&e));
    e.type=EV_KEY; e.code=KEY_A; e.value=1; assert(!hotkey(&e));
    for (int code=BTN_SIDE;code<=BTN_TASK;code++) {
        e.code=code; e.value=1; assert(!hardware(hotkey(&e)));
        assert(mouse_lights==(1<<(code-BTN_LEFT)));
        e.value=0; assert(!hardware(hotkey(&e)) && !mouse_lights);
    }
    assert(!mkdir(".input",0700));
    assert(!mkdir(".input/mouse0",0700));
    assert(!mkdir(".input/mouse0/device",0700));
    assert(!mkdir(".input/mouse0/device/capabilities",0700));
    supply(".input/mouse0/device/name","Test Mouse");
    supply(".input/mouse0/device/capabilities/key","1f0000 0 0 0 0");
    detect_mouse(".input"); assert(mouse_buttons==31 && !strcmp(mouse_model,"Test Mouse"));
    supply(".input/mouse0/device/capabilities/key","ab ff0000 0 0 0 0");
    detect_mouse(".input"); assert(mouse_buttons==255);
    assert(!unlink(".input/mouse0/device/capabilities/key"));
    detect_mouse(".input"); assert(mouse_buttons==3);
    action(hardware('S')); paint(); assert(menu);
    action('s'); action('e'); action('t'); paint();
    assert(first_match==LAUNCH+SETTINGS);
    action('\r'); assert(!menu && view==SETTINGS);
    for (int i=0;i<7;i++) { action(TAB+i); paint(); assert(category==i); }
    action(TAB+1); action(BAR); paint(); assert(no_bar && bar_height()==0);
    action(keyboard(0)); paint(); assert(menu);
    action(PIN+NOTES_ID); action(PIN+SYSTEM);
    no_bar=false; pins=0; settings(false);
    assert(no_bar && (pins&(1u<<NOTES_ID)) && (pins&(1u<<SYSTEM)));
    action(27); action(BAR); paint();
    action(PIN+NETWORK); paint();
    assert(!action(TASK+NOTES_ID) && view==NOTES_ID);
    keyboard('Q'); keyboard('a'); keyboard(19); assert(!dirty && used==2);
    action(1901); action(1903); assert(!strcmp(clipboard,"Qa"));
    keyboard(24); assert(!used); keyboard(26); assert(used==2); keyboard(25); assert(!used);
    action(1922); assert(used==2); keyboard(4); keyboard(2); keyboard(3);
    assert(!strcmp(clipboard,"a")); keyboard(4); keyboard(6);
    action(START); action(keyboard(22)); assert(!strcmp(query,"a"));
    action('b'); action(keyboard(3)); assert(!strcmp(clipboard,"ab")); action(27);
    action('Q'); action('2'); assert(used==2 && !memcmp(note,"Qa",2)); action('Q');
    unlink("Documents/Notes.txt");
    assert(action(TASK+FILES)==0 && view==FILES);
    action(PIN+FILES); paint(); assert(windows[FILES].open);
    action('Q'); assert(!windows[FILES].open);
    action(RESET); action(TAB); action('Q'); assert(view==HOME);
    int guard_pair[2];
    assert(!socketpair(AF_UNIX,SOCK_SEQPACKET,0,guard_pair));
    int original_auth=auth_fd;
    auth_fd=guard_pair[0];
    gated=installed=true;
    assert(!system("mkdir -p .local/share/bypasser-shield/definitions && touch .local/share/bypasser-shield/definitions/main.cvd"));
    assert(send(guard_pair[1],"\0",1,0)==1);
    unsigned char request[3];
    if (getuid()==1000) {
    action(EXEC_GUARD);
    assert(recv(guard_pair[1],request,3,MSG_DONTWAIT)==3 && !request[0] && request[1]=='G');
    } else { action(EXEC_GUARD); assert(recv(guard_pair[1],request,3,MSG_DONTWAIT)<0); }
    close(guard_pair[0]); close(guard_pair[1]); auth_fd=original_auth;
    gated=installed=true; action(LID); action(POWERKEY);
    assert(hardware('P')=='L' && hardware('L')=='L');
    gated=installed=false; action(RESET);
    paint();
    action(pointer_down(width-52,height-24)); paint();
    assert(calendar && pointer_down(20,20)=='T');
    action(27); assert(!calendar && view==HOME);
    assert(hit(20,20)=='J'  && action('j')=='J');
    installed=true; paint();
    assert(hit(20,20)=='6' && action('j')==0);
    installed=false; paint();
    action(hit(20,66)); paint();
    assert(view==FILES && lists[FILES].total==1);
    action('a'); paint();
    assert(action('a')=='E' && !strcmp(selection,"hello world"));
    action(OPTIONS); paint(); assert(editing==FILE_MENU); action('c');
    action('u'); action('v'); assert(!access("hello world",F_OK));
    action('v'); assert(!strcmp(lists[FILES].notice,"Name exists"));
    paint(); int fx=windows[FILES].x+30,fy=windows[FILES].y+110;
    assert(start_drop('B',fx,fy+43)); assert(update_drop(fx,fy+43,true)=='B');
    assert(start_drop('B',fx,fy+43)); update_drop(fx,fy,false); paint();
    update_drop(fx,fy,true); assert(editing==MOVE_CONFIRM); paint();
    action(27); assert(!editing && !access("hello world",F_OK));
    paint(); assert(start_drop('B',fx,fy+43)); update_drop(fx,fy,true);
    action('\r'); assert(!strcmp(lists[FILES].notice,"Name exists"));
    assert(!rename("hello world","move-test")); refresh(); paint();
    assert(start_drop('B',fx,fy+43)); update_drop(fx,fy,true); action('\r');
    assert(!access("Documents/move-test",F_OK) && access("move-test",F_OK));
    action('A'); paint(); assert(start_drop('B',fx,fy+43));
    update_drop(fx+90,fy+190,true); assert(editing==MOVE_CONFIRM); action('\r');
    assert(!rename("../move-test","../hello world")); action('U');
    action(OPTIONS+1); action('r'); strcpy(field,"Documents"); action('\r'); assert(problem && editing);
    strcpy(field,"renamed"); action('\r'); assert(!access("renamed",F_OK));
    action(OPTIONS+1); action('d'); action('\r'); assert(access("renamed",F_OK));
    assert(!close(creat("renamed",0600)));
    action(BIN_LIST); action('1'); assert(!strcmp(lists[FILES].notice,"Name exists"));
    struct stat check;
    assert(!stat("renamed",&check) && check.st_size==0 && !unlink("renamed"));
    action(BIN_LIST); paint(); assert(item_count==1); action('1'); assert(!access("renamed",F_OK));
    action(OPTIONS+1); action('x'); action('a'); action('v'); assert(!access("renamed",F_OK));
    char sample[6]={0}; example=open("renamed",O_RDONLY);
    assert(example>=0 && read(example,sample,5)==5 && !strcmp(sample,"hello") && !close(example));
    assert(!unlink("renamed")); action('u');
    action('N'); paint(); strcpy(field,"../bad"); action('\r'); assert(editing && problem);
    strcpy(field,"New folder"); action('\r'); assert(!editing && !rmdir("New folder"));
    action('7'); action('a'); action('p'); paint();
    action('b'); paint(); assert(plain && screen[0]==0);
    plain=false; avatar=theme=0; settings(false);
    assert(plain); action('b'); assert(!plain);
    assert(avatar==1 && theme==1);
    action('5'); paint();
    assert(view==NETWORK && action('X')=='X');
    assert(action('i')=='I');
    if (lists[NETWORK].total>0) assert(action('A')=='W' && *selection);
    action('3'); paint(); assert(action('i')=='3' && action('v')=='v');
    action(LAYOUT); action(REGION); assert(month_first && layout_key('@')=='"');
    action(LAYOUT); assert(layout_key('Y')=='Z');
    action(ZONE); assert(zone==1); set_zone(0); settings(false); assert(zone==1);
    assert(layout==2 && month_first); action(LAYOUT); action(REGION);
    set_zone(0); settings(true);
    assert(depth==4);
    for (int i=0;i<4;i++) {
        char path[8]; snprintf(path,sizeof path,"%d",i);
        assert(!close(creat(path,0600)));
    }
    action('6'); action('r'); action('>');
    assert(lists[FILES].page==4);
    action('5'); action('7'); action(TASK+FILES);
    assert(view==FILES && lists[FILES].page==4);
    paint(); assert(hit(66,height-26)==TASK+FILES);
    action(TASK+FILES); assert(windows[FILES].hidden && view==SETTINGS);
    action('m'); assert(windows[SETTINGS].hidden && view==NETWORK);
    action('Z'); paint(); assert(windows[NETWORK].full);
    action('Z'); assert(!windows[NETWORK].full);
    canvas(960,600);
    action('3'); paint();
    struct window *syswin=&windows[SYSTEM];
    move_window(syswin,150,10);
    assert(pointer_down(470,339)==DRAG && resizing);
    drag_motion(642,402,true);
    assert(!dragging && normal_width(syswin)==500 && normal_height(syswin)==399);
    assert(pointer_down(175,34)==DRAG);
    drag_motion(0,112,false); paint(); assert(pending_snap==-1);
    drag_motion(0,112,true); paint(); assert(syswin->snap==-1);
    int sx,sy,sw,sh;
    bounds(SYSTEM,&sx,&sy,&sw,&sh);
    assert(sx==left_edge() && sw==410 && sh==554);
    action(']'); bounds(SYSTEM,&sx,&sy,&sw,&sh); assert(sx+sw==width);
    action(']'); assert(syswin->snap==0 && normal_width(syswin)==500);
    assert(pointer_down(syswin->x+18,syswin->y+18)==DRAG);
    drag_motion(450,0,true); assert(syswin->full);
    action('Z'); action('M');
    action('6'); paint();
    int x=windows[FILES].x,y=windows[FILES].y;
    assert(hit(x+44,y+210)==ATLAS_HOME+1);
    assert(hit(x+45,y+78)=='U');
    action(ATLAS_HOME+1); char subdir[4096]; assert(getcwd(subdir,sizeof subdir) && strstr(subdir,"/Documents"));
    action(ATLAS_HOME);
    assert(pointer_down(x+20,y+22)==DRAG && dragging);
    move_window(&windows[FILES],5000-dx,5000-dy); dragging=false;
    assert(windows[FILES].x==width-normal_width(&windows[FILES]) && windows[FILES].y==height-bar_height()-normal_height(&windows[FILES]));
    paint();
    action(pointer_down(width-20,windows[FILES].y+22));
    assert(!windows[FILES].open && depth==3 && lists[FILES].entries==NULL);
    action('\t'); assert(view==stack[depth-1]);
    action('4'); paint(); assert(action('y')=='4');
    action(27); assert(view==HOME && action('y')==0);
    assert(!action('2') && view==NOTES_ID);
    canvas(768,1366); paint();
    canvas(480,400);
    assert(!idle_lock(10,310));
    gated=installed=true;
    assert(!mkdir("Videos",0700));
    action(keyboard(11)); assert(clip_panel && !replay);
    duration=0; action(RECORD); assert(replay && !clip_panel);
    for (int i=0;i<53;i++) { next_frame=0; sample_screen(); }
    assert(frames==50 && head==3);
    action(keyboard(11)); paint(); assert(clip_panel && !strcmp(clip_status,"Saved in Videos"));
    assert(!idle_lock(10,309));
    remember_copies=true;
    clipboard_set("prior",5);
    clipboard_set("test",4);
    assert(!strcmp(clip_recent[1],"prior"));
    assert(idle_lock(10,310) && locked && !replay && !clip_panel);
    assert(!clipboard[0] && !can_swap && !remember_copies && !clip_recent[1][0]);
    locked=false;
    action(CLIPS); paint(); assert(video_count==1);
    action(D_PLAY); assert(playing_clip==0 && play_frames==50); paint();
    action(' '); assert(paused); action('f'); assert(cinema); paint();
    action(27); assert(!cinema); action(27); assert(playing_clip<0);
    supply("Videos/demo.mp4","placeholder"); action(D_REFRESH); paint();
    assert(video_count==2 && action(D_PLAY+1)=='E' && file_handler(selection)=='V');
    assert(!unlink("Videos/demo.mp4"));
    for (int i=0;i<6;i++) { action(D_PAGE+i); paint(); assert(studio_page==i); }
    action(D_KEYS); action(D_MOUSE); action(D_HALF); action(D_LAYOUT); action(D_POS);
    assert(show_keys && show_mouse && half_keys && azerty && hud_edit);
    paint(); assert(hud_grab(hud_item.x+3,hud_item.y+3));
    hud_move(width+10,-20,true); assert(hud_x==1000 && !hud_y && !hud_drag);
    hud_x=0; settings(false); assert(hud_x==1000 && !hud_y);
    action(D_GROUP); paint(); assert(separate && hud_grab(hud_device.x+2,hud_device.y+2));
    hud_move(10,10,true); assert(!mouse_x && !mouse_y && hud_x==1000);
    action(D_POS); assert(!hud_edit);
    action(D_PAGE+2); action(D_APPS); paint(); action(D_SOURCE+NOTES_ID);
    assert(studio_page==1 && target==NOTES_ID); paint();
    action(SHORT_KEY); action(LONG_KEY);
    assert(quick!=continuous && quick!=0 && continuous!=1);
    duration=8; target=NOTES_ID; assert(capacity()==18000);
    action(27); action(DESKSIZE); action(DOCKSIZE); action(DOCKSIZE);
    assert(desk_size==2 && dock_size==0);
    duration=target=quick=0; continuous=1; desk_size=dock_size=1;
    settings(false);
    assert(desk_size==2 && dock_size==0 && target==NOTES_ID && capacity()==18000 && quick!=continuous);
    action(keyboard(combos[continuous])); assert(movie && !replay);
    paint(); assert(next_frame>0);
    next_frame=0; paint();
    action(keyboard(combos[continuous])); assert(!movie && clip_panel);
    action(27); action(RESET);
    action(DEFAULT_APPS); paint(); assert(editing==DEFAULT_APPS);
    action(IMAGE_APP); action(TEXT_APP); action(HTML_APP);
    file_preferences=0; settings(false); assert(file_preferences==7);
    assert(file_handler("demo.HTML")=='R');
    strcpy(selection,"demo.jpg"); assert(open_document()=='E' && file_handler(selection)=='V');
    action('0'); action(27); assert(!editing && !file_preferences);
    assert(file_handler("demo.PDF")=='P' && file_handler("test.docx")=='D');
    assert(file_handler("demo.mp4")=='V' && file_handler("test.ZIP")=='A');
    signin=true;
    paint(); assert(hit(326,335)==OFF && hit(160,335)==RECOVER);
    assert(!action(RECOVER) && recovery_stage==1);
    for (int i=0;i<32;i++) action('a');
    action('\r'); assert(recovery_stage==2 && !*answer); paint();
    action(RECOVER); assert(!recovery_stage && !*recovery_secret && !*replacement);
    assert(action('A')==0 && answer[0]=='A');
    assert(!action(27) && answer[0]=='A'); action(127); assert(!*answer);
    signin=false; action('l'); paint();
    assert(!action(TASK+FILES) && locked && !windows[FILES].open);
    assert(locked && hit(240,335)!=OFF && hit(240,290)==ACCEPT);
    action('A'); assert(!action(27) && locked && answer[0]=='A'); clear_secret();
    gated=installed=locked=false;
    char *manage[]={"manage","Drivers","1 / 1","PCI   /   3 devices"};
    init_dialog(manage); paint(); assert(action('3')==NEXT && answer[0]=='3'); clear_secret();
    char *update_list[]={"manage","Update Manager","2 available","Verified catalogue: v1.0.0\ncalculator 1 > 2\ntimer 1 > 2"};
    init_dialog(update_list); paint();
    int ux=(width-(width>=700?660:456))/2,uy=(height-374)/2;
    int uw=width>=700?660:456;
    assert(hit(ux+uw-100,uy+160)=='1' && hit(ux+uw-100,uy+202)=='2');
    assert(hit(ux+uw-100,uy+330)=='a' && hit(ux+40,uy+330)=='r');
    assert(action('a')==NEXT && answer[0]=='a'); clear_secret();
    update_list[3]="No matching updates"; paint();
    assert(hit(ux+uw-100,uy+330)!='a');
    char *hardware[]={"wifi","Hardware","Radio hardware",
        "Wi-Fi   /   1 detected\nDriver: iwlwifi\nBluetooth   /   1 detected\nDriver: btusb\nFirmware inventory: 14 files\nBluetooth audio: installed"};
    init_dialog(hardware); paint(); assert(action(27)==CANCEL);
    char *pairing[]={"bluetooth","Passkey","Confirm device","Submit"};
    init_dialog(pairing); paint();
    action('A'); assert(!*answer);
    for (int i=0;i<5;i++) action('0');
    assert(!action(NEXT)); action('7'); assert(action(NEXT)==NEXT && !strcmp(answer,"000007"));
    clear_secret(); pairing[1]="PIN code"; action('a'); action('2'); action(127); action('1');
    assert(!strcmp(answer,"a1") && action(NEXT)==NEXT); clear_secret();
    char *save[]={"wifi","Save network","Choose storage.",""};
    init_dialog(save); paint(); assert(action('e')==NEXT && answer[0]=='e'); clear_secret();
    save[1]="Profile password"; save[3]="Continue"; paint();
    for (int i=0;i<11;i++) action('x');
    assert(!action(NEXT)); action('1'); assert(action(NEXT)==NEXT); clear_secret();
    char *store[]={"software","Available","Bypasser","Calculator\tBasic arithmetic\tInstall"};
    init_dialog(store); paint(); assert(action(hit(390,175))==NEXT && answer[0]=='1');
    assert(action(27)==CANCEL); answer[0]=0;
    char *restore[]={"software","Manage","calculator","Current: 2  /  Saved: 1"};
    init_dialog(restore); paint(); assert(action('r')==NEXT && answer[0]=='r'); clear_secret();
    char *protection[]={"layout","Disk protection","vda",""};
    init_dialog(protection); paint(); assert(!action('\r') && !action('x'));
    assert(action('e')==NEXT && answer[0]=='e'); clear_secret();
    assert(action('p')==NEXT && answer[0]=='p'); clear_secret();
    char names[]="vda1:1536 vda2:5120 vda3:800";
    char *prompt[]={"disk","1 / 4   System","Select system",names};
    init_dialog(prompt); paint();
    assert(!strcmp(capacities[0],"1.5 GiB") && !strcmp(capacities[2],"800 MiB"));
    assert(hit(212,190)==PICK+1);
    action(PICK+1); assert(!strcmp(answer,"vda2"));
    action('>'); action(PICK); assert(!strcmp(answer,"vda3"));
    assert(action(27)==CANCEL && action('\r')==NEXT);
    char *secret[]={"secret","Password","Choose password",""};
    init_dialog(secret); disk_count=0; answer[0]=0;
    for (int i=0;i<65;i++) action('A');
    paint(); assert(action(NEXT)==0 && too_long);
    action(127); assert(action(NEXT)==NEXT && strlen(answer)==64);
    // Aggregate samples are live, while selectable process rows remain fixed.
    assert(!mkdir("metric-proc",0700));
    supply("metric-proc/stat","cpu 20 0 10 70 0 0 0 0");
    supply("metric-proc/meminfo","MemTotal: 1000 kB\nMemAvailable: 600 kB");
    struct task_metrics metrics={0};
    assert(task_read_metrics("metric-proc",&metrics));
    assert(!metrics.have_cpu && metrics.have_mem && metrics.mem==40);
    supply("metric-proc/stat","cpu 50 0 20 130 0 0 0 0");
    assert(task_read_metrics("metric-proc",&metrics));
    assert(metrics.have_cpu && metrics.cpu==40 && metrics.count==2);
    supply("metric-proc/meminfo","MemTotal: 1000 kB");
    assert(!task_read_metrics("metric-proc",&metrics));
    supply("metric-proc/meminfo","MemTotal: 1000 kB\nMemAvailable: 1200 kB");
    assert(!task_read_metrics("metric-proc",&metrics));
    supply("metric-proc/meminfo","MemTotal: 1000 kB\nMemAvailable: 600 kB");
    supply("metric-proc/stat","cpu malformed");
    assert(!task_read_metrics("metric-proc",&metrics));
    for (int i=0;i<40;i++) {
        char data[128]; snprintf(data,sizeof data,"cpu %d 0 20 130 0 0 0 0",51+i);
        supply("metric-proc/stat",data); assert(task_read_metrics("metric-proc",&metrics));
    }
    // Exercise the parser against a real same-user process as well as the
    // synthetic PID-reuse fixture below.
    FILE *self=fopen("/proc/self/stat","r"); assert(self);
    char self_line[4096]; assert(fgets(self_line,sizeof self_line,self)); fclose(self);
    char *self_rest=strrchr(self_line,')'); assert(self_rest && self_rest[1]==' ');
    self_rest+=2;
    char *self_fields[20];
    for (int i=0;i<20;i++) self_fields[i]=strsep(&self_rest," ");
    unsigned long long self_start; assert(task_number(self_fields[19],&self_start));
    char self_row[128];
    snprintf(self_row,sizeof self_row,"test\t%ld\tRunning\t0%%\t0 MB\t%llu",(long)getpid(),self_start);
    task_init_processes(self_row); task_read_processes("/proc",0,false);
    assert(task_processes[0].available && task_processes[0].start==self_start);
    assert(!mkdir("metric-proc/700",0700));
    task_init_processes("demo\t700\tRunning\t2.5%\t23 MB\t123");
    supply("metric-proc/700/stat","700 (demo) R 1 2 3 4 5 6 7 8 9 10 20 5 13 14 15 16 17 18 123 20 1024 22");
    task_read_processes("metric-proc",0,false);
    assert(task_processes[0].available && !task_processes[0].have_cpu);
    assert(task_processes[0].memory_mb==1024*(unsigned long long)sysconf(_SC_PAGESIZE)/1048576);
    supply("metric-proc/700/stat","700 (demo) S 1 2 3 4 5 6 7 8 9 10 25 10 13 14 15 16 17 18 123 20 2048 22");
    task_read_processes("metric-proc",100,true);
    assert(task_processes[0].available && task_processes[0].have_cpu &&
           task_processes[0].cpu_tenths==100 && task_processes[0].state=='S');
    supply("metric-proc/700/stat","700 (reused) R 1 2 3 4 5 6 7 8 9 10 99 99 13 14 15 16 17 18 124 20 2048 22");
    task_read_processes("metric-proc",100,true);
    assert(!task_processes[0].available && !task_processes[0].baseline);
    unlink("metric-proc/700/stat"); rmdir("metric-proc/700");
    task_live=metrics; task_live.attempted=true;
    char *task[]={"manage","Tools: Task Manager","14 32 1 1 1 1 -1 0 m",
        "Logical processors: 4\nLoad average: 0.5\nVisible processes: 1\nTotal: 1 GiB\nIn use: 0.5 GiB\nAvailable: 0.5 GiB"};
    init_dialog(task); canvas(480,400); paint();
    canvas(1280,720); paint();
    task[2]="14 32 1 1 1 0 -1 0 m";
    task[3]="demo\t700\tRunning\t2.5%\t23 MB\t123";
    paint(); assert(strstr(task[3],"demo\t700"));
    unlink("metric-proc/stat"); unlink("metric-proc/meminfo"); rmdir("metric-proc");
    free(screen);
    puts("Window controls, task switching, file paging, preferences, wired controls and power checks passed.");
}
