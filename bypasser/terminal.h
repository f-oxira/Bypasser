// Single interactive PTY. Bound the history and parse only display operations;
// output from the shell never dispatches desktop actions.
#include <errno.h>
#include <pty.h>
#include <signal.h>
#include <sys/wait.h>

enum { HISTORY=512, COLS=200 };
static struct terminal {
    int fd,child,cols,rows,col,row,first,history,back;
    int escape,arg[2],param;
    char lines[HISTORY][COLS];
} term={.fd=-1};

static char *line_at(int y)
{
    return term.lines[(term.first+y+HISTORY)%HISTORY];
}

static void scroll_line(void)
{
    term.first=(term.first+1)%HISTORY;
    if (term.history<HISTORY-term.rows) term.history++;
    if (term.back && term.back<term.history) term.back++;
    memset(line_at(term.rows-1),0,COLS);
}

static void newline(void)
{
    if (term.row+1<term.rows) term.row++;
    else scroll_line();
}

static void term_resize(int w,int h)
{
    int cols=clamp((w-32)/8,1,COLS),rows=clamp((h-100)/16,1,100);
    if (term.cols==cols && term.rows==rows) return;
    term.cols=cols; term.rows=rows;
    while (term.row>=rows) { scroll_line(); term.row--; }
    term.history=clamp(term.history,0,HISTORY-rows);
    term.back=clamp(term.back,0,term.history);
    term.col=clamp(term.col,0,cols-1);
    struct winsize size={.ws_col=cols,.ws_row=rows};
    if (term.fd>=0) ioctl(term.fd,TIOCSWINSZ,&size);
}

static void csi(unsigned char key)
{
    int a=term.arg[0],n=a?a:1;
    switch (key) {
    case 'A': term.row=clamp(term.row-n,0,term.rows-1); break;
    case 'B': term.row=clamp(term.row+n,0,term.rows-1); break;
    case 'C': term.col=clamp(term.col+n,0,term.cols-1); break;
    case 'D': term.col=clamp(term.col-n,0,term.cols-1); break;
    case 'G': term.col=clamp(n-1,0,term.cols-1); break;
    case 'H': case 'f':
        term.row=clamp(n-1,0,term.rows-1);
        term.col=clamp(term.arg[1]-1,0,term.cols-1);
        break;
    case 'J':
        if (a==2 || a==3) {
            memset(term.lines,0,sizeof term.lines);
            term.back=term.history=term.row=term.col=0;
        } else if (!a) {
            for (int y=term.row+1;y<term.rows;y++) memset(line_at(y),0,COLS);
            memset(line_at(term.row)+term.col,0,COLS-term.col);
        }
        break;
    case 'K':
        if (a==1) memset(line_at(term.row),0,clamp(term.col+1,0,COLS));
        else {
            int start=a==2?0:term.col;
            memset(line_at(term.row)+start,0,COLS-start);
        }
        break;
    }
}

static void term_feed(const char *bytes,size_t len)
{
    for (size_t i=0;i<len;i++) {
        unsigned char c=bytes[i];
        if (term.escape==1) {
            term.escape=c=='['?2:c==']'?3:0;
            term.param=term.arg[0]=term.arg[1]=0;
        } else if (term.escape==2) {
            int *arg=&term.arg[term.param];
            if (c>='0' && c<='9') *arg=clamp(*arg*10+c-'0',0,9999);
            else if (c==';') term.param=1;
            else if (c>=64 && c<=126) { csi(c); term.escape=0; }
        } else if (term.escape==3) {
            if (c==7) term.escape=0;
            if (c==27) term.escape=1;
        } else if (c==27) term.escape=1;
        else if (c=='\r') term.col=0;
        else if (c=='\n') newline();
        else if (c=='\b') { if (term.col) term.col--; }
        else if (c=='\t') term.col=clamp((term.col/8+1)*8,0,term.cols-1);
        else if (c>=32 && c<127) {
            if (term.col>=term.cols) { term.col=0; newline(); }
            line_at(term.row)[term.col++]=c;
        }
    }
}

