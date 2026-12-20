#define _GNU_SOURCE
// Bypasser live desktop for Linux virtual consoles.
#include <fcntl.h>
#include <grp.h>
#include <linux/fb.h>
#include <linux/kd.h>
#include <limits.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <termios.h>
#include <unistd.h>

static uint8_t *screen;
static unsigned stride;
static int width,height,theme,avatar;

static void rect(int x, int y, int w, int h, uint32_t color)
{
    if (x<0) { w+=x; x=0; }
    if (y<0) { h+=y; y=0; }
    if (x>=width || y>=height || w<=0 || h<=0) return;
    if (w>width-x) w=width-x;
    if (h>height-y) h=height-y;
    for (int row = y; row < y + h; row++) {
        uint32_t *line = (uint32_t *)(screen + row * stride);
        for (int i = x; i < x + w; i++) line[i] = color;
    }
}

#include <dirent.h>
#include <poll.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/prctl.h>
#include <sys/sysinfo.h>
#include <time.h>

#include "pictures.h"
#include "style.h"
static enum view { HOME, FILES, NETWORK, SYSTEM, SETTINGS, TERMINAL, NOTES_ID, SHUTDOWN } view;
static struct button { int x,y,w,key; } buttons[96];
static int count;
static char selection[4096];
static struct listing { int page,total; struct dirent **entries; const char *notice; } lists[SHUTDOWN+1];

#include "preferences.h"
static void button(int x,int y,int w,int key,const char *text,bool active)
{
    buttons[count++]=(struct button){x,y,w,key};
    rounded(x,y,w,36,8,active?primary[theme]:0x232326);
    const char *keys="JL612357H4";
    const char *icon=(x==12 || y==height-41)?strchr(keys,key):NULL;
    if (icon) {
        int size=x==12?icon_px[desk_size]:20;
        scaled_symbol(x+17-size/2,y+18-size/2,icon-keys,active?0xffffff:0xe1dfe1,size);
        label(x+33,y+9,text,1);
    } else {
        char shortkey[]={key,0};
        ink(x+10,y+9,shortkey,1,active?0xffffff:0xff7080);
        label(x+28,y+9,text,1);
    }
}

// Dragon tiles can be taller than one ordinary control. Keep a single
// hit target per tile even on high-resolution desktops.
static int tile_height,first_tile,last_tile;
static int hit(int x,int y)
{
    for (int i=0;i<count;i++) {
        struct button b=buttons[i];
        if (x>=b.x && x<b.x+b.w && y>=b.y && y<b.y+((i>=first_tile && i<last_tile)?tile_height:36)) return b.key;
    }
    return 0;
}

static int visible(const struct dirent *d)
{
    if (*d->d_name=='.') return 0;
    if (view!=NETWORK) return 1;
    char path[320];
    snprintf(path,sizeof path,"/sys/class/net/%s/type",d->d_name);
    FILE *fp=fopen(path,"r"); int type=0;
    if (!fp) return 0;
    if (fscanf(fp,"%d",&type)!=1) type=0;
    fclose(fp);
    snprintf(path,sizeof path,"/sys/class/net/%s/wireless",d->d_name);
    if (type!=1 || !access(path,F_OK)) return 0;
    snprintf(path,sizeof path,"/sys/class/net/%s/phy80211",d->d_name);
    return access(path,F_OK)!=0;
}

static void clear_listing(void)
{
    for (int i=0;i<lists[view].total;i++) free(lists[view].entries[i]);
    free(lists[view].entries);
    lists[view]=(struct listing){0};
}

static void refresh(void)
{
    clear_listing();
    if (view==FILES || view==NETWORK) {
        lists[view].total=scandir(view==FILES?".":"/sys/class/net",&lists[view].entries,visible,alphasort);
        if (lists[view].total<0) lists[view].notice="Cannot read location";
    }
}

#include "setup.h"
#include "access.h"

#include <errno.h>
static bool clip_panel;
#include "network.h"
#include "quick.h"
#include "notes.h"
#include "text-transfer.h"
#include "windows.h"
#include "display.h"
#include "defaults.h"
#include "clips.h"
#include "customise.h"
#include "atlas.h"
#include "pointer.h"
#include "applications.h"
#include "search.h"
#include "shell.h"
#include "terminal.h"

static void panel(bool active)
{
    int x=(width+132-328)/2,y=(height-46-336)/2;
    int w=328,h=336;
    bool app=view!=HOME && view!=SHUTDOWN;
    if (app) bounds(view,&x,&y,&w,&h);
    card(x,y,w,h,active);
    if (app) {
        uint32_t head=active?0x25262d:0x1d1e24;
        rounded(x+1,y+1,w-2,52,13,head);
        rect(x+1,y+38,w-2,16,head);
        rect(x+1,y+54,w-2,1,0x393a41);
    } else if (active) rounded(x+16,y+53,w-32,2,1,accents[theme]);
    if (app) { controls(x,y,w); resize_handle(x,y,w,h); }
    const char *names[]={"Bypasser","Atlas","Network","System","Settings","Terminal","Quill","Power off?"};
    if (app && w>=440) {
        uint32_t tint=(uint32_t[]){0,0xffcc66,0x77ccff,0x95baff,0x9ebaff,0x83e3b9,0xc1a2ff}[view];
        rounded(x+14,y+11,32,32,8,mix(0x1a1b20,tint,45));
        symbol(x+20,y+17,(int[]){0,2,6,5,7,3,4}[view],tint);
        label(x+56,y+8,names[view],2);
        if (view==NOTES_ID && w>=520) ink(x+172,y+18,dirty?"Notes.txt  *":"Notes.txt",1,0xbfc2ce);
        if (view==TERMINAL && w>=520) ink(x+211,y+18,"/bin/sh",1,0xbfc2ce);
    } else label(x+16,y+14,installed && view==SHUTDOWN?"Sign out?":names[view],2);
    if (view==FILES && w>=660 && h>=478) { atlas_explorer(x,y,w,h); return; }
    if (view==FILES) software_button(x+w-210,y+10,104,'N',"+ Folder",false);
    if (view==NOTES_ID) { draw_notes(x,y,w,h); return; }
    if (view==SETTINGS) { draw_settings(x,y,w,h); return; }
    if (view==TERMINAL) { draw_terminal(x,y,w,h,active); return; }
    x+=(w-328)/2;
    y+=(h-336)/2;
    char text[40];
    if (view==HOME) {
        logo(x+238,y+74,64);
        ink(x+18,y+82,installed?"PERSONAL":"LIVE SESSION",1,accents[theme]);
        label(x+18,y+109,installed?"Welcome back":"Welcome",2);
        label(x+18,y+168,installed?"Your personal workspace is ready.":"Explore without changing your disk.",1);
        ink(x+18,y+201,installed?"Sign out when you are finished.":"Live files disappear on shutdown.",1,0xb8b5bb);
        button(x+16,y+268,296,'7',"Personalise desktop",true);
    } else if (view==FILES || view==NETWORK) {
        char *cwd=getcwd(NULL,0);
        const char *title=view==NETWORK?installed && !gated?"Network status (read only)":"Select a device to request DHCP":cwd?cwd:"Atlas";
        if (view==FILES && cwd && getenv("HOME") && !strcmp(cwd,getenv("HOME"))) title="Home";
        if (view==NETWORK && (!installed || gated)) {
            title="";
            software_button(x+16,y+54,90,'I',"Check",false);
            software_button(x+112,y+54,76,'F',"Wi-Fi",false);
            software_button(x+194,y+54,118,'Y',"Bluetooth",false);
        }
        if (view==FILES && lists[view].notice) title=lists[view].notice;
        size_t len=strlen(title);
        size_t limit=view==FILES?(source_dir>=0?17:25):36;
        label(x+16,y+64,title+(len>limit?len-limit:0),1);
        if (view==FILES) {
            if (source_dir>=0) software_button(x+178,y+57,66,22,"Paste",false);
            software_button(x+248,y+57,64,BIN_LIST,"Trash",false);
        }
        free(cwd);
        if (!lists[view].total) label(x+16,y+114,view==FILES?"Empty folder":"No wired devices detected",1);
        for (int i=0;i<4 && lists[view].page+i<lists[view].total;i++) {
            const char *name=lists[view].entries[lists[view].page+i]->d_name;
            struct stat st;
            bool folder=view==FILES && !stat(name,&st) && S_ISDIR(st.st_mode);
            snprintf(text,sizeof text,"%s%.28s",folder?"/ ":"",name);
            char addr[INET_ADDRSTRLEN];
            if (view==NETWORK && address_of(name,addr,sizeof addr))
                snprintf(text,sizeof text,"%.12s  %s",name,addr);
            if (view==FILES) text[22]=0;
            button(x+16,y+96+i*43,view==FILES?248:296,'A'+i,text,folder);
            if (view==FILES) software_button(x+270,y+96+i*43,42,OPTIONS+i,"...",false);
        }
        if (lists[view].page) button(x+16,y+286,82,'<',"Prev",false);
        if (view==FILES) software_button(x+104,y+286,120,'U',"Up",false);
        else if (!installed || gated) button(x+104,y+286,120,'X',"Disconnect",false);
        if (lists[view].page+4<lists[view].total) button(x+230,y+286,82,'>',"Next",false);
    } else if (view==SYSTEM) {
        struct sysinfo s={0}; sysinfo(&s);
        snprintf(text,sizeof text,"Memory: %lu MiB free",s.freeram*s.mem_unit>>20);
        label(x+16,y+90,text,1);
        snprintf(text,sizeof text,"Uptime: %ld min",s.uptime/60);
        label(x+16,y+134,text,1);
        label(x+16,y+178,installed?"Installed  /  x86-64":"Live session  /  x86-64",1);
        button(x+16,y+213,296,'V',"System Manager",true);
        button(x+16,y+268,296,'I',"Detailed status",false);
    } else {
        label(x+16,y+98,installed?"Return to the login prompt?":"Unsaved live files will be lost.",1);
        button(x+16,y+176,296,'Y',installed?"Sign out now":"Power off now",true);
        button(x+16,y+226,296,'H',"Cancel",false);
    }
}

