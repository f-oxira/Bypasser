// Silent indexed GIF. Replay uses an unlinked circular file; long recordings
// write directly to the destination. Neither keeps a history in process RAM.
#include <sys/statvfs.h>
enum { CLIPS=970, RECORD, EXPORT, LONG_REC, TARGET, LENGTH, SHORT_KEY, LONG_KEY, FORMAT, CW=320 };
static const int seconds[]={10,30,60,120,300,600,900,1800,3600};
static const char *lengths[]={"10 seconds","30 seconds","1 minute","2 minutes","5 minutes","10 minutes","15 minutes","30 minutes","1 hour"};
static const int combos[]={11,18,15,20,16,21};
static const char *shortcuts[]={"Ctrl+K","Ctrl+R","Ctrl+O","Ctrl+T","Ctrl+P","Ctrl+U"};
static int duration=1,quick,continuous=1,target;
static FILE *replay,*movie;
static unsigned char pixels[CW*400];
static int clip_h,head,frames;
static long long next_frame;
static const char *clip_status="Replay: silent GIF at 5 fps";
static const char *targets[]={"Screen","Atlas","Network","System","Settings","Terminal","Quill"};
#include "dragon.h"
static bool recording(void) { return movie || encoder>0; }
static bool capturing(void) { return replay || recording(); }
static int capacity(void) { return seconds[duration]*5; }
static void gif_size(FILE *f)
{
    fputc(CW&255,f); fputc(CW>>8,f); fputc(clip_h&255,f); fputc(clip_h>>8,f);
}
static FILE *output(bool ring)
{
    char path[4096];
    if (snprintf(path,sizeof path,"%s/Videos/%s-XXXXXX.gif",getenv("HOME")?:".",ring?".buffer":movie || replay?"Clip":"Recording")>=(int)sizeof path) return NULL;
    int fd=mkstemps(path,4);
    if (fd<0) return NULL;
    if (ring && unlink(path)) { close(fd); return NULL; }
    FILE *f=fdopen(fd,"w+b");
    if (!f) { close(fd); unlink(path); return NULL; }
    if (ring) return f;
    fwrite("GIF89a",1,6,f); gif_size(f); fwrite("\xf6\0\0",1,3,f);
    for (int i=0;i<128;i++) {
        fputc((i>>4)*255/7,f); fputc(((i>>2)&3)*85,f); fputc((i&3)*85,f);
    }
    fwrite("\x21\xff\x0bNETSCAPE2.0\x03\x01\0\0\0",1,19,f);
    return f;
}
static void append_frame(FILE *f)
{
    fwrite("\x21\xf9\x04\0\x14\0\0\0\x2c\0\0\0\0",1,13,f);
    gif_size(f); fputc(0,f); fputc(7,f);
    unsigned char *p=pixels;
    // Reset LZW before code width grows beyond eight bits.
    for (int left=CW*clip_h;left>0;) {
        int n=left<120?left:120;
        fputc(n+1,f); fputc(128,f); fwrite(p,1,n,f); p+=n; left-=n;
    }
    fputc(1,f); fputc(129,f); fputc(0,f);
}
static bool finish_movie(FILE *f)
{
    fputc(59,f);
    bool ok=!ferror(f);
    return !fclose(f) && ok;
}
static void stop_capture(void)
{
    if (encoder>0) {
        clip_status=finish_video()?"MP4 saved in Videos":"MP4 failed. Check audio and disk.";
        if (output_mode==2) output_mode=1;
        notify(clip_status);
    }
    if (movie) clip_status=finish_movie(movie)?"Recording saved in Videos":"Recording write failed";
    if (replay) { fclose(replay); clip_status="Replay cleared"; }
    explicit_bzero(pixels,sizeof pixels);
    replay=movie=NULL; frames=head=0; next_frame=0; clip_panel=false;
}
static void export_clip(void)
{
    if (!replay || !frames) { clip_status="Start replay first"; return; }
    struct statvfs space;
    uint64_t required=(uint64_t)frames*(CW*clip_h+CW*clip_h/50+64)+16*1024*1024;
    if (fstatvfs(fileno(replay),&space) || space.f_bavail*space.f_frsize<required) {
        clip_status="Not enough space to save this clip"; return;
    }
    FILE *f=output(false);
    clip_status="Save failed";
    if (!f) return;
    int bytes=CW*clip_h;
    bool ok=true;
    for (int i=0;i<frames;i++) {
        off_t slot=(head+capacity()-frames+i)%capacity();
        if (fseeko(replay,slot*bytes,SEEK_SET) || fread(pixels,bytes,1,replay)!=1) { ok=false; break; }
        append_frame(f);
        if (ferror(f)) { ok=false; break; }
    }
    if (finish_movie(f) && ok) clip_status="Saved in Videos";
    notify(clip_status);
}
static void start_capture(bool direct)
{
    if (capturing()) { clip_status="Stop current mode first"; return; }
    int x,y,w=width,h=height;
    if (target) {
        if (!windows[target].open || windows[target].hidden) { clip_status="Open that window first"; return; }
        bounds(target,&x,&y,&w,&h);
    }
    clip_h=clamp(CW*h/w,1,400);
    if (direct && output_mode) {
        if (!start_video(w,h)) { clip_status="MP4 needs installed account and encoder"; return; }
    } else if (direct) movie=output(false); else replay=output(true);
    if (!capturing()) { clip_status="Cannot write to Videos"; return; }
    clip_panel=calendar=menu=false; clip_status=direct?"Long recording active":"Replay active";
}
static void sample_raw(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    long long now=ts.tv_sec*1000LL+ts.tv_nsec/1000000;
    if (now<next_frame) return;
    next_frame=now+(encoder>0?100:200);
    int left=0,top=0,w=width,h=height;
    if (target) bounds(target,&left,&top,&w,&h);
    if (encoder>0) {
        if (!video_frame(left,top,w,h)) {
            stop_capture(); clip_status="Encoder stopped. Check audio or disk."; clip_panel=true;
        }
        return;
    }
    unsigned char *p=pixels;
    for (int y=0;y<clip_h;y++) {
        int sy=y*h/clip_h;
        uint32_t *row=(uint32_t *)(screen+(top+sy)*stride);
        for (int x=0;x<CW;x++) {
            int sx=x*w/CW;
            bool corner=target && (sx<14 || sx>=w-14) && (sy<14 || sy>=h-14);
            uint32_t c=corner?0:row[left+sx];
            *p++=((c>>17)&112)|((c>>12)&12)|((c>>6)&3);
        }
    }
    FILE *f=movie?movie:replay;
    struct statvfs space;
    bool ok=!fstatvfs(fileno(f),&space) && space.f_bavail*space.f_frsize>16*1024*1024;
    if (ok && movie) append_frame(movie);
    else if (ok) {
        int bytes=CW*clip_h;
        ok=!fseeko(replay,(off_t)head*bytes,SEEK_SET) && fwrite(pixels,bytes,1,replay)==1;
        head=(head+1)%capacity();
        if (frames<capacity()) frames++;
    }
    if (!ok || ferror(f)) { stop_capture(); clip_status="Storage full or write error"; clip_panel=true; }
}
static void dragon_button(int x,int y,int w,int key,const char *title,uint32_t color)
{
    rounded(x,y,w,36,9,mix(color,0xd7caff,40));
    rounded(x+1,y+1,w-2,34,8,color);
    int length=0;
    for (const char *p=title;*p;p++) length+=atlas[(*p-32)*SMALL];
    label(x+(w-length)/2,y+9,title,1);
    buttons[count++]=(struct button){x,y,w,key};
}

