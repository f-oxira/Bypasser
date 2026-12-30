#define GATE_FIXTURE 1
#define sethostname mock_hostname
#define main gate_main
#include "../gate.c"
#undef main
#include <assert.h>
#include <pty.h>

int mock_hostname(const char *name,size_t n)
{
    return n==6 && !memcmp(name,"lab-23",6)?0:-1;
}

static void fixture_value(const char *path,const char *value)
{
    int fd=open(path,O_WRONLY|O_CREAT|O_TRUNC,0644);
    assert(fd>=0 && write(fd,value,strlen(value))==(ssize_t)strlen(value));
    assert(!close(fd));
}

static void radio_fixture(void)
{
    const char *base="/sys/class/rfkill/rfkill2";
    assert(!mkdir(base,0755));
    fixture_value("/sys/class/rfkill/rfkill2/type","wlan\n");
    fixture_value("/sys/class/rfkill/rfkill2/soft","0\n");
    fixture_value("/sys/class/rfkill/rfkill2/hard","0\n");
    struct stat info;
    assert(!stat(base,&info));
    unsigned char request[16]={0,'K',1,1,0,0,0,2};
    uint64_t ino=(uint64_t)info.st_ino;
    for (int i=15;i>=8;i--) { request[i]=ino&255; ino>>=8; }
    assert(network_request((char *)request,8));
    request[15]^=1;
    assert(network_request((char *)request,sizeof request));
    request[15]^=1;
    request[2]=2;
    assert(network_request((char *)request,sizeof request));
    request[2]=1;
    fixture_value("/sys/class/rfkill/rfkill2/hard","1\n");
    assert(network_request((char *)request,sizeof request));
    fixture_value("/sys/class/rfkill/rfkill2/hard","0\n");
    fixture_value("/sys/class/rfkill/rfkill2/soft","1\n");
    assert(network_request((char *)request,sizeof request));
    fixture_value("/sys/class/rfkill/rfkill2/soft","0\n");
    assert(!network_request((char *)request,sizeof request));
    char value[3]={0};
    int fd=open("/sys/class/rfkill/rfkill2/soft",O_RDONLY);
    assert(fd>=0 && read(fd,value,2)==2 && !close(fd) && !strcmp(value,"1\n"));
    assert(!unlink("/sys/class/rfkill/rfkill2/soft"));
    assert(!symlink("/etc/shadow","/sys/class/rfkill/rfkill2/soft"));
    assert(network_request((char *)request,sizeof request));
    assert(!rename(base,"/sys/class/rfkill/old-radio"));
    assert(!mkdir(base,0755));
    fixture_value("/sys/class/rfkill/rfkill2/type","wlan\n");
    fixture_value("/sys/class/rfkill/rfkill2/soft","0\n");
    fixture_value("/sys/class/rfkill/rfkill2/hard","0\n");
    assert(network_request((char *)request,sizeof request));
    fd=open("/sys/class/rfkill/rfkill2/soft",O_RDONLY);
    assert(fd>=0 && read(fd,value,2)==2 && !close(fd) && !strcmp(value,"0\n"));
    puts("Per-radio gate rejects stale, blocked and malformed requests.");
}

static void usb_video_fixture(void)
{
    const char *base="/sys/bus/usb/devices/1-2.3:1.0";
    assert(!mkdir(base,0755));
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/bInterfaceClass","0e\n");
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/authorized","1\n");
    struct stat info; assert(!stat(base,&info));
    unsigned char request[64]={0,'k',0};
    uint64_t inode=info.st_ino;
    for (int i=10;i>=3;i--) { request[i]=inode&255; inode>>=8; }
    strcpy((char *)request+11,"1-2.3:1.0");
    size_t length=11+strlen((char *)request+11)+1;
    assert(!usb_interface_name("../../shadow") && !usb_interface_name("1-2:1.0/../../x"));
    assert(!usb_interface_name("1-2:1") && usb_interface_name("1-2.3:1.0"));
    assert(usb_interface_request((char *)request,length-1));
    request[10]^=1; assert(usb_interface_request((char *)request,length)); request[10]^=1;
    request[2]=2; assert(usb_interface_request((char *)request,length)); request[2]=0;
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/bInterfaceClass","03\n");
    assert(usb_interface_request((char *)request,length));
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/bInterfaceClass","0e\n");
    assert(!network_request((char *)request,length));
    char value[3]={0};
    int fd=open("/sys/bus/usb/devices/1-2.3:1.0/authorized",O_RDONLY);
    assert(fd>=0 && read(fd,value,2)==2 && !close(fd) && !strcmp(value,"0\n"));
    assert(usb_interface_request((char *)request,length)); // no stale repeat
    request[2]=1; assert(!usb_interface_request((char *)request,length));
    assert(!unlink("/sys/bus/usb/devices/1-2.3:1.0/authorized"));
    assert(!symlink("/etc/shadow","/sys/bus/usb/devices/1-2.3:1.0/authorized"));
    assert(usb_interface_request((char *)request,length));
    assert(!rename(base,"/sys/bus/usb/devices/old"));
    assert(!mkdir(base,0755));
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/bInterfaceClass","0e\n");
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/authorized","0\n");
    assert(usb_interface_request((char *)request,length)); // replaced inode
    assert(!stat(base,&info)); inode=info.st_ino;
    for (int i=10;i>=3;i--) { request[i]=inode&255; inode>>=8; }
    request[1]='j'; request[2]=1;
    assert(usb_interface_request((char *)request,length)); // video is not audio
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/bInterfaceClass","01\n");
    assert(!network_request((char *)request,length)); // allow audio
    request[2]=0; assert(!network_request((char *)request,length)); // block audio
    request[1]='k'; request[2]=1;
    assert(usb_interface_request((char *)request,length)); // audio is not video
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/bInterfaceClass","03\n");
    request[1]='j'; assert(usb_interface_request((char *)request,length)); // never HID
    // The seat test below uses independent, initially blocked interfaces.
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/bInterfaceClass","0e\n");
    fixture_value("/sys/bus/usb/devices/1-2.3:1.0/authorized","0\n");
    assert(!mkdir("/sys/bus/usb/devices/1-2.3:1.1",0755));
    fixture_value("/sys/bus/usb/devices/1-2.3:1.1/bInterfaceClass","01\n");
    fixture_value("/sys/bus/usb/devices/1-2.3:1.1/authorized","0\n");
    puts("USB audio/video authorization rejects stale and other interfaces.");
}