#include "studio-panel.h"
static void paint(void)
{
    first_tile=last_tile=0;
    count=0;
    wallpaper();
    if (signin || locked) { draw_access(); return; }
    if (dialog && !strcmp(dialog[0],"mixer")) {
        int x=(width-388)/2,y=(height-340)/2;
        card(x,y,388,340,true); draw_mixer(x,y); return;
    }
    if (dialog && !strcmp(dialog[0],"studio")) { studio_panel(); return; }
    if (pdf_page) { draw_gallery(); return; }
    if (dialog) { paint_dialog(); return; }
    if (!no_icons) {
        if (gated) button(12,14,112,'L',"Lock",true);
        else if (!installed) button(12,14,112,'J',"Install",true);
        const int apps[]={FILES,TERMINAL,NOTES_ID,SYSTEM,SETTINGS};
        for (int i=0;i<5;i++) {
            int app=apps[i];
            button(12,14+(i+(!installed || gated))*46,112,app_keys[app],app_names[app],app==(int)view);
        }
    }
    if (capturing() && target && (!windows[target].open || windows[target].hidden)) stop_capture();
    source_ready=0;
    enum view front=view;
    if (front==HOME || front==SHUTDOWN) { if (!menu) panel(true); }
    else for (int i=0;i<depth;i++) {
        view=stack[i];
        if (windows[view].hidden) continue;
        int before=count;
        panel(view==front);
        if (clip_panel && studio_page==2 && choose_app) snapshot_source(view);
        // Sample after this window is drawn but before any overlapping windows.
        if (capturing() && target==(int)view) sample_screen();
        if (view!=front) count=before;
    }
    view=front;
    taskbar();
    snap_outline();
    if (calendar) {
        time_t now=time(NULL); struct tm tm; localtime_r(&now,&tm);
        draw_calendar(tm);
    }
    if (tray_open) quick_draw();
    else if (!menu && !calendar && !editing && !clip_panel && notice_count && monotime()<banner_until) {
        rounded(width-380,40,366,42,14,0x303036);
        label(width-366,52,notices[0],1);
    }
    if (menu) draw_menu();
    if (editing==DESKTOP_MENU) draw_desktop_menu();
    else if (editing==MOVE_CONFIRM || drop.key) draw_drop();
    else if (editing==DEFAULT_APPS) draw_defaults();
    else if (editing==DISPLAY_PANEL) draw_display();
    else if (editing>=FILE_MENU) draw_file_menu();
    else if (editing) draw_editor();
    if (clip_panel) draw_clips();
    if (capturing()) {
        rounded(width-76,6,68,24,12,0x970c21);
        label(width-60,9,encoder>0 && output_mode==2?"MIC":"REC",1);
    }
}

