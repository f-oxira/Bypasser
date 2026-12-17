// Only printable ASCII and LF can enter Quill's fixed glyph atlas. Never
// interpret the transferred data as key presses, a command, or a file name.
#include <stdbool.h>
#include <sys/socket.h>
#include <stddef.h>
#define TRANSFER_LIMIT 32768
static bool transferable(const char *text,size_t size)
{
    if (!size || size>=TRANSFER_LIMIT) return false;
    for (size_t i=0;i<size;i++)
        if (text[i]!='\n' && (text[i]<32 || text[i]>126)) return false;
    return true;
}

static ssize_t receive_text(int fd,char *text)
{
    ssize_t n=recv(fd,text,TRANSFER_LIMIT,MSG_DONTWAIT|MSG_TRUNC);
    return n>0 && transferable(text,n)?n:0;
}
