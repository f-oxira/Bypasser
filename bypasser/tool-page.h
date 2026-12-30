// A month view uses the same day selection as the compact agenda.
static bool month_view(int l,int y,int w,int h)
{
    int first,days,selected;
    char date[64],one[64]={0},two[64]={0};
    if (sscanf(dialog[3],"%d %d %d\n%63[^\n]\n%63[^\n]\n%63[^\n]",&first,&days,&selected,date,one,two)<4 ||
        days<28 || days>31 || first<0 || first>6 || selected<1 || selected>days) return false;
    int cell=(w-48)/7,step=(h-184)/6;
    label(l,y+86,date,1);
    const char *names[]={"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};
    for (int i=0;i<7;i++) ink(l+i*cell+(cell-text_width(names[i]))/2,y+116,names[i],1,0xa9b9ce);
    for (int i=0;i<days;i++) {
        int pos=first+i,x=l+(pos%7)*cell,t=y+140+(pos/7)*step;
        char value[16]; snprintf(value,sizeof value,"%d",i+1);
        rounded(x+2,t,cell-4,step-3,8,selected==i+1?primary[theme]:0x272830);
        label(x+(cell-text_width(value))/2,t+(step-22)/2,value,1);
        buttons[count++]=(struct button){x+2,t,cell-4,19000+i};
        if (step>39) buttons[count++]=(struct button){x+2,t+step-39,cell-4,19000+i};
    }
    ink(l,y+h-40,one,1,0xffb2bd);
    ink(l,y+h-21,two,1,0xffb2bd);
    return true;
}
// Session tools share a header bar and grouped list. Keep unfamiliar and
// confirmation prompts on the compact dialog path (no implicit actions).
static bool tool_page(void)
{
    static const struct { const char *name,*hint; int icon; uint32_t tint; bool selectable; } pages[]={
        {"Control Panel","Choose a tool, then open it.",5,0x79c9ff,true},
        {"Switch apps","Select a session. Alt+T switches apps, Ctrl+] closes one.",5,0x88cbff,true},
        {"Resource Monitor","Processor, memory and network activity",8,0x70dbc3,false},
        {"Event Viewer","Readable tails grouped by source, newest first within each",4,0x99bcff,false},
        {"Device Manager","Hardware and device availability",5,0x7ed5ff,false},
        {"Driver Manager","Kernel and device bindings",6,0x8ecaff,false},
        {"Disk Management","Storage capacity and partitions",2,0xffca75,false},
        {"Disk Optimisation","System drive maintenance",2,0x8ecaff,false},
        {"Disk Cleanup","Review files before removing them.",2,0xffcb75,false},
        {"Services Manager","Manage background jobs for this session.",6,0x90d3ff,true},
        {"Startup Apps Manager","Choose what runs when you sign in.",8,0x78dab5,true},
        {"Task Scheduler","Choose a job to change its schedule.",4,0xc3a1ff,true},
        {"Camera","Photos and video",5,0xc3a1ff,false},
        {"Sound Recorder","Microphone recording",8,0xff8ea3,false},
        {"Printer Manager","Secure printing over IPPS",4,0x80c9ff,false},
        {"Remote Desktop","Connect to a computer using Brave.",5,0x8ecaff,false},
        {"VPN Manager","WireGuard connection",1,0x78dab5,false},
        {"Firewall Manager","Network protection",1,0xffb46a,false},
        {"Calendar","Daily events and reminders",4,0xff91aa,false},
        {"Clock","World time and alarms",8,0xb19aff,false},
        {"Font Manager","Browse and manage typefaces",4,0x9dbaff,false},
        {"Help and Support","Desktop shortcuts and guides",6,0x88cbff,false},
        {NULL,NULL,0,0,false}
    };
    if (width<700 || height<480) return false;
    int k=0;
    while (pages[k].name && strcmp(pages[k].name,dialog[1]+7)) k++;
    if (!pages[k].name) return false;
    int w=width>940?860:width-64,h=height>620?540:height-64;
    int x=(width-w)/2,y=(height-h)/2,l=x+24,r=x+w-24;
    uint32_t tint=pages[k].tint;
    card(x,y,w,h,true);
    rounded(x+1,y+1,w-2,68,13,0x222329);
    rect(x+1,y+50,w-2,20,0x222329);
    rounded(l,y+16,38,38,11,mix(0x1c2025,tint,50));
    symbol(l+9,y+25,pages[k].icon,tint);
    label(l+52,y+14,pages[k].name,2);
    if (!strcmp(pages[k].name,"Device Manager")) software_button(r-268,y+17,112,'d',"Devices",false);
    if (!strcmp(pages[k].name,"Services Manager")) software_button(r-268,y+17,112,'d',"Details",false);
    software_button(r-146,y+17,96,'r',"Refresh",false);
    software_button(r-38,y+17,38,27,"X",false);
    bool month=!strcmp(pages[k].name,"Calendar") && h>=484 && month_view(l,y,w,h-66);
    if (!month) ink(l,y+91,pages[k].hint,1,0xc7cad4);
    char body[1024]; snprintf(body,sizeof body,"%s",dialog[3]);
    char *data=body,*line,*lines[5]; int n=0;
    if (!month && !strcmp(pages[k].name,"Calendar")) strsep(&data,"\n");
    while (!month && n<5 && (line=strsep(&data,"\n"))) if (*line) lines[n++]=line;
    int pitch=(h-206)/5;
    if (pitch>62) pitch=62;
    int start=y+126;
    if (n) rounded(l,start,r-l,n*pitch,11,0x24252b);
    for (int i=0;i<n;i++) {
        int t=start+i*pitch,mid=t+pitch/2;
        char *s=lines[i];
        bool chosen=pages[k].selectable && !strncmp(s,"> ",2);
        if (pages[k].selectable && (chosen || !strncmp(s,"  ",2))) s+=2;
        if (i) rect(l+14,t,r-l-28,1,0x393a42);
        if (chosen) {
            rounded(l+3,t+2,r-l-6,pitch-4,9,mix(0x24252b,tint,42));
            rounded(l+5,mid-11,4,22,2,tint);
        }
        if (pages[k].selectable) {
            buttons[count++]=(struct button){l,t,r-l,'1'+i};
            buttons[count++]=(struct button){l,t+pitch-36,r-l,'1'+i};
            symbol(l+18,mid-10,!k?(int[]){5,6,8,2,4}[i]:pages[k].icon,chosen?tint:0xacb1bf);
        }
        int tx=l+(pages[k].selectable?53:19);
        char *value=strstr(s,": ");
        if (value && value-s<23 && !strstr(s,"://") && strlen(value)<29) {
            *value=0; value+=2;
            ink(r-20-text_width(value),mid-10,value,1,tint);
        }
        ink(tx,mid-10,s,1,chosen || (!i && !pages[k].selectable)?tint:0xf0f1f5);
    }
    rect(x+1,y+h-66,w-2,1,0x32333a);
    int bottom=y+h-51;
    software_button(l,bottom,90,'<',"Previous",false);
    software_button(l+98,bottom,78,'>',"Next",false);
    const char *extra=NULL;
    if (!strcmp(pages[k].name,"Camera") || !strcmp(pages[k].name,"Sound Recorder")) extra="Live studio";
    if (!strcmp(pages[k].name,"Event Viewer")) extra="Search";
    if (!strcmp(pages[k].name,"Services Manager")) extra="Run now";
    if (!strcmp(pages[k].name,"Task Scheduler")) extra="Custom";
    if (!strcmp(pages[k].name,"Printer Manager")) extra="Queue";
    if (!strcmp(pages[k].name,"Driver Manager")) extra="Updates";
    if (!strcmp(pages[k].name,"Device Manager")) extra="App access";
    if (!strcmp(pages[k].name,"Disk Management")) extra="New image";
    if (!strcmp(pages[k].name,"Disk Optimisation")) extra="Weekly";
    if (!strcmp(pages[k].name,"Firewall Manager")) extra="Rules";
    if (!strcmp(pages[k].name,"VPN Manager") && !strcmp(dialog[2],"Connect")) extra="Tunnel mode";
    if (extra) software_button(l+188,bottom,122,'g',extra,false);
    bool owner=dialog[2][0]=='@';
    if (owner) software_button(r-282,bottom,106,'a',!strcmp(pages[k].name,"Device Manager")?"Radios":"Time sync",false);
    if (*dialog[2]) software_button(r-168,bottom,168,'s',dialog[2]+owner,true);
    return true;
}