static void settings(bool save)
{
    // Desktop is launched from HOME; browsing must not redirect preference writes.
    int dir=open(getenv("HOME")?:".",O_DIRECTORY|O_RDONLY);
    if (dir<0) return;
    const char *name=".bypasser-desktop";
    char temp[64]; snprintf(temp,sizeof temp,".bypasser-desktop.tmp.%ld",(long)getpid());
    int fd=openat(dir,save?temp:name,O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC|
        (save?O_WRONLY|O_CREAT|O_EXCL:O_RDONLY),0600);
    if (fd<0) { close(dir); return; }
    unsigned char buf[78]={'0'+theme,' ','0'+avatar,'0'+plain,pins&255,no_bar,zone,
        no_clock,clock12,show_date,no_icons,speed,big_cursor,reverse_mouse,idle,lid_lock,power_lock,centered,custom[0],custom[1],pins>>8,desk_size,dock_size,duration,quick,continuous,target,quiet_mode};
    if (save) {
        buf[73]=mouse_x&255; buf[74]=mouse_x>>8; buf[75]=mouse_y&255; buf[76]=mouse_y>>8; buf[77]=separate;
        buf[69]=hud_x&255; buf[70]=hud_x>>8; buf[71]=hud_y&255; buf[72]=hud_y>>8;
        buf[65]=contrast; buf[66]=cursor_color; buf[67]=alert_length; buf[68]=file_preferences;
        buf[63]=layout; buf[64]=month_first;
        buf[60]=warning; buf[61]=scale_index; buf[62]=warmth;
        memcpy(buf+28,audio_card,sizeof audio_card);
        bool ok=write(fd,buf,sizeof buf)==sizeof buf && !fsync(fd);
        if (close(fd)) ok=false;
        if (!ok || renameat(dir,temp,dir,name)) {
            unlinkat(dir,temp,0); notify("Could not save preferences");
        } else fsync(dir);
        close(dir); return;
    } else {
        close(dir);
        ssize_t n=read(fd,buf,sizeof buf);
        if (n>=78) {
            mouse_x=clamp(buf[73]+256*buf[74],0,1000);
            mouse_y=clamp(buf[75]+256*buf[76],0,1000); separate=buf[77]!=0;
        }
        if (n>=73) {
            hud_x=clamp(buf[69]+256*buf[70],0,1000);
            hud_y=clamp(buf[71]+256*buf[72],0,1000);
        }
        if (n>=69) {
            contrast=buf[65]!=0; cursor_color=buf[66]%3; alert_length=buf[67]%3;
            file_preferences=buf[68]&7;
        }
        if (n>=3 && buf[0]>='0' && buf[0]<='2' && buf[2]>='0' && buf[2]<='2') {
            theme=buf[0]-'0'; avatar=buf[2]-'0'; plain=buf[3]=='1';
        }
        if (n>=65) { layout=buf[63]%3; month_first=buf[64]!=0; }
        if (n>=7) set_zone(buf[6]);
        if (n>=63 && !dialog) set_display(buf[61],buf[62]);
        if (n>=61) warning=buf[60]%5;
        if (n>=60 && !buf[59]) select_card((char *)buf+28);
        if (n>=28) quiet_mode=buf[27];
        if (n>=27) {
            desk_size=buf[21]%3; dock_size=buf[22]%3; duration=buf[23]%9;
            quick=buf[24]%6; continuous=buf[25]%6; target=buf[26]%7;
            if (quick==continuous) continuous=(quick+1)%6;
        }
        if (n>=17) {
            pins=(buf[4]&254) | (n>=21?(buf[20]&31)<<8:0); no_bar=buf[5]; no_clock=buf[7];
            clock12=buf[8]; show_date=buf[9]; no_icons=buf[10]; speed=buf[11]%3;
            big_cursor=buf[12]; reverse_mouse=buf[13]; idle=buf[14]%5;
            lid_lock=gated && buf[15]; power_lock=gated && buf[16]; centered=buf[17];
            for (int i=0;i<2;i++) custom[i]=n>=20 && buf[18+i] && picture_file(i,NULL);
        }
    }
    close(fd);
}

static void reset_preferences(void)
{
    hud_x=0; hud_y=mouse_x=mouse_y=1000; separate=false;
    month_first=false; layout=0; set_zone(0); set_display(0,0); stop_capture(); desk_size=dock_size=duration=continuous=1; quick=target=0;
    contrast=false; cursor_color=alert_length=file_preferences=0;
    theme=avatar=0; speed=idle=1; pins=DEFAULT_PINS;
    warning=1; select_card(""); quiet_mode=false; centered=true; custom[0]=custom[1]=no_bar=no_clock=clock12=show_date=no_icons=big_cursor=reverse_mouse=false;
    plain=lid_lock=power_lock=false;
}

static void screenshot(void)
{
    char path[4096];
    if (snprintf(path,sizeof path,"%s/Pictures/Screen-XXXXXX.bmp",getenv("HOME")?:".")>=(int)sizeof path) return;
    int fd=mkstemps(path,4);
    if (fd<0) { notify("Cannot save to Pictures"); return; }
    // Little-endian, bottom-up 32-bit BMP. Do not copy stride padding.
    uint32_t header[]={54+width*height*4,0,54,40,width,height,0x200001,0,0,0,0,0,0};
    FILE *file=fdopen(fd,"wb");
    bool ok=file && fwrite("BM",1,2,file)==2 && fwrite(header,sizeof header,1,file)==1;
    for (int i=0;ok && i<height;i++) ok=fwrite(screen+(height-1-i)*stride,4,width,file)==(size_t)width;
    if (!file) close(fd);
    else if (fclose(file)) ok=false;
    if (!ok) unlink(path);
    notify(ok?"Screenshot saved in Pictures":"Screenshot failed");
}

