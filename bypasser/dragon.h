// Long MP4 recordings: raw frames on a private socket, never a shell command.
#include <sys/wait.h>
#include <signal.h>
#include <sys/time.h>
#ifndef DRAGON_ENCODER
#define DRAGON_ENCODER "/usr/bin/ffmpeg"
#endif
static int output_mode,video_socket=-1,video_file=-1,video_w,video_h;
static pid_t encoder=-1;
static uint32_t *video_pixels;

static bool start_video(int w,int h)
{
    if (!getuid() || access(DRAGON_ENCODER,X_OK)) return false;
    video_w=clamp(w,2,1280)&~1;
    video_h=clamp((int64_t)video_w*h/w,2,1080)&~1;
    char size[32],path[4096];
    snprintf(size,sizeof size,"%dx%d",video_w,video_h);
    if (snprintf(path,sizeof path,"%s/Videos/Dragon-XXXXXX.mp4",getenv("HOME")?:".")>=(int)sizeof path) return false;
    int pair[2];
    if (socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,pair)) return false;
    struct timeval limit={.tv_sec=1};
    if (setsockopt(pair[0],SOL_SOCKET,SO_SNDTIMEO,&limit,sizeof limit)) goto fail;
    video_pixels=malloc((size_t)video_w*video_h*4);
    if (!video_pixels) goto fail;
    video_file=mkostemps(path,4,O_CLOEXEC);
    if (video_file<0) goto fail;
    encoder=fork();
    if (!encoder) {
        if (prctl(PR_SET_PDEATHSIG,SIGTERM) || prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0) ||
            dup2(pair[1],0)<0 || dup2(video_file,1)<0) _exit(1);
        int null=open("/dev/null",O_WRONLY);
        if (null<0 || dup2(null,2)<0) _exit(1);
        close_range(3,~0U,0);
        char *args[56]={"ffmpeg","-nostdin","-loglevel","error","-f","rawvideo","-pix_fmt","bgra",
                       "-s",size,"-framerate","10","-use_wallclock_as_timestamps","1","-i","pipe:0"};
        int i=16;
        if (output_mode==2) {
#ifdef DRAGON_TEST_TONE
            args[i++]="-f"; args[i++]="lavfi"; args[i++]="-i"; args[i++]="sine=frequency=440:duration=3";
#else
            args[i++]="-f"; args[i++]="alsa"; args[i++]="-i"; args[i++]="default";
#endif
            args[i++]="-c:a"; args[i++]="aac"; args[i++]="-shortest";
        }
        char *options[]={"-c:v","libx264","-threads","2","-preset","ultrafast","-pix_fmt","yuv420p",
                         "-g","20","-movflags","+frag_keyframe+empty_moov+default_base_moof","-f","mp4","pipe:1",NULL};
        memcpy(args+i,options,sizeof options);
        execv(DRAGON_ENCODER,args);
        _exit(127);
    }
    if (encoder<0) { close(video_file); video_file=-1; unlink(path); goto fail; }
    close(pair[1]); video_socket=pair[0];
    return true;
fail:
    free(video_pixels); video_pixels=NULL; close(pair[0]); close(pair[1]); return false;
}

static bool video_frame(int x,int y,int w,int h)
{
    struct statvfs space;
    if (fstatvfs(video_file,&space) || space.f_bavail*space.f_frsize<32*1024*1024) return false;
    for (int j=0;j<video_h;j++) {
        int sy=j*h/video_h;
        const uint32_t *row=(uint32_t *)(screen+(y+sy)*stride)+x;
        for (int i=0;i<video_w;i++) {
            int sx=i*w/video_w;
            bool corner=target && (sx<14 || sx>=w-14) && (sy<14 || sy>=h-14);
            video_pixels[j*video_w+i]=corner?0:row[sx];
        }
    }
    const unsigned char *data=(const unsigned char *)video_pixels;
    size_t remaining=(size_t)video_w*video_h*4;
    while (remaining) {
        ssize_t n=send(video_socket,data,remaining,MSG_NOSIGNAL);
        if (n<=0) return false;
        remaining-=n; data+=n;
    }
    return true;
}

static bool finish_video(void)
{
    close(video_socket); video_socket=-1;
    int status=0;
    pid_t result=0;
    for (int i=0;i<150;i++) {
        result=waitpid(encoder,&status,WNOHANG);
        if (result==encoder || (result<0 && errno!=EINTR)) break;
        usleep(20000);
    }
    if (!result || (result<0 && errno==EINTR)) {
        kill(encoder,SIGKILL);
        while (waitpid(encoder,NULL,0)<0 && errno==EINTR) {}
    }
    struct stat st;
    bool ok=result==encoder && WIFEXITED(status) && !WEXITSTATUS(status) &&
            !fstat(video_file,&st) && st.st_size>1024 && !fsync(video_file);
    close(video_file); video_file=-1; encoder=-1;
    explicit_bzero(video_pixels,(size_t)video_w*video_h*4);
    free(video_pixels); video_pixels=NULL;
    return ok;
}
