#include <linux/input.h>
// Ignore releases, keyboard auto-repeat, power holds and lid opening.
static char hotkey(const struct input_event *e)
{
    if (e->type==EV_KEY && e->code>=BTN_SIDE && e->code<=BTN_TASK && (e->value==0 || e->value==1))
        return (char)(0x80 | (e->value<<3) | (e->code-BTN_LEFT));
    if (e->value!=1) return 0;
    if (e->type==EV_SW && e->code==SW_LID) return 'L';
    if (e->type!=EV_KEY) return 0;
    switch (e->code) {
    case KEY_LEFTMETA: case KEY_RIGHTMETA: case KEY_SEARCH: return 'S';
    case KEY_POWER: return 'P';
    default: return 0;
    }
}