static bool show_keys,show_mouse,half_keys,azerty;
static int mouse_lights,move_light;
#include "dragon-mouse.h"
static long long light_until;
static uint32_t studio_preview[800*450];
static int preview_w,preview_h;
static long long hud_time(void)
{
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC,&ts);
    return ts.tv_sec*1000LL+ts.tv_nsec/1000000;
}
// Supersample the curved shell against the underlying frame, not a matte.
static void hud_mouse(int x,int y,int w)
{
    int slot=0;
    for (int i=3;i<8;i++) if (mouse_buttons&(1<<i)) {
        int yy=y+1+slot++*22;
        rounded(x,yy,34,20,7,mouse_lights&(1<<i)?0x9355ff:0x38344b);
        char number[]={'M',(char)('1'+i),0};
        label(x+5,yy,number,1);
    }
    x+=w-72;
    for (int j=0;j<112;j++) for (int i=0;i<72;i++) {
        int coverage=0,inner=0;
        for (int v=0;v<4;v++) for (int u=0;u<4;u++) {
            int a=abs(4*i+u-144),b=4*j+v;
            int dy=b<141?141-b:b>303?b-303:0;
            int radius=140-((b>145 && b<300)?(b-145)*(300-b)/740:0);
            int d=a*a+dy*dy;
            coverage+=d<radius*radius; inner+=d<(radius-6)*(radius-6);
        }
        if (!coverage) continue;
        uint32_t *dest=(uint32_t *)(screen+(y+j)*stride)+x+i;
        bool click=j<46+abs(i-36)/6;
        uint32_t c=mix(0x49475e,0x181827,j*2);
        if (click) c=mouse_lights&(i<36?1:2)?0x975aff:mix(0x75728a,0x44415a,j*4);
        if ((abs(i-36)<2 && j<47) || abs(j-46-abs(i-36)/6)<2) c=0x15131f;
        *dest=mix(mix(*dest,0xc6b9ee,coverage*16),c,inner*16);
    }
    if (mouse_buttons&4) {
        rounded(x+28,y+11,16,32,8,0x14121e);
        rounded(x+31,y+14,10,26,5,mouse_lights&4?0xf87cc5:0xa48bfc);
        for (int i=0;i<5;i++) rect(x+32,y+18+4*i,8,1,0x6247a3);
    }
    for (int i=0;i<12;i++) {
        rect(x+33-i/3,y+77+i,4,1,0xc6a7ff);
        rect(x+40-i/3,y+77+i,3,1,0xff669c);
    }
}
static void draw_hud(struct hud_box keys,struct hud_box mouse,bool demo)
{
    const char *rows[]={azerty?"AZERTYUIOP":"QWERTYUIOP",azerty?"QSDFGHJKLM":"ASDFGHJKL",azerty?"WXCVBN":"ZXCVBNM"};
    int size=keys.w/(half_keys?5:10);
    if (show_keys && size>=6) {
        int key_h=clamp(size,6,37);
        for (int r=0;r<3;r++) for (int i=0;rows[r][i] && (!half_keys || i<5);i++) {
            char text[]={rows[r][i],0};
            int xx=keys.x+i*size,yy=keys.y+(112-3*key_h)/2+r*key_h;
            bool lit=demo?(r==0 && i==1):(text[0]==move_light && hud_time()<light_until);
            int rad=clamp(size/4,1,8);
            rounded(xx,yy,size-3,key_h-3,rad,lit?0xd5bcff:0x87819e);
            rounded(xx+1,yy+1,size-5,key_h-6,rad-1,lit?0x8847ed:0x312e42);
            if (size>=21) label(xx+(size-15)/2,yy+(key_h-24)/2,text,1);
        }
    }
    if (show_mouse) hud_mouse(mouse.x,mouse.y,mouse.w);
}
#include "dragon-studio.h"
static void clip_action(int k)
{
    if (k==27 || k=='X' || k=='x') clip_panel=false;
    else if (k==RECORD || k=='r' || k=='R') { if (replay) stop_capture(); else start_capture(false); }
    else if (k==EXPORT || k=='s' || k=='S') export_clip();
    else if (k==LONG_REC || k=='l' || k=='L') { if (recording()) stop_capture(); else start_capture(true); }
    else if (k==FORMAT || k=='f' || k=='F') {
        if (!capturing()) output_mode=(output_mode+1)%3;
    }
    else if (k>=TARGET && k<=LONG_KEY) {
        if (capturing() && k<=LENGTH) { clip_status="Stop before changing source or duration"; return; }
        if (k==TARGET) target=(target+1)%7;
        if (k==LENGTH) duration=(duration+1)%9;
        if (k==SHORT_KEY) do quick=(quick+1)%6; while (quick==continuous);
        if (k==LONG_KEY) do continuous=(continuous+1)%6; while (quick==continuous);
        settings(true);
    }
}

