// Decode only on explicit import. Keep bounded, screen-ready RGB copies in HOME.
#define STBI_ONLY_BMP
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#define STBI_NO_HDR
#define STBI_NO_LINEAR
#define STBI_MAX_DIMENSIONS 8192
#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"
struct picture { int w,h; uint32_t *pixels; };
static struct picture photos[2];
static bool custom[2];
static const char *photo_names[]={".bypasser-wallpaper",".bypasser-avatar"};

static void blit_photo(struct picture p,int x,int y,int w,int h,bool circle)
{
    // Centre crop to fill, without changing the source aspect ratio.
    int sw=p.w,sh=p.h;
    if (sw*h>sh*w) sw=sh*w/h; else sh=sw*h/w;
    for (int j=0;j<h;j++) {
        uint32_t *dst=(uint32_t *)(screen+(y+j)*stride)+x;
        const uint32_t *src=p.pixels+((p.h-sh)/2+j*sh/h)*p.w+(p.w-sw)/2;
        for (int i=0;i<w;i++) {
            int dx=2*i+1-w,dy=2*j+1-h;
            if (!circle || dx*dx+dy*dy<=w*w) dst[i]=src[i*sw/w];
        }
    }
}

static bool picture_file(int id,const char *source)
{
    int dir=open(getenv("HOME")?:".",O_RDONLY|O_DIRECTORY);
    if (dir<0) return false;
    int fd=source?open(source,O_RDONLY|O_NONBLOCK|O_NOFOLLOW):
        openat(dir,photo_names[id],O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
    struct stat st;
    struct picture p={0};
    bool ok=false;
    if (fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size>(source?24:32)*1024*1024) goto done;
    FILE *f=fdopen(fd,"rb");
    if (!f) goto done;
    fd=-1;
    if (source) {
        int w,h,c;
        if (stbi_info_from_file(f,&w,&h,&c) && w>0 && h>0 && w<=8192 && h<=8192 && w*h<=16000000) {
            unsigned char *rgb=stbi_load_from_file(f,&w,&h,&c,3);
            if (rgb) {
                int limit=id?256:2560, longest=w>h?w:h;
                p.w=longest>limit?1+(w-1)*limit/longest:w;
                p.h=longest>limit?1+(h-1)*limit/longest:h;
                p.pixels=malloc(p.w*p.h*4);
                if (p.pixels) for (int j=0;j<p.h;j++) for (int i=0;i<p.w;i++) {
                    unsigned char *s=rgb+3*((j*h/p.h)*w+i*w/p.w);
                    p.pixels[j*p.w+i]=(s[0]<<16)|(s[1]<<8)|s[2];
                }
                stbi_image_free(rgb);
            }
        }
    } else {
        int size[2],limit=id?256:2560;
        if (fread(size,sizeof size,1,f)==1 && size[0]>0 && size[1]>0 && size[0]<=limit && size[1]<=limit) {
            p.w=size[0]; p.h=size[1]; p.pixels=malloc(p.w*p.h*4);
            ok=p.pixels && fread(p.pixels,p.w*p.h*4,1,f)==1;
        }
    }
    fclose(f);
    if (source && p.pixels) {
        const char *tmp=".bypasser-import.tmp";
        fd=openat(dir,tmp,O_WRONLY|O_CREAT|O_EXCL,0600);
        if (fd<0) goto done;
        int size[]={p.w,p.h},bytes=p.w*p.h*4;
        ok=write(fd,size,sizeof size)==sizeof size && write(fd,p.pixels,bytes)==bytes && !fsync(fd);
        if (close(fd)) ok=false;
        fd=-1;
        if (!ok || renameat(dir,tmp,dir,photo_names[id])) { unlinkat(dir,tmp,0); ok=false; }
    }
done:
    if (fd>=0) close(fd);
    close(dir);
    if (!ok) { free(p.pixels); return false; }
    free(photos[id].pixels); photos[id]=p; custom[id]=true;
    return true;
}