static int action(int key)
{
    if (signin || locked) return access_key(key);
    if (dialog && !strcmp(dialog[0],"mixer")) {
        if (key==27 || key==MIX_PANEL) return CANCEL;
        if (key>=MIX_DOWN && key<MIX_DOWN+2*MIX_COUNT) {
            int n=key-MIX_DOWN;
            mix_adjust(n/2,n%2?5:-5,NULL);
        }
        return 0;
    }
    if (pdf_page) {
        if (key==27) return CANCEL;
        if (key=='<' || key=='>') { answer[0]=key; return NEXT; }
        atlas_action(key); return 0;
    }
    if (dialog) return edit_dialog(key);
    if (editing==MOVE_CONFIRM) {
        if (key=='\r' || key=='\n') confirm_drop();
        else if (key==27 || key=='L') editing=0;
        if (key!='L') return 0;
    }
    if (editing==DESKTOP_MENU) {
        editing=0;
        if (key==PERSONALISE) { focus(SETTINGS); category=0; return 0; }
        if (key==DESKTOP_INBOX) { action(QUICK); return action(HISTORY_PANEL); }
        if (key!=DESKTOP && key!=BAR && key!=DISPLAY_PANEL && key!='L') return 0;
    }
    if (key==DESKTOP_MENU) { editing=key; return 0; }
    if (editing==DEFAULT_APPS) { defaults_key(key); return 0; }
    if (editing==DISPLAY_PANEL) { display_key(key); return 0; }
    if (editing>=FILE_MENU) { atlas_action(key); return 0; }
    if (editing) return edit_setting(key);
    if (tray_open) {
        if (key==HISTORY_PANEL) { history_open=true; notice_page=0; return 0; }
        if (key==CLEAR_ALL) {
            while (notice_count) dismiss_notice(notice_count-1);
            return 0;
        }
        if (history_open && key!=QUIET) {
            if (key==REVIEW_UPDATES && installed) {
                history_open=tray_open=battery_panel=sound_panel=false;
                return 'Z';
            }
            if (key==HISTORY_BACK) { history_open=false; return 0; }
            if (key==HISTORY_NEXT && notice_page+4<notice_count) { notice_page+=4; return 0; }
            if (key==HISTORY_PREV && notice_page) { notice_page-=4; return 0; }
            if (key>=DISMISS_NOTICE && key<DISMISS_NOTICE+4) {
                dismiss_notice(notice_page+key-DISMISS_NOTICE); return 0;
            }
            if (key!=27 && key!=START && key!='L') return 0;
            history_open=false;
        }
        if (key==BATTERY_PANEL) { battery_panel=!battery_panel; sound_panel=false; return 0; }
        if (battery_panel && key==WARN_LEVEL) { warning=(warning+1)%5; settings(true); return 0; }
        if (battery_panel && key==NEXT_PACK && pack_count) { pack_index=(pack_index+1)%pack_count; return 0; }
        if (key==SOUND_PANEL) {
            mix_panel=false;
            sound_panel=!sound_panel;
            if (sound_panel) levels[2]=adjust_level(2,0);
            return 0;
        }
        if (sound_panel && mix_panel && key==STOP_MUSIC) { stop_music(); return 0; }
        if (sound_panel && key==MIX_PANEL) { mix_panel=!mix_panel; return 0; }
        if (sound_panel && mix_panel && key>=MIX_DOWN && key<MIX_DOWN+2*MIX_COUNT) {
            int n=key-MIX_DOWN;
            if (mix_adjust(n/2,n%2?5:-5,NULL)<0) notify("Volume change failed");
            return 0;
        }
        if (sound_panel && key==CARD_NEXT) {
            cycle_card(); settings(true);
            for (int i=0;i<=2;i+=2) levels[i]=adjust_level(i,0);
            return 0;
        }
        if (sound_panel && (key==MIC_SWITCH || key==SPEAKER_SWITCH)) {
            int i=key==MIC_SWITCH?2:0;
            levels[i]=adjust_level(i,2); return 0;
        }
        if (key==QUIET) { quiet_mode=!quiet_mode; settings(true); return 0; }
        if (key>=LEVEL && key<LEVEL+6) {
            int i=(key-LEVEL)/2;
            levels[i]=adjust_level(i,(key-LEVEL)%2?1:-1);
            return 0;
        }
        if (!battery_panel && !sound_panel && (!installed || gated) && (key=='F' || key=='Y')) {
            tray_open=false;
            return key;
        }
        battery_panel=sound_panel=tray_open=false;
        if (key!='5' && key!='L' && key!=START) return 0;
    }
    if (key==BATTERY_PANEL && !clip_panel) {
        if (menu) toggle_menu();
        action(QUICK); return action(BATTERY_PANEL);
    }
    if (key==SOUND_PANEL && !clip_panel) {
        if (menu) toggle_menu();
        action(QUICK); return action(SOUND_PANEL);
    }
    if (key==QUICK && !menu && !clip_panel) {
        history_open=false; tray_open=true; dragging=calendar=false; banner_until=0;
        for (int i=0;i<2;i++) levels[i]=adjust_level(i,0);
        return 0;
    }
    if ((key==DISPLAY_PANEL || key==DEFAULT_APPS) && !clip_panel) {
        if (menu) toggle_menu();
        calendar=dragging=accessible_page=false; editing=key; return 0;
    }
    if (view==FILES && !menu && !clip_panel && !calendar) {
        if (key>=ATLAS_HOME && key<ATLAS_HOME+6) { atlas_place(key-ATLAS_HOME); return 0; }
        if (key==BIN_LIST) { atlas_action('b'); return 0; }
        if (key==22 || key=='V' || key=='v') { atlas_action('v'); return 0; }
        if (key>=OPTIONS && key<OPTIONS+4) {
            int i=lists[FILES].page+key-OPTIONS;
            if (i<lists[FILES].total) {
                strcpy(picked,lists[FILES].entries[i]->d_name);
                editing=FILE_MENU;
            }
            return 0;
        }
    }
    if (view==FILES && !menu && !clip_panel && (key=='N' || key=='n')) key=NEW_DIR;
    if (gated && getuid()!=1000 && (key==DEVICE || key==AUTO_TIME || key==EXEC_GUARD || key==LOCAL_USERS)) {
        notify("Only the owner can change this");
        return 0;
    }
    if (key>=WALL_FILE && key<=NEW_DIR) {
        editing=key; field[0]=0; problem=NULL; dragging=false; return 0;
    }
    if (clip_panel && playing_clip>=0) return studio_action(key);
    if (key==combos[continuous]) {
        menu=calendar=dragging=false;
        clip_action(LONG_REC);
        if (!recording()) { library_dirty=true; studio_page=0; clip_panel=true; }
        return 0;
    }
    if (key==CLIPS || key==combos[quick]) {
        menu=calendar=dragging=false;
        if (key!=CLIPS && replay) export_clip();
        if (!clip_panel) { hud_drag=hud_edit=false; studio_page=0; playing_clip=-1; }
        library_dirty=true; clip_panel=true; return 0;
    }
    if (clip_panel) return studio_action(key);
    if (key==19 && view==NOTES_ID) return notes_key(key);
    if (key==START) { toggle_menu(); return 0; }
    if (key>=PIN+FILES && key<=PIN+LAST_APP) {
        pins^=1u<<(key-PIN); settings(true); return 0;
    }
    if (menu) {
        if (key==27 || key==DISMISS) { toggle_menu(); return 0; }
        if (key=='\r' || key=='\n') {
            if (!first_match) return 0;
            key=first_match;
            if (key==CLIPS || key==DISPLAY_PANEL || key==DEFAULT_APPS) return action(key);
        }
        if (key==SOUND_PANEL) return action(SOUND_PANEL);
        if (key>=16100 && key<=16104) {
            if (key==16100) {
                if (remember_copies) clipboard_set("",0);
                else remember_copies=true;
            } else {
                memcpy(clipboard,clip_recent[key-16101],sizeof clipboard);
                toggle_menu();
            }
            return 0;
        }
        if (key>=TOOL_BASE && key<TOOL_BASE+(int)(sizeof tools/sizeof *tools)-1) {
            strcpy(selection,tools[key-TOOL_BASE]); toggle_menu();
            if (!strcmp(selection,"Screenshot Tool")) { paint(); screenshot(); return 0; }
            return (!strcmp(selection,"Gmail") || !strcmp(selection,"Password Manager") ||
                    !strcmp(selection,"Remote Desktop"))?'~':'^';
        }
        if (key==SHIELD_APP && installed) { toggle_menu(); return 'T'; }
        if (key==UPDATE_CENTER && installed) { toggle_menu(); return 'Z'; }
        if (key==PACKAGES && installed) { toggle_menu(); return 'K'; }
        if (key>=EXTERNAL && key<EXTERNAL+extras) {
            strcpy(launch_flags,extra[key-EXTERNAL].flags);
            strcpy(selection,extra[key-EXTERNAL].exec); toggle_menu(); return 'G';
        }
        if (key>=RESULT && key<RESULT+matches) {
            strcpy(selection,hits[key-RESULT]);
            toggle_menu();
            struct stat st;
            return !lstat(selection,&st) && S_ISREG(st.st_mode)?open_document():0;
        }
        if (key>=TAB && key<TAB+7) {
            toggle_menu(); category=key-TAB; focus(SETTINGS); return 0;
        }
        if (key>=LAUNCH && key<=LAUNCH+LAST_APP+1) {
            toggle_menu(); key=key==LAUNCH+LAST_APP+1?'4':app_keys[key-LAUNCH];
        } else {
            size_t n=strlen(query);
            if (key==3 && n) clipboard_set(query,n);
            else if (key==22) {
                size_t length=strlen(clipboard);
                if (length<sizeof query-n && !strchr(clipboard,'\n')) memcpy(query+n,clipboard,length+1);
            }
            else if ((key==127 || key==8) && n) query[n-1]=0;
            else if (key>=32 && key<127 && n<sizeof query-1) { query[n]=key; query[n+1]=0; }
            return 0;
        }
    }
    if (key==LOCAL_USERS && gated && getuid()==1000) return 'a';
    if (key==BACKUPS && gated) return 'u';
    if (key==OPEN_MANAGER) return 'v';
    if (key==RECOVERY_CODE && gated) return 'k';
    if (key==CHANGE_PASS && gated) return 'p';
    if (key>=TAB && key<TAB+7) { category=key-TAB; return 0; }
    if (key>=BAR && key<=EXEC_GUARD) {
        switch (key) {
        case DESKSIZE: desk_size=(desk_size+1)%3; break;
        case DOCKSIZE: dock_size=(dock_size+1)%3; break;
        case ALIGN: centered=!centered; break;
        case BAR: no_bar=!no_bar; break;
        case CLOCK: no_clock=!no_clock; break;
        case REGION: month_first=!month_first; break;
        case LAYOUT: layout=(layout+1)%3; break;
        case EXEC_GUARD: {
            if (!gated) return 0;
            unsigned char packet[]={0,'G',access("/etc/shield-guard",F_OK)!=0},reply;
            if (packet[2] && (access(".local/share/bypasser-shield/definitions/main.cvd",R_OK) && access(".local/share/bypasser-shield/definitions/main.cld",R_OK)))
                notify("Update Shield definitions first");
            else if (send(auth_fd,packet,3,MSG_NOSIGNAL)!=3 || recv(auth_fd,&reply,1,0)!=1 || reply)
                notify("Shield preference failed");
            else notify(packet[2]?"Shield exec on after restart":"Shield exec off after restart");
            return 0;
        }
        case AUTO_TIME: {
            if (!gated) return 0;
            unsigned char packet[]={0,'T',access("/etc/bypasser-clock",F_OK)!=0},reply;
            if (send(auth_fd,packet,3,MSG_NOSIGNAL)!=3 || recv(auth_fd,&reply,1,0)!=1 || reply)
                notify("Clock preference failed");
            else notify(packet[2]?"Time sync: Google + Cloudflare":"Automatic time off");
            return 0;
        }
        case ZONE: set_zone(zone+1); break;
        case CLOCK12: clock12=!clock12; break;
        case DATE: show_date=!show_date; break;
        case DESKTOP: no_icons=!no_icons; break;
        case SPEED: speed=(speed+1)%3; break;
        case POINTER: big_cursor=!big_cursor; break;
        case REVERSE: reverse_mouse=!reverse_mouse; break;
        case IDLE: idle=(idle+1)%5; break;
        case LID: lid_lock=gated && !lid_lock; break;
        case POWERKEY: power_lock=gated && !power_lock; break;
        case RESET:
            reset_preferences();
            break;
        }
        for (int i=FILES;i<=NOTES_ID;i++) if (windows[i].open)
            move_window(&windows[i],windows[i].x,windows[i].y);
        settings(true); return 0;
    }
    if (key>='a' && key<='z') key-='a'-'A';
    if (key=='T') { calendar=!calendar; return 0; }
    if (calendar) {
        calendar=false;
        if (key==27) return 0;
    }
    if (view==NOTES_ID && (key==1901 || key==1903 || key==1922)) return notes_key(key-1900);
    if (key==DRAG) return 0;
    if ((key=='[' || key==']') && view>=FILES && view<=NOTES_ID) {
        int side=key=='['?-1:1;
        snap_window(view,(windows[view].snap==side || (!can_tile() && windows[view].full))?0:side);
        return 0;
    }
    if (key>=TASK+FILES && key<=TASK+LAST_APP) {
        enum view app=key-TASK;
        if ((int)app>NOTES_ID || !windows[app].open) return action(app_keys[app]);
        if (app==view) hide_window(false); else focus(app);
        return 0;
    }
    if (key=='Q' && view==NOTES_ID && dirty) { note_file(true); if (dirty) return 0; }
    if (key=='M' || key=='Q') { hide_window(key=='Q'); return 0; }
    if (key=='Z' && view!=HOME && view!=SHUTDOWN) {
        windows[view].full=!windows[view].full; return 0;
    }
    if (key=='\t' && depth) { focus(stack[0]); return 0; }
    switch (key) {
    case 'L': if (gated) { drop.key=0; dragging=false; stop_capture(); clear_secret(); clipboard_set("",0); reset_edits(); locked=true; } return 0;
    case 'J': return installed?0:'J';
    case '1':
        focus(TERMINAL);
        if (term.fd<0) { stop_shell(); start_shell(); }
        return 0;
    case '%': case '@': case '!': case '8': case '9': case '0': return key;
    case '2': if (!windows[NOTES_ID].open) { reset_edits(); note_file(false); } focus(NOTES_ID); return 0;
    case '3': focus(SYSTEM); return 0;
    case '4': home(); view=SHUTDOWN; return 0;
    case 'F': return view==NETWORK && (!installed || gated)?'F':0;
    case '5': focus(NETWORK); return 0;
    case '6': focus(FILES); return 0;
    case '7': focus(SETTINGS); return 0;
    case 27: if (view==HOME) return 27; home(); return 0;
    case 'H': home(); return 0;
    case 'Y': return view==SHUTDOWN?'4':view==NETWORK && (!installed || gated)?'Y':0;
    case 'V': return view==SYSTEM?'v':0;
    case 'I': return view==SYSTEM?'3':view==NETWORK?'I':0;
    case 'X': return (!installed || gated) && view==NETWORK?'X':0;
    case 'P': case 'A': case 'B':
        if (view==SETTINGS) {
            if (key=='P') theme=(theme+1)%3;
            else if (key=='B') { if (custom[0]) { custom[0]=false; plain=false; } else plain=!plain; }
            else if (custom[1]) { custom[1]=false; avatar=0; }
            else avatar=(avatar+1)%3;
            settings(true); return 0;
        }
        break;
    }
    if ((view==NETWORK || view==FILES) && key>='A' && key<='D') {
        int index=lists[view].page+key-'A';
        if (index>=lists[view].total) return 0;
        strcpy(selection,lists[view].entries[index]->d_name);
        if (view==NETWORK) return installed && !gated?'3':'W';
        struct stat st;
        if (!stat(selection,&st) && S_ISREG(st.st_mode)) return open_document();
        if (chdir(selection)) { lists[view].notice="Cannot open item"; return 0; }
    }
    if (key=='N' && view==SETTINGS && gated && getuid()==1000) return 'a';
    if (key=='U' && view==SETTINGS && gated) return 'u';
    if (key=='U' && view==FILES && chdir("..")) return 0;
    if (key=='<') { if (lists[view].page) lists[view].page-=4; return 0; }
    if (key=='>') { if (lists[view].page+4<lists[view].total) lists[view].page+=4; return 0; }
    if (key=='U' || (key>='A' && key<='D') || key=='R') refresh();
    return 0;
}

