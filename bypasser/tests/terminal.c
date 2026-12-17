#define main desktop_main
#include "../desk.c"
#undef main
#include <assert.h>

static void type(const char *s)
{
    while (*s) assert(!keyboard(*s++));
}

static void wait_for(const char *text)
{
    time_t deadline=monotime()+5;
    for (;;) {
        for (int i=0;i<term.rows;i++)
            if (memmem(line_at(i),term.cols,text,strlen(text))) return;
        struct pollfd p={term.fd,POLLIN,0};
        assert(term.fd>=0 && monotime()<deadline);
        if (poll(&p,1,200)>0) read_shell();
    }
}

int main(int argc,char **argv)
{
    (void)argv;
    width=960; height=600; stride=4*width;
    screen=calloc(height,stride);
    assert(screen);
    assert(!action('1') && view==TERMINAL && term.fd>=0);
    int child=term.child;
    wait_for(getuid()?"$ ":"# ");
    type("project=Bypasser; echo $project:ready\r");
    wait_for("Bypasser:ready");
    type("echo $project:running\r");
    action(keyboard(29));
    assert(windows[TERMINAL].hidden && view==HOME);
    action('7');
    wait_for("Bypasser:running");
    action(TASK+TERMINAL);
    assert(view==TERMINAL && term.child==child);
    type("echo $project:restored\r");
    wait_for("Bypasser:restored");
    if (argc==2) {
        move_window(&windows[TERMINAL],154,60);
        windows[SETTINGS].hidden=true;
        paint();
        fwrite(screen,stride,height,stdout);
    }
    action('1'); action('Z'); paint();
    struct winsize size;
    assert(!ioctl(term.fd,TIOCGWINSZ,&size));
    assert(size.ws_col==term.cols && size.ws_row==term.rows);
    for (int i=0;i<600;i++) term_feed("line\r\n",6);
    assert(term.history==HISTORY-term.rows);
    keyboard(25); assert(term.back>0);
    keyboard(22); assert(term.back==0);
    const char clear[]="\033[2J\033[Htest";
    term_feed(clear,sizeof clear-1);
    assert(!memcmp(line_at(0),"test",4));
    gated=true;
    action(keyboard(7));
    assert(locked && keyboard('a')=='a');
    locked=false;
    type("exit\r");
    for (int i=0;i<20 && term.fd>=0;i++) {
        struct pollfd p={term.fd,POLLIN,0};
        if (poll(&p,1,100)>0) read_shell();
    }
    assert(term.fd<0);
    action('Q'); assert(!windows[TERMINAL].open && !term.child);
    free(screen);
    if (argc==1) puts("Real shell, background output, state, resize, scrollback, lock and exit passed.");
}
