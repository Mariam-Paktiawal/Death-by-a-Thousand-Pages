#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <sys/time.h>

static long elapsed_us(struct timeval *s, struct timeval *e)
{
    return (e->tv_sec - s->tv_sec) * 1000000L + (e->tv_usec - s->tv_usec);
}

static void bench_fork(int n_forks, const char *label)
{
    struct timeval start, end;
    gettimeofday(&start, NULL);
    for (int i = 0; i < n_forks; i++) {
        pid_t p = fork();
        if (p == 0)
            _exit(0);
        if (p < 0) {
            perror("fork");
            exit(1);
        }
        waitpid(p, NULL, 0);
    }
    gettimeofday(&end, NULL);
    printf("%s,fork,%d,%ld\n", label, n_forks, elapsed_us(&start, &end));
}

static void bench_mmap_munmap(int n_maps, size_t size, const char *tag,
                              const char *label)
{
    void **addrs = calloc(n_maps, sizeof(void *));
    struct timeval start, end;

    gettimeofday(&start, NULL);
    for (int i = 0; i < n_maps; i++) {
        addrs[i] = mmap(NULL, size, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (addrs[i] == MAP_FAILED) {
            perror("mmap");
            exit(1);
        }
    }
    gettimeofday(&end, NULL);
    printf("%s,mmap_%s,%d,%ld\n", label, tag, n_maps, elapsed_us(&start, &end));

    gettimeofday(&start, NULL);
    for (int i = 0; i < n_maps; i++)
        munmap(addrs[i], size);
    gettimeofday(&end, NULL);
    printf("%s,munmap_%s,%d,%ld\n", label, tag, n_maps, elapsed_us(&start, &end));
    free(addrs);
}

static void bench_fork_with_maps(int n_large, size_t large_size, int n_forks,
                                  const char *label)
{
    void **addrs = calloc(n_large, sizeof(void *));
    struct timeval start, end;

    for (int i = 0; i < n_large; i++) {
        addrs[i] = mmap(NULL, large_size, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (addrs[i] == MAP_FAILED) {
            perror("mmap");
            exit(1);
        }
    }

    gettimeofday(&start, NULL);
    for (int i = 0; i < n_forks; i++) {
        pid_t p = fork();
        if (p == 0)
            _exit(0);
        if (p < 0) {
            perror("fork");
            exit(1);
        }
        waitpid(p, NULL, 0);
    }
    gettimeofday(&end, NULL);
    printf("%s,fork_with_%d_large,%d,%ld\n", label, n_large, n_forks,
           elapsed_us(&start, &end));

    for (int i = 0; i < n_large; i++)
        munmap(addrs[i], large_size);
    free(addrs);
}

int main(int argc, char **argv)
{
    const char *label = (argc > 1) ? argv[1] : "test";

    printf("label,op,count,time_us\n");

    /* Baseline: fork with minimal mappings */
    bench_fork(200, label);

    /* mmap/munmap many small regions */
    bench_mmap_munmap(2000, 4096, "4k", label);

    /* mmap/munmap fewer large regions */
    bench_mmap_munmap(20, 10 * 1024 * 1024, "10m", label);

    /* Fork with large mappings present */
    bench_fork_with_maps(10, 10 * 1024 * 1024, 50, label);

    return 0;
}
