#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/time.h>

static long elapsed_us(struct timeval *s, struct timeval *e)
{
    return (e->tv_sec - s->tv_sec) * 1000000L + (e->tv_usec - s->tv_usec);
}

int main(int argc, char **argv)
{
    int n = (argc > 1) ? atoi(argv[1]) : 100;
    struct timeval start, end;

    gettimeofday(&start, NULL);
    for (int i = 0; i < n; i++) {
        pid_t p = fork();
        if (p < 0) {
            perror("fork");
            return 1;
        }
        if (p == 0) {
            execl("/bin/true", "true", NULL);
            _exit(127);
        }
        if (waitpid(p, NULL, 0) < 0) {
            perror("waitpid");
            return 1;
        }
    }
    gettimeofday(&end, NULL);
    printf("fork_exec,%d,%ld\n", n, elapsed_us(&start, &end));
    return 0;
}