static void stop_shell(void)
{
    if (term.fd>=0) close(term.fd);
    if (term.child>0) {
        if (!waitpid(term.child,NULL,WNOHANG)) {
            kill(term.child,SIGHUP);
            for (int i=0;i<10;i++) {
                if (waitpid(term.child,NULL,WNOHANG)!=0) break;
                usleep(10000);
            }
            if (!waitpid(term.child,NULL,WNOHANG)) {
                kill(term.child,SIGKILL);
                waitpid(term.child,NULL,0);
            }
        }
    }
    term=(struct terminal){.fd=-1};
}

static bool start_shell(void)
{
    int x,y,w,h;
    bounds(TERMINAL,&x,&y,&w,&h);
    term_resize(w,h);
    struct winsize size={.ws_col=term.cols,.ws_row=term.rows};
    int master;
    pid_t pid=forkpty(&master,NULL,NULL,&size);
    if (pid==0) {
        // Do not pass the login socket, mouse or framebuffer to the shell.
        close_range(3,~0U,0);
        unsetenv("BYPASSER_GATE");
        signal(SIGINT,SIG_DFL); signal(SIGQUIT,SIG_DFL); signal(SIGTSTP,SIG_DFL);
        setenv("TERM","vt100",1);
        setenv("PS1",getuid()?"$ ":"# ",1);
        if (getenv("HOME") && chdir(getenv("HOME"))) _exit(1);
        if (!getenv("BYPASSER_A2DP") && getenv("HOME")) {
            char path[4096];
            int fd=mix_open(MIX_COUNT-1);
            if (fd>=0) {
                close(fd);
                snprintf(path,sizeof path,"%s/.volume-terminal",getenv("HOME"));
                setenv("BYPASSER_GAIN",path,1);
                setenv("ALSA_CONFIG_PATH","/usr/share/bypasser/volume.conf",1);
            }
        }
        execl("/bin/sh","sh","-i",(char *)NULL);
        _exit(127);
    }
    if (pid<0) return false;
    term.fd=master; term.child=pid;
    fcntl(master,F_SETFD,FD_CLOEXEC);
    fcntl(master,F_SETFL,O_NONBLOCK);
    return true;
}

static void read_shell(void)
{
    char data[4096];
    ssize_t n=read(term.fd,data,sizeof data);
    if (n>0) term_feed(data,n);
    else if (!n || (errno!=EINTR && errno!=EAGAIN)) {
        close(term.fd); term.fd=-1;
        if (term.child>0 && waitpid(term.child,NULL,WNOHANG)>0) term.child=0;
    }
}

static void draw_terminal(int x,int y,int w,int h,bool active)
{
    term_resize(w,h);
    rounded(x+8,y+62,w-16,h-95,6,0x0c0e14);
    if (w>=560) {
        char size[32]; snprintf(size,sizeof size,"%d x %d",term.cols,term.rows);
        ink(x+w-96,y+h-28,size,1,0x8ae3c2);
    }
    for (int row=0;row<term.rows;row++) {
        const char *line=line_at(row-term.back);
        for (int col=0;col<term.cols;col++) {
            if (line[col]>' ') mask(x+16+col*8,y+66+row*16,8,16,
                atlas+MONO+(line[col]-32)*128,8,col==0 && (line[0]=='$' || line[0]=='#')?0x82efbd:0xe7e7eb);
        }
    }
    if (active && !term.back && term.fd>=0)
        rect(x+16+8*clamp(term.col,0,term.cols-1),y+80+term.row*16,8,2,accents[theme]);
    const char *hint=term.fd<0?"Shell ended  /  Enter to restart":
        term.back?"Scrollback   /   Ctrl + V to return":"Ctrl + ]  minimise    Ctrl + Y / V  history";
    ink(x+14,y+h-28,hint,1,0xbcb9c2);
}