static int studio_action(int key)
{
    if (hud_edit) {
        if (key==27 || key==D_POS) hud_edit=hud_drag=false;
        if (key==D_GROUP) {
            separate=!separate;
            if (separate && show_mouse && show_keys) {
                mouse_x=hud_x>=500?0:1000;
                mouse_y=hud_y>=500?0:1000;
            }
            settings(true);
        }
        if (key==D_REFRESH) { hud_x=0; hud_y=mouse_y=mouse_x=1000; settings(true); }
        return 0;
    }
    if (playing_clip>=0) {
        if (key=='f' || (cinema && key==27)) cinema=!cinema;
        else if (key==27 || key=='b') playing_clip=-1;
        else if (key==' ') {
            if (paused) play_start+=hud_time()-pause_at;
            else pause_at=hud_time();
            paused=!paused;
        }
        return 0;
    }
    if (key>=D_PAGE && key<D_PAGE+6) {
        studio_page=key-D_PAGE; library_dirty=true;
        if (studio_page==2) choose_app=target!=0;
    } else if (key==D_APPS) {
        choose_app=true;
    } else if (key>=D_SOURCE && key<=D_SOURCE+6) {
        if (capturing()) clip_status="Stop capture first";
        else {
            target=key-D_SOURCE; settings(true);
            if (target || !choose_app) studio_page=1;
            choose_app=target!=0;
        }
    } else if (key==D_NEXT || key==D_PREV || key==D_REFRESH) {
        if (key==D_NEXT && library_offset+dragon_per()<video_total) library_offset+=dragon_per();
        if (key==D_PREV) library_offset=clamp(library_offset-dragon_per(),0,video_total);
        library_dirty=true;
    } else if (key>=D_PLAY && key<D_PLAY+video_count) {
        if (capturing()) clip_status="Stop capture to play";
        else if (video_path(selection,sizeof selection,video_names[key-D_PLAY])) {
            play_start=hud_time(); paused=cinema=false;
            if (dragon_poster(video_names[key-D_PLAY],0,0,1,1,true)) playing_clip=key-D_PLAY;
            else return 'E';
        }
    } else if (key==D_KEYS) show_keys=!show_keys;
    else if (key==D_MOUSE) show_mouse=!show_mouse;
    else if (key==D_LAYOUT) azerty=!azerty;
    else if (key==D_HALF) half_keys=!half_keys;
    else if (key==D_POS) {
        if (!show_keys && !show_mouse) show_mouse=true;
        hud_edit=true;
    }
    else { clip_action(key); library_dirty=true; }
    return 0;
}

static void sample_screen(void)
{
    if ((!show_keys && !show_mouse) || clip_panel || editing || locked || signin || dialog) { sample_raw(); return; }
    int x=0,y=0,w=width,h=height;
    if (target) bounds(target,&x,&y,&w,&h);
    if (w<200 || h<128 || x<0 || y<0 || x+w>width || y+h>height) { sample_raw(); return; }
    if (show_mouse) refresh_mouse();
    struct hud_box b[2];
    layout_hud((struct hud_box){x+8,y+8,w-16,h-16},b,b+1);
    static uint32_t save[2][380*112];
    for (int i=0;i<2;i++) for (int j=0;j<112;j++)
        memcpy(save[i]+j*b[i].w,screen+(b[i].y+j)*stride+b[i].x*4,b[i].w*4);
    draw_hud(b[0],b[1],false);
    sample_raw();
    for (int i=0;i<2;i++) for (int j=0;j<112;j++)
        memcpy(screen+(b[i].y+j)*stride+b[i].x*4,save[i]+j*b[i].w,b[i].w*4);
}
