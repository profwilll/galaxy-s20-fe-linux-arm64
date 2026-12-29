// SPDX-License-Identifier: MIT
// Reach the Samsung download UI from the bring-up ramdisk without Android.
#define _GNU_SOURCE
#include <linux/reboot.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <unistd.h>

int main(void)
{
    struct utsname u;
    char args[8192];
    if (getuid() || uname(&u) || strcmp(u.machine, "aarch64") ||
        !strstr(u.release, "-r8q-debian"))
        return 1;
    FILE *f = fopen("/proc/cmdline", "r");
    if (!f || !fgets(args, sizeof(args), f) || !strchr(args, '\n') ||
        !strstr(args, " r8q.target=G780GXXS3CVJ1 ") ||
        !strstr(args, "androidboot.bootdevice=1d84000.ufshc") ||
        !strstr(args, "androidboot.bootloader=G780GXXS3CVJ1"))
        return 1;
    fclose(f);
    sync();
    syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
            LINUX_REBOOT_CMD_RESTART2, "download");
    return 1;
}
