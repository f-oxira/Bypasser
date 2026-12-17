// Each preview file is published by atomic rename in a private directory.
static void studio_panel(void)
{
    bool camera=!strcmp(dialog[1],"Camera"),recording=!strcmp(dialog[2],"Recording");
    int w=width>736?704:width-32,h=(w-32)*9/16;
    if (h>height-160) h=height-160;
    int x=(width-w)/2,y=(height-h-136)/2,top=y+60;
    card(x,y,w,h+136,true);
    label(x+16,y+10,dialog[1],2);
    ink(x+w-114,y+20,dialog[2],1,recording?0xff8491:0x8edab9);
    rect(x+16,top,w-32,h,0x0b0c10);
    int fd=open(dialog[3],O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if (fd>=0 && camera) {
        FILE *src=fdopen(fd,"rb");
        if (src) {
            int iw,ih,n;
            if (stbi_info_from_file(src,&iw,&ih,&n) && iw==640 && ih==360) {
                unsigned char *pixels=stbi_load_from_file(src,&iw,&ih,&n,3);
                if (pixels) {
                    int dw=h*16/9;
                    for (int j=0;j<h;j++) {
                        uint32_t *dst=(uint32_t *)(screen+(top+j)*stride)+x+(w-dw)/2;
                        for (int i=0;i<dw;i++) {
                            const unsigned char *rgb=pixels+3*((j*ih/h)*iw+i*iw/dw);
                            dst[i]=(rgb[0]<<16)|(rgb[1]<<8)|rgb[2];
                        }
                    }
                    stbi_image_free(pixels);
                }
            }
            fclose(src);
        } else close(fd);
    } else if (fd>=0) {
        int16_t samples[1600];
        if (read(fd,samples,sizeof samples)==sizeof samples) for (int i=0;i<100;i++) {
            int peak=0;
            for (int j=0;j<16;j++) if (abs(samples[16*i+j])>peak) peak=abs(samples[16*i+j]);
            int size=2+peak*(h-12)/32768;
            rect(x+18+i*(w-36)/100,top+(h-size)/2,3,size,recording?0xff718d:0x7dcfff);
        }
        close(fd);
    }
    int t=top+h+18;
    software_button(x+16,t,96,27,"Discard",false);
    software_button(x+w-258,t,114,'p',recording?"Pause":!strcmp(dialog[2],"Paused")?"Resume":"Record",true);
    if (strcmp(dialog[2],"Preview")) software_button(x+w-136,t,120,'s',"Stop & save",false);
}
