// Exercise the actual transfer callback without requiring a sound card.
#include "../volume.c"
int main(void)
{
    FILE *f=tmpfile(); assert(f);
    volume_t vol={.fd=fileno(f)};
    vol.ext.private_data=&vol; vol.ext.channels=2;
    int16_t samples[]={0,0,-32768,32767,100,-100},output[4]={0};
    snd_pcm_channel_area_t src[]={{samples,0,32},{samples,16,32}};
    snd_pcm_channel_area_t dst[]={{output,0,32},{output,16,32}};
    for (unsigned char gain=0;gain<=100;gain+=25) {
        assert(pwrite(vol.fd,&gain,1,0)==1);
        assert(transfer(&vol.ext,dst,0,src,1,2)==2);
        for (int i=0;i<4;i++) assert(output[i]==samples[i+2]*gain/100);
    }
    fclose(f);
}