static bool idle_lock(time_t last_input,time_t now)
{
    if (!gated || signin || locked || now-last_input<minutes[idle]*60) return false;
    end_browse(); close_atlas_overlay(); clip_panel=menu=false; action('L');
    return locked;
}

// Keep keyboard input distinct from desktop buttons. In particular, typing
// a letter into a focused shell cannot activate a desktop shortcut.
static int keyboard(int key)
{
    if (!key && !signin && !locked && !dialog) return START;
    // Keep login, disk unlock and other secret prompts on the boot keymap.
    if (!signin && !locked && !dialog && (editing || menu || view==NOTES_ID || view==TERMINAL))
        key=layout_key(key);
    if (editing || tray_open || clip_panel || key==combos[quick] || key==combos[continuous]) return key;
    if (view==NOTES_ID && !menu && !locked && !signin && !dialog && !calendar) return notes_key(key);
    if (view!=TERMINAL || menu || locked || signin || dialog || calendar) return key;
    if (key==29) return 'M'; // Ctrl+]
    if (key==7 && gated) return 'L'; // Ctrl+G
    if (key==25 || key==22) {
        int step=term.rows-1;
        term.back=clamp(term.back+(key==25?step:-step),0,term.history);
    } else if (term.fd<0) {
        if (key=='\r' || key=='\n') return '1';
    } else {
        term.back=0;
        unsigned char byte=key;
        if (write(term.fd,&byte,1)<0 && errno!=EAGAIN && errno!=EINTR) stop_shell();
    }
    return 0;
}

