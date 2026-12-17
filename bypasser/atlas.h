// Atlas keeps a directory handle for the clipboard, independent of navigation.
enum { FILE_MENU=1200, RENAME_ITEM, CONFIRM_TRASH, BIN_LIST, GALLERY, OPTIONS=1220 };
static int source_dir=-1;
static char picked[256],source_name[256];
static struct stat source_stat;
static bool moving;
static const char *bin_name=".atlas-trash";
static unsigned char *image_data;
static int iw,ih,turn,zoom;
static bool pdf_page;
static int pan_x,pan_y;

static void close_atlas_overlay(void)
{
    stbi_image_free(image_data); image_data=NULL;
    editing=0; problem=NULL;
}

static int open_document(void)
{
    const char *ext=strrchr(selection,'.');
    if ((file_preferences&1) || !ext || (strcasecmp(ext,".jpg") && strcasecmp(ext,".jpeg") && strcasecmp(ext,".png") && strcasecmp(ext,".bmp"))) return 'E';
    int fd=open(selection,O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
    struct stat st;
    if (fd<0) return 0;
    FILE *f=fdopen(fd,"rb");
    if (!f) { close(fd); return 0; }
    int channels;
    if (!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size<=24*1024*1024 &&
        stbi_info_from_file(f,&iw,&ih,&channels) && iw>0 && ih>0 && iw<=8192 && ih<=8192 && iw*ih<=16000000)
        image_data=stbi_load_from_file(f,&iw,&ih,&channels,3);
    fclose(f);
    if (!image_data) { notify("Gallery: unsupported or large image"); return 0; }
    editing=GALLERY; pan_x=pan_y=turn=zoom=0;
    return 0;
}

static void draw_gallery(void)
{
    int w=width-56,h=height-144,sw=turn%2?ih:iw,sh=turn%2?iw:ih;
    int dw=w,dh=(int64_t)w*sh/sw;
    if (dh>h) { dh=h; dw=(int64_t)h*sw/sh; }
    dw=(dw?dw:1)<<zoom; dh=(dh?dh:1)<<zoom;
    card(12,12,width-24,height-24,true);
    if (pdf_page) {
        char title[32]; snprintf(title,sizeof title,"PDF  /  Page %.6s",dialog[1]);
        label(30,34,title,1);
        software_button(width-199,24,80,'<',"Prev",false);
        software_button(width-110,24,80,'>',"Next",false);
    } else label(30,28,"Gallery",2);
    char text[64]; snprintf(text,sizeof text,"%d x %d   /   %dx",sw,sh,1<<zoom);
    if (!pdf_page) ink(width-208,36,text,1,0xbabac0);
    int mx=dw>w?(dw-w)/2:0,my=dh>h?(dh-h)/2:0;
    pan_x=clamp(pan_x,-mx,mx); pan_y=clamp(pan_y,-my,my);
    rect(28,68,w,h,0x08080a);
    for (int y=0;y<h;y++) {
        int v=y+(dh-h)/2+pan_y;
        if (v<0 || v>=dh) continue;
        v=(int64_t)v*sh/dh;
        uint32_t *row=(uint32_t *)(screen+(68+y)*stride)+28;
        for (int x=0;x<w;x++) {
            int u=x+(dw-w)/2+pan_x;
            if (u<0 || u>=dw) continue;
            u=(int64_t)u*sw/dw;
            int sx=turn%2?v:u,sy=turn%2?u:v;
            if (turn==2 || turn==3) sx=iw-1-sx;
            if (turn==1 || turn==2) sy=ih-1-sy;
            unsigned char *p=image_data+3*(sy*iw+sx);
            row[x]=(p[0]<<16)|(p[1]<<8)|p[2];
        }
    }
    int x=(width-420)/2,y=height-62;
    software_button(x,y,54,'-',"-",false); software_button(x+60,y,54,'+',"+",false);
    software_button(x+120,y,64,'0',"Fit",false); software_button(x+190,y,110,'r',"Rotate",false);
    software_button(x+306,y,114,27,"Close",true);
    if (pdf_page) ink(30,68,"W A S D to pan",1,0xff6074);
}

static bool copy_regular(void)
{
    int in=openat(source_dir,source_name,O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
    if (in<0) return false;
    struct stat st;
    if (fstat(in,&st) || !S_ISREG(st.st_mode) || st.st_ino!=source_stat.st_ino || st.st_dev!=source_stat.st_dev) {
        close(in); errno=ESTALE; return false;
    }
    char tmp[]=".atlas-copy-XXXXXX";
    int out=mkstemp(tmp);
    if (out<0) { close(in); return false; }
    char buf[65536]; ssize_t n;
    while ((n=read(in,buf,sizeof buf))>0) if (write(out,buf,n)!=n) break;
    bool ok=n==0 && !fsync(out);
    if (close(out)) ok=false;
    close(in);
    if (ok) ok=!renameat2(AT_FDCWD,tmp,AT_FDCWD,source_name,RENAME_NOREPLACE);
    if (!ok) { int error=errno; unlink(tmp); errno=error; }
    return ok;
}

static void file_result(bool ok,const char *success)
{
    int error=errno;
    close_atlas_overlay(); refresh();
    lists[FILES].notice=ok?success:error==EEXIST?"Name exists":error==EXDEV?"Different disk":"Action failed";
    notify(lists[FILES].notice);
}

static int open_bin(bool create)
{
    if (create && mkdir(bin_name,0700) && errno!=EEXIST) return -1;
    int fd=open(bin_name,O_DIRECTORY|O_RDONLY|O_NOFOLLOW);
    if (fd<0) return -1;
    struct stat st;
    if (fstat(fd,&st) || st.st_uid!=geteuid() || (st.st_mode&077)) { close(fd); errno=EACCES; return -1; }
    return fd;
}

static void draw_file_menu(void)
{
    count=0;
    if (editing==GALLERY) { draw_gallery(); return; }
    int x=(width-432)/2,y=(height-320)/2;
    card(x,y,432,320,true);
    label(x+20,y+18,editing==BIN_LIST?"Folder trash":editing==CONFIRM_TRASH?"Move to trash?":editing==RENAME_ITEM?"Rename":"File actions",2);
    software_button(x+370,y+16,42,27,"X",false);
    if (editing==BIN_LIST) {
        ink(x+20,y+70,"Select an item to restore it here",1,0xbdbdc6);
        if (!item_count) label(x+20,y+120,"Trash is empty",1);
        for (int i=0;i<3 && page+i<item_count;i++) {
            char line[40]; snprintf(line,sizeof line,"%d   %.23s",i+1,items[page+i]->d_name);
            software_button(x+20,y+104+i*46,392,'1'+i,line,false);
        }
        if (page) software_button(x+20,y+262,120,'<',"Previous",false);
        if (page+3<item_count) software_button(x+292,y+262,120,'>',"Next",false);
        return;
    }
    char line[40]; snprintf(line,sizeof line,"%.24s",picked);
    ink(x+20,y+70,line,1,0xff8491);
    if (editing==FILE_MENU) {
        software_button(x+20,y+110,190,'c',"Copy",false);
        software_button(x+222,y+110,190,'x',"Cut",false);
        software_button(x+20,y+160,190,'r',"Rename",false);
        software_button(x+222,y+160,190,'d',"Trash",false);
        software_button(x+20,y+210,190,'b',"Folder trash",false);
        if (source_dir>=0) software_button(x+222,y+210,190,'v',"Paste here",true);
        if (music_file(picked) && getuid()) software_button(x+20,y+263,392,'p',"Play in background",true);
        else ink(x+20,y+273,"Copy files or move items on the same disk.",1,0xbdbdc6);
        return;
    }
    if (editing==RENAME_ITEM) {
        rounded(x+20,y+115,392,44,8,0x29292e);
        size_t n=strlen(field); label(x+30,y+127,field+(n>22?n-22:0),1);
        if (problem) ink(x+20,y+180,problem,1,0xff8491);
    } else label(x+20,y+125,"Restore later from this folder's trash.",1);
    software_button(x+20,y+257,130,27,"Cancel",false);
    software_button(x+246,y+257,166,'\r',editing==RENAME_ITEM?"Rename":"Move to trash",true);
}

static void atlas_action(int key)
{
    if (key==27) { end_browse(); close_atlas_overlay(); return; }
    if (editing==GALLERY) {
        if (key=='r' || key=='R') turn=(turn+1)%4;
        if (key=='+' || key=='=') zoom=clamp(zoom+1,0,3);
        if (key=='-') zoom=clamp(zoom-1,0,3);
        if (key=='0') zoom=pan_x=pan_y=0;
        if (key=='w' || key=='W') pan_y-=100;
        if (key=='s' || key=='S') pan_y+=100;
        if (key=='a' || key=='A') pan_x-=100;
        if (key=='d' || key=='D') pan_x+=100;
        return;
    }
    if (editing==BIN_LIST) {
        if (key=='<' && page) page-=3;
        if (key=='>' && page+3<item_count) page+=3;
        int i=page+key-'1';
        if (key<'1' || key>'3' || i>=item_count) return;
        const char *s=items[i]->d_name;
        int fd=open_bin(false);
        bool ok=fd>=0 && !renameat2(fd,s,AT_FDCWD,s,RENAME_NOREPLACE);
        if (fd>=0) close(fd);
        end_browse(); file_result(ok,"Restored"); return;
    }
    if (editing==CONFIRM_TRASH) {
        if (key!='\r' && key!='\n') return;
        int fd=open_bin(true);
        bool ok=fd>=0 && !renameat2(AT_FDCWD,picked,fd,picked,RENAME_NOREPLACE);
        if (fd>=0) close(fd);
        file_result(ok,"Moved to folder trash"); return;
    }
    if (editing==RENAME_ITEM) {
        size_t n=strlen(field);
        if (key==127 || key==8) { if (n) field[n-1]=0; }
        else if (key=='\r' || key=='\n') {
            if (!n || *field=='.' || strchr(field,'/')) { problem="Enter a visible name without slashes"; return; }
            if (renameat2(AT_FDCWD,picked,AT_FDCWD,field,RENAME_NOREPLACE)) { problem="Name exists or access denied"; return; }
            file_result(true,"Renamed");
        } else if (key>=32 && key<=126 && n<255) { field[n]=key; field[n+1]=0; }
        return;
    }
    if (key=='p' && music_file(picked)) {
        notify(play_music(picked)?"VLC started / stop in App volume":"Cannot start playback");
        close_atlas_overlay(); return;
    }
    if (key=='b') {
        int fd=open_bin(false);
        if (fd>=0) {
            int n=scandirat(fd,".",&items,visible,alphasort); close(fd);
            if (n>=0) item_count=n;
        }
        editing=BIN_LIST; return;
    }
    if (key=='v' && source_dir>=0) {
        struct stat st;
        bool valid=!fstatat(source_dir,source_name,&st,AT_SYMLINK_NOFOLLOW) && st.st_ino==source_stat.st_ino && st.st_dev==source_stat.st_dev;
        bool ok=valid && (moving?!renameat2(source_dir,source_name,AT_FDCWD,source_name,RENAME_NOREPLACE):copy_regular());
        if (ok && moving) { close(source_dir); source_dir=-1; }
        file_result(ok,moving?"Moved":"Copied"); return;
    }
    if (key=='r') { editing=RENAME_ITEM; strcpy(field,picked); problem=NULL; }
    if (key=='d') editing=CONFIRM_TRASH;
    if (key=='c' || key=='x') {
        struct stat st;
        if (lstat(picked,&st) || (!S_ISREG(st.st_mode) && !(key=='x' && S_ISDIR(st.st_mode)))) {
            editing=0; lists[FILES].notice="Files only"; return;
        }
        if (source_dir>=0) close(source_dir);
        source_dir=open(".",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
        source_stat=st; strcpy(source_name,picked); moving=key=='x'; editing=0;
        lists[FILES].notice=source_dir<0?"Clipboard error":"Ready to paste";
    }
}

// Quick access uses the same working directory as file actions and drag/drop.
enum { ATLAS_HOME=18000 };
static const char *places[]={"Home","Documents","Downloads","Pictures","Videos","Music"};
static void atlas_place(int i)
{
    const char *home=getenv("HOME");
    char path[4096];
    if (!home || snprintf(path,sizeof path,"%s/%s",home,i?places[i]:"")>=(int)sizeof path || chdir(path)) {
        lists[FILES].notice="Folder unavailable"; return;
    }
    refresh();
}
static void folder_icon(int x,int y)
{
    rounded(x,y,11,8,2,0xe99a28); rounded(x,y+3,23,15,3,0xe9a432);
    rect(x+2,y+5,19,6,0xffefb6); rounded(x,y+7,23,12,3,0xffcc55);
}
static void atlas_explorer(int x,int y,int w,int h)
{
    int left=x+184,right=x+w-16;
    struct listing *files=&lists[FILES];
    char *cwd=getcwd(NULL,0); const char *home=getenv("HOME");
    const char *path=cwd?cwd:"Unavailable";
    bool personal=home && !strncmp(path,home,strlen(home)) && (!path[strlen(home)] || path[strlen(home)]=='/');
    if (personal) path+=strlen(home);
    char text[256];
    snprintf(text,sizeof text,"%s%s%.180s",personal?"Home":"",personal && *path?"  >  ":"",personal && *path?path+1:path);
    int max=(w-262)/10;
    rounded(x+12,y+60,w-24,44,8,0x232328);
    software_button(x+16,y+64,55,'U',"Up",false);
    software_button(x+77,y+64,82,'R',"Refresh",false);
    rounded(x+168,y+64,w-188,36,7,0x16161b);
    folder_icon(x+180,y+72);
    label(x+214,y+72,text+(strlen(text)>(size_t)max?strlen(text)-max:0),1);
    rounded(x+12,y+114,154,h-132,10,0x1c1c22);
    ink(x+27,y+130,"Quick access",1,0xaaaab9);
    for (int i=0;i<6;i++) {
        int top=y+162+i*39;
        bool selected=personal && (i?(*path && !strcmp(path+1,places[i])):!*path);
        if (selected) { rounded(x+18,top,142,36,7,0x38242e); rect(x+18,top+8,3,20,accents[theme]); }
        if (i) folder_icon(x+27,top+8); else symbol(x+28,top+8,0,0xff8394);
        label(x+59,top+8,places[i],1);
        buttons[count++]=(struct button){x+18,top,142,ATLAS_HOME+i};
    }
    software_button(x+20,y+h-63,138,BIN_LIST,"Recycle Bin",false);
    software_button(left,y+114,122,'N',"+ New folder",false);
    if (source_dir>=0) software_button(left+130,y+114,82,22,"Paste",false);
    ink(left,y+166,"Name",1,0xbdbcc9); ink(right-208,y+166,"Type",1,0xbdbcc9); ink(right-116,y+166,"Size",1,0xbdbcc9);
    rect(left,y+192,right-left,1,0x35353c);
    if (!files->total) ink(left,y+221,"This folder is empty",1,0xbbbbc5);
    for (int i=0;i<4 && files->page+i<files->total;i++) {
        int t=y+200+i*46;
        const char *name=files->entries[files->page+i]->d_name;
        struct stat st; bool exists=!stat(name,&st),folder=exists && S_ISDIR(st.st_mode);
        if (folder) folder_icon(left+6,t+8);
        else { rounded(left+9,t+7,17,22,3,0xc4d9ff); for (int j=0;j<3;j++) rect(left+12,t+12+j*4,11,2,0x5273aa); }
        snprintf(text,sizeof text,"%.*s",(right-left-260)/11,name); label(left+39,t+8,text,1);
        const char *ext=strrchr(name,'.');
        snprintf(text,sizeof text,"%.8s",folder?"Folder":ext?ext+1:"File"); ink(right-208,t+8,text,1,0xbcbcc6);
        if (exists && !folder) { snprintf(text,sizeof text,"%.0f KB",(double)st.st_size/1024); ink(right-116,t+8,text,1,0xbcbcc6); }
        buttons[count++]=(struct button){left,t,right-left-50,'A'+i};
        software_button(right-44,t,44,OPTIONS+i,"...",false);
    }
    int bottom=y+h-60;
    rect(left,bottom-9,right-left,1,0x35353c);
    snprintf(text,sizeof text,"%d items    /    Page %d of %d",files->total,files->page/4+1,(files->total+3)/4?:1);
    ink(left,bottom+9,files->notice?files->notice:text,1,0xbbbbc5);
    if (files->page) software_button(right-148,bottom,70,'<',"Prev",false);
    if (files->page+4<files->total) software_button(right-72,bottom,72,'>',"Next",false);
    free(cwd);
}
