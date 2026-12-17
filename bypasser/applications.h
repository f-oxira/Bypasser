// 32 px RGBA marks, in ZIP_ID through PRISM_ID order.
extern const unsigned char brands[];
__asm__(".pushsection .rodata\n.balign 4\nbrands:\n.incbin \"brands.bin\"\n.popsection");
static void brand_icon(const unsigned char *rgba,int w,int h,int x,int y,int size)
{
    for (int j=0;j<size;j++) {
        uint32_t *row=(uint32_t *)(screen+(y+j)*stride)+x;
        for (int i=0;i<size;i++) {
            const unsigned char *p=rgba+4*(j*h/size*w+i*w/size);
            row[i]=mix(row[i],(p[0]<<16)|(p[1]<<8)|p[2],p[3]+1);
        }
    }
}

enum { SHIELD_APP=1097, UPDATE_CENTER=1098, PACKAGES=1099, EXTERNAL=1100 };
struct entry { char name[96],comment[256],icon[512],exec[512],flags[512]; unsigned char *image; int w,h; };
static struct entry extra[3];
static int extras;
static char launch_flags[512];
static void clear_apps(void)
{
    for (int i=0;i<extras;i++) stbi_image_free(extra[i].image);
    extras=0;
}
static void load_mark(struct entry *e)
{
    char path[1024];
    const char *formats[]={"/usr/share/icons/hicolor/48x48/apps/%s.png",
        "/usr/share/icons/hicolor/128x128/apps/%s.png","/usr/share/icons/hicolor/256x256/apps/%s.png",
        "/usr/share/icons/hicolor/32x32/apps/%s.png","/usr/share/pixmaps/%s.png"};
    if (!*e->icon) return;
    for (unsigned i=0;i<sizeof formats/sizeof *formats;i++) {
        snprintf(path,sizeof path,*e->icon=='/'?"%s":formats[i],e->icon);
        struct stat st;
        int channels;
        if (!stat(path,&st) && S_ISREG(st.st_mode) && st.st_size<2097152 &&
            stbi_info(path,&e->w,&e->h,&channels) && e->w<=1024 && e->h<=1024) {
            e->image=stbi_load(path,&e->w,&e->h,&channels,4);
            if (e->image) return;
        }
        if (*e->icon=='/') return;
    }
}
// Support simple graphical desktop entries without interpreting shell syntax.
static bool read_entry(FILE *f,struct entry *e)
{
    char line[1024]; bool section=false,app=false;
    while (fgets(line,sizeof line,f)) {
        line[strcspn(line,"\r\n")]=0;
        if (*line=='[') { section=!strcmp(line,"[Desktop Entry]"); continue; }
        char *v=strchr(line,'=');
        if (!section || !v) continue;
        *v++=0;
        if (!strcmp(line,"Type")) app=!strcmp(v,"Application");
        if ((!strcmp(line,"Hidden") || !strcmp(line,"NoDisplay") || !strcmp(line,"Terminal")) && !strcmp(v,"true")) return false;
        if (!strcmp(line,"Name") && strlen(v)<sizeof e->name) strcpy(e->name,v);
        if (!strcmp(line,"Comment") && strlen(v)<sizeof e->comment) strcpy(e->comment,v);
        if (!strcmp(line,"Icon") && strlen(v)<sizeof e->icon) strcpy(e->icon,v);
        if (!strcmp(line,"Exec")) {
            // Support common flag-only launchers without invoking a shell or
            // evaluating desktop entry substitutions. No filenames are supplied.
            char *rest=v;
            v=strsep(&rest," ");
            e->flags[0]=0;
            int total=0;
            while (rest) {
                char *arg=strsep(&rest," ");
                if (!*arg || (strlen(arg)==2 && arg[0]=='%' && strchr("fFuU",arg[1]))) continue;
                if (*arg!='-' || strspn(arg,"-abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_=.,:/+")!=strlen(arg)
                    || ++total>12 || strlen(e->flags)+strlen(arg)+2>sizeof e->flags) return false;
                if (*e->flags) strcat(e->flags," ");
                strcat(e->flags,arg);
            }
            if (!*v || (*v!='/' && strchr(v,'/')) || strlen(v)>490) return false;
            snprintf(e->exec,sizeof e->exec,"%s%s",*v=='/'?"":"/usr/bin/",v);
        }
    }
    return app && *e->name && *e->exec && !access(e->exec,X_OK);
}
static void search_apps(const char *dir)
{
    DIR *d=opendir(dir);
    if (!d) return;
    struct dirent *item;
    while (extras<3 && (item=readdir(d))) {
        const char *ext=strrchr(item->d_name,'.');
        if (!ext || strcmp(ext,".desktop")) continue;
        int fd=openat(dirfd(d),item->d_name,O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
        if (fd<0) continue;
        struct stat st;
        if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size>65536) { close(fd); continue; }
        FILE *f=fdopen(fd,"r");
        if (!f) { close(fd); continue; }
        struct entry e={0};
        if (read_entry(f,&e) && (strcasestr(e.name,query) || strcasestr(e.comment,query))) {
            load_mark(&e); extra[extras++]=e;
        }
        fclose(f);
    }
    closedir(d);
}
