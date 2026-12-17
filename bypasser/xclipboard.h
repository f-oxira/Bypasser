// A private X server exists for exactly one foreground session. Nothing is
// advertised to its clients until the user explicitly offers desktop text.
#include <X11/Xatom.h>
#include "text-transfer.h"
static struct {
    Window window;
    Atom selection,utf8,targets,property;
    char offered[TRANSFER_LIMIT],copied[TRANSFER_LIMIT];
    ssize_t length,received;
    bool pending;
} bridge;

static void clipboard_init(Display *d,int fd)
{
    bridge.window=XCreateSimpleWindow(d,DefaultRootWindow(d),0,0,1,1,0,0,0);
    bridge.selection=XInternAtom(d,"CLIPBOARD",False);
    bridge.utf8=XInternAtom(d,"UTF8_STRING",False);
    bridge.targets=XInternAtom(d,"TARGETS",False);
    bridge.property=XInternAtom(d,"BYPASSER_TEXT",False);
    bridge.length=receive_text(fd,bridge.offered);
}

static void offer_text(Display *d)
{
    if (bridge.length>0) XSetSelectionOwner(d,bridge.selection,bridge.window,CurrentTime);
}

static void request_text(Display *d)
{
    bridge.received=0;
    bridge.pending=true;
    XDeleteProperty(d,bridge.window,bridge.property);
    XConvertSelection(d,bridge.selection,bridge.utf8,bridge.property,bridge.window,CurrentTime);
}

static void clipboard_event(Display *d,XEvent *event)
{
    if (event->type==SelectionRequest) {
        XSelectionRequestEvent req=event->xselectionrequest;
        if (req.selection!=bridge.selection || req.owner!=bridge.window ||
            !bridge.length || XGetSelectionOwner(d,bridge.selection)!=bridge.window) return;
        Atom property=req.property==None?req.target:req.property;
        XEvent reply={0};
        reply.xselection=(XSelectionEvent){.type=SelectionNotify,.display=d,.requestor=req.requestor,
            .selection=req.selection,.target=req.target,.property=property,.time=req.time};
        if (req.target==bridge.targets) {
            Atom supported[]={bridge.targets,bridge.utf8,XA_STRING};
            XChangeProperty(d,req.requestor,property,XA_ATOM,32,PropModeReplace,(unsigned char *)supported,3);
        } else if (req.target==bridge.utf8 || req.target==XA_STRING) {
            XChangeProperty(d,req.requestor,property,req.target,8,PropModeReplace,
                            (unsigned char *)bridge.offered,bridge.length);
        } else reply.xselection.property=None;
        XSendEvent(d,req.requestor,False,0,&reply);
    } else if (event->type==SelectionNotify && bridge.pending) {
        XSelectionEvent result=event->xselection;
        if (result.selection!=bridge.selection || result.requestor!=bridge.window || result.target!=bridge.utf8) return;
        bridge.pending=false;
        if (result.property!=bridge.property) return;
        Atom type;
        int format;
        unsigned long count,left;
        unsigned char *data=NULL;
        if (XGetWindowProperty(d,bridge.window,bridge.property,0,TRANSFER_LIMIT/4,True,
                bridge.utf8,&type,&format,&count,&left,&data)==Success && type==bridge.utf8 &&
                format==8 && !left && data && transferable((const char *)data,count)) {
            memcpy(bridge.copied,data,count);
            bridge.received=count;
        }
        if (data) XFree(data);
    }
}
