// Copy a private 24-bit Xvfb display to the Linux console. Only forward
// input while this foreground helper owns the display. Ctrl+] exits.
#include <X11/keysym.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/XTest.h>
#include <linux/fb.h>
#include <linux/kd.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <termios.h>
#include <unistd.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <string.h>
#include <stdint.h>
#include "xclipboard.h"
#include "app-volume.h"

static volatile sig_atomic_t done;
static void stop(int sig) { done=sig; }
static KeySym special(const char *sequence)
{
    static const struct { const char *sequence; KeySym symbol; } table[]={
        {"[A",XK_Up},{"[B",XK_Down},{"[C",XK_Right},{"[D",XK_Left},
        {"[H",XK_Home},{"[F",XK_End},{"[1~",XK_Home},{"[2~",XK_Insert},
        {"[3~",XK_Delete},{"[4~",XK_End},{"[5~",XK_Page_Up},{"[6~",XK_Page_Down},
        {"[[A",XK_F1},{"[[B",XK_F2},{"[[C",XK_F3},{"[[D",XK_F4},{"[[E",XK_F5},
        {"[17~",XK_F6},{"[18~",XK_F7},{"[19~",XK_F8},{"[20~",XK_F9},
        {"[21~",XK_F10},{"[23~",XK_F11},{"[24~",XK_F12}
    };
    for (size_t i=0;i<sizeof table/sizeof *table;i++) if (!strcmp(sequence,table[i].sequence)) return table[i].symbol;
    return NoSymbol;
}

// Temporarily hand console input to the desktop mixer, not to the X client.
// The client keeps playing audio. Never pass its clipboard socket to desk.
static void foreground_mixer(void)
{
    pid_t pid=fork();
    if (!pid) {
        close(3);
        execl("/bin/desk","desk","--prompt","mixer","","","",(char *)NULL);
        _exit(1);
    }
    if (pid>0) {
        while (waitpid(pid,NULL,0)<0 && errno==EINTR) {}
        ioctl(0,KDSETMODE,KD_GRAPHICS);
    }
}

static KeySym escape_key(void)
{
    char buf[5]={0}; struct pollfd input={0,POLLIN,0};
    for (int i=0;i<4;i++) {
        if (poll(&input,1,25)<=0 || read(0,&buf[i],1)!=1) break;
        if (!i && *buf=='t' && getenv("BYPASSER_SWITCH")) { done=42; return NoSymbol; }
        if (!i && *buf=='m') { foreground_mixer(); return NoSymbol; }
        if (!i && (*buf=='-' || *buf=='=' || *buf=='+')) {
            const char *app=getenv("BYPASSER_AUDIO_APP");
            if (app && !strcmp(app,"passwords")) app="brave";
            for (int j=0;app && j<MIX_COUNT;j++) if (!strcmp(app,mix_ids[j])) {
                mix_adjust(j,*buf=='-'?-5:5,NULL);
                return NoSymbol;
            }
        }
        KeySym sym=special(buf);
        if (sym!=NoSymbol) return sym;
        if (!i && *buf!='[') break;
    }
    return XK_Escape;
}

