// Dragon studio: only regular, non-symlink video files directly in ~/Videos.
enum { D_PAGE=17000,D_SOURCE=17020,D_PLAY=17040,D_PREV=17060,D_NEXT,D_MOUSE,D_KEYS,D_LAYOUT,D_HALF,D_POS,D_REFRESH,D_APPS,D_GROUP };
static int studio_page,library_offset,last_per;
static bool choose_app;
// Copy each visible application immediately after its panel is drawn, before
// the next window covers it. Never bring a hidden application to the front.
static uint32_t source_preview[7][112][192];
static unsigned source_ready;
static void snapshot_source(int app)
{
    int x,y,w,h; bounds(app,&x,&y,&w,&h);
    if (w<=0 || h<=0) return;
    for (int row=0;row<112;row++) {
        uint32_t *line=(uint32_t *)(screen+clamp(y+row*h/112,0,height-1)*stride);
        for (int col=0;col<192;col++) source_preview[app][row][col]=line[clamp(x+col*w/192,0,width-1)];
    }
    source_ready|=1u<<app;
}
static const char *studio_titles[]={"My clips","Capture","Source","Recording","Hotkeys","Overlays"};
static char video_names[6][256];
static int video_total,video_count;
static bool library_dirty=true;
static int video_filter(const struct dirent *e)
{
    const char *ext=strrchr(e->d_name,'.');
    return e->d_name[0]!='.' && ext && (!strcasecmp(ext,".gif") || !strcasecmp(ext,".mp4"));
}
static bool video_path(char *path,size_t size,const char *name)
{
    return snprintf(path,size,"%s/Videos/%s",getenv("HOME")?:".",name)<(int)size;
}
static void library_scan(int per)
{
    char path[4096]; struct dirent **entries=NULL;
    int n=video_path(path,sizeof path,"")?scandir(path,&entries,video_filter,alphasort):-1;
    video_total=video_count=0;
    for (int i=0;i<n;i++) {
        struct stat st;
        if (video_path(path,sizeof path,entries[i]->d_name) && !lstat(path,&st) && S_ISREG(st.st_mode)) {
            if (video_total>=library_offset && video_count<per)
                strcpy(video_names[video_count++],entries[i]->d_name);
            video_total++;
        }
        free(entries[i]);
    }
    free(entries); library_dirty=false;
    if (!video_count && library_offset) { library_offset=0; library_scan(per); }
}
// Decode only the literal 7-bit first frame written by append_frame. Other
// encoders get a format tile; the media player handles the complete file.
static int playing_clip=-1;
static bool cinema,paused;
static long long play_start,pause_at;
static int play_frames;
static bool dragon_poster(const char *name,int x,int y,int w,int h,bool play)
{
    char path[4096];
    if (!video_path(path,sizeof path,name)) return false;
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return false;
    struct stat st; unsigned char hdr[435],data[CW*400];
    bool ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && read(fd,hdr,sizeof hdr)==sizeof hdr &&
        !memcmp(hdr,"GIF89a\x40\x01",8) && hdr[434]==7;
    int rows=ok?hdr[8]+256*hdr[9]:0;
    ok=rows>0 && rows<=400;
    int bytes=CW*rows,frame_size=19+bytes+2*((bytes+119)/120)+3;
    if (ok && play) {
        play_frames=(int)((st.st_size-417)/frame_size);
        if (play_frames<=0) ok=false;
        else {
            long long elapsed=(paused?pause_at:hud_time())-play_start;
            off_t frame=(elapsed/200)%play_frames;
            ok=lseek(fd,435+frame*frame_size,SEEK_SET)>=0;
        }
        if (w*rows>h*CW) { int nw=h*CW/rows; x+=(w-nw)/2; w=nw; }
        else { int nh=w*rows/CW; y+=(h-nh)/2; h=nh; }
    }
    unsigned char packed[CW*400+2140];
    int n=bytes+2*((bytes+119)/120);
    if (ok) ok=read(fd,packed,n)==n;
    close(fd);
    for (int pos=0,offset=0;ok && pos<bytes;) {
        int len=clamp(bytes-pos,1,120);
        ok=packed[offset]==len+1 && packed[offset+1]==128;
        if (ok) memcpy(data+pos,packed+offset+2,len);
        pos+=len; offset+=len+2;
    }
    if (!ok) return false;
    for (int j=0;j<h;j++) {
        uint32_t *line=(uint32_t *)(screen+(y+j)*stride)+x;
        for (int i=0;i<w;i++) {
            int c=data[j*rows/h*CW+i*CW/w];
            line[i]=((c>>4)*255/7<<16)|(((c>>2)&3)*85<<8)|(c&3)*85;
        }
    }
    return true;
}
static void dragon_area(int x,int y,int w,int h,int key)
{
    if (!last_tile) first_tile=count;
    tile_height=h;
    buttons[count++]=(struct button){x,y,w,key};
    last_tile=count;
}
static int dragon_columns(void) { return width>=880?3:2; }
static int dragon_per(void) { return dragon_columns()*(height>=500?2:1); }
static void dragon_tile(int x,int y,int w,int h,int i,bool source)
{
    bool selected=source && target==i;
    bool available=!source || (windows[i].open && !windows[i].hidden);
    uint32_t accent=selected?0xb88bff:0x383546;
    rounded(x,y,w,h,12,accent); rounded(x+1,y+1,w-2,h-2,11,selected?0x392856:0x211f2d);
    int a=x+8,b=y+8,tw=w-16,th=h-48;
    bool gif=!source && !strcasecmp(strrchr(video_names[i],'.'),".gif");
    if (source && available && (source_ready&(1u<<i))) {
        for (int j=0;j<th;j++) {
            uint32_t *line=(uint32_t *)(screen+(b+j)*stride)+a;
            for (int col=0;col<tw;col++) line[col]=source_preview[i][j*112/th][col*192/tw];
        }
    } else if (source || !gif || !dragon_poster(video_names[i],a,b,tw,th,false)) {
        const uint32_t colors[]={0x58338d,0x255c85,0x285b58,0x543f8e,0x903c66,0x394976,0x895035};
        for (int j=0;j<th;j++) rect(a,b+j,tw,1,mix(colors[i],0x16131f,j*205/th));
        if (source) {
            rounded(a+tw/2-23,b+th/2-22,46,44,12,0x1c1928);
            symbol(a+tw/2-10,b+th/2-10,(int[]){0,2,6,5,7,3,4}[i],0xf6f2ff);
        }
    }
    if (!source) {
        rounded(a+tw/2-18,b+th/2-18,36,36,18,0x14111d);
        for (int j=-8;j<=8;j++) rect(a+tw/2-5,b+th/2+j,14-abs(j)*3/2,1,0xffffff);
    }
    const char *tag=source?(selected?"Selected":available?"Open":"Closed"):gif?"GIF":"MP4";
    rounded(a+5,b+5,source?76:48,24,7,selected?0x7041ca:0x171520); ink(a+12,b+8,tag,1,0xe4dafa);
    char title[32]; snprintf(title,sizeof title,"%.*s",clamp((w-20)/10,5,30),source?targets[i]:video_names[i]);
    label(x+11,y+h-30,title,1);
    dragon_area(x,y,w,h,(source?D_SOURCE:D_PLAY)+i);
}
static void draw_clips(void)
{
    first_tile=last_tile=0;
    if (studio_page==5) refresh_mouse();
    if (hud_edit) {
        count=0;
        wallpaper();
        rect(0,0,width,96,0x171622);
        label(18,12,width>=640?"Move overlay":"Move",2);
        dragon_button(width-340,14,130,D_GROUP,separate?"Separate":"Grouped",0x493573);
        dragon_button(width-200,14,82,D_REFRESH,"Reset",0x343041);
        dragon_button(width-108,14,88,D_POS,"Done",0x7040d8);
        ink(18,62,separate?"Drag each device separately.":"Drag together. Click Grouped to split.",1,0xc4a2ff);
        hud_area=(struct hud_box){16,108,width-32,height-126};
        layout_hud(hud_area,&hud_item,&hud_device);
        draw_hud(hud_item,hud_device,true);
        if (!separate) hud_item.w=hud_device.x+hud_device.w-hud_item.x;
        return;
    }
    if (playing_clip>=0) {
        count=0; rect(0,0,width,height,0x08070c);
        int inset=cinema?0:20;
        if (!dragon_poster(video_names[playing_clip],inset,cinema?0:64,width-2*inset,cinema?height:height-140,true)) {
            playing_clip=-1; clip_status="Cannot open clip";
        } else {
            if (cinema) {
                buttons[count++]=(struct button){width-70,4,70,'f'};
                return;
            }
            dragon_button(20,14,96,'b',"< Clips",0x343041);
            char name[36]; snprintf(name,sizeof name,"%.32s",video_names[playing_clip]);
            label(135,23,name,1);
            int y=height-54;
            dragon_button(20,y,110,' ',paused?"Play":"Pause",0x7040d8);
            dragon_button(width-156,y,136,'f',"Full screen",0x343041);
            long long elapsed=((paused?pause_at:hud_time())-play_start)/200%play_frames;
            rect(20,y-13,width-40,3,0x383346);
            rect(20,y-13,(width-40)*(elapsed+1)/play_frames,3,0xb58cff);
            char stamp[48]; snprintf(stamp,sizeof stamp,"%lld:%02lld  /  %d:%02d",elapsed/300,elapsed/5%60,play_frames/300,play_frames/5%60);
            label(148,y+9,stamp,1);
            return;
        }
    }
    int side=width>=760?188:126,pad=width>=760?24:10;
    int x=side+pad,w=width-x-pad,foot=height-65;
    uint32_t quiet=0xaaa5bf,accent=0xc4a2ff,base=0x292638,active=0x7040d8;
    if (studio_page==1 || (studio_page==2 && !choose_app)) {
        int a=0,b=0,sw=width,sh=height;
        if (target && studio_page==1) bounds(target,&a,&b,&sw,&sh);
        preview_w=0;
        if (sw>0 && sh>0 && (!target || (windows[target].open && !windows[target].hidden))) {
            int maxh=clamp(foot-(studio_page==1?100:150),1,450);
            preview_w=clamp(w-8,1,800); preview_h=preview_w*sh/sw;
            if (preview_h>maxh) { preview_h=maxh; preview_w=maxh*sw/sh; }
            for (int j=0;j<preview_h;j++) {
                uint32_t *line=(uint32_t *)(screen+clamp(b+j*sh/preview_h,0,height-1)*stride);
                for (int i=0;i<preview_w;i++) studio_preview[j*preview_w+i]=line[clamp(a+i*sw/preview_w,0,width-1)];
            }
        }
    }
    count=0; rect(0,0,width,height,0x111019); rect(0,0,side,height,0x191722);
    rect(side-1,0,1,height,0x322f40);
    if (side>150) for (int j=0;j<25;j++) {
        rect(28-j/3,24+j,9,1,mix(0xbe7bff,0xff4878,j*10));
        rect(41-j/3,24+j,6,1,mix(0xff4878,0xff8844,j*10));
    }
    label(side>150?56:7,15,"Dragon",2);
    int gap=height>=500?46:38;
    for (int i=0;i<6;i++) {
        int t=72+i*gap+(i>=2?35:0);
        if (i==2) ink(18,t-26,"SETTINGS",1,quiet);
        if (studio_page==i) {
            rounded(9,t,side-18,36,9,0x3b295b); rounded(9,t+8,3,20,1,accent);
        }
        if (side>150) symbol(21,t+8,(int[]){5,8,1,3,6,4}[i],i==studio_page?accent:quiet);
        ink(side>150?52:18,t+9,studio_titles[i],1,i==studio_page?0xffffff:quiet);
        buttons[count++]=(struct button){9,t,side-18,D_PAGE+i};
    }
    if (height>=500) {
        rounded(17,foot+23,9,9,4,capturing()?0xff5578:0x61e3b9);
        label(34,foot+18,recording()?"Recording":replay?"Buffering":"Ready",1);
    }
    rect(side,0,width-side,60,0x1a1825);
    rect(side,59,width-side,1,0x363143);
    label(x,12,studio_titles[studio_page],2);
    dragon_button(width-pad-36,17,36,27,"X",base);
    int bottom=foot-16;
    if (studio_page==0 || studio_page==2) {
        bool src=studio_page==2;
        int cols=dragon_columns(),per=dragon_per();
        if (library_dirty || last_per!=per) { last_per=per; library_scan(per); }
        int total=src?6:video_total;
        if (src) {
            dragon_button(x,68,w/2-4,D_SOURCE,"Full screen",!choose_app?active:base);
            dragon_button(x+w/2+4,68,w/2-4,D_APPS,"Application",choose_app?active:base);
        } else {
            char summary[64]; snprintf(summary,sizeof summary,"%d videos   /   Page %d of %d",total,library_offset/per+1,total?(total+per-1)/per:1);
            ink(x,72,w<430?strstr(summary,"Page"):summary,1,quiet);
            dragon_button(x+w-162,63,36,D_PREV,"<",base);
            dragon_button(x+w-120,63,36,D_NEXT,">",base);
            dragon_button(x+w-78,63,78,D_REFRESH,"Refresh",base);
        }
        if (src && !choose_app) {
            for (int j=0;j<preview_h;j++)
                memcpy(screen+(118+j)*stride+4*(x+(w-preview_w)/2),studio_preview+j*preview_w,preview_w*4);
            dragon_area(x,116,w,bottom-116,D_SOURCE);
            total=0;
        }
        int rows=src?6/cols:per/cols;
        int tw=(w+14)/cols-14,th=(bottom-116+12)/rows-12;
        for (int i=0;i<(src?total:video_count);i++) {
            int tx=x+i%cols*(tw+14),ty=116+i/cols*(th+12);
            if (src && th<96) {
                int app=i+1;
                dragon_button(tx,ty,tw,D_SOURCE+app,targets[app],target==app?active:base);
            } else dragon_tile(tx,ty,tw,th,src?i+1:i,src);
        }
        if (!src && !total) {
            ink(x,145,"Your library is empty",2,0xffffff);
            ink(x,195,"Record or save a replay to Videos.",1,quiet);
            dragon_button(x,238,155,D_PAGE+1,"Open capture",active);
        }
    } else if (studio_page==1) {
        int h=bottom-76;
        rounded(x,72,w,h,14,base);
        // Use the source snapshot taken before covering the desktop.
        if (preview_w) for (int j=0;j<preview_h;j++)
            memcpy(screen+(74+(h-preview_h)/2+j)*stride+4*(x+(w-preview_w)/2),studio_preview+j*preview_w,preview_w*4);
        else ink(x+18,141,"Open the selected window first",1,quiet);
        dragon_button(x+12,84,135,D_PAGE+2,targets[target],active);
    } else {
        bool hot=studio_page==4,overlay=studio_page==5;
        const char *names[]={"Replay length","Record format","Save clip","Start / stop","Keyboard","Key layout","Keyboard size","Mouse","Position"};
        const char *values[]={lengths[duration],(const char *[]){"Silent GIF","Silent MP4","MP4 + mic"}[output_mode],shortcuts[quick],shortcuts[continuous],show_keys?"On":"Off",azerty?"AZERTY":"QWERTY",half_keys?"Half":"Full",show_mouse?"On":"Off","Move overlay"};
        int keys[]={LENGTH,FORMAT,SHORT_KEY,LONG_KEY,D_KEYS,D_LAYOUT,D_HALF,D_MOUSE,D_POS};
        int first=overlay?4:hot?2:0;
        int step=height>=540?52:40;
        for (int i=0;i<(overlay?5:2);i++) {
            int t=76+i*step,k=first+i;
            rounded(x,t,w,36,9,0x211f2d);
            if (k==7) {
                char info[100];
                snprintf(info,sizeof info,"%d buttons / %.*s",__builtin_popcount(mouse_buttons),clamp((w-300)/10,3,50),mouse_model);
                ink(x+12,t+9,info,1,0xf4eefc);
            } else label(x+12,t+9,names[k],1);
            dragon_button(x+w-154,t,154,keys[k],values[k],active);
        }
        if (overlay && height>=560) {

            ink(x+16,355,"Overlay preview",1,quiet);
            struct hud_box keys,mouse;
            layout_hud((struct hud_box){x+12,378,w-24,clamp(bottom-380,112,900)},&keys,&mouse);
            draw_hud(keys,mouse,true);
        } else if (!overlay) {
            ink(x,204,hot?"Select a shortcut to cycle keys.":"Instant replay saves silent GIFs.",1,quiet);
            ink(x,234,hot?"Hotkeys work in the desktop.":"MP4 requires an installed account.",1,quiet);
        }
    }
    rect(side,foot,width-side,1,0x383348);
    if (w<660) { char mini[32]; snprintf(mini,sizeof mini,"%.29s",clip_status); ink(x,foot+1,mini,1,quiet); }
    if (w>=660) { char msg[42]; snprintf(msg,sizeof msg,"%.*s",(w-365)/10,clip_status); ink(x,foot+22,msg,1,quiet); }
    int bw=clamp((w-16)/3,92,112),bx=x+w-3*bw-16;
    dragon_button(bx,foot+(w<660?23:14),bw,RECORD,replay?"Stop replay":"Replay",replay?active:base);
    dragon_button(bx+bw+8,foot+(w<660?23:14),bw,EXPORT,"Save clip",base);
    dragon_button(bx+2*bw+16,foot+(w<660?23:14),bw,LONG_REC,recording()?"Finish":"Record",0xbf2459);
}
