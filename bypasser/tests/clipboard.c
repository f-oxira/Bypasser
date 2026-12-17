#include <assert.h>
#define main bridge_main
#include "../discord.c"
#undef main

int main(void)
{
    assert(special("[D")==XK_Left && special("[24~")==XK_F12 && special("[X")==NoSymbol);
    int fd[2];
    assert(!socketpair(AF_UNIX,SOCK_SEQPACKET,0,fd));
    Display *d=XOpenDisplay(NULL); assert(d);
    assert(send(fd[0],"Example\ntext",12,0)==12);
    clipboard_init(d,fd[1]);
    assert(!XGetSelectionOwner(d,bridge.selection));
    offer_text(d);
    assert(XGetSelectionOwner(d,bridge.selection)==bridge.window);
    request_text(d);
    while (bridge.pending) {
        XEvent event;
        XNextEvent(d,&event);
        clipboard_event(d,&event);
    }
    assert(bridge.received==12 && !memcmp(bridge.copied,"Example\ntext",12));
    assert(send(fd[0],"bad\033input",9,0)==9 && !receive_text(fd[1],bridge.offered));
    assert(!transferable("abc\0d",5));
    assert(!transferable("A",TRANSFER_LIMIT));
    close(fd[0]); close(fd[1]); XCloseDisplay(d);
    puts("Explicit selection exchange and invalid input refusal passed.");
}
