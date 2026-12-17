#include "device.h"
static char field[4096];
enum { BROWSE=930, CHOOSE };
static struct dirent **items;
static int item_count,page;
static char folder_path[4096];

static void end_browse(void)
{
    for (int i=0;i<item_count;i++) free(items[i]);
    free(items); items=NULL; item_count=page=0; folder_path[0]=0;
}

static void browse(const char *path)
{
    char resolved[4096];
    struct dirent **entries=NULL;
    if (!realpath(path,resolved)) return;
    int n=scandir(resolved,&entries,visible,alphasort);
    if (n<0) return;
    end_browse();
    strcpy(folder_path,resolved); items=entries; item_count=n;
}

static void draw_browser(void)
{
    int x=(width-448)/2,y=(height-340)/2;
    card(x,y,448,340,true);
    label(x+18,y+15,editing==FACE_FILE?"Choose avatar":"Choose wallpaper",2);
    size_t n=strlen(folder_path);
    ink(x+18,y+56,folder_path+(n>27?n-27:0),1,0xbdbdc6);
    if (!item_count) label(x+18,y+106,"Empty folder",1);
    for (int i=0;i<4 && page+i<item_count;i++) {
        char line[32];
        struct dirent *d=items[page+i];
        snprintf(line,sizeof line,"%s%.23s",d->d_type==DT_DIR?"/ ":"",d->d_name);
        button(x+18,y+88+i*44,412,'A'+i,line,false);
        buttons[count-1].key=CHOOSE+i;
    }
    button(x+18,y+286,92,'U',"Up",false);
    if (page) button(x+116,y+286,92,'<',"Prev",false);
    if (page+4<item_count) button(x+214,y+286,92,'>',"Next",false);
    button(x+318,y+286,112,'C',"Back",false);
    buttons[count-1].key=27;
}

static const char *problem;

static void draw_editor(void)
{
    int x=(width-448)/2,y=(height-228)/2;
    count=0;
    if (*folder_path) { draw_browser(); return; }
    card(x,y,448,228,true);
    label(x+20,y+18,editing==NEW_DIR?"New folder":editing==DEVICE?"Device name":editing==FACE_FILE?"Import avatar":"Import wallpaper",2);
    label(x+20,y+65,editing==NEW_DIR?"Create a folder in this location":editing==DEVICE?"Letters, numbers and hyphens (1-63)":"PNG or JPEG - Full path or relative to Home",1);
    rounded(x+18,y+94,412,38,7,0x29292e);
    size_t n=strlen(field);
    label(x+28,y+104,n?field+(n>23?n-23:0):editing>=DEVICE?"new-name":"Pictures/photo.jpg",1);
    if (problem) ink(x+20,y+141,problem,1,0xff8491);
    button(x+18,y+177,120,'X',"Cancel",false);
    buttons[count-1].key=27;
    if (editing<DEVICE) {
        button(x+151,y+177,132,'+',"Browse",false);
        buttons[count-1].key=BROWSE;
    }
    button(x+296,y+177,134,'>',editing==NEW_DIR?"Create":editing==DEVICE?"Rename":"Import",true);
    buttons[count-1].key='\r';
}

static int edit_setting(int key)
{
    size_t n=strlen(field);
    problem=NULL;
    if (key==BROWSE || (key=='\t' && editing<DEVICE)) { browse(getenv("HOME")?:"."); return 0; }
    if (*folder_path) {
        if (key==27) end_browse();
        else if (key=='<' && page) page-=4;
        else if (key=='>' && page+4<item_count) page+=4;
        else {
            if (key>='a' && key<='z') key-=32;
            if (key>='A' && key<='D') key=CHOOSE+key-'A';
            int i=page+key-CHOOSE;
            if (key!='U' && (key<CHOOSE || key>=CHOOSE+4 || i>=item_count)) return 0;
            char path[4096];
            if (snprintf(path,sizeof path,"%s/%s",folder_path,key=='U'?"..":items[i]->d_name)>=(int)sizeof path) return 0;
            struct stat st;
            if (!stat(path,&st) && S_ISDIR(st.st_mode)) browse(path);
            else { strcpy(field,path); end_browse(); }
        }
        return 0;
    }
    if (key==27) editing=0;
    else if (key==127 || key==8) { if (n) field[n-1]=0; }
    else if (key=='\r' || key=='\n') {
        if (editing==NEW_DIR) {
            if (!n || n>255 || field[0]=='.' || strchr(field,'/')) {
                problem="Choose a visible name without slashes"; return 0;
            }
            if (mkdir(field,0700)) { problem="Already exists or access denied"; return 0; }
            refresh();
        } else if (editing==DEVICE) {
            if (!valid_device(field,n)) { problem="Invalid device name"; return 0; }
            bool ok=false;
            if (gated) {
                char packet[65]={0,'H'};
                memcpy(packet+2,field,n);
                unsigned char reply;
                ok=send(auth_fd,packet,n+2,MSG_NOSIGNAL)==(ssize_t)n+2 &&
                    recv(auth_fd,&reply,1,0)==1 && reply==0;
            } else if (!installed) ok=!sethostname(field,n);
            if (!ok) { problem="Could not rename device"; return 0; }
        } else {
            char path[4096];
            int len=field[0]=='/'?snprintf(path,sizeof path,"%s",field):
                snprintf(path,sizeof path,"%s/%s",getenv("HOME")?:".",field);
            if (len<0 || len>=(int)sizeof path || !picture_file(editing==FACE_FILE,path)) {
                problem="Cannot import. Check path, size and format."; return 0;
            }
            settings(true);
        }
        editing=0;
    } else if (key>=32 && key<127 && n<sizeof field-1) { field[n]=key; field[n+1]=0; }
    return 0;
}
