// Keep the hardware mode untouched. With no effects the desktop draws directly
// into the native framebuffer. Other modes use a bounded logical canvas.
enum { DISPLAY_PANEL=1180, SCALE_DOWN, SCALE_UP, WARMTH, NATIVE, ACCESSIBILITY, CONTRAST, CURSOR_COLOR, ALERT_LENGTH };
static uint8_t *physical;
static unsigned pitch;
static int native_w,native_h,scale_index,warmth;
static int *columns;
static const int scales[]={100,125,150,175,200};
static const char *tones[]={"Off","Low","Medium","High"};
static const char *display_error;

static bool fits_scale(int index)
{
    return index>=0 && index<5 && native_w*100/scales[index]>=480 && native_h*100/scales[index]>=400;
}

static void set_display(int index,int tint)
{
    if (!physical || !fits_scale(index) || tint<0 || tint>3) return;
    display_error=NULL;
    int w=native_w*100/scales[index],h=native_h*100/scales[index];
    uint8_t *next=physical;
    if (index || tint) {
        if (screen!=physical && width==w && height==h) next=screen;
        else if ((size_t)w*h>16777216 || !(next=calloc((size_t)w*h,4))) {
            display_error="Not enough memory for this setting";
            return;
        }
    }
    if (next!=physical && !columns) {
        columns=malloc((size_t)native_w*sizeof *columns);
        if (!columns) {
            if (next!=screen) free(next);
            display_error="Not enough memory for this setting";
            return;
        }
    }
    if (next==physical) { free(columns); columns=NULL; }
    else for (int i=0;i<native_w;i++) columns[i]=(int64_t)i*w/native_w;
    if (screen!=physical && screen!=next) free(screen);
    screen=next; width=w; height=h; stride=next==physical?pitch:4u*w;
    scale_index=index; warmth=tint;
    dragging=false;
    for (int i=FILES;i<=NOTES_ID;i++) if (windows[i].open)
        move_window(&windows[i],windows[i].x,windows[i].y);
}

static void present_display(void)
{
    if (!physical || screen==physical) return;
    int last=-1;
    for (int y=0;y<native_h;y++) {
        int sy=(int64_t)y*height/native_h;
        uint32_t *dst=(uint32_t *)(physical+(size_t)y*pitch);
        if (sy==last) { memcpy(dst,(uint8_t *)dst-pitch,4u*native_w); continue; }
        last=sy;
        const uint32_t *src=(uint32_t *)(screen+(size_t)sy*stride);
        for (int x=0;x<native_w;x++) {
            uint32_t c=src[columns[x]];
            if (warmth) {
                unsigned g=((c>>8)&255)*(256-12*warmth)/256;
                unsigned b=(c&255)*(256-38*warmth)/256;
                c=(c&0xff0000)|(g<<8)|b;
            }
            dst[x]=c;
        }
    }
}

static bool accessible_page;
static void draw_display(void)
{
    int x=(width-444)/2,y=(height-330)/2;
    count=0;
    card(x,y,444,330,true);
    if (accessible_page) {
        label(x+20,y+17,"Accessibility",2);
        software_button(x+380,y+14,44,27,"X",false);
        const char *colors[]={"White","Yellow","Mint"},*times[]={"3 seconds","7 seconds","15 seconds"};
        label(x+20,y+76,"High contrast",1);
        software_button(x+232,y+67,194,CONTRAST,contrast?"On":"Off",contrast);
        label(x+20,y+128,"Large pointer",1);
        software_button(x+232,y+119,194,POINTER,big_cursor?"On":"Off",big_cursor);
        label(x+20,y+180,"Pointer colour",1);
        software_button(x+232,y+171,194,CURSOR_COLOR,colors[cursor_color],false);
        rounded(x+395,y+182,14,14,7,pointer_colors[cursor_color]);
        label(x+20,y+232,"Show banners for",1);
        software_button(x+232,y+223,194,ALERT_LENGTH,times[alert_length],false);
        software_button(x+20,y+282,178,ACCESSIBILITY,"Back to display",false);
        software_button(x+310,y+282,116,27,"Done",true);
        return;
    }
    label(x+20,y+17,"Display",2);
    software_button(x+380,y+14,44,27,"X",false);
    rounded(x+18,y+64,408,74,12,0x242428);
    rounded(x+34,y+78,72,42,5,0x84848a);
    rect(x+37,y+81,66,36,0x111115);
    logo(x+56,y+85,28); rect(x+60,y+120,20,5,0x84848a);
    char text[64];
    snprintf(text,sizeof text,"Native   %d x %d",native_w,native_h);
    label(x+128,y+78,text,1);
    snprintf(text,sizeof text,"Workspace   %d x %d",width,height);
    ink(x+128,y+105,text,1,0xbcbcc4);
    label(x+20,y+163,"Desktop scale",1);
    if (scale_index) software_button(x+232,y+154,44,SCALE_DOWN,"-",false);
    snprintf(text,sizeof text,"%d%%",scales[scale_index]); label(x+304,y+163,text,1);
    if (fits_scale(scale_index+1)) software_button(x+382,y+154,44,SCALE_UP,"+",false);
    label(x+20,y+215,"Night light",1);
    software_button(x+232,y+206,194,WARMTH,tones[warmth],warmth!=0);
    ink(x+20,y+253,display_error?:"Only sizes that fit this screen are offered.",1,0xc4c4cc);
    software_button(x+20,y+282,94,NATIVE,"Reset",false);
    software_button(x+122,y+282,172,ACCESSIBILITY,"Accessibility",false);
    software_button(x+310,y+282,116,27,"Done",true);
}

static void display_key(int key)
{
    if (key==27 || key=='\r') { editing=0; accessible_page=false; return; }
    if (key==ACCESSIBILITY || key=='a') { accessible_page=!accessible_page; return; }
    if (accessible_page) {
        if (key==CONTRAST || key=='c') contrast=!contrast;
        else if (key==POINTER || key=='p') big_cursor=!big_cursor;
        else if (key==CURSOR_COLOR || key=='t') cursor_color=(cursor_color+1)%3;
        else if (key==ALERT_LENGTH || key=='b') alert_length=(alert_length+1)%3;
        else return;
        settings(true); return;
    }
    if (key==SCALE_UP || key=='+' || key=='=') set_display(scale_index+1,warmth);
    else if (key==SCALE_DOWN || key=='-') set_display(scale_index-1,warmth);
    else if (key==WARMTH || key=='n') set_display(scale_index,(warmth+1)%4);
    else if (key==NATIVE || key=='0') set_display(0,0);
    else return;
    settings(true);
}
