// Context menus and Atlas gestures are local to this framebuffer session.
enum { DESKTOP_MENU=2000, PERSONALISE, DESKTOP_INBOX, MOVE_CONFIRM };
static int popup_x,popup_y;
static struct {
    int key,x,y,start_x,start_y;
    bool moved,valid;
    char name[256],target[256];
    struct stat source,destination;
} drop;

static bool desktop_space(int x,int y)
{
    if (menu || view==SHUTDOWN || y>=height-bar_height() || hit(x,y)) return false;
    for (int i=0;i<depth;i++) {
        int l,t,w,h;
        if (windows[stack[i]].hidden) continue;
        bounds(stack[i],&l,&t,&w,&h);
        if (x>=l && y>=t && x<l+w && y<t+h) return false;
    }
    return true;
}

static void draw_desktop_menu(void)
{
    count=0;
    int x=popup_x,y=popup_y;
    card(x,y,236,276,true);
    label(x+18,y+16,"Desktop",1);
    software_button(x+180,y+7,42,27,"X",false);
    software_button(x+14,y+50,208,PERSONALISE,"Personalise",true);
    software_button(x+14,y+94,208,DISPLAY_PANEL,"Display settings",false);
    software_button(x+14,y+138,208,DESKTOP,no_icons?"Show icons":"Hide icons",false);
    software_button(x+14,y+182,208,BAR,no_bar?"Show taskbar":"Hide taskbar",false);
    software_button(x+14,y+226,208,DESKTOP_INBOX,"Notifications",false);
}

static const char *file_row(int key)
{
    int i=lists[FILES].page+key-'A';
    if (key<'A' || key>'D' || i>=lists[FILES].total) return NULL;
    return lists[FILES].entries[i]->d_name;
}

static bool start_drop(int key,int x,int y)
{
    if (view!=FILES || locked || signin || menu || dialog || editing || tray_open || calendar || clip_panel) return false;
    const char *name=file_row(key);
    if (!name) return false;
    drop.key=key; drop.start_x=x; drop.start_y=y; drop.moved=false;
    strcpy(drop.name,name);
    drop.valid=!lstat(name,&drop.source) && (S_ISREG(drop.source.st_mode) || S_ISDIR(drop.source.st_mode));
    return true;
}

static int update_drop(int x,int y,bool release)
{
    if (!drop.key) return 0;
    if (view!=FILES || locked || signin || menu || dialog || editing || tray_open || calendar || clip_panel) {
        drop.key=0; return 0;
    }
    drop.x=x; drop.y=y;
    if (abs(x-drop.start_x)>5 || abs(y-drop.start_y)>5) drop.moved=true;
    if (!release) return 0;
    int original=drop.key;
    drop.key=0;
    int key=hit(x,y);
    if (!drop.moved) return key==original?key:0;
    if (!drop.valid || key==original) return 0;
    const char *target=key=='U'?"..":file_row(key);
    if (!target || lstat(target,&drop.destination) || !S_ISDIR(drop.destination.st_mode)) return 0;
    strcpy(drop.target,target);
    editing=MOVE_CONFIRM;
    return 0;
}

static void draw_drop(void)
{
    if (editing==MOVE_CONFIRM) {
        count=0;
        int x=(width-420)/2,y=(height-248)/2;
        card(x,y,420,248,true); label(x+20,y+18,"Move item?",2);
        char line[48];
        snprintf(line,sizeof line,"Item: %.32s",drop.name); label(x+20,y+76,line,1);
        snprintf(line,sizeof line,"Into: %.32s",!strcmp(drop.target,"..")?"Parent folder":drop.target);
        label(x+20,y+110,line,1);
        ink(x+20,y+149,"Existing names will not be replaced.",1,0xbdbdc6);
        software_button(x+20,y+192,148,27,"Cancel",false);
        software_button(x+252,y+192,148,'\r',"Move",true);
    } else if (drop.key && drop.moved) {
        int x=clamp(drop.x+12,0,width-224),y=clamp(drop.y+18,0,height-42);
        char line[30]; snprintf(line,sizeof line,"Move %.19s",drop.name);
        rounded(x,y,222,40,10,primary[theme]); label(x+10,y+10,line,1);
    }
}

static void confirm_drop(void)
{
    int fd=open(drop.target,O_DIRECTORY|O_NOFOLLOW|O_RDONLY|O_CLOEXEC);
    struct stat dir,item;
    bool valid=fd>=0 && !fstat(fd,&dir) && !lstat(drop.name,&item) &&
        dir.st_dev==drop.destination.st_dev && dir.st_ino==drop.destination.st_ino &&
        item.st_dev==drop.source.st_dev && item.st_ino==drop.source.st_ino;
    bool ok=valid && !renameat2(AT_FDCWD,drop.name,fd,drop.name,RENAME_NOREPLACE);
    int error=valid?errno:ESTALE;
    if (fd>=0) close(fd);
    errno=error;
    file_result(ok,"Moved");
}