static int hardware(char code)
{
    if (signin || locked || dialog) return 0;
    unsigned b=(unsigned char)code;
    if ((b&0xf0)==0x80 && (b&7)>=3) {
        int bit=1<<(b&7);
        if (b&8) mouse_lights|=bit; else mouse_lights&=~bit;
        return 0;
    }
    if (code=='S') return START;
    if (gated && ((code=='L' && lid_lock) || (code=='P' && power_lock))) {
        end_browse(); close_atlas_overlay(); clip_panel=menu=false; return 'L';
    }
    return 0;
}

static int pin_at(int x,int y)
{
    if (editing || tray_open || locked || signin || dialog || calendar || clip_panel) return 0;
    int key=hit(x,y);
    if (desktop_space(x,y)) {
        popup_x=clamp(x,4,width-240); popup_y=clamp(y,4,height-bar_height()-280);
        return DESKTOP_MENU;
    }
    if (!menu && view==FILES && key>='A' && key<='D') return OPTIONS+key-'A';
    if (key>=TASK+FILES && key<=TASK+LAST_APP) return PIN+key-TASK;
    if (key>=LAUNCH+FILES && key<=LAUNCH+LAST_APP) return PIN+key-LAUNCH;
    if (x<132 && !menu && !no_icons) {
        for (int i=FILES;i<=LAST_APP;i++) if (key==app_keys[i]) return PIN+i;
    }
    return 0;
}

static int report_desktop(void)
{
    if (!gated || signin || dialog || locked) return 1;
    unsigned char request[]={0,'B'},status;
    if (send(auth_fd,request,sizeof request,MSG_NOSIGNAL)!=sizeof request ||
        recv(auth_fd,&status,1,0)!=1) return -1;
    return status;
}

