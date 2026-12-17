// ALSA playback effect. The outer plug converts to signed 16-bit audio;
// sysdefault retains the card's normal routing and capture path.
#include <alsa/asoundlib.h>
#include <alsa/pcm_external.h>
#include <sys/file.h>
#include <stdint.h>
typedef struct { snd_pcm_extplug_t ext; int fd; } volume_t;
static snd_pcm_sframes_t transfer(snd_pcm_extplug_t *ext,
    const snd_pcm_channel_area_t *dst,snd_pcm_uframes_t to,
    const snd_pcm_channel_area_t *src,snd_pcm_uframes_t from,snd_pcm_uframes_t frames)
{
    volume_t *vol=ext->private_data;
    unsigned char gain;
    if (pread(vol->fd,&gain,1,0)!=1 || gain>100) gain=100;
    for (unsigned c=0;c<ext->channels;c++) {
        const char *in=(const char *)src[c].addr+(src[c].first+from*src[c].step)/8;
        char *out=(char *)dst[c].addr+(dst[c].first+to*dst[c].step)/8;
        for (snd_pcm_uframes_t n=0;n<frames;n++) {
            int16_t value;
            memcpy(&value,in,sizeof value);
            value=value*gain/100;
            memcpy(out,&value,sizeof value);
            in+=src[c].step/8; out+=dst[c].step/8;
        }
    }
    return frames;
}
static int release(snd_pcm_extplug_t *ext)
{
    volume_t *vol=ext->private_data;
    if (vol->fd>=0) close(vol->fd);
    free(vol); return 0;
}
static const snd_pcm_extplug_callback_t callbacks={.transfer=transfer,.close=release};
SND_PCM_PLUGIN_DEFINE_FUNC(bypasservol)
{
    snd_config_t *slave;
    if (snd_config_search(conf,"slave",&slave)<0 || stream!=SND_PCM_STREAM_PLAYBACK) return -EINVAL;
    volume_t *vol=calloc(1,sizeof *vol);
    if (!vol) return -ENOMEM;
    vol->ext=(snd_pcm_extplug_t){.version=SND_PCM_EXTPLUG_VERSION,.name="App volume",.callback=&callbacks,.private_data=vol};
    vol->fd=open(getenv("BYPASSER_GAIN")?:"/tmp/app-gain",O_RDONLY|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW);
    if (vol->fd>=0) flock(vol->fd,LOCK_SH|LOCK_NB);
    int err=snd_pcm_extplug_create(&vol->ext,name,root,slave,stream,mode);
    if (err<0) { release(&vol->ext); return err; }
    snd_pcm_extplug_set_param(&vol->ext,SND_PCM_EXTPLUG_HW_FORMAT,SND_PCM_FORMAT_S16);
    snd_pcm_extplug_set_slave_param(&vol->ext,SND_PCM_EXTPLUG_HW_FORMAT,SND_PCM_FORMAT_S16);
    *pcmp=vol->ext.pcm;
    return 0;
}
SND_PCM_PLUGIN_SYMBOL(bypasservol)
