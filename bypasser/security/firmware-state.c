// Early boot: efivarfs values start with four attribute bytes. Read the
// complete flag in one operation; do not seek or depend on shell formatting.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <unistd.h>
#define VARS "/sys/firmware/efi/efivars"
#define GUID "-8be4df61-93ca-11d2-aa0d-00e098032b8c"

static int flag(const char *path, unsigned char expected)
{
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) { perror(path); return 0; }
    unsigned char bytes[6]={0};
    ssize_t n=read(fd,bytes,sizeof bytes);
    if (n<0) perror(path);
    close(fd);
    if (n!=5 || bytes[4]!=expected) {
        fprintf(stderr,"EFI state: %s size=%zd value=%u\n",path,n,bytes[4]);
        return 0;
    }
    return 1;
}

int main(void)
{
    if (mount("efivarfs",VARS,"efivarfs",MS_RDONLY|MS_NOEXEC|MS_NODEV|MS_NOSUID,NULL)) {
        perror("EFI variable mount"); return 1;
    }
    int ok=flag(VARS "/SecureBoot" GUID,1) && flag(VARS "/SetupMode" GUID,0);
    if (umount(VARS)) { perror("EFI variable unmount"); return 1; }
    if (!ok) return 1;
    puts("Bypasser | UEFI Secure Boot confirmed");
    return 0;
}
