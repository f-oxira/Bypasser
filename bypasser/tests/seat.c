// Substitute only the display/input hardware. Exercise the real gate over its
// private socket, using the same desktop actions as a person at the keyboard.
#define main desktop_main
#include "../desk.c"
#undef main
#include <assert.h>

static void type(const char *s)
{
    while (*s) assert(!action(*s++));
}

static unsigned char radio_switch(unsigned char target)
{
    struct stat info;
    assert(!stat("/sys/class/rfkill/rfkill2",&info));
    unsigned char packet[16]={0,'K',1,target,0,0,0,2},status=255;
    uint64_t inode=(uint64_t)info.st_ino;
    for (int i=15;i>=8;i--) { packet[i]=inode&255; inode>>=8; }
    assert(send(auth_fd,packet,sizeof packet,MSG_NOSIGNAL)==sizeof packet);
    assert(recv(auth_fd,&status,1,0)==1);
    return status;
}

static unsigned char interface_switch(unsigned char opcode,unsigned char target)
{
    const char *name=opcode=='k'?"1-2.3:1.0":"1-2.3:1.1";
    const char *path=opcode=='k'?"/sys/bus/usb/devices/1-2.3:1.0":"/sys/bus/usb/devices/1-2.3:1.1";
    struct stat info;
    assert(!stat(path,&info));
    unsigned char packet[64]={0,opcode,target},status=255;
    uint64_t inode=(uint64_t)info.st_ino;
    for (int i=10;i>=3;i--) { packet[i]=inode&255; inode>>=8; }
    strcpy((char *)packet+11,name);
    size_t len=12+strlen(name);
    assert(send(auth_fd,packet,len,MSG_NOSIGNAL)==(ssize_t)len);
    assert(recv(auth_fd,&status,1,0)==1);
    return status;
}

int main(int argc,char **argv)
{
    signin=argc==2 && !strcmp(argv[1],"--signin");
    installed=gated=true;
    if (!signin && getuid()==1001) {
        assert(!strcmp(getenv("USER"),"sam") && !report_desktop());
        assert(access("/home/alex/resumed",R_OK) && access("/etc/shadow",R_OK));
        assert(!action('7') && !action(DEVICE) && !editing && !action(LOCAL_USERS));
        assert(!request_radio('F') && !request_wired("eth0"));
        // Direct requests must fail even when bypassing the settings UI.
        assert(radio_switch(1)!=0);
        assert(interface_switch('k',1)!=0);
        assert(interface_switch('j',1)!=0);
        for (const char *op="ONWwVv"; *op; op++) {
            unsigned char packet[]={0,*op},status;
            assert(send(auth_fd,packet,2,MSG_NOSIGNAL)==2);
            assert(recv(auth_fd,&status,1,0)==1 && status!=0);
        }
        for (const char *op="TG"; *op; op++) {
            unsigned char packet[]={0,*op,1},status;
            assert(send(auth_fd,packet,3,MSG_NOSIGNAL)==3);
            assert(recv(auth_fd,&status,1,0)==1 && status!=0);
        }
        assert(!close(creat("resumed",0600)));
        putchar('4');
        return 0;
    }
    assert(getenv("BYPASSER_GATE") && !strcmp(getenv("USER"),"alex"));
    assert(getuid()==(signin?0:1000));
    assert(getgid()==(signin?0:1000));
    if (signin) {
        assert(!request_radio('F') && report_desktop()==1);
        type("discard"); assert(!action(9) && !*answer && !strcmp(getenv("USER"),"sam"));
        assert(!action(SWITCH_USER) && !strcmp(getenv("USER"),"alex"));
        assert(!action(RECOVER));
        type("0123456789abcdef0123456789abcdef\rUpdated pass 123\rUpdated pass 123\r");
        assert(!recovery_stage && !*recovery_secret && !*replacement && !*answer);
        assert(recovery_notice && !strcmp(recovery_notice,"Changed. Sign in again"));
    }
    if (!signin) {
        assert(!report_desktop());
        assert(request_radio('F') && request_radio('Y'));
        assert(!radio_switch(1) && !radio_switch(0));
        assert(!interface_switch('k',1) && !interface_switch('k',0));
        assert(!interface_switch('j',1) && !interface_switch('j',0));
        assert(!request_radio('Z'));
        char invalid[]={0,'F','x'}; unsigned char status=0;
        assert(send(auth_fd,invalid,sizeof invalid,MSG_NOSIGNAL)==sizeof invalid);
        assert(recv(auth_fd,&status,1,0)==1 && status!=0);
        assert(request_wired("eth0"));
        assert(!request_wired("../invalid"));
        assert(request_wired(NULL));
        assert(access("/etc/shadow",R_OK)!=0);
        assert(!action('7') && view==SETTINGS);
        assert(access("/etc/bypasser-clock",F_OK));
        action(AUTO_TIME); assert(!access("/etc/bypasser-clock",F_OK));
        action(AUTO_TIME); assert(access("/etc/bypasser-clock",F_OK));
        action(DEVICE); type("lab-23\r"); assert(!editing);
        assert(!action('L') && locked && !request_radio('Y'));
    }
    type("Wrong pass");
    assert(!action('\r') && !*answer && retry_at>monotime());
    assert(signin || locked);
    type("ignored"); assert(!*answer);
    sleep(2);
    type("Updated pass 123");
    if (signin) {
        assert(action('\r')==ACCEPT);
    } else {
        assert(!action('\r') && !locked && view==SETTINGS);
        assert(!close(creat("resumed",0600)));
        putchar('4');
    }
    return 0;
}
