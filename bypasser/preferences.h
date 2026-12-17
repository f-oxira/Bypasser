enum { BROWSER_ID=NOTES_ID+1, ZIP_ID, VLC_ID, DISCORD_ID, PRISM_ID, NOTION_ID, LAST_APP=NOTION_ID, START=800, BAR, CLOCK12, CLOCK, DESKTOP,
       IDLE, LID, POWERKEY, SPEED, REVERSE, DATE, POINTER, ALIGN, DESKSIZE, DOCKSIZE, ZONE, REGION, LAYOUT, AUTO_TIME, RESET, EXEC_GUARD, TAB=850,
       PIN=870, LAUNCH=890, DISMISS=910, WALL_FILE, FACE_FILE, DEVICE, NEW_DIR, CHANGE_PASS, RECOVERY_CODE, OPEN_MANAGER, BACKUPS, LOCAL_USERS };
enum { QUICK=1150, QUIET, CLEAR_ALL, LEVEL, SOUND_PANEL=1160, CARD_NEXT, SPEAKER_SWITCH, MIC_SWITCH };
static bool tray_open,quiet_mode;
static int editing,desk_size=1,dock_size=1;
static const char *sizes[]={"Small","Normal","Large"};
static const int icon_px[]={15,20,28};
static bool centered=true,menu,no_bar,clock12,no_clock,no_icons,lid_lock,power_lock;
static bool reverse_mouse,show_date,big_cursor;
static int category,speed=1,idle=1;
static const int minutes[]={1,5,10,15,30};
enum { DEFAULT_PINS=(1<<BROWSER_ID)|(1<<NOTION_ID)|(1<<FILES)|(1<<TERMINAL)|(1<<SETTINGS)|(1<<DISCORD_ID)|(1<<PRISM_ID) };
static unsigned pins=DEFAULT_PINS;
static char query[32];
static int bar_height(void) { return no_bar?0:46; }
static int left_edge(void) { return no_icons?0:132; }
static void settings(bool save);

static const struct { const char *city,*file; } zones[]={
    {"UTC","UTC"},{"London","Europe/London"},{"Paris","Europe/Paris"},
    {"Berlin","Europe/Berlin"},{"Helsinki","Europe/Helsinki"},{"Dubai","Asia/Dubai"},
    {"Kolkata","Asia/Kolkata"},{"Bangkok","Asia/Bangkok"},{"Singapore","Asia/Singapore"},
    {"Tokyo","Asia/Tokyo"},{"Sydney","Australia/Sydney"},{"Auckland","Pacific/Auckland"},
    {"Honolulu","Pacific/Honolulu"},{"LA","America/Los_Angeles"},{"Denver","America/Denver"},
    {"Chicago","America/Chicago"},{"New York","America/New_York"},{"Toronto","America/Toronto"},
    {"Sao Paulo","America/Sao_Paulo"},{"Lagos","Africa/Lagos"},{"Cairo","Africa/Cairo"}
};
static unsigned zone;
static void set_zone(unsigned value)
{
    zone=value<sizeof zones/sizeof *zones?value:0;
    setenv("TZ",zones[zone].file,1);
    tzset();
}

static bool month_first;
static int layout;
static const char *layouts[]={"US","UK @ swap","Y/Z swap"};
static int layout_key(int key)
{
    if (layout==1) {
        if (key=='@') return '"';
        if (key=='"') return '@';
    }
    if (layout==2) {
        switch (key) {
        case 'y': return 'z'; case 'z': return 'y';
        case 'Y': return 'Z'; case 'Z': return 'Y';
        }
    }
    return key;
}
