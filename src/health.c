// SPDX-License-Identifier: MIT
// A single, dependency-free observation. Missing or unreadable sensors stay null.
#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <dirent.h>
#include <limits.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#define MISSING LONG_MIN

static long read_number(const char *path) {
    FILE *fp = fopen(path, "r");
    if (!fp) return MISSING;
    long value;
    if (fscanf(fp, "%ld", &value) != 1) value = MISSING;
    fclose(fp);
    return value;
}

static void metric(const char *name, long value) {
    printf(",\"%s\":", name);
    if (value == MISSING) printf("null");
    else printf("%ld", value);
}

static void memory(void) {
    FILE *fp = fopen("/proc/meminfo", "r");
    long total = MISSING, available = MISSING;
    if (fp) {
        char line[256];
        while (fgets(line, sizeof(line), fp)) {
            if (sscanf(line, "MemTotal: %ld kB", &total) == 1) continue;
            if (sscanf(line, "MemAvailable: %ld kB", &available) == 1) break;
        }
        fclose(fp);
    }
    metric("mem_total_kib", total);
    metric("mem_available_kib", available);
}

static long max_temperature(void) {
    DIR *dir = opendir("/sys/class/thermal");
    if (!dir) return MISSING;
    long max = MISSING;
    struct dirent *item;
    while ((item = readdir(dir))) {
        if (strncmp(item->d_name, "thermal_zone", 12)) continue;
        char path[320], kind[80] = "";
        snprintf(path, sizeof(path), "/sys/class/thermal/%s/type", item->d_name);
        FILE *fp = fopen(path, "r");
        if (!fp) continue;
        if (!fgets(kind, sizeof(kind), fp)) kind[0] = 0;
        fclose(fp);
        if (strncmp(kind, "cpu", 3) && strncmp(kind, "tsens", 5)
            && strncmp(kind, "soc", 3)) continue;
        snprintf(path, sizeof(path), "/sys/class/thermal/%s/temp", item->d_name);
        long temp = read_number(path);
        if (temp > max && temp >= -40000 && temp <= 150000) max = temp;
    }
    closedir(dir);
    return max;
}

static int memory_check(void) {
    const size_t bytes = 4 * 1024 * 1024;
    const size_t count = bytes / sizeof(uint32_t);
    struct timespec start, end;
    if (clock_gettime(CLOCK_MONOTONIC, &start)) return 1;
    volatile uint32_t *array = malloc(bytes);
    if (!array) return 1;
    for (size_t n = 0; n < count; n++) array[n] = (uint32_t)n ^ 0xa55aa55aU;
    int failed = 0;
    for (size_t n = 0; n < count; n++) {
        if (array[n] != ((uint32_t)n ^ 0xa55aa55aU)) { failed = 1; break; }
    }
    free((void *)array);
    if (failed || clock_gettime(CLOCK_MONOTONIC, &end)) return 1;
    metric("verified_bytes", bytes);
    metric("elapsed_us", (end.tv_sec - start.tv_sec) * 1000000L
                         + (end.tv_nsec - start.tv_nsec) / 1000L);
    return 0;
}

int main(int argc, char **argv) {
    if (argc > 2 || (argc == 2 && strcmp(argv[1], "--check"))) return 2;
    struct utsname info;
    if (uname(&info) != 0) return 1;
    const char *arch = !strcmp(info.machine, "aarch64") ? "aarch64" :
                       !strcmp(info.machine, "x86_64") ? "x86_64" : "other";
    printf("{\"arch\":\"%s\",\"epoch_s\":%ld", arch, (long)time(NULL));
    metric("uptime_s", read_number("/proc/uptime"));
    metric("online_cpus", sysconf(_SC_NPROCESSORS_ONLN));
    memory();
    double load[1];
    metric("load1_milli", getloadavg(load, 1) == 1 ? (long)(1000 * load[0]) : MISSING);
    metric("soc_max_milli_c", max_temperature());
    metric("battery_deci_c", read_number("/sys/class/power_supply/battery/temp"));
    metric("battery_pct", read_number("/sys/class/power_supply/battery/capacity"));
    metric("battery_uv", read_number("/sys/class/power_supply/battery/voltage_now"));
    metric("usb_online", read_number("/sys/class/power_supply/usb/online"));
    if (argc == 2 && memory_check()) return 1;
    puts("}");
    return ferror(stdout) != 0;
}
