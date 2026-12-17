// Filename search only. Don't follow symlinks, cross hidden directories or
// recursively index an unbounded home tree on the desktop event loop.
enum { RESULT=1000, RESULTS=3 };
static char hits[RESULTS][4096],previous_query[sizeof query];
static int matches,remaining;
static void find_files(const char *folder,int level)
{
    DIR *d=opendir(folder);
    if (!d) return;
    struct dirent *e;
    while (matches<RESULTS && remaining>0 && (e=readdir(d))) {
        remaining--;
        if (e->d_name[0]=='.') continue;
        struct stat st;
        if (fstatat(dirfd(d),e->d_name,&st,AT_SYMLINK_NOFOLLOW)) continue;
        char path[4096];
        if (snprintf(path,sizeof path,"%s/%s",folder,e->d_name)>=(int)sizeof path) continue;
        if (S_ISDIR(st.st_mode) && level<6) find_files(path,level+1);
        if (S_ISREG(st.st_mode) && strcasestr(e->d_name,query)) strcpy(hits[matches++],path);
    }
    closedir(d);
}
static void search_home(void)
{
    if (!strcmp(previous_query,query)) return;
    strcpy(previous_query,query); matches=0; remaining=4096;
    clear_apps();
    if (*query) {
        search_apps("/usr/share/applications");
        search_apps("/usr/local/share/applications");
        if (installed && getenv("HOME")) {
            char path[4096];
            if (snprintf(path,sizeof path,"%s/.local/share/applications",getenv("HOME"))<(int)sizeof path) search_apps(path);
        }
    }
    const char *base=getenv("HOME");
    if (*query && base && *base=='/') find_files(base,0);
}

// Route Files and Start through the same handlers. Unknown binary data is
// never handed to the text editor automatically.
static int file_handler(const char *name)
{
    const char *ext=strrchr(name,'.');
    if (ext && ext[1]) {
        static const struct { char key; const char *types; } groups[]={
            {'V',"|mp4|mkv|webm|mov|avi|mpeg|mpg|m4v|ogv|flv|wmv|mp3|wav|flac|ogg|opus|m4a|aac|wma|gif|jpg|jpeg|png|bmp|webp|tif|tiff|"},
            {'A',"|zip|7z|rar|tar|gz|tgz|xz|bz2|iso|cab|zst|jar|epub|"},
            {'P',"|pdf|"}, {'B',"|htm|html|"},
            {'D',"|docx|odt|pptx|xlsx|ods|odp|"}
        };
        char token[24];
        if (strlen(ext)<sizeof token-2 && !strchr(ext,'|')) {
            snprintf(token,sizeof token,"|%s|",ext+1);
            for (size_t i=0;i<sizeof groups/sizeof groups[0];i++)
                if (strcasestr(groups[i].types,token)) {
                    if (groups[i].key=='B' && (file_preferences&2)) return 'R';
                    return groups[i].key;
                }
        }
    }
    int fd=open(name,O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
    if (fd<0) return 'U';
    char data[4096]; ssize_t n=read(fd,data,sizeof data); close(fd);
    return n>=0 && !memchr(data,0,n)?(file_preferences&4?'R':'E'):'U';
}
