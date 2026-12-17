// Linux x86-64 exports input capabilities as most-significant word first.
// BTN_LEFT..BTN_TASK occupy bits 272..279, not keyboard scan codes.
static unsigned mouse_buttons=3;
static char mouse_model[80]="Standard mouse";
static time_t mouse_scan_due;
static unsigned mouse_mask(char *line)
{
    unsigned long long words[5]={0};
    int n=0; char *s;
    while ((s=strsep(&line," \t\r\n"))) {
        if (!*s) continue;
        if (strlen(s)>16 || strspn(s,"0123456789abcdefABCDEF")!=strlen(s)) return 0;
        words[n++%5]=strtoull(s,NULL,16);
    }
    return n<5?0:(words[n%5]>>16)&255;
}
static void detect_mouse(const char *root)
{
    unsigned best=0;
    char model[80]="Standard mouse";
    DIR *dir=opendir(root);
    if (dir) {
        struct dirent *entry;
        while ((entry=readdir(dir))) {
            const char *name=entry->d_name;
            if (strncmp(name,"mouse",5) || !name[5] || strspn(name+5,"0123456789")!=strlen(name+5)) continue;
            char path[4096],line[512];
            snprintf(path,sizeof path,"%s/%s/device/capabilities/key",root,name);
            FILE *in=fopen(path,"r");
            if (!in) continue;
            unsigned mask=fgets(line,sizeof line,in)?mouse_mask(line):0;
            fclose(in);
            if (!(mask&1) || __builtin_popcount(mask)<=__builtin_popcount(best)) continue;
            best=mask;
            strcpy(model,"Standard mouse");
            snprintf(path,sizeof path,"%s/%s/device/name",root,name);
            in=fopen(path,"r");
            if (!in) continue;
            if (fgets(model,sizeof model,in)) {
                model[strcspn(model,"\r\n")]=0;
                for (char *p=model;*p;p++) if (*p<' ' || *p>126) *p='?';
            }
            fclose(in);
        }
        closedir(dir);
    }
    if (!best) best=3;
    if (mouse_buttons!=best || strcmp(model,mouse_model)) mouse_lights=0;
    mouse_buttons=best; strcpy(mouse_model,model);
}
static void refresh_mouse(void)
{
    time_t now=monotime();
    if (now<mouse_scan_due) return;
    mouse_scan_due=now+2;
    detect_mouse("/sys/class/input");
}

// Save relative position in the available travel, not raw desktop pixels.
static int hud_x,hud_y=1000;
static bool hud_drag,hud_edit;
static int hud_dx,hud_dy;
struct hud_box { int x,y,w,h; };
static struct hud_box hud_area,hud_item;
static bool separate,drag_mouse;
static int mouse_x=1000,mouse_y=1000;
static struct hud_box hud_device;
static int mouse_width(void) { return mouse_buttons&0xf8?112:72; }
static struct hud_box placed(struct hud_box area,int w,int x,int y)
{
    return (struct hud_box){area.x+(area.w-w)*x/1000,area.y+(area.h-112)*y/1000,w,112};
}
static void layout_hud(struct hud_box area,struct hud_box *keys,struct hud_box *mouse)
{
    int mw=show_mouse?mouse_width():0;
    int gap=show_keys && show_mouse && !separate?clamp(area.w/12,12,56):0;
    int kw=show_keys?clamp(half_keys?190:380,0,area.w-gap-(separate?0:mw)):0;
    *keys=placed(area,separate?kw:kw+gap+mw,hud_x,hud_y);
    *mouse=separate?placed(area,mw,mouse_x,mouse_y):
        (struct hud_box){keys->x+kw+gap,keys->y,mw,112};
    keys->w=kw;
}
static bool hud_contains(struct hud_box box,int x,int y)
{
    return x>=box.x && x<box.x+box.w && y>=box.y && y<box.y+box.h;
}
static bool hud_grab(int x,int y)
{
    if (!hud_edit) return false;
    drag_mouse=separate && hud_contains(hud_device,x,y);
    if (!drag_mouse && !hud_contains(hud_item,x,y)) return false;
    struct hud_box box=drag_mouse?hud_device:hud_item;
    hud_dx=x-box.x; hud_dy=y-box.y;
    hud_drag=true; return true;
}
static void hud_move(int x,int y,bool release)
{
    struct hud_box box=drag_mouse?hud_device:hud_item;
    int dx=hud_area.w-box.w,dy=hud_area.h-box.h;
    int *px=drag_mouse?&mouse_x:&hud_x,*py=drag_mouse?&mouse_y:&hud_y;
    if (dx>0) *px=clamp(x-hud_dx-hud_area.x,0,dx)*1000/dx;
    if (dy>0) *py=clamp(y-hud_dy-hud_area.y,0,dy)*1000/dy;
    if (release) { hud_drag=false; settings(true); }
}
