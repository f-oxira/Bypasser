// Installed single-seat login supervisor. Not setuid. Only this process reads
// shadow; its socket never accepts a login name, command, or filesystem path.
#define _GNU_SOURCE
#include <crypt.h>
#include <linux/fs.h>
#include <arpa/inet.h>
#include <sys/ioctl.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <poll.h>
#include <sched.h>
#include <sys/syscall.h>
#include <sys/mount.h>
#include <pwd.h>
#include <shadow.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/pidfd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "device.h"

// Fixed at build time. The slot VM uses a private persistent directory;
// ordinary installations retain the standard shadow and recovery paths.
#ifndef ACCOUNT_DIR
#define ACCOUNT_DIR "/etc"
#endif
static int boot_setting(const char *message,size_t length)
{
    if (length!=3 || (message[2]!=0 && message[2]!=1)) return 1;
    const char *file=message[1]=='G'?"/etc/shield-guard":"/etc/bypasser-clock";
    if (!message[2]) {
        if (unlink(file) && errno!=ENOENT) return 1;
        if (message[1]=='T') unlink("/run/clock-synced");
        return 0;
    }
    int fd=open(file,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0644);
    if (fd<0) return 1;
    return close(fd)!=0;
}

static int rename_device(const char *name,size_t n)
{
    if (!valid_device(name,n)) return 1;
    int fd=open("/etc/.hostname.new",O_CREAT|O_TRUNC|O_WRONLY|O_NOFOLLOW,0644);
    if (fd<0) return 1;
    bool ok=write(fd,name,n)==(ssize_t)n && write(fd,"\n",1)==1 && !fsync(fd);
    if (close(fd) || !ok || sethostname(name,n) || rename("/etc/.hostname.new","/etc/hostname")) {
        unlink("/etc/.hostname.new"); return 1;
    }
    return 0;
}

static char user[25];
static char home[40];

#include "users.h"

static bool verify(const char *password)
{
    FILE *fp=fopen(ACCOUNT_DIR "/shadow","r");
    if (!fp) return false;
    bool valid=false;
    struct spwd *sp;
    while ((sp=fgetspent(fp))) {
        if (strcmp(user,sp->sp_namp)) continue;
        const char *hash=sp->sp_pwdp;
        if (!*password || !hash || strncmp(hash,"$6$",3)) break;
        struct crypt_data data={0};
        const char *candidate=crypt_r(password,hash,&data);
        if (candidate && strlen(candidate)==strlen(hash)) {
            unsigned diff=0;
            for (size_t i=0;hash[i];i++) diff|=hash[i]^candidate[i];
            valid=diff==0;
        }
        explicit_bzero(&data,sizeof data);
        break;
    }
    fclose(fp);
    return valid;
}

static unsigned failures;
static time_t blocked;
static unsigned attempt(const char *password,time_t now)
{
    if (now<blocked) return blocked-now;
    if (verify(password)) { failures=0; blocked=0; return 0; }
    unsigned delay=++failures%3 ? 2 : 30;
    blocked=now+delay;
    return delay;
}