// Check private reminders only while the unlocked desktop is visible.
static void reminders(void)
{
    static char shown[65];
    const char *home=getenv("HOME");
    char path[4096],now[24],line[65];
    time_t t=time(NULL);
    if (!home || !strftime(now,sizeof now,"%Y-%m-%d %H:%M",localtime(&t))) return;
    if (snprintf(path,sizeof path,"%s/.local/share/system-tools",home)>=(int)sizeof path) return;
    int dir=open(path,O_DIRECTORY|O_NOFOLLOW|O_RDONLY);
    if (dir<0) return;
    if (gated && getuid()==1000) {
        int flag=openat(dir,"weekly-trim",O_RDWR|O_NOFOLLOW|O_NONBLOCK);
        if (flag>=0) {
            struct stat st;
            if (!fstat(flag,&st) && S_ISREG(st.st_mode) && st.st_uid==getuid() && st.st_nlink==1 &&
                t-st.st_mtime>=7*86400 && !futimens(flag,NULL)) {
                unsigned char reply=1;
                bool ok=send(auth_fd,"\0O",2,MSG_NOSIGNAL)==2 && recv(auth_fd,&reply,1,0)==1 && !reply;
                notify(ok?"Weekly TRIM completed":"Weekly TRIM unavailable");
            }
            close(flag);
        }
    }
    for (int i=0;i<2;i++) {
        char name[32]="alarm";
        if (i) snprintf(name,sizeof name,"agenda-%.10s",now);
        int fd=openat(dir,name,O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
        if (fd<0) continue;
        ssize_t n=read(fd,line,64); close(fd);
        if (n<=0) continue;
        line[n]=0;
        if (!i && n==16 && strcmp(line,now)<=0 && !unlinkat(dir,name,0)) notify("Clock: alarm due");
        if (i && strcmp(shown,now) && n>=6 && !strncmp(line,now+11,5) && line[5]==' ') {
            strcpy(shown,now); notify(line+6);
        }
    }
    close(dir);
}

static int interact(int mouse,int hotkeys)
{
    struct pollfd p[]={{0,POLLIN,0},{mouse,POLLIN,0},{-1,POLLIN,0},{hotkeys,POLLIN,0}};
    int x=width/2,y=height/2;
    bool redraw=true;
    int pressed=0;
    time_t minute=0,last_input=monotime(),power_check=0;
    bool account_dialog=dialog && !strncmp(dialog[0],"account",7);
    bool task_dialog=dialog && !strcmp(dialog[0],"manage") && !strcmp(dialog[1],"Tools: Task Manager");
    time_t task_due=0;
    if (task_dialog) {
        memset(&task_live,0,sizeof task_live);
        task_init_processes(dialog[3]);
    }
    time_t expires=last_input+90;
    for (;;) {
        if (dialog && !strcmp(dialog[0],"studio") && access(dialog[3],R_OK)) return CANCEL;
        if (task_dialog && monotime()>=task_due) {
            unsigned long long previous=task_live.total;
            bool baseline=task_live.baseline;
            if (!task_read_metrics("/proc",&task_live)) {
                task_live.have_cpu=task_live.have_mem=task_live.baseline=false;
                task_live.count=0;
                for (int i=0;i<6;i++) task_processes[i].baseline=task_processes[i].available=false;
            } else task_read_processes("/proc",task_live.total-previous,
                                       baseline && task_live.have_cpu);
            task_live.attempted=true;
            task_due=monotime()+1;
            redraw=true;
        }
        if (!signin && !dialog && !locked && monotime()>=power_check) {
            music_active();
            reminders();
            if (gated) update_notice();
            read_power("/sys/class/power_supply"); power_check=monotime()+30; redraw=true;
        }
        if (redraw || minute!=time(NULL)/60) { paint(); minute=time(NULL)/60; }
        redraw=false;
        uint8_t behind[24][64];
        int cursor=big_cursor?24:12;
        x=clamp(x,0,width-16); y=clamp(y,0,height-24);
        for (int i=0;i<cursor;i++) {
            memcpy(behind[i],screen+(y+i)*stride+x*4,64);
            int length=1+i/2;
            if (contrast || cursor_color) rect(x,y+i,length+2,1,0x000000);
            rect(x+(contrast || cursor_color),y+i,length,1,pointer_colors[cursor_color]);
        }
        int timeout=1000*(60-time(NULL)%60);
        if (!signin && !dialog && !locked) {
            int remaining=clamp((int)(power_check-monotime()),0,30)*1000;
            if (timeout>remaining) timeout=remaining;
            if ((tray_open || view==NETWORK) && timeout>3000) timeout=3000;
        }
        if (banner_until>monotime() || (dialog && !strcmp(dialog[0],"mixer"))) timeout=1000;
        if (dialog && !strcmp(dialog[0],"studio")) timeout=100;
        if (task_dialog && timeout>1000) timeout=1000;
        if (clip_panel && playing_clip>=0 && !paused) timeout=100;
        if (clip_panel && studio_page==5 && timeout>1000) timeout=1000;
        if (retry_at>monotime() || account_dialog || recovery_stage) timeout=1000;
        if (gated && !locked && !signin) {
            int left=minutes[idle]*60-(monotime()-last_input);
            if (left<=0) timeout=0;
            else if (timeout>left*1000) timeout=left*1000;
        }
        p[2].fd=term.fd;
        if (capturing()) {
            if (!target) sample_screen();
            struct timespec ts;
            clock_gettime(CLOCK_MONOTONIC,&ts);
            long long wait=next_frame-ts.tv_sec*1000LL-ts.tv_nsec/1000000;
            if (timeout>wait) timeout=wait>0?(int)wait:0;
        }
        present_display();
        static bool reported;
        if (!reported && gated && !signin && !dialog && !locked) {
            reported=true;
            int status=report_desktop();
            if (status<0) return BROKEN;
            if (status) { notify("Startup checks incomplete"); redraw=true; timeout=0; }
        }
        int result=poll(p,4,timeout);
        for (int i=0;i<cursor;i++) memcpy(screen+(y+i)*stride+x*4,behind[i],64);
        if (result<0) return EOF;
        if (account_dialog && monotime()>=expires) { clear_secret(); return CANCEL; }
        if (signin && recovery_stage && monotime()-last_input>=90) {
            clear_recovery(); redraw=true; continue;
        }
        if (idle_lock(last_input,monotime())) {
            tcflush(0,TCIFLUSH); redraw=true; continue;
        }
        if (!result) { redraw=true; continue; }
        if (p[2].revents) {
            read_shell();
            if (!locked && !windows[TERMINAL].hidden) redraw=true;
        }
        if (p[3].revents) {
            char code;
            if (read(hotkeys,&code,1)!=1) p[3].fd=-1;
            else {
                int special=hardware(code);
                if (clip_panel && studio_page==5) redraw=true;
                if (special) {
                    drop.key=0; action(special); redraw=true; last_input=monotime(); continue;
                }
            }
        }
        if (!p[0].revents && !p[1].revents) continue;
        last_input=monotime();
        int key=0;
        if (p[0].revents) {
            unsigned char byte;
            if (read(0,&byte,1)!=1) return EOF;
            drop.key=0; key=keyboard(byte);
            // Only light movement controls, never collect typed text.
            if (show_keys && capturing() && !locked && !signin && !dialog && !editing && !menu && !clip_panel && view!=TERMINAL && view!=NOTES_ID &&
                byte && strchr(azerty?"zqsd":"wasd",byte)) {
                move_light=byte-32; light_until=hud_time()+240;
            }
            redraw=true;
        }
        if (p[1].revents) {
            unsigned char b[3];
            if (read(mouse,b,3)!=3) p[1].fd=-1;
            else {
                int vx=(signed char)b[1],vy=(signed char)b[2];
                if (!speed) { vx-=vx/2; vy-=vy/2; }
                if (speed==2) { vx*=2; vy*=2; }
                x=clamp(x+vx,0,width-16); y=clamp(y-vy,0,height-24);
                int left=reverse_mouse?2:1, right=reverse_mouse?1:2;
                if (!(pressed&left) && (b[0]&left)) {
                    if (!(clip_panel && hud_grab(x,y))) key=pointer_down(x,y);
                    if (start_drop(key,x,y)) key=0;
                    else if (editing==DESKTOP_MENU && !key) key=27;
                }
                if (drop.key) {
                    key=update_drop(x,y,!(b[0]&left));
                    redraw=true;
                }
                if (!(pressed&right) && (b[0]&right)) { drop.key=0; key=pin_at(x,y); }
                if (dragging && !locked && !signin && !dialog && view!=HOME && view!=SHUTDOWN) {
                    drag_motion(x,y,!(b[0]&left));
                    redraw=true;
                }
                if (clip_panel && hud_drag) hud_move(x,y,!(b[0]&left));
                if (clip_panel && studio_page==5) redraw=true;
                pressed=b[0]&3;
                mouse_lights=(mouse_lights&~7)|(b[0]&7);
            }
        }
        if (key) {
            if (key!=DRAG) dragging=false;
            int command=action(key);
            if (gated && (command=='W' || command=='X')) {
                lists[NETWORK].notice=command=='W'?"Requesting DHCP lease...":"Disconnecting...";
                paint(); present_display();
                bool ok=request_wired(command=='W'?selection:NULL);
                refresh();
                notify(ok?(command=='W'?"Wired network connected":"Disconnected"):"Network request failed");
                lists[NETWORK].notice=ok?(command=='W'?"Connected":"Disconnected"):"Failed. Check cable or disconnect first.";
            } else if (command) return command;
            redraw=true;
        }
    }
}
// Temporarily hand the console to vi or a helper, without tearing down
// desktop state. Consume PTY output while the helper has keyboard focus.
enum { REVIEW_SAVED_SYSTEM=10000 };
static void foreground(int command)
{
    struct sigaction ignore={.sa_handler=SIG_IGN},previous;
    sigaction(SIGINT,&ignore,&previous);
    int pair[2]={-1,-1};
    bool bridge=strchr("8!@%G~",command) && !socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,pair);
    if (bridge && *clipboard) {
        ssize_t sent=send(pair[0],clipboard,strlen(clipboard),MSG_DONTWAIT|MSG_NOSIGNAL);
        (void)sent;
    }
    pid_t child=fork();
    if (!child) {
        signal(SIGINT,SIG_DFL);
        if (dup2(2,1)<0) _exit(1);
        if (command=='^' && !strcmp(selection,"Disk Management") && !installed && getuid()==0) {
            close_range(3,~0U,0);
            pid_t choice=fork();
            if (!choice) {
                int null=open("/dev/null",O_WRONLY);
                if (null<0 || dup2(null,1)<0) _exit(1);
                execl("/bin/desk","desk","--prompt","message","Blank disk setup","Continue for blank disk setup.","Cancel for storage reports and images.",(char *)NULL);
                _exit(1);
            }
            int result;
            if (choice>0 && waitpid(choice,&result,0)==choice && WIFEXITED(result) && !WEXITSTATUS(result)) {
                execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/prepare.py",(char *)NULL);
                _exit(1);
            }
        }
        const char *seat_tool=!strcmp(selection,"Device Manager")?"--device-seat":
            !strcmp(selection,"Services Manager")?"--services-seat":!strcmp(selection,"VPN Manager")?"--vpn-seat":
            !strcmp(selection,"Disk Optimisation")?"--trim-seat":
            !strcmp(selection,"Firewall Manager")?"--firewall-seat":NULL;
        if (command=='^' && seat_tool && gated && getuid()==1000) {
            close_range(4,~0U,0);
            if (fcntl(auth_fd,F_SETFD,0)<0) _exit(1);
            execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/tools.py",seat_tool,(char *)NULL);
            _exit(1);
        }
        if ((command=='p'  || command=='k' || command=='a' || command=='u' || command==REVIEW_SAVED_SYSTEM) && gated) {
            close_range(4,~0U,0);
            if (fcntl(auth_fd,F_SETFD,0)<0) _exit(1);
            if (command==REVIEW_SAVED_SYSTEM) {
                execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/recovery.py","saved",(char *)NULL);
                _exit(1);
            }
            if (command=='u') {
                execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/recovery.py","gui",(char *)NULL);
                _exit(1);
            }
            execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/account.py",command=='k'?"code":command=='a'?"users":"change",(char *)NULL);
            _exit(1);
        }
        if (bridge) {
            if (dup2(pair[1],3)<0 || fcntl(3,F_SETFD,0)<0) _exit(1);
            close_range(4,~0U,0);
        } else close_range(3,~0U,0);
        if (command=='E') command=file_handler(selection);
        if (command=='Z' && gated && getuid()==1000) setenv("BYPASSER_UPDATE_SEAT","1",1);
        char code[]={command,0};
        bool file=strchr("VAPBDR",command)!=NULL;
        if (file || strchr("890!@%GKZT~^",command)) {
            if (file) {
                int fd=open(selection,O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
                struct stat st;
                if (fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || dup2(fd,3)<0) _exit(1);
                if (fd!=3) close(fd);
            }
            if (!getuid()) {
                if (setgroups(0,NULL) || setgid(1000) || setuid(1000) ||
                    setenv("HOME","/home/live",1)) _exit(1);
            }
            if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) _exit(1);
            char *args[16]={"apps",code,selection};
            if (command=='G' && *launch_flags) {
                char *rest=launch_flags;
                for (int i=3;i<15 && rest;i++) args[i]=strsep(&rest," ");
            }
            execv("/bin/apps",args);
            _exit(127);
        }
        execl("/bin/desktop-tool","desktop-tool",code,selection,(char *)NULL);
        _exit(127);
    }
    if (bridge) close(pair[1]);
    int status=-1;
    if (child>0) {
        while (term.fd>=0) {
            pid_t done=waitpid(child,&status,WNOHANG);
            if (done==child || (done<0 && errno!=EINTR)) break;
            struct pollfd p={term.fd,POLLIN,0};
            if (poll(&p,1,100)>0) read_shell();
        }
        if (term.fd<0) while (waitpid(child,&status,0)<0 && errno==EINTR) {}
        if (bridge && WIFEXITED(status) && WEXITSTATUS(status)!=0) notify("Graphical application exited early");
        if (command=='u' && WIFEXITED(status) && WEXITSTATUS(status)==42) {
            reset_preferences(); settings(false);
            for (int i=FILES;i<=NOTES_ID;i++) if (windows[i].open)
                move_window(&windows[i],windows[i].x,windows[i].y);
            notify("Desktop preferences applied");
        }
    }
    if (bridge) {
        char text[TRANSFER_LIMIT];
        ssize_t n=receive_text(pair[0],text);
        if (n) { clipboard_set(text,n); notify("Copied to desktop clipboard"); }
        explicit_bzero(text,sizeof text); close(pair[0]);
    }
    sigaction(SIGINT,&previous,NULL);
    // Never hand the privileged seat socket to the package manager.
    if (command=='Z' && gated && getuid()==1000 && WIFEXITED(status) && WEXITSTATUS(status)==43)
        foreground(REVIEW_SAVED_SYSTEM);
}

