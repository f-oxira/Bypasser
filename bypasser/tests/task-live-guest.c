// The VM injects this current source-built static test into an earlier ISO.
#define main desktop_main
#include "../desk.c"
#undef main
#include <assert.h>

int main(void)
{
    assert(getuid()==1000 && !access("/session-lock-test",F_OK) && !access("/live/linux",F_OK));
    struct task_metrics metrics={0};
    assert(task_read_metrics("/proc",&metrics) && metrics.have_mem && !metrics.have_cpu);
    FILE *statfile=fopen("/proc/self/stat","r"); assert(statfile);
    char line[4096]; assert(fgets(line,sizeof line,statfile)); fclose(statfile);
    char *rest=strrchr(line,')'); assert(rest && rest[1]==' '); rest+=2;
    char *fields[20];
    for (int i=0;i<20;i++) fields[i]=strsep(&rest," ");
    unsigned long long start; assert(task_number(fields[19],&start));
    char row[128];
    snprintf(row,sizeof row,"test\t%ld\tRunning\t0%%\t0 MB\t%llu",(long)getpid(),start);
    task_init_processes(row); task_read_processes("/proc",0,false);
    assert(task_processes[0].available && !task_processes[0].have_cpu);
    unsigned long long before=metrics.total;
    sleep(2);
    assert(task_read_metrics("/proc",&metrics) && metrics.have_cpu && metrics.total>before);
    task_read_processes("/proc",metrics.total-before,true);
    assert(task_processes[0].available && task_processes[0].have_cpu);
    assert(metrics.count==2 && metrics.cpus[0]==-1 && metrics.cpus[1]>=0);
    puts("BYPASSER_TASK_LIVE_OK");
    return 0;
}