// Only the signed-in account may be changed. No names, hashes or paths in IPC.
static bool replace_password(const char *next)
{
    char salt[CRYPT_GENSALT_OUTPUT_SIZE];
    if (!crypt_gensalt_rn("$6$",100000,NULL,0,salt,sizeof salt)) return false;
    struct crypt_data data={0};
    char *hash=crypt_r(next,salt,&data);
    FILE *in=NULL,*out=NULL;
    char tmp[]=ACCOUNT_DIR "/.shadow-XXXXXX";
    bool ok=false,changed=false;
    if (!hash || strncmp(hash,"$6$",3) || !(in=fopen(ACCOUNT_DIR "/shadow","r"))) goto done;
    int fd=mkstemp(tmp);
    if (fd<0) goto done;
    if (!(out=fdopen(fd,"w"))) { close(fd); goto discard; }
    char line[4096];
    while (fgets(line,sizeof line,in)) {
        if (!strchr(line,'\n')) goto discard;
        if (!strncmp(line,user,strlen(user)) && line[strlen(user)]==':') {
            char *tail=strchr(line+strlen(user)+1,':');
            if (!tail || changed || fprintf(out,"%s:%s%s",user,hash,tail)<0) goto discard;
            changed=true;
        } else if (fputs(line,out)<0) goto discard;
    }
    if (!changed || ferror(in) || fflush(out) || fsync(fd)) goto discard;
    int result=fclose(out); out=NULL;
    if (!result && !rename(tmp,ACCOUNT_DIR "/shadow")) {
        int dir=open(ACCOUNT_DIR,O_DIRECTORY|O_RDONLY);
        if (dir>=0) { int synced=fsync(dir); (void)synced; close(dir); }
        ok=true;
    }
discard:
    if (out) fclose(out);
    if (!ok) unlink(tmp);
done:
    if (in) fclose(in);
    explicit_bzero(&data,sizeof data);
    return ok;
}


static bool save_recovery(const char *code)
{
    if (strlen(code)!=32 || strspn(code,"0123456789abcdef")!=32) return false;
    char salt[CRYPT_GENSALT_OUTPUT_SIZE],tmp[]=ACCOUNT_DIR "/.recovery-XXXXXX";
    if (!crypt_gensalt_rn("$6$",100000,NULL,0,salt,sizeof salt)) return false;
    struct crypt_data data={0};
    char *hash=crypt_r(code,salt,&data);
    int fd=mkstemp(tmp);
    bool ok=fd>=0 && hash && !strncmp(hash,"$6$",3) &&
        write(fd,hash,strlen(hash))==(ssize_t)strlen(hash) && !fsync(fd);
    if (fd>=0) {
        if (close(fd) || !ok || rename(tmp,RECOVERY)) { unlink(tmp); ok=false; }
    }
    explicit_bzero(&data,sizeof data);
    return ok;
}

