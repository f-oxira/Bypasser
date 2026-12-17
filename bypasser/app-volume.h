// One byte per application in the user's home, shared with live PCM streams.
#include <sys/file.h>
#include <sys/stat.h>
static const char *const mix_ids[]={"brave","discord","vlc","prism","gmail","notion","remote","terminal"};
#define MIX_COUNT ((int)(sizeof mix_ids/sizeof *mix_ids))
static int mix_open(int i)
{
    char path[4096]; const char *home=getenv("HOME");
    if (!home || i<0 || i>=MIX_COUNT ||
        snprintf(path,sizeof path,"%s/.volume-%s",home,mix_ids[i])>=(int)sizeof path) return -1;
    int fd=open(path,O_RDWR|O_CREAT|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW,0600);
    struct stat st;
    if (fd<0) return -1;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_uid!=getuid() || st.st_nlink!=1) {
        close(fd); return -1;
    }
    return fd;
}
static int mix_adjust(int i,int delta,int *active)
{
    int fd=mix_open(i);
    if (fd<0) return -1;
    if (active) *active=flock(fd,LOCK_EX|LOCK_NB)<0 && errno==EWOULDBLOCK;
    unsigned char level=100;
    ssize_t n=pread(fd,&level,1,0);
    int v=level+delta;
    level=v<0?0:v>100?100:v;
    int ok=n>=0 && (!delta || pwrite(fd,&level,1,0)==1);
    close(fd);
    return ok?level:-1;
}
