// Display interface-local IPv4 state, not remote connectivity.
// Leading NUL distinguishes these packets from non-empty password attempts.
#include <net/if.h>
#include <netinet/in.h>
#include <arpa/inet.h>

static bool address_of(const char *name,char *text,size_t size)
{
    struct ifreq request={0};
    if (strlen(name)>=IFNAMSIZ) return false;
    strcpy(request.ifr_name,name);
    int fd=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);
    if (fd<0) return false;
    bool ok=ioctl(fd,SIOCGIFADDR,&request)==0;
    close(fd);
    if (!ok) return false;
    struct sockaddr_in addr;
    memcpy(&addr,&request.ifr_addr,sizeof addr);
    return inet_ntop(AF_INET,&addr.sin_addr,text,size)!=NULL;
}

enum link_kind { LINK_OFFLINE, LINK_WIRED, LINK_WIRELESS };

static enum link_kind network_kind(void)
{
    char address[INET_ADDRSTRLEN],path[320];
    DIR *dir=opendir("/sys/class/net");
    if (!dir) return LINK_OFFLINE;
    enum link_kind kind=LINK_OFFLINE;
    struct dirent *e;
    while ((e=readdir(dir))) {
        const char *name=e->d_name;
        if (*name=='.' || !strcmp(name,"lo") || !address_of(name,address,sizeof address)) continue;
        snprintf(path,sizeof path,"/sys/class/net/%s/carrier",name);
        FILE *carrier=fopen(path,"r");
        if (carrier) {
            int first=fgetc(carrier); fclose(carrier);
            if (first!='1') continue;
        }
        snprintf(path,sizeof path,"/sys/class/net/%s/phy80211",name);
        if (!access(path,F_OK)) { kind=LINK_WIRELESS; break; }
        kind=LINK_WIRED;
    }
    closedir(dir);
    return kind;
}

static bool request_radio(int key)
{
    if (!gated || locked || signin || (key!='F' && key!='Y')) return false;
    char packet[2]={0,key};
    unsigned char reply;
    return send(auth_fd,packet,sizeof packet,MSG_NOSIGNAL)==sizeof packet &&
           recv(auth_fd,&reply,1,0)==1 && !reply;
}

static bool request_wired(const char *device)
{
    char packet[2+IFNAMSIZ]={0,device?'U':'D'};
    size_t n=2;
    if (device) {
        if (strlen(device)>=IFNAMSIZ) return false;
        strcpy(packet+2,device); n+=strlen(device);
    }
    unsigned char reply;
    return send(auth_fd,packet,n,MSG_NOSIGNAL)==(ssize_t)n &&
           recv(auth_fd,&reply,1,0)==1 && reply==0;
}