int main(int argc,char **argv)
{
    assert(argc==2);
    int master,slave;
    assert(openpty(&master,&slave,NULL,NULL,NULL)==0);
    assert(dup2(slave,0)==0);
    close(slave);
    assert(!chroot(argv[1]) && !chdir("/") && account());
    radio_fixture();
    usb_video_fixture();
    assert(attempt("wrong",100)==2);
    assert(attempt("wrong",102)==2);
    assert(attempt("wrong",104)==30);
    assert(attempt("Test pass 1234",130)==4);
    assert(!attempt("Test pass 1234",134));
    assert(!blocked && !failures);
    const char bad[]="\0PTest pass 1234\0short";
    const char change[]="\0PTest pass 1234\0New pass 98765";
    const char back[]="\0PNew pass 98765\0Test pass 1234";
    assert(change_password(bad,sizeof bad,135)==1);
    assert(!change_password(change,sizeof change,135));
    assert(!verify("Test pass 1234") && verify("New pass 98765"));
    assert(change_password(change,sizeof change,136)==2);
    assert(change_password(back,sizeof back,137)==1);
    assert(!change_password(back,sizeof back,138));
    struct stat info;
    assert(!stat("/etc/shadow",&info) && (info.st_mode&0777)==0600);
    const char enroll[]="\0RTest pass 1234\0" "0123456789abcdef0123456789abcdef";
    const char recover[]="\0Q0123456789abcdef0123456789abcdef\0Recovered pass 42";
    assert(!change_password(enroll,sizeof enroll,140));
    assert(!stat(RECOVERY,&info) && (info.st_mode&0777)==0600);
    assert(!change_password(recover,sizeof recover,141));
    assert(verify("Recovered pass 42") && !verify("Test pass 1234"));
    assert(change_password(recover,sizeof recover,142)==2 && access(RECOVERY,F_OK)!=0);
    assert(replace_password("Test pass 1234"));
    assert(!attempt("Test pass 1234",145));
    const char malformed[]="\0JNTest pass 1234\0extra";
    const char wrong[]="\0JNwrong";
    assert(profile_request(malformed,sizeof malformed,146)==1);
    assert(!failures);
    assert(profile_request(wrong,sizeof wrong,146)==1 && failures==1);
    assert(!attempt("Test pass 1234",150));
    assert(!change_password(enroll,sizeof enroll,151));
    const char add[]="\0ATest pass 1234\0sam\0Other pass 123";
    assert(!add_user(add,sizeof add,152));
    assert(add_user(add,sizeof add,153));
    assert(next_account() && seat_uid==1001 && verify("Other pass 123"));
    assert(!verify("Test pass 1234") && !consume_recovery("0123456789abcdef0123456789abcdef"));
    assert(add_user(add,sizeof add,154) && profile_request(wrong,sizeof wrong,155));
    assert(!stat(home,&info) && info.st_uid==1001 && !(info.st_mode&077));
    assert(next_account() && seat_uid==1000);
    assert(desktop_ready());
    assert(!close(creat("/run/startup-complete",0600)) && desktop_ready());
    assert(!close(creat("/run/firewall-ready",0600)) && desktop_ready());
    assert(!close(creat("/run/table-present",0600)));
    assert(!close(creat("/run/recovery-mode",0600)) && desktop_ready());
    assert(!unlink("/run/recovery-mode") && access("/run/desktop-ready",F_OK));
    alarm(15);
    assert(!gate_main());
    assert(!access("/run/desktop-ready",F_OK));
    FILE *host=fopen("/etc/hostname","r");
    char line[64]; assert(host && fgets(line,sizeof line,host) && !strcmp(line,"lab-23\n"));
    fclose(host);
    assert(!access("/home/alex/resumed",F_OK));
    assert(!access("/run/wifi.called",F_OK) && !access("/run/bluetooth.called",F_OK));
    assert(next_account() && seat_uid==1001);
    assert(!session(false));
    assert(!access("/home/sam/resumed",F_OK));
    assert(access("/etc/bypasser-clock",F_OK) && access("/etc/shield-guard",F_OK));
    puts("Standard seat isolation and owner-only controls passed.");
    puts("Sign-in, throttling, radio handoff, UID drop, wrong-password lock and settings resume passed.");
}