static void key(Display *d,unsigned char c)
{
    int ctrl=c>0 && c<=26 && c!=9 && c!=13;
    KeySym sym=c;
    if (c==13) sym=XK_Return;
    else if (c==127) sym=XK_BackSpace;
    else if (c==9) sym=XK_Tab;
    else if (c==27) sym=escape_key();
    else if (ctrl) sym=XK_a+c-1;
    else if (c<32) return;
    if (sym==NoSymbol) return;
    KeyCode code=XKeysymToKeycode(d,sym),shift=XKeysymToKeycode(d,XK_Shift_L);
    if (!code) return;
    int n;
    KeySym *map=XGetKeyboardMapping(d,code,1,&n);
    int upper=map && n>1 && map[1]==sym;
    if (map) XFree(map);
    KeyCode control=XKeysymToKeycode(d,XK_Control_L);
    if (ctrl) XTestFakeKeyEvent(d,control,True,0);
    if (upper) XTestFakeKeyEvent(d,shift,True,0);
    XTestFakeKeyEvent(d,code,True,0); XTestFakeKeyEvent(d,code,False,0);
    if (upper) XTestFakeKeyEvent(d,shift,False,0);
    if (ctrl) XTestFakeKeyEvent(d,control,False,0);
}
int main(int argc,char **argv)
{
    (void)argv;
    int fd=open("/dev/fb0",O_RDWR);
    struct fb_var_screeninfo v;
    struct fb_fix_screeninfo f;
    if (fd<0 || ioctl(fd,FBIOGET_VSCREENINFO,&v) || ioctl(fd,FBIOGET_FSCREENINFO,&f) ||
        v.bits_per_pixel!=32 || v.xoffset || v.yoffset || f.line_length<v.xres*4ULL ||
        f.line_length*(uint64_t)v.yres>f.smem_len) return 1;
    int w=v.xres,h=v.yres;
    if (argc>1) { printf("%dx%dx24\n",w,h); return 0; }
    Display *d=NULL;
    for (int i=0;i<100 && !d;i++) { d=XOpenDisplay(NULL); if (!d) usleep(50000); }
    if (!d) return 1;
    clipboard_init(d,3);
    Window root=DefaultRootWindow(d);
    uint8_t *fb=mmap(NULL,f.smem_len,PROT_WRITE|PROT_READ,MAP_SHARED,fd,0);
    struct termios old,raw;
    if (fb==MAP_FAILED || tcgetattr(0,&old)) return 1;
    signal(SIGTERM,stop); signal(SIGINT,stop);
    raw=old; cfmakeraw(&raw);
    if (tcsetattr(0,TCSAFLUSH,&raw) || ioctl(0,KDSETMODE,KD_GRAPHICS)) {
        tcsetattr(0,TCSAFLUSH,&old); return 1;
    }
    struct pollfd p[]={{0,POLLIN,0},{open("/dev/input/mice",O_RDONLY|O_NONBLOCK),POLLIN,0}};
    int x=w/2,y=h/2,last=0;
    const char *client=getenv("BYPASSER_CLIENT_PID");
    pid_t pid=client?atoi(client):0;
    int status=0;
    while (!done) {
        if (pid>1 && kill(pid,0)<0 && errno==ESRCH) { status=2; break; }
        while (XPending(d)) {
            XEvent event; XNextEvent(d,&event); clipboard_event(d,&event);
        }
        if (poll(p,2,50)<0) break;
        if (p[0].revents) {
            unsigned char c;
            if (read(0,&c,1)!=1 || c==29) break;
            if (c==28) offer_text(d);       // Ctrl+backslash
            else if (c==30) request_text(d); // Ctrl+caret
            else key(d,c);
        }
        unsigned char m[3];
        while (read(p[1].fd,m,3)==3) {
            x+=(signed char)m[1]; y-=(signed char)m[2];
            x=x<0?0:x>=w?w-1:x; y=y<0?0:y>=h?h-1:y;
            XTestFakeMotionEvent(d,0,x,y,0);
            for (int i=0;i<3;i++) if ((last^m[0])&(1<<i))
                XTestFakeButtonEvent(d,(int[]){1,3,2}[i],!!(m[0]&(1<<i)),0);
            last=m[0];
        }
        XImage *img=XGetImage(d,root,0,0,w,h,AllPlanes,ZPixmap);
        if (!img || img->bits_per_pixel!=32) break;
        for (int j=0;j<h;j++) memcpy(fb+j*f.line_length,img->data+j*img->bytes_per_line,w*4);
        XDestroyImage(img);
        for (int j=0;j<12 && y+j<h;j++) for (int i=0;i<=j/2 && x+i<w;i++)
            ((uint32_t *)(fb+(y+j)*f.line_length))[x+i]=i?0xffffff:0;
    }
    if (bridge.received) {
        ssize_t sent=send(3,bridge.copied,bridge.received,MSG_NOSIGNAL|MSG_DONTWAIT);
        (void)sent;
    }
    ioctl(0,KDSETMODE,KD_TEXT); tcsetattr(0,TCSAFLUSH,&old);
    return done==42?42:status;
}
