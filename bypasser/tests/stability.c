// Deterministic framebuffer stress test. No child applications or real hardware.
#define main desktop_main
#include "../desk.c"
#undef main
#include <assert.h>

static unsigned seed=0x53544142;
static int choose(unsigned n)
{
    seed=1664525*seed+1013904223;
    return (seed>>8)%n;
}

static void check_stack(void)
{
    bool seen[NOTES_ID+1]={0};
    assert(depth>=0 && depth<=NOTES_ID);
    for (int i=0;i<depth;i++) {
        enum view app=stack[i];
        assert(app>=FILES && app<=NOTES_ID && windows[app].open && !seen[app]);
        seen[app]=true;
        int x,y,w,h; bounds(app,&x,&y,&w,&h);
        assert(x>=left_edge() && y>=0 && w>=328 && h>=336);
        assert(x+w<=width && y+h<=height-bar_height());
    }
    if (view!=HOME) assert(seen[view] && !windows[view].hidden);
    assert(used<sizeof note && caret<=used && (!selecting || anchor<=used));
    assert(notice_count>=0 && notice_count<=NOTICE_LIMIT);
}

int main(void)
{
    if (getenv("STABILITY_SEED")) seed=strtoul(getenv("STABILITY_SEED"),NULL,0);
    fprintf(stderr,"Seed: %u\n",seed);
    const int modes[][2]={{480,400},{577,444},{795,600},{796,600},{960,800},{1366,768},{1920,1080}};
    const int keys[]={'2','3','5','6','7','M','Z','Q','H','[',']','\t'};
    const int edits[]={1,2,3,4,6,8,22,24,25,26,127,'\n','A','B','C','D'};
    assert(!mkdir("Documents",0700));
    assert(!setenv("HOME",getcwd(selection,sizeof selection),1));
    for (size_t k=0;k<sizeof modes/sizeof modes[0];k++) {
        width=native_w=modes[k][0]; height=native_h=modes[k][1];
        stride=pitch=width*4+32;
        physical=screen=calloc(height,pitch); assert(physical);
        for (int y=0;y<height;y++) memset(physical+(y+1)*pitch-32,0x5a,32);
        set_display(0,0);
        for (int i=0;i<3000;i++) {
            switch (choose(13)) {
            case 0: case 1: case 2: case 3:
                action(keys[choose(sizeof keys/sizeof keys[0])]); break;
            case 4:
                if (view==NOTES_ID) notes_key(edits[choose(sizeof edits/sizeof edits[0])]);
                else action('2');
                break;
            case 5:
                if (view!=HOME) {
                    struct window *w=&windows[view];
                    snap_window(view,0);
                    move_window(w,choose(width*2)-width/2,choose(height*2)-height/2);
                    dragging=resizing=true; dx=dy=8;
                    drag_motion(choose(width),choose(height),true);
                }
                break;
            case 6: notify("Session stability check"); break;
            case 7: dismiss_notice(choose(32)); break;
            case 8: contrast=choose(2); category=choose(7); break;
            case 9: if (i%10==0) set_display(choose(5),choose(4)); break;
            case 10: pins=choose(8192); desk_size=choose(3); dock_size=choose(3); break;
            case 11: if (i%32==0) action(choose(2)?BAR:DESKTOP); break;
            case 12: if (view!=HOME) snap_window(view,choose(4)-1); break;
            }
            check_stack();
            if (i%40==0) {
                if (i%120==0) { toggle_menu(); paint(); toggle_menu(); }
                paint(); present_display();
                assert(count>=0 && (size_t)count<sizeof buttons/sizeof buttons[0]);
                for (int y=0;y<native_h;y++) for (int j=1;j<=32;j++)
                    assert(physical[(y+1)*pitch-j]==0x5a);
            }
        }
        set_display(0,0);
        free(physical); physical=screen=NULL;
    }
    puts("21,000 desktop transitions across seven display modes passed with framebuffer guards.");
}
