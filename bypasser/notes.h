// One plain text scratchpad. Never truncate an oversized or non-text document.
static char note[32768];
static size_t used,caret;
static bool dirty,read_only;
static const char *note_status;

static void note_file(bool save)
{
    if (save && (!dirty || read_only)) return;
    note_status="Documents unavailable";
    int homefd=open(getenv("HOME")?:".",O_RDONLY|O_DIRECTORY);
    if (homefd<0) return;
    int dir=openat(homefd,"Documents",O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    close(homefd);
    if (dir<0) return;
    if (!save) {
        read_only=true;
        used=caret=0;
        int fd=openat(dir,"Notes.txt",O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
        if (fd<0 && errno==ENOENT) { read_only=false; note_status="New note"; }
        else if (fd>=0) {
            struct stat st;
            note_status="Open in Files instead";
            if (!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size>=0 && st.st_size<(off_t)sizeof note &&
                read(fd,note,sizeof note)==st.st_size) {
                size_t i=0;
                while (i<(size_t)st.st_size && (note[i]=='\n' || (note[i]>=32 && note[i]<=126))) i++;
                if (i==(size_t)st.st_size) {
                    used=caret=i; read_only=false; note_status="Saved";
                }
            }
            close(fd);
        }
    } else {
        note_status="Save failed";
        int fd=openat(dir,".Notes.tmp",O_WRONLY|O_CREAT|O_EXCL,0600);
        if (fd>=0) {
            bool ok=write(fd,note,used)==(ssize_t)used && !fsync(fd);
            if (!close(fd) && ok && !renameat(dir,".Notes.tmp",dir,"Notes.txt")) {
                dirty=false; note_status="Saved"; notify("Quill: note saved");
            } else unlinkat(dir,".Notes.tmp",0);
        }
    }
    close(dir);
}

// Ctrl+A selects the document. Ctrl+D anchors a range at the caret;
// Ctrl+B/F then extends it without requiring escape-sequence parsing.
static size_t anchor;
static bool selecting;
static char clipboard[sizeof note];
static char clip_recent[4][sizeof note];
static bool remember_copies;
static struct snapshot { char text[sizeof note]; size_t length,pos; } prior;
static bool can_swap,redo;

static void clipboard_set(const char *text,size_t size)
{
    if (size>=sizeof clipboard) return;
    if (!size) {
        explicit_bzero(clip_recent,sizeof clip_recent);
        remember_copies=false;
    } else if (remember_copies) {
        memmove(clip_recent+1,clip_recent,3*sizeof clipboard);
        explicit_bzero(clip_recent[0],sizeof clipboard);
        memcpy(clip_recent[0],text,size);
    }
    explicit_bzero(clipboard,sizeof clipboard);
    memcpy(clipboard,text,size);
}

static void reset_edits(void)
{
    selecting=can_swap=redo=false;
    explicit_bzero(&prior,sizeof prior);
}

static void replace_range(size_t start,size_t end,const char *text,size_t size)
{
    if (read_only || start>end || end>used) return;
    if (size>=sizeof note-(used-(end-start))) { note_status="Note full"; return; }
    prior.length=used; prior.pos=caret;
    memcpy(prior.text,note,used); can_swap=true; redo=false;
    memmove(note+start+size,note+end,used-end);
    memcpy(note+start,text,size);
    used=used-(end-start)+size; caret=start+size;
    selecting=false; dirty=true; note_status="Unsaved";
}

static int notes_key(int k)
{
    if (k==19) { note_file(true); return 0; }
    if (k==29 || k==27) return 'M';
    if (k==7) return 'L';
    if (k==1) { selecting=true; anchor=0; caret=used; return 0; }
    if (k==4) { selecting=!selecting; anchor=caret; return 0; }
    if (k==2 && caret) caret--;
    if (k==6 && caret<used) caret++;
    size_t start=selecting && anchor<caret?anchor:caret;
    size_t end=selecting && anchor>caret?anchor:caret;
    if ((k==3 || k==24) && end>start) {
        clipboard_set(note+start,end-start);
        note_status="Copied";
        if (k==24) replace_range(start,end,"",0);
    } else if (k==22 && *clipboard) replace_range(start,end,clipboard,strlen(clipboard));
    else if ((k==26 || k==25) && can_swap && !read_only && redo==(k==25)) {
        struct snapshot current={.length=used,.pos=caret};
        memcpy(current.text,note,used);
        used=prior.length; caret=prior.pos; memcpy(note,prior.text,used);
        prior=current; redo=!redo; selecting=false; dirty=true; note_status="Unsaved";
    } else if (k==127 || k==8) {
        if (start!=end) replace_range(start,end,"",0);
        else if (caret) replace_range(caret-1,caret,"",0);
    } else if (k=='\r' || k=='\n' || (k>=32 && k<=126)) {
        char c=k=='\r'?'\n':k;
        replace_range(start,end,&c,1);
    }
    return 0;
}

static void draw_notes(int x,int y,int w,int h)
{
    rounded(x+13,y+64,w-26,h-128,10,0x373841);
    rounded(x+14,y+65,w-28,h-130,9,0x202127);
    int cols=(w-54)/8,rows=(h-154)/21,line=0,col=0,first=0;
    for (size_t i=0;i<caret;i++) if (note[i]=='\n' || ++col==cols) { line++; col=0; }
    if (w>=630) {
        char position[48]; snprintf(position,sizeof position,"Ln %d, Col %d",line+1,col+1);
        ink(x+w-480,y+h-40,position,1,0xaab5c9);
    }
    if (line>=rows) first=line-rows+1;
    line=col=0;
    for (size_t i=0;i<=used && line<first+rows;i++) {
        if (line>=first) {
            int px=x+26+8*col,py=y+78+21*(line-first);
            if (selecting && ((i>=anchor && i<caret) || (i>=caret && i<anchor)))
                rect(px,py,8,18,primary[theme]);
            if (i<used && note[i]!='\n') mask(px,py,8,16,atlas+MONO+(note[i]-32)*128,8,0xeeeeee);
            if (i==caret) rect(px-1,py,2,18,accents[theme]);
        }
        if (i<used && (note[i]=='\n' || ++col==cols)) { line++; col=0; }
    }
    ink(x+18,y+h-40,note_status,1,0xbcbcc4);
    if (w>=510) {
        software_button(x+w-350,y+h-52,60,1901,"All",selecting);
        software_button(x+w-284,y+h-52,64,1903,"Copy",false);
        software_button(x+w-214,y+h-52,68,1922,"Paste",false);
    }
    software_button(x+w-140,y+h-52,124,19,"Save",dirty);
}