static bool consume_recovery(const char *code)
{
    if (strlen(code)!=32) return false;
    int fd=open(RECOVERY,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return false;
    char hash[256]={0};
    ssize_t n=read(fd,hash,sizeof hash-1);
    close(fd);
    if (n<=0 || strncmp(hash,"$6$",3)) return false;
    struct crypt_data data={0};
    char *candidate=crypt_r(code,hash,&data);
    unsigned diff=!candidate || strlen(candidate)!=(size_t)n;
    if (!diff) for (ssize_t i=0;i<n;i++) diff|=candidate[i]^hash[i];
    explicit_bzero(&data,sizeof data);
    return !diff && !unlink(RECOVERY);
}

static unsigned change_password(const char *packet,size_t n,time_t now)
{
    if (n<2 || n>132 || packet[n-1] || !access("/.factory/pending",F_OK)) return 1;
    const char *old=packet+2,*end=packet+n;
    const char *sep=memchr(old,0,n-2);
    if (!sep || sep==old || sep-old>64) return 1;
    const char *next=sep+1;
    if (end-next<13 || end-next>65 || strlen(next)!=(size_t)(end-next-1) ||
        !strcmp(next,old) || strchr(next,':')) return 1;
    for (const char *c=next;*c;c++) if (*c<32 || *c>126) return 1;
    if (packet[1]=='Q') {
        if (now<blocked) return blocked-now;
        if (!consume_recovery(old)) return attempt("",now);
        failures=0; blocked=0;
    } else {
        unsigned delay=attempt(old,now);
        if (delay) return delay;
        if (packet[1]=='R') return save_recovery(next)?0:1;
        if (unlink(RECOVERY) && errno!=ENOENT) return 1;
    }
    return replace_password(next)?0:1;
}

// USB interface names are kernel identifiers, not paths. Limit the grammar to
// bus-port[.port]*:configuration.interface and never accept separators or
// traversal components. Only audio and video interfaces can be controlled below.
static bool usb_interface_name(const char *s)
{
    if (!s || !*s || strlen(s)>40) return false;
    const char *p=s;
    if (*p<'0' || *p>'9') return false;
    while (*p>='0' && *p<='9') p++;
    if (*p++!='-' || *p<'0' || *p>'9') return false;
    while (*p>='0' && *p<='9') p++;
    while (*p=='.') {
        p++;
        if (*p<'0' || *p>'9') return false;
        while (*p>='0' && *p<='9') p++;
    }
    if (*p++!=':' || *p<'0' || *p>'9') return false;
    while (*p>='0' && *p<='9') p++;
    if (*p++!='.' || *p<'0' || *p>'9') return false;
    while (*p>='0' && *p<='9') p++;
    return !*p;
}

static unsigned char usb_interface_request(const char *message,size_t length)
{
    // NUL, opcode, target, 8-byte inode, NUL-terminated interface name.
    if (length<15 || length>52 || message[0] ||
        (message[1]!='k' && message[1]!='j' && message[1]!='l') ||
        (message[2]!=0 && message[2]!=1) || message[length-1] ||
        strlen(message+11)!=length-12 || !usb_interface_name(message+11)) return 1;
    uint64_t inode=0;
    for (int i=3;i<11;i++) inode=(inode<<8)|(unsigned char)message[i];
    if (!inode) return 1;
    int parent=open("/sys/bus/usb/devices",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    if (parent<0) return 1;
    // Entries in /sys/bus/usb/devices are kernel-provided symlinks.
    int dir=openat(parent,message+11,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    close(parent);
    if (dir<0) return 1;
    struct stat info;
    char klass[8]={0},state[8]={0};
    int ok=0;
    if (fstat(dir,&info) || (uint64_t)info.st_ino!=inode) goto video_done;
    int fd=openat(dir,"bInterfaceClass",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    ssize_t n=fd<0?-1:read(fd,klass,sizeof klass-1);
    if (fd>=0) close(fd);
    const char *expected=message[1]=='k'?"0e\n":message[1]=='j'?"01\n":"07\n";
    if (n<=0 || strcmp(klass,expected)) goto video_done;
    fd=openat(dir,"authorized",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    n=fd<0?-1:read(fd,state,sizeof state-1);
    if (fd>=0) close(fd);
    if (n<=0 || strcmp(state,message[2]?"0\n":"1\n")) goto video_done;
    fd=openat(dir,"authorized",O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
    if (fd>=0) { ok=write(fd,message[2]?"1":"0",1)==1; close(fd); }
video_done:
    close(dir);
    return !ok;
}

// No user-supplied command or path. Only the already authenticated desktop
// can launch the fixed radio panels, request DHCP, or disconnect our lease.
static unsigned char network_request(const char *message,size_t length)
{
    char name[16]={0};
    if (length>=2 && (message[1]=='k' || message[1]=='j')) return usb_interface_request(message,length);
    if (length==2 && message[1]=='O') {
        // Owner only. Fixed mount and range; the filesystem selects free blocks.
        int fd=open("/",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
        if (fd<0) return 1;
        struct fstrim_range range={.len=~0ULL,.minlen=4096};
        int result=ioctl(fd,FITRIM,&range);
        close(fd);
        return result!=0;
    }
    // Reject stale selections if a radio disappeared or its index was reused.
    // The displayed sysfs inode is a lifetime token, not an authorization secret.
    if (length==16 && message[1]=='K' && (message[2]==1 || message[2]==2) &&
        (message[3]==0 || message[3]==1)) {
        uint32_t index;
        uint64_t inode=0;
        memcpy(&index,message+4,sizeof index);
        for (int i=8;i<16;i++) inode=(inode<<8)|(unsigned char)message[i];
        char path[64],type[24]={0},soft[8]={0},hard[8]={0};
        snprintf(path,sizeof path,"/sys/class/rfkill/rfkill%u",ntohl(index));
        int dir=open(path,O_DIRECTORY|O_RDONLY|O_CLOEXEC);
        if (dir<0) return 1;
        struct stat info;
        int ok=0;
        if (fstat(dir,&info) || !inode || (uint64_t)info.st_ino!=inode) goto radio_done;
        int fd=openat(dir,"type",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        ssize_t n=fd<0?-1:read(fd,type,sizeof type-1);
        if (fd>=0) close(fd);
        if (n<=0 || strcmp(type,message[2]==1?"wlan\n":"bluetooth\n")) goto radio_done;
        fd=openat(dir,"soft",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        n=fd<0?-1:read(fd,soft,sizeof soft-1);
        if (fd>=0) close(fd);
        if (n<=0 || strcmp(soft,message[3]?"0\n":"1\n")) goto radio_done;
        fd=openat(dir,"hard",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        n=fd<0?-1:read(fd,hard,sizeof hard-1);
        if (fd>=0) close(fd);
        if (n<=0 || strcmp(hard,"0\n")) goto radio_done;
        fd=openat(dir,"soft",O_WRONLY|O_NOFOLLOW|O_CLOEXEC);
        if (fd>=0) {
            ok=write(fd,message[3]?"1":"0",1)==1;
            close(fd);
        }
radio_done:
        close(dir);
        return !ok;
    }
    bool destination=(length==6 || length==18) && (message[1]=='X' || message[1]=='x');
    bool firewall=length==2 && message[1]=='N';
    bool full=length==2 && message[1]>='1' && message[1]<='3';
    bool vpn=full || (length==2 && (message[1]=='W' || message[1]=='w' || message[1]=='V' || message[1]=='v'));
    bool radio=length==2 && (message[1]=='F' || message[1]=='Y');
    if (message[1]=='U') {
        if (length<3 || length>17) return 1;
        memcpy(name,message+2,length-2);
        if (strspn(name,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")!=length-2 ||
            name[0]=='-' || name[0]=='.') return 1;
    } else if (!destination && !firewall && !vpn && !radio && (message[1]!='D' || length!=2)) return 1;
    pid_t pid=fork();
    if (!pid) {
        close_range(3,~0U,0);
        if (radio) {
            if (clearenv() || setenv("PATH","/bin:/sbin:/usr/bin:/usr/sbin",1) ||
                setenv("HOME","/root",1) || chdir("/")) _exit(1);
            execl(message[1]=='F'?"/bin/wifi":"/bin/bluetooth","radio","--gui",(char *)NULL);
            _exit(1);
        }
        int null=open("/dev/null",O_RDWR);
        if (null<0) _exit(1);
        for (int fd=0;fd<3;fd++) if (dup2(null,fd)<0) _exit(1);
        if (clearenv() || setenv("PATH","/bin:/sbin:/usr/bin:/usr/sbin",1) || chdir("/")) _exit(1);
        if (destination) {
            const unsigned char *ip=(const unsigned char *)message+2;
            char address[INET6_ADDRSTRLEN];
            if (!inet_ntop(length==6?AF_INET:AF_INET6,ip,address,sizeof address)) _exit(1);
            execl("/usr/sbin/nft","nft",message[1]=='X'?"add":"delete","element","inet","bypasser",length==6?"blocked4":"blocked6","{",address,"}",(char *)NULL);
            _exit(1);
        }
        if (firewall) {
            execl("/usr/sbin/nft","nft","-f","/etc/firewall.nft",(char *)NULL);
            _exit(1);
        }
        if (vpn) {
            execl("/usr/bin/python3","/usr/bin/python3","-I","/usr/lib/bypasser/vpn.py",
                  full?(message[1]=='1'?"full1":message[1]=='2'?"full2":"full3"):
                  message[1]=='W'?"up":message[1]=='V'?"up2":message[1]=='v'?"up3":"down",(char *)NULL);
            _exit(1);
        }
        execl("/bin/wired","wired",*name?"up":"down",name,(char *)NULL);
        _exit(1);
    }
    if (pid<0) return 1;
    int status;
    while (waitpid(pid,&status,0)<0) if (errno!=EINTR) return 1;
    return !(WIFEXITED(status) && WEXITSTATUS(status)==0);
}

// Only a fixed operation crosses the privilege boundary, never a path.
static unsigned profile_request(const char *packet,size_t n,time_t now)
{
    if (seat_uid!=FIRST_UID || n<5 || packet[n-1]) return 1;
    bool saved=packet[2]=='D' || packet[2]=='d';
    size_t offset=saved?67:3;
    if (n<offset+2 || n>offset+65 || strlen(packet+offset)!=n-offset-1) return 1;
    char manifest[65]={0};
    if (saved) {
        memcpy(manifest,packet+3,64);
        if (strspn(manifest,"0123456789abcdef")!=64) return 1;
    }
    bool restart=saved?packet[2]=='d':packet[2]=='i' || packet[2]=='v';
    const char *system_action=(saved || packet[2]=='I' || packet[2]=='i')?"install":
                              (packet[2]=='V' || packet[2]=='v')?"restore":packet[2]=='X'?"cancel":NULL;
    const char *action=packet[2]=='N'?"reset":packet[2]=='S'?"restore":packet[2]=='C'?"cancel":NULL;
    const char *factory=packet[2]=='F'?"schedule":packet[2]=='U'?"cancel":NULL;
    if ((!action && !system_action && !factory) || attempt(packet+offset,now)) return 1;
    if (!factory && !access("/.factory/pending",F_OK)) return 1;
    if (system_action && (access("/run/slot-confirmed",F_OK) || !access("/run/recovery-mode",F_OK))) return 1;
    pid_t child=fork();
    if (!child) {
        close_range(3,~0U,0);
        if (clearenv() || chdir("/")) _exit(1);
        if (factory) {
            execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/factory.py",factory,(char *)NULL);
            _exit(1);
        }
        if (system_action) {
            execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/boot_slots.py",system_action,saved?manifest:NULL,(char *)NULL);
            _exit(1);
        }
        execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/profile_switch.py",action,(char *)NULL);
        _exit(1);
    }
    if (child<0) return 1;
    int status;
    while (waitpid(child,&status,0)<0) if (errno!=EINTR) return 1;
    if (saved && status && !access("/boot-state/private/vm-diagnostic",F_OK)) {
        int serial=open("/dev/ttyS0",O_WRONLY|O_NOCTTY|O_NONBLOCK);
        if (serial>=0) {
            dprintf(serial,"\nSLOT-ERROR helper status %d\n",status);
            close(serial);
        }
    }
    if (restart && WIFEXITED(status) && WEXITSTATUS(status)==0) {
        // The privileged helper has already fsynced the selected trial.
        // Do not force a reset; ask init to shut down services normally.
        sync();
        struct stat running_init,installed_init;
        if (stat("/proc/1/exe",&running_init) || stat("/sbin/init",&installed_init) ||
            running_init.st_dev!=installed_init.st_dev || running_init.st_ino!=installed_init.st_ino) return 2;
        return kill(1,SIGTERM)==0 ? 0 : 2;
    }
    return !(WIFEXITED(status) && WEXITSTATUS(status)==0);
}

// Only a signed-in workspace can report its first displayed frame. This
// records boot readiness, never a caller-specified slot or revision.
static int desktop_ready(void)
{
    if (!access("/run/recovery-mode",F_OK) || access("/etc/installed",F_OK) ||
        access("/run/firewall-ready",F_OK) || access("/run/startup-complete",F_OK)) return 1;
    pid_t child=fork();
    if (!child) {
        close_range(3,~0U,0);
        int null=open("/dev/null",O_RDWR);
        if (null<0) _exit(1);
        for (int fd=0;fd<3;fd++) if (dup2(null,fd)<0) _exit(1);
        if (clearenv() || chdir("/")) _exit(1);
        execl("/usr/sbin/nft","nft","list","table","inet","bypasser",(char *)NULL);
        _exit(1);
    }
    if (child<0) return 1;
    int status;
    while (waitpid(child,&status,0)<0) if (errno!=EINTR) return 1;
    if (!WIFEXITED(status) || WEXITSTATUS(status)) return 1;
    int fd=open("/run/desktop-ready",O_CREAT|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
    if (fd<0 || close(fd)) return 1;
    if (access("/etc/bypasser-running-slot",F_OK)) return errno!=ENOENT;
    child=fork();
    if (!child) {
        close_range(3,~0U,0);
        if (clearenv() || chdir("/")) _exit(1);
        execl("/usr/bin/python3","python3","-I","/usr/lib/bypasser/boot_slots.py",(char *)NULL);
        _exit(1);
    }
    if (child<0) return 1;
    while (waitpid(child,&status,0)<0) if (errno!=EINTR) return 1;
    if (!WIFEXITED(status) || WEXITSTATUS(status)) return 1;
    fd=open("/run/slot-confirmed",O_CREAT|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
    return fd<0 || close(fd)!=0;
}

static unsigned add_user(const char *packet,size_t n,time_t now)
{
    if (seat_uid!=FIRST_UID || n<18 || n>157 || packet[n-1]) return 1;
    const char *end=packet+n,*owner=packet+2;
    const char *sep=memchr(owner,0,end-owner);
    if (!sep || sep==owner || sep-owner>64 || sep+1>=end) return 1;
    const char *name=sep+1;
    sep=memchr(name,0,end-name);
    if (!sep || sep+1>=end || !user_name(name)) return 1;
    const char *password=sep+1;
    if (strlen(password)!=(size_t)(end-password-1) || !strcmp(owner,password) || attempt(owner,now)) return 1;
    return !create_standard(name,password);
}

// An authentication packet contains one NUL-terminated password. The reply is a one-byte
// delay, with zero reserved for successful authentication.
static bool service(int fd, int pidfd, bool login)
{
    bool accepted=false;
    struct pollfd fds[]={{fd,POLLIN,0},{pidfd,POLLIN,0}};
    for (;;) {
        if (poll(fds,2,-1)<0) {
            if (errno==EINTR) continue;
            break;
        }
        if (fds[1].revents) break;
        char buf[160];
        ssize_t n=recv(fd,buf,sizeof buf,MSG_TRUNC);
        if (login && n==2 && !buf[0] && buf[1]=='A') {
            next_account();
            if (send(fd,user,strlen(user)+1,MSG_NOSIGNAL)!=(ssize_t)strlen(user)+1) break;
            continue;
        }
        if (!login && n>=2 && n<=(ssize_t)sizeof buf && !buf[0] && buf[1]=='A') {
            struct timespec now;
            clock_gettime(CLOCK_MONOTONIC,&now);
            unsigned char status=add_user(buf,n,now.tv_sec);
            explicit_bzero(buf,sizeof buf);
            if (send(fd,&status,1,MSG_NOSIGNAL)!=1) break;
            continue;
        }
        if (n>=2 && n<=132 && !buf[0] && (login ? buf[1]=='Q' : (buf[1]=='P' || buf[1]=='R' || buf[1]=='J'))) {
            struct timespec now;
            clock_gettime(CLOCK_MONOTONIC,&now);
            unsigned char status=buf[1]=='J'?profile_request(buf,n,now.tv_sec):change_password(buf,n,now.tv_sec);
            explicit_bzero(buf,sizeof buf);
            if (send(fd,&status,1,MSG_NOSIGNAL)!=1) break;
            continue;
        }
        if (!login && n>=2 && n<=65 && !buf[0]) {
            unsigned char status=(n==2 && buf[1]=='B')?(seat_uid==FIRST_UID?desktop_ready():0):
                                 seat_uid!=FIRST_UID?1:
                                 (buf[1]=='T'||buf[1]=='G')?boot_setting(buf,n):
                                 buf[1]=='H'?rename_device(buf+2,n-2):network_request(buf,n);
            if (send(fd,&status,1,MSG_NOSIGNAL)!=1) break;
            continue;
        }
        if (n<=0 || n>65 || buf[n-1]!=0 || strlen(buf)!=(size_t)n-1) {
            explicit_bzero(buf,sizeof buf);
            break;
        }
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC,&ts);
        unsigned char delay=attempt(buf,ts.tv_sec);
        explicit_bzero(buf,sizeof buf);
        if (send(fd,&delay,1,MSG_NOSIGNAL)!=1) break;
        if (!delay && login) { accepted=true; break; }
    }
    return accepted;
}

static void launch(int channel,bool login)
{
    if (dup2(channel,3)<0) _exit(1);
    if (channel!=3) close(channel);
    if (clearenv() || setenv("USER",user,1) || setenv("HOME",home,1) ||
        setenv("PATH","/bin:/usr/bin",1) || setenv("BYPASSER_GATE","1",1)) _exit(1);
    if (login) {
        if (next_account()) {
            if (!account() || setenv("BYPASSER_MULTI","1",1)) _exit(1);
        }
        // No shell, no user-controlled executables or preferences before login.
        execl("/bin/desk","desk","--signin",(char *)NULL);
        _exit(1);
    }
    if (fchown(0,seat_uid,1000) || fchmod(0,0600) || setgroups(0,NULL) ||
        setgid(1000) || setuid(seat_uid) || getuid()!=seat_uid || geteuid()!=seat_uid || chdir(home)) _exit(1);
    umask(0077);
    signal(SIGINT,SIG_DFL);
    signal(SIGQUIT,SIG_DFL);
    if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) _exit(1);
    execl("/bin/workspace","workspace",(char *)NULL);
    _exit(1);
}

static int session(bool login)
{
    // End every descendant (including detached clients) when this seat ends.
    // The fixture chroot has no procfs. The real seat must have one.
    bool isolated=!login;
#ifdef GATE_FIXTURE
    isolated=false;
#endif
    int pair[2];
    if (socketpair(AF_UNIX,SOCK_SEQPACKET,0,pair)) return 1;
    pid_t child=isolated?syscall(SYS_clone,CLONE_NEWPID|SIGCHLD,NULL,NULL,NULL,0):fork();
    if (child<0) return 1;
    if (!child) {
        close(pair[0]);
        if (isolated && (unshare(CLONE_NEWNS) || mount(NULL,"/",NULL,MS_PRIVATE|MS_REC,NULL) ||
            mount("proc","/proc","proc",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL))) _exit(1);
        launch(pair[1],login);
    }
    close(pair[1]);
    int pidfd=pidfd_open(child,0);
    if (pidfd<0) kill(child,SIGKILL);
    bool accepted=pidfd>=0 && service(pair[0],pidfd,login);
    close(pair[0]); close(pidfd);
    int status;
    while (waitpid(child,&status,0)<0) if (errno!=EINTR) return 1;
    if (!WIFEXITED(status)) return 1;
    if (login && WEXITSTATUS(status)==77) return 77;
    if (login && WEXITSTATUS(status)==2) return 2;
    return (!login || accepted) && WEXITSTATUS(status)==0 ? 0 : 1;
}

int main(void)
{
    struct rlimit limit={0,0};
    if (getuid()!=0 || setrlimit(RLIMIT_CORE,&limit) || !account()) return 1;
    int status=session(true);
    if (status==2) { execl("/sbin/poweroff","poweroff",(char *)NULL); return 1; }
    if (status) return status;
    status=session(false);
    if (fchown(0,0,0)) return 1;
    return status;
}
