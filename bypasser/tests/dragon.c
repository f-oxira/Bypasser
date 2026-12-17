#define main desktop_main
#define DRAGON_TEST_TONE
#include "../desk.c"
#undef main
#include <assert.h>
int main(void)
{
    width=640; height=480; stride=width*4; screen=calloc(height,stride);
    assert(screen && getuid());
    clip_action(FORMAT); clip_action(FORMAT);
    assert(output_mode==2);
    start_capture(true); assert(encoder>0);
    for (int i=0;i<14;i++) {
        rect(0,0,width,height,i%2?0x442299:0x88aa66);
        sample_screen(); assert(recording()); usleep(105000);
    }
    stop_capture();
    fprintf(stderr,"%s\n",clip_status);
    assert(!capturing() && output_mode==1 && !strcmp(clip_status,"MP4 saved in Videos"));
    free(screen);
}