int main(int argc,char **argv)
{
    installed=access("/etc/installed",F_OK)==0;
    gated=installed && getenv("BYPASSER_GATE")!=NULL;
    signin=argc==2 && !strcmp(argv[1],"--signin");
    if (gated) fcntl(auth_fd,F_SETFD,FD_CLOEXEC);
    if (argc==6 && !strcmp(argv[1],"--prompt")) init_dialog(argv+2);
    int mode;
    struct fb_var_screeninfo v;
    struct fb_fix_screeninfo f;
    struct termios saved, input;
    int fd = open("/dev/fb0", O_RDWR|O_CLOEXEC);
    if (fd < 0 || ioctl(fd, FBIOGET_VSCREENINFO, &v) ||
        ioctl(fd, FBIOGET_FSCREENINFO, &f) || v.bits_per_pixel != 32 ||
        v.xres < 480 || v.yres < 400 || v.xoffset || v.yoffset ||
        f.line_length < 4ULL*v.xres || (uint64_t)f.line_length*v.yres > f.smem_len ||
        ioctl(0, KDGETMODE, &mode) ||
        tcgetattr(0, &saved)) {
        if (signin) return 77;
        fprintf(stderr, "Unsupported display; starting console.\n");
        return 1;
    }
    stride = f.line_length;
    screen = mmap(NULL, f.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (screen == MAP_FAILED || ioctl(0, KDSETMODE, KD_GRAPHICS)) return 1;
    input = saved;
    cfmakeraw(&input);
    int key = EOF;
    physical=screen; pitch=stride;
    native_w=width=v.xres; native_h=height=v.yres;
    set_zone(0);
    if (!signin) settings(false);
    if (installed && !signin && !dialog && getenv("HOME")) {
        const int keys[]={'6','2','7','3','5','1'};
        for (int i=0;i<6;i++) {
            char path[4096];
            if (snprintf(path,sizeof path,"%s/.local/share/system-tools/open%d",getenv("HOME"),i+5)<(int)sizeof path && !access(path,F_OK))
                action(keys[i]);
        }
    }
    if (dialog && !strcmp(dialog[0],"pdf")) {
        snprintf(selection,sizeof selection,"%s",dialog[3]);
        file_preferences=0;
        open_document();
        if (!image_data) { ioctl(0,KDSETMODE,KD_TEXT); return 1; }
        pdf_page=true;
    }
    for (;;) {
        if (tcsetattr(0,TCSAFLUSH,&input)) { key=EOF; break; }
        int mouse=open("/dev/input/mice",O_RDONLY|O_NONBLOCK|O_CLOEXEC);
        int hotkeys=signin || dialog?-1:open("/run/desktop-keys",O_RDWR|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
        if (dialog && !strcmp(dialog[0],"manage") && !strcmp(dialog[1],"Updating")) {
            struct pollfd done={atoi(dialog[3]),POLLIN,0};
            paint(); present_display();
            if (done.fd>=3) while (poll(&done,1,-1)<0 && errno==EINTR) {}
            key=CANCEL;
        } else key=interact(mouse,hotkeys);
        if (hotkeys>=0) close(hotkeys);
        if (mouse>=0) close(mouse);
        tcsetattr(0,TCSAFLUSH,&saved);
        if (key<=0 || key>127 || !strchr("E3IvupkaJFYWX890!@%GKZT~^",key)) break;
        if (capturing()) stop_capture();
        ioctl(0,KDSETMODE,KD_TEXT);
        if (gated && (key=='F' || key=='Y')) {
            if (!request_radio(key))
                notify("Radio manager unavailable");
        } else {
            foreground(key);
            if (clip_panel && key=='E') library_dirty=true;
        }
        if (ioctl(0,KDSETMODE,KD_GRAPHICS)) { key=EOF; break; }
        if (view==FILES || view==NETWORK) refresh();
    }
    if (dirty) note_file(true);
    stop_capture();
    stop_shell();
    stop_music();
    ioctl(0,KDSETMODE,KD_TEXT);
    if (signin || locked || key==BROKEN) {
        clear_secret();
        if (signin && key==ACCEPT) return 0;
        if (signin && key==OFF) return 2;
        return 1;
    }
    if (dialog) {
        if (key==NEXT) puts(answer);
        explicit_bzero(answer,sizeof answer);
        return key==NEXT?0:2;
    }
    if (key==EOF) return 1;
    putchar(key);
    return 0;
}
