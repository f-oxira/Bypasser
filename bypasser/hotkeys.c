// Filter in the kernel. Never give the desktop access to keyboard event nodes.
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdint.h>
#include <signal.h>
#include <unistd.h>
#include <sys/inotify.h>
#include "hotkeys.h"

static int filter(int fd,int type,const unsigned long *bits,size_t length)
{
    struct input_mask mask={.type=type,.codes_size=length,.codes_ptr=(uintptr_t)bits};
    return ioctl(fd,EVIOCSMASK,&mask);
}

static int open_device(int n)
{
    char path[64];
    snprintf(path,sizeof path,"/dev/input/event%d",n);
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_CLOEXEC);
    if (fd<0) return -1;
    unsigned long types=(1UL<<EV_KEY)|(1UL<<EV_SW),lid=1UL<<SW_LID;
    unsigned long keys[KEY_MAX/64+1]={0};
    int wanted[]={KEY_LEFTMETA,KEY_RIGHTMETA,KEY_SEARCH,KEY_POWER};
    for (int i=0;i<4;i++) keys[wanted[i]/64]|=1UL<<(wanted[i]%64);
    for (int b=BTN_SIDE;b<=BTN_TASK;b++) keys[b/64]|=1UL<<(b%64);
    if (filter(fd,EV_KEY,keys,sizeof keys) || filter(fd,EV_SW,&lid,sizeof lid) ||
        filter(fd,EV_SYN,&types,sizeof types)) { close(fd); return -1; }
    return fd;
}

int main(void)
{
    signal(SIGPIPE,SIG_IGN);
    struct pollfd p[65];
    int watch=inotify_init1(IN_NONBLOCK|IN_CLOEXEC);
    if (watch<0) return 1;
    p[0]=(struct pollfd){watch,POLLIN,0};
    for (int i=1;i<=64;i++) p[i]=(struct pollfd){-1,POLLIN,0};
    for (;;) {
        int wd=inotify_add_watch(watch,"/dev/input",IN_CREATE|IN_DELETE);
        for (int i=1;i<=64;i++) if (p[i].fd<0) p[i].fd=open_device(i-1);
        for (;;) {
            int ready=poll(p,65,wd<0?3000:-1);
            if (ready<0) return 1;
            if (!ready) break;
            if (p[0].revents) {
                char buf[4096];
                while (read(watch,buf,sizeof buf)>0) {}
                break;
            }
            for (int i=1;i<=64;i++) if (p[i].revents) {
                struct input_event e;
                if (read(p[i].fd,&e,sizeof e)!=sizeof e) {
                    close(p[i].fd); p[i].fd=-1; continue;
                }
                char code=hotkey(&e);
                if (!code) continue;
                int pipe=open("/run/desktop-keys",O_WRONLY|O_NONBLOCK|O_NOFOLLOW);
                if (pipe>=0) {
                    ssize_t sent=write(pipe,&code,1);
                    (void)sent;
                    close(pipe);
                }
            }
        }
    }
}
