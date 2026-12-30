// Toggle only an emulated USB audio interface in an isolated QEMU guest.
#define main gate_main
#include "../gate.c"
#undef main
#include <assert.h>
#include <dirent.h>

int main(void)
{
    assert(!getuid() && !access("/session-lock-test",F_OK) && !access("/live/linux",F_OK));
    for (int attempt=0;attempt<15;attempt++) {
        DIR *dir=opendir("/sys/bus/usb/devices");
        if (!dir) { sleep(1); continue; }
        struct dirent *entry;
        while ((entry=readdir(dir))) {
            if (!usb_interface_name(entry->d_name)) continue;
            char path[256],klass[16]={0},state[8]={0};
            snprintf(path,sizeof path,"/sys/bus/usb/devices/%.40s",entry->d_name);
            int node=open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
            if (node<0) continue;
            struct stat info;
            int fd=openat(node,"bInterfaceClass",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
            ssize_t n=fd<0?-1:read(fd,klass,sizeof klass-1);
            if (fd>=0) close(fd);
            fd=openat(node,"authorized",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
            ssize_t m=fd<0?-1:read(fd,state,sizeof state-1);
            if (fd>=0) close(fd);
            int failed=fstat(node,&info);
            close(node);
            if (failed || n<=0 || m<=0 || strcmp(klass,"01\n") || strcmp(state,"1\n")) continue;
            char packet[64]={0,'j',0};
            uint64_t inode=info.st_ino;
            for (int i=10;i>=3;i--) { packet[i]=inode&255; inode>>=8; }
            strcpy(packet+11,entry->d_name);
            size_t len=12+strlen(entry->d_name);
            assert(!usb_interface_request(packet,len));
            node=open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC); assert(node>=0);
            fd=openat(node,"authorized",O_RDONLY|O_NOFOLLOW|O_CLOEXEC); assert(fd>=0);
            memset(state,0,sizeof state);
            assert(read(fd,state,sizeof state-1)>0 && !strcmp(state,"0\n"));
            close(fd); close(node);
            packet[2]=1;
            assert(!usb_interface_request(packet,len));
            node=open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC); assert(node>=0);
            fd=openat(node,"authorized",O_RDONLY|O_NOFOLLOW|O_CLOEXEC); assert(fd>=0);
            memset(state,0,sizeof state);
            assert(read(fd,state,sizeof state-1)>0 && !strcmp(state,"1\n"));
            close(fd); close(node); closedir(dir);
            puts("BYPASSER_AUDIO_INTERFACE_OK");
            return 0;
        }
        closedir(dir); sleep(1);
    }
    fprintf(stderr,"No authorized emulated USB audio interface in disposable guest\n");
    return 1;
}
