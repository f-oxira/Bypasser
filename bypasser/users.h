// Included by gate.c. One console seat, one owner, non-recycled local UIDs.
#define FIRST_UID 1000
#define LAST_UID 1015
static uid_t seat_uid=FIRST_UID;
static char recovery_path[256];
#define RECOVERY recovery_path

static bool user_name(const char *s)
{
    return s[0]>='a' && s[0]<='z' && strcmp(s,"root") && strlen(s)<=24 &&
        strspn(s,"abcdefghijklmnopqrstuvwxyz0123456789")==strlen(s);
}

static bool select_account(uid_t id)
{
    if (id<FIRST_UID || id>LAST_UID) return false;
    FILE *fp=fopen("/etc/passwd","r");
    if (!fp) return false;
    struct passwd *pw;
    char name[25]={0},path[40]={0};
    while ((pw=fgetpwent(fp))) {
        if (pw->pw_uid!=id) continue;
        if (*name || pw->pw_gid!=1000 || !user_name(pw->pw_name) || strcmp(pw->pw_shell,"/bin/workspace")) {
            name[0]=0; break;
        }
        snprintf(path,sizeof path,"/home/%.24s",pw->pw_name);
        if (strcmp(path,pw->pw_dir)) break;
        strcpy(name,pw->pw_name);
    }
    fclose(fp);
    if (!*name) return false;
    struct stat st;
    if (lstat(path,&st) || !S_ISDIR(st.st_mode) || st.st_uid!=id) return false;
    if (id==FIRST_UID) strcpy(recovery_path,ACCOUNT_DIR "/bypasser-recovery");
    else snprintf(recovery_path,sizeof recovery_path,ACCOUNT_DIR "/bypasser-recovery-%u",id);
    strcpy(user,name); strcpy(home,path); seat_uid=id;
    return true;
}

static bool account(void) { return select_account(FIRST_UID); }

static bool next_account(void)
{
    for (unsigned i=1;i<=LAST_UID-FIRST_UID;i++) {
        uid_t id=FIRST_UID+(seat_uid-FIRST_UID+i)%(LAST_UID-FIRST_UID+1);
        if (select_account(id)) return true;
    }
    return false;
}

// Write complete replacement files. No user data is passed to a shell or argv.
static bool append_record(const char *source,char *temp,mode_t mode,const char *line)
{
    FILE *in=fopen(source,"r");
    if (!in) return false;
    int fd=mkstemp(temp);
    if (fd<0) { fclose(in); return false; }
    FILE *out=fdopen(fd,"w");
    if (!out) { close(fd); fclose(in); unlink(temp); return false; }
    bool ok=true;
    char buf[4096];
    while (fgets(buf,sizeof buf,in)) {
        if (!strchr(buf,'\n') || fputs(buf,out)<0) { ok=false; break; }
    }
    ok=ok && !ferror(in) && fputs(line,out)>=0 && !fflush(out) && !fchmod(fd,mode) && !fsync(fd);
    fclose(in);
    if (fclose(out)) ok=false;
    if (!ok) unlink(temp);
    return ok;
}

static bool sync_account_dir(const char *path)
{
    int fd=open(path,O_DIRECTORY|O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return false;
    bool ok=!fsync(fd);
    return !close(fd) && ok;
}

static bool create_standard(const char *name,const char *password)
{
    // The diagnostic overlay rebuilds passwd at boot and must never offer creation.
    if (!access("/.factory/pending",F_OK) || seat_uid!=FIRST_UID ||
        ((strcmp(ACCOUNT_DIR,"/etc") || !access("/etc/bypasser-running-slot",F_OK)) && access("/etc/bypasser-slot-host",F_OK)) ||
        !user_name(name) || strlen(password)<12 || strlen(password)>64 || strchr(password,':')) return false;
    for (const char *p=password;*p;p++) if (*p<32 || *p>126) return false;
    FILE *in=fopen(ACCOUNT_DIR "/passwd","r");
    if (!in) return false;
    struct passwd *pw;
    uid_t id=FIRST_UID+1;
    bool exists=false;
    while ((pw=fgetpwent(in))) {
        if (!strcmp(pw->pw_name,name)) exists=true;
        if (pw->pw_uid>=id && pw->pw_uid<=LAST_UID) id=pw->pw_uid+1;
    }
    if (ferror(in)) exists=true;
    fclose(in);
    if (exists || id>LAST_UID || !(in=fopen(ACCOUNT_DIR "/shadow","r"))) return false;
    struct spwd *sp;
    while ((sp=fgetspent(in))) if (!strcmp(sp->sp_namp,name)) exists=true;
    if (ferror(in)) exists=true;
    fclose(in);
    if (exists) return false;
    char path[40],entry[128],secret[512],salt[CRYPT_GENSALT_OUTPUT_SIZE];
    snprintf(path,sizeof path,"/home/%.24s",name);
    snprintf(entry,sizeof entry,"%.24s:x:%u:1000:Standard user:%s:/bin/workspace\n",name,id,path);
    if (!crypt_gensalt_rn("$6$",100000,NULL,0,salt,sizeof salt)) return false;
    struct crypt_data data={0};
    char *hash=crypt_r(password,salt,&data);
    if (!hash || strncmp(hash,"$6$",3)) { explicit_bzero(&data,sizeof data); return false; }
    snprintf(secret,sizeof secret,"%.24s:%s:0:0:99999:7:::\n",name,hash);
    explicit_bzero(&data,sizeof data);
    char passwd[]=ACCOUNT_DIR "/.passwd-XXXXXX",shadow[]=ACCOUNT_DIR "/.shadow-XXXXXX";
    bool ok=false;
    if (mkdir(path,0700)) goto done;
    if (chown(path,id,1000) || !sync_account_dir(path) || !sync_account_dir("/home")) goto discard;
    if (!append_record(ACCOUNT_DIR "/passwd",passwd,0644,entry)) goto discard;
    if (!append_record(ACCOUNT_DIR "/shadow",shadow,0600,secret)) { unlink(passwd); goto discard; }
    // Publish passwd last. A power loss may leave an orphaned shadow record,
    // never a newly visible account with a missing or empty password.
    if (rename(shadow,ACCOUNT_DIR "/shadow")) { unlink(shadow); unlink(passwd); goto discard; }
    if (!sync_account_dir(ACCOUNT_DIR) || rename(passwd,ACCOUNT_DIR "/passwd")) { unlink(passwd); goto discard; }
    ok=sync_account_dir(ACCOUNT_DIR);
    goto done;
discard:
    rmdir(path);
done:
    explicit_bzero(secret,sizeof secret);
    return ok;
}
