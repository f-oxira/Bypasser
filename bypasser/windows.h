// The built-in apps share a framebuffer and one event loop. The stack is
// ordered back to front; minimized windows keep their position and listing.
struct window { int x,y,w,h,snap; bool open,hidden,full; };
static struct window windows[NOTES_ID+1];
static enum view stack[NOTES_ID];
static int depth,dx,dy;
static bool dragging,calendar,resizing,moved;
static int pending_snap,grab_x,grab_y;
enum { TASK=700, DRAG=720 };

static int clamp(int n,int lo,int hi)
{
    if (hi<lo) return lo;
    return n<lo?lo:n>hi?hi:n;
}

static int normal_width(const struct window *w)
{
    if (w->w) return clamp(w->w,328,width-left_edge());
    if (w==&windows[FILES]) return clamp(width-left_edge()-28,328,980);
    if (w==&windows[SETTINGS] || w==&windows[NOTES_ID]) return clamp(width-left_edge()-20,328,656);
    return w==&windows[TERMINAL]?clamp(width-156,328,608):328;
}

static int normal_height(const struct window *w)
{
    if (w->h) return clamp(w->h,336,height-bar_height());
    if (w==&windows[FILES]) return clamp(height-bar_height()-28,336,650);
    return (w==&windows[SETTINGS] || w==&windows[NOTES_ID])?clamp(height-bar_height()-16,336,464):336;
}

static void stop_shell(void);

static void move_window(struct window *w,int x,int y)
{
    w->x=clamp(x,left_edge(),width-normal_width(w));
    w->y=clamp(y,0,height-bar_height()-normal_height(w));
}

static void remove_from_stack(enum view app)
{
    for (int i=0;i<depth;i++) if (stack[i]==app) {
        depth--;
        memmove(stack+i,stack+i+1,(depth-i)*sizeof *stack);
        break;
    }
}

static void focus(enum view app)
{
    struct window *w=&windows[app];
    view=app;
    if (!w->open) {
        int offset=(depth%3)*44;
        move_window(w,(width+left_edge()-normal_width(w))/2+offset,(height-bar_height()-normal_height(w))/2+offset);
        w->open=true;
        refresh();
    } else remove_from_stack(app);
    stack[depth++]=app;
    w->hidden=false;
}

static void hide_window(bool close_app)
{
    if (view==HOME || view==SHUTDOWN) return;
    if (close_app) {
        if (view==TERMINAL) stop_shell();
        remove_from_stack(view);
        windows[view]=(struct window){0};
        clear_listing();
    } else windows[view].hidden=true;
    view=HOME;
    for (int i=depth-1;i>=0;i--) if (!windows[stack[i]].hidden) {
        view=stack[i]; break;
    }
}

static void home(void)
{
    for (int i=0;i<depth;i++) windows[stack[i]].hidden=true;
    view=HOME;
}

static void bounds(enum view app,int *x,int *y,int *w,int *h)
{
    struct window *win=&windows[app];
    if (win->snap && !win->full && width-left_edge()>=664) {
        *w=(width-left_edge()-8)/2; *h=height-bar_height();
        *x=win->snap<0?left_edge():width-*w;
        *y=0;
        return;
    }
    *x=win->full?left_edge():win->x;
    *y=win->full?0:win->y;
    *w=win->full?width-left_edge():normal_width(win);
    *h=win->full?height-bar_height():normal_height(win);
}

// Snapping does not overwrite the last floating rectangle. Left/right tiling
// needs enough space for two instances of the smallest supported panel.
static bool can_tile(void) { return width-left_edge()>=664; }
static void snap_window(enum view app,int side)
{
    if (app<FILES || app>NOTES_ID) return;
    struct window *win=&windows[app];
    win->full=side==2 || (side && !can_tile());
    win->snap=win->full?0:side;
}

static int drag_target(int x,int y)
{
    if (y<=5) return 2;
    if (!can_tile()) return 0;
    if (x<=6) return -1;
    if (x>=width-21) return 1;
    return 0;
}

