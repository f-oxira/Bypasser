// Keep a single local audio track alongside foreground applications. The
// player inherits the opened file only, never the seat or clipboard socket.
#include <sys/wait.h>
#include <signal.h>
static pid_t music;
enum { STOP_MUSIC=18600 };
static bool music_active(void)
{
    if (music>0 && waitpid(music,NULL,WNOHANG)==music) music=0;
    return music>0;
}
static void stop_music(void)
{
    if (!music_active()) return;
    kill(music,SIGTERM);
    for (int i=0;i<20 && music_active();i++) usleep(10000);
    if (music_active()) {
        kill(music,SIGKILL);
        while (waitpid(music,NULL,0)<0 && errno==EINTR) {}
        music=0;
    }
}
static bool music_file(const char *name)
{
    const char *ext=strrchr(name,'.');
    if (!ext) return false;
    const char *types[]={".wav",".flac",".mp3",".ogg",".opus",".m4a",".aac",NULL};
    for (int i=0;types[i];i++) if (!strcasecmp(ext,types[i])) return true;
    return false;
}
static bool play_music(const char *name)
{
    if (!getuid() || !music_file(name)) return false;
    int fd=open(name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    struct stat st;
    if (fd<0) return false;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode)) { close(fd); return false; }
    stop_music();
    music=fork();
    if (!music) {
        if (dup2(fd,3)<0) _exit(1);
        close_range(4,~0U,0);
        int null=open("/dev/null",O_RDWR|O_CLOEXEC);
        if (null<0) _exit(1);
        for (int i=0;i<3;i++) if (dup2(null,i)<0) _exit(1);
        unsetenv("BYPASSER_GATE");
        if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) _exit(1);
        execl("/bin/apps","apps","audio",(char *)NULL);
        _exit(1);
    }
    close(fd);
    return music>0;
}
