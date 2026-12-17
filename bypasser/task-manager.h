// The session helper supplies a snapshot. Only fixed row and column keys
// are sent back; display names are never treated as commands.
static void task_page(void)
{
    int w=width>1160?1120:width-32,h=height>680?640:height<416?400:height-16;
    int x=(width-w)/2,y=(height-h)/2,side=w>=850?176:0;
    int a=x+side+12,b=x+w-12,span=b-a;
    int cpu=0,mem=0,total=0,page=0,pages=0,perf=0,slot=-1,allowed=0;
    char sort='m';
    sscanf(dialog[2],"%d %d %d %d %d %d %d %d %c",&cpu,&mem,&total,&page,&pages,&perf,&slot,&allowed,&sort);
    card(x,y,w,h,true);
    rounded(x+14,y+14,31,30,6,0x173b53);
    for (int i=0;i<4;i++) {
        int n=(int[]){7,17,11,21}[i];
        rect(x+19+6*i,y+39-n,4,n,0x78d7ff);
    }
    label(x+54,y+9,"Task Manager",2);
    software_button(b-42,y+11,42,27,"X",false);
    rect(x+1,y+56,w-2,1,0x343438);
    const char *tabs[]={"Processes","Performance","Startup apps"};
    if (side) {
        rounded(x+6,y+60,side-6,h-68,9,0x19191e);
        for (int i=0;i<3;i++) {
            int t=y+74+i*46;
            if (i==perf) { rounded(x+11,t,side-16,36,6,0x313138); rect(x+11,t+8,3,20,0x72ceff); }
            symbol(x+23,t+8,(int[]){8,5,6}[i],i==perf?0x72ceff:0xc8c8d0);
            label(x+53,t+8,tabs[i],1);
            buttons[count++]=(struct button){x+11,t,side-16,"pab"[i]};
        }
    } else software_button(a,y+62,125,perf?'p':'a',perf?"Processes":"Performance",false);
    if (side) label(a+9,y+71,tabs[!!perf],1);
    software_button(b-225,y+62,100,'r',"Refresh",false);
    if (!perf && allowed) software_button(b-116,y+62,116,'s',"End task",true);
    else if (!side || perf) software_button(b-116,y+62,116,'b',"Startup apps",false);
    else ink(b-101,y+70,"End task",1,0x85858b);
    char text[80];
    if (perf) {
        char data[512]; snprintf(data,sizeof data,"%s",dialog[3]);
        char *rest=data,*line;
        for (int i=0;i<2;i++) {
            int t=y+110+i*(h-120)/2,v=i?mem:cpu;
            snprintf(text,sizeof text,"%s   %d%%",i?"Memory":"CPU",v);
            label(a+8,t,text,2);
            rect(a+10,t+44,span-20,12,0x363640);
            if (v>=0 && v<=100) rect(a+10,t+44,(span-20)*v/100,12,i?0xbd97ff:0x69ccff);
            for (int j=0;j<3 && (line=strsep(&rest,"\n"));j++)
                ink(a+10,t+65+j*22,line,1,0xcacbd4);
        }
        return;
    }
    int ram=b-112,load=ram-92,pid=load-78,state=pid-112;
    bool status=span>=610;
    int cols[]={a,state,pid,load,ram};
    const char *names[]={"Name","Status","PID","CPU","Memory"};
    int header=y+99,top=header+(h>=470?60:36);
    rect(a,header,span,top-header,0x202025);
    for (int i=0;i<5;i++) {
        if (i==1 && !status) continue;
        int l=cols[i],r=i==4?b:cols[!status && !i?2:i+1];
        char key="n dcm"[i];
        if (key==sort) rect(l,top-2,r-l,2,0x72ceff);
        if (i>=3 && h>=470) {
            snprintf(text,sizeof text,"%d%%",i==3?cpu:mem);
            label(l+10,header+4,text,1);
        }
        ink(l+10,top-27,names[i],1,key==sort?0x86dbff:0xe0dfe7);
        if (i!=1) buttons[count++]=(struct button){l,top-36,r-l,key};
    }
    char body[1024]; snprintf(body,sizeof body,"%s",dialog[3]);
    char *rest=body,*line;
    int pitch=(h-(top-y)-48)/6;
    if (pitch>56) pitch=56;
    for (int i=0;i<6 && (line=strsep(&rest,"\n")) && *line;i++) {
        char *name=strsep(&line,"\t"),*id=strsep(&line,"\t"),*st=strsep(&line,"\t"),*usage=strsep(&line,"\t");
        if (!line || !usage) break;
        int t=top+i*pitch,ty=t+(pitch-20)/2;
        rect(a,t,span,pitch-1,i==slot?0x303239:0x19191e);
        if (i==slot) rect(a,t+5,3,pitch-11,0x73ccff);
        rect(load,t,92,pitch-1,i==slot?0x20567a:atoi(usage)>10?0x16496b:0x123047);
        rect(ram,t,112,pitch-1,i==slot?0x24638a:atoi(line)>300?0x184668:0x153650);
        int icon=strstr(name,"brave")?4:strstr(name,"discord")?6:strstr(name,"sh")?3:8;
        symbol(a+12,ty,icon,(uint32_t[]){0x75d4ff,0xccacff,0xffaf7a,0x84e3bf}[(unsigned)atoi(id)%4]);
        snprintf(text,sizeof text,"%.*s",((status?state:pid)-a-42)/10,name);
        label(a+40,ty,text,1);
        if (status) ink(state+10,ty,st,1,0xb8bbc8);
        label(pid+10,ty,id,1); label(load+10,ty,usage,1); label(ram+10,ty,line,1);
        buttons[count++]=(struct button){a,t,span,'1'+i};
        if (pitch>36) buttons[count++]=(struct button){a,t+pitch-36,span,'1'+i};
    }
    snprintf(text,sizeof text,"%d processes    /    %d of %d",total,page,pages);
    ink(a+6,y+h-33,text,1,0xb4b7c5);
    if (page>1) software_button(b-153,y+h-43,72,'<',"Prev",false);
    if (page<pages) software_button(b-75,y+h-43,75,'>',"Next",false);
}