static void drag_motion(int x,int y,bool release)
{
    if (!dragging || view<FILES || view>NOTES_ID) return;
    struct window *win=&windows[view];
    if (resizing) {
        win->w=clamp(x-win->x+dx,328,width-win->x);
        win->h=clamp(y-win->y+dy,336,height-bar_height()-win->y);
    } else if (moved || abs(x-grab_x)>3 || abs(y-grab_y)>3) {
        if (!moved && (win->full || win->snap)) {
            int left,top,w,h;
            bounds(view,&left,&top,&w,&h);
            dx=dx*normal_width(win)/w;
            win->full=false; win->snap=0;
        }
        moved=true;
        pending_snap=drag_target(x,y);
        move_window(win,x-dx,y-dy);
        if (release && pending_snap) snap_window(view,pending_snap);
    }
    if (release) { dragging=resizing=false; pending_snap=0; }
}

static void snap_outline(void)
{
    if (!dragging || !pending_snap || resizing) return;
    int x=left_edge(),w=width-x,h=height-bar_height();
    if (pending_snap!=2) {
        w=(w-8)/2;
        if (pending_snap==1) x=width-w;
    }
    rect(x,0,w,3,accents[theme]); rect(x,h-3,w,3,accents[theme]);
    rect(x,0,3,h,accents[theme]); rect(x+w-3,0,3,h,accents[theme]);
}

static void resize_handle(int x,int y,int w,int h)
{
    if (windows[view].full || windows[view].snap) return;
    for (int i=0;i<3;i++) for (int j=0;j<3-i;j++)
        rect(x+w-8-4*i,y+h-8-4*j,2,2,0x939398);
}

static void controls(int x,int y,int w)
{
    const char *keys="MZQ";
    for (int i=0;i<3;i++) {
        int left=x+w-100+32*i;
        buttons[count++]=(struct button){left,y+10,28,keys[i]};
        uint32_t fill=i==2?0x493039:0x373840;
        rounded(left,y+14,28,28,14,fill);
        if (!i) rect(left+9,y+28,10,1,0xffffff);
        else if (i==1) {
            rect(left+9,y+23,10,10,0xffffff); rect(left+10,y+24,8,8,fill);
            if (windows[view].full) { rect(left+7,y+25,10,10,0xffffff); rect(left+8,y+26,8,8,fill); }
        } else for (int j=0;j<10;j++) {
            rect(left+9+j,y+23+j,2,1,0xffcbd1); rect(left+18-j,y+23+j,2,1,0xffcbd1);
        }
    }
}

static int pointer_down(int x,int y)
{
    if (tray_open) { int k=hit(x,y); return k?k:27; }
    if (menu) { int k=hit(x,y); return k?k:DISMISS; }
    if (calendar) return 'T';
    if (clip_panel || editing || locked || signin || dialog || view==SHUTDOWN || y>=height-bar_height()) return hit(x,y);
    for (int i=depth-1;i>=0;i--) {
        enum view app=stack[i];
        if (windows[app].hidden) continue;
        int left,top,w,h;
        bounds(app,&left,&top,&w,&h);
        if (x<left || y<top || x>=left+w || y>=top+h) continue;
        bool was_active=view==app;
        focus(app);
        if (was_active && app==FILES && hit(x,y)=='N') return 'N';
        bool grip=!windows[app].full && !windows[app].snap && x>=left+w-18 && y>=top+h-18;
        if (grip || (y<top+54 && x<left+w-100)) {
            dragging=true; resizing=grip; moved=false; pending_snap=0;
            grab_x=x; grab_y=y;
            dx=grip?left+w-x:x-left; dy=grip?top+h-y:y-top;
            return DRAG;
        }
        return was_active?hit(x,y):DRAG;
    }
    return hit(x,y);
}

static void draw_calendar(struct tm today)
{
    int x=width-316,y=height-356;
    card(x,y,304,298,true);
    char title[40];
    strftime(title,sizeof title,"%B %Y",&today);
    label(x+20,y+15,title,2);
    const char *days[]={"Mo","Tu","We","Th","Fr","Sa","Su"};
    for (int i=0;i<7;i++) ink(x+27+i*39,y+67,days[i],1,0xc5c3c6);
    struct tm date=today;
    date.tm_mday=1;
    timegm(&date);
    int offset=(date.tm_wday+6)%7;
    date.tm_mon++; date.tm_mday=0;
    timegm(&date);
    for (int d=1;d<=date.tm_mday;d++) {
        int slot=offset+d-1;
        int left=x+20+39*(slot%7), top=y+94+32*(slot/7);
        if (d==today.tm_mday) rounded(left,top,31,30,10,primary[theme]);
        char num[12]; snprintf(num,sizeof num,"%d",d);
        label(left+(d<10?11:7),top+6,num,1);
    }
}
