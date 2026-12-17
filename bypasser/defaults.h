// Only choose between built-in handler codes, never arbitrary command strings.
enum { DEFAULT_APPS=2100, IMAGE_APP, HTML_APP, TEXT_APP, RESET_APPS };
static void draw_defaults(void)
{
    int x=(width-444)/2,y=(height-330)/2;
    count=0;
    card(x,y,444,330,true);
    label(x+20,y+17,"Default apps",2);
    software_button(x+380,y+14,44,27,"X",false);
    const char *types[]={"JPEG and PNG","HTML pages","Plain text"};
    const char *names[][2]={{"Gallery","VLC"},{"Links","Source viewer"},{"Vi editor","Read only"}};
    for (int i=0;i<3;i++) {
        label(x+20,y+78+i*55,types[i],1);
        int option=(file_preferences>>i)&1;
        software_button(x+218,y+68+i*55,206,IMAGE_APP+i,names[i][option],option);
    }
    ink(x+20,y+238,"Used by Atlas and desktop search.",1,0xc4c4cc);
    software_button(x+20,y+282,178,RESET_APPS,"Restore defaults",false);
    software_button(x+310,y+282,116,27,"Done",true);
}

static void defaults_key(int key)
{
    if (key==27 || key=='\r') { editing=0; return; }
    if (key>='1' && key<='3') key=IMAGE_APP+key-'1';
    if (key>=IMAGE_APP && key<=TEXT_APP) file_preferences^=1<<(key-IMAGE_APP);
    else if (key==RESET_APPS || key=='0') file_preferences=0;
    else return;
    settings(true);
}
