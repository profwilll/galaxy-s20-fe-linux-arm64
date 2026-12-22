# Kernel and board evidence for SM-G780G/DS

Source review on 2026-12-22. **Build upstream Linux first. Keep handset boot experimental.** The strongest support for this exact LTE model comes from LineageOS. Its Samsung kernel is a useful hardware reference and a possible compatibility fallback. The native ports below leave critical questions about charging, USB recovery and hangs.

## Identify the board before selecting a boot path

[LineageOS variant 1][variant] and its [pinned model record][variant-data]
list SM-G780G and SM-G780G/DS. The record specifies Android 13 firmware. Its [variant table][models] maps SM-G780G to `r8qxx` and SM-G781B to `r8qxxx`. Both report `r8q`. [The selector][selector] reads `ro.boot.em.model`. Match the model, bootloader prefix, product, SoC and physical label. Check the board revision against the [Samsung overlays][overlays] before reusing wiring. A dual-SIM property alone cannot establish the retail suffix.

[LineageOS installation][install] requires **stock Android 13**. The [device requirement][min] and [OTA assertion][ota] invoke a [check of the fourth character from the end][check] of `ro.boot.bootloader` against `E`. A suffix of `CVJ1` yields `C` and fails. This check applies to the reviewed LineageOS build. Samsung rollback enforcement and native Linux firmware compatibility require separate verification.

## Native Linux

- The [initial upstream change][first] mentions 4G and 5G but lists inconsistent model numbers. It reports framebuffer and ramoops support. [A later change][common-change] adds UFS, USB and keys. Include the [reserved GPIO correction][gpio-fix] when selecting a kernel.
- In Linux 6.18.70 the [board DTS][board] declares `samsung,r8q`, enables three DSPs and names their firmware. [The common DTSI][common] enables UFS and USB 2.0 peripheral mode. [PCIe0][pcie] remains disabled. No QCA6390 power sequence or MAX77705 charger is described there. For a headless build, evaluate disabling unused remote processors before sourcing DSP firmware.
- The [Nura / postmarketOS SM8250 package][nura-pkg] uses a 7.3.0 fork. Its [board DTS][nura-dts] and [Samsung DTSI][nura-common] match the Linux 6.18.70 files byte for byte. The underlying `sm8250.dtsi` differs. Its [device page][nura] covers SM-G781B, reports partial battery support and leaves Wi-Fi untested.
- The [ARM64 defconfig][defconfig] selects modules for Qualcomm UFS, QMP PHY, USB configfs and ramoops. Include the dependency chain in early userspace or build it in. Check the resolved configuration. Building [the DTB][dtb] leaves physical compatibility untested.

## Board driver experiment

The [SM8250 CPU nodes](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L95-L113)
reference the EPSS L3 interconnect. The [CPU frequency driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/cpufreq/qcom-cpufreq-hw.c#L655-L669)
checks for interconnect paths during probe, so missing providers can affect
the CPU frequency and thermal controls. The separate [board fragment](../../kernel/board-lab.config)
adds the [L3 provider](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/interconnect/qcom/osm-l3.c) and the CPU and
LLCC [bandwidth monitors](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/soc/qcom/icc-bwmon.c).
The [three SMP2P links](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L874-L950)
and [AOSS](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L5083-L5094)
use IPCC mailboxes. Compile the IPC drivers while keeping the three DSPs off.
Bandwidth voting and mailbox operations require hardware testing.

The [PM8150 description](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/pm8150.dtsi#L119-L128)
uses the PM8941 RTC binding. Build the [PM8xxx driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/rtc/rtc-pm8xxx.c#L622-L643),
leave `allow-set-time` absent and disable [periodic kernel writeback](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/rtc/Kconfig#L74-L81).
Probe itself can enable the RTC. These precautions cannot make a physical
boot read-only or establish the clock offset. Validate wall time and network
time synchronization before relying on TLS or unattended timers. No
charging, PCIe, hardware Wi-Fi or bootloader change is part of this experiment.

## CPU idle and hardware watchdog comparison

For an offline comparison, run the following after the normal kernel
build. Reuse completed inputs if present. The [check](../../tests/idle.sh)
runs on a Linux workstation using fdtget. It never requests a power
transition, opens a watchdog or communicates with a phone.

```sh
make board-kernel
make downstream-history
make board-idle
```

All four merged downstream DTBs and the headless DTB describe eight
CPUs with PSCI 1.0 via SMC. The check follows numeric phandles from
each CPU to its corresponding idle state through the upstream power
domains. In the downstream trees it checks the CPU membership of each
low-power group. Numeric phandles are only meaningful within one file.
The [upstream states](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L339-L373)
and [downstream parameters](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/vendor/qcom/kona-pm.dtsi#L1-L99)
give the following values. All three timings are in microseconds.

| Scope | Linux entry / exit / minimum residency | Downstream entry / exit / minimum residency | Linux PSCI parameter |
| --- | --- | --- | --- |
| CPUs 0–3, rail collapse | 360 / 531 / 3934 | 360 / 531 / 3934 | `0x40000004` |
| CPUs 4–7, rail collapse | 702 / 1061 / 4488 | 702 / 1061 / 4488 | `0x40000004` |
| Shared cluster, LLCC off | 3264 / 6562 / 9987 | 3263 / 6562 / 9987 | `0x4100c244` |

The [LineageOS code](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/cpuidle/lpm-levels.c#L1342-L1411)
combines the CPU state with a reset bit and conditionally with an affinity
level and cluster state. For the synchronized, non-default cluster case
shown here, `(0xc24 << 4) + 4 + (1 << 30) + (1 << 24)` gives
`0x4100c244`. Without the cluster contribution the two CPU groups use
`(1 << 30) + 4`. The near match in metadata cannot explain a reported
stall, establish how the shipped firmware configures the platform or
predict wake-up reliability. These values describe policy. Measuring latency requires hardware.

### Idle policy also depends on userspace

The [LineageOS boot configuration](https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/BoardConfigCommon.mk#L59-L74)
includes `lpm_levels.sleep_disabled=1` and `console=null`. Its Qualcomm
[low-power driver](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/cpuidle/lpm-levels.c#L670-L690)
checks this setting for non-isolated CPUs when
[choosing a state](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/cpuidle/lpm-levels.c#L712-L737).
The device build [includes](https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/common.mk#L43-L76) a
[post-boot service](https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/init/init.qcom.rc#L608-L629).
The [Kona branch](https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/init/init.qcom.post_boot.sh#L5523-L5530)
of its script [tries to clear that setting](https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/init/init.qcom.post_boot.sh#L5681-L5689).
The sources document intent only. They cannot establish which states
the test phone actually entered under the original Samsung OS.

A Debian root with a downstream kernel would need an explicit review of
these early and late policy changes. The [upstream driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/cpuidle/cpuidle-psci.c)
uses a different interface. Do not pass Android's command line or run
its tuning script in the server. In particular, losing early console
output would undermine the first bring-up test.

### A watchdog driver can change hardware during probe

The [Linux node](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L6112-L6117)
and [Qualcomm downstream node](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/vendor/qcom/kona.dtsi#L676-L686)
share a 4 KiB window at `0x17c10000`. Linux lists SPI 0, rising edge.
Both downstream sources list SPIs 0 and 1, high level, with
`qcom,bark-time=11000` and `qcom,pet-time=9360`.
See the [interrupt flags](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/include/dt-bindings/interrupt-controller/irq.h#L10-L18).
Do not port interrupt or timing properties between these drivers.

The board build includes `QCOM_WDT` via the
[compatible fallback](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/watchdog/qcom-wdt.c#L330-L337).
When the bootloader leaves the timer running, [driver probe](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/watchdog/qcom-wdt.c#L276-L300)
can reprogram it before any init script runs. The build selects
`WATCHDOG_HANDLE_BOOT_ENABLED=y` and `WATCHDOG_OPEN_TIMEOUT=0`.
In this [core configuration](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/watchdog/Kconfig#L50-L69),
the deadline for opening the inherited watchdog is unbounded by default.
A [worker](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/watchdog/watchdog_dev.c#L65-L98)
can feed a running timer before a userspace owner takes over.
A stopped application may therefore leave a responsive kernel and a
ticking watchdog. Keep hardware reset policy separate from the
[service supervisor](../lab.md#recover-a-stalled-agent-and-bound-repeated-failures).

Before any hardware trial check firmware handoff, reset causes, thermal
and charging protection across reset and a way out of a reboot loop.
Record repeated command completions and progress across active and idle
periods. Never use a successful ping as the sole health signal.

## What to reuse from the 5G port

[sitsirK/r8q-arch][prereqs] specifies **SM-G781x**. Its [installation][arch-install] replaces BOOT with Mu-Silicium, uses `cache` as the EFI system partition and erases `userdata`. Even the SD installer assumes custom UEFI. [Upstream Mu][mu-status] marks r8q inactive and Linux boot unsupported. The [fork][mu-fork] enables DT embedding. Its [binary dependencies][mu-binaries] need separate provenance and redistribution review.

| Area | Evidence and next validation |
| --- | --- |
| Wi-Fi | [Samsung's downstream board][down-wlan] and the [5G port][arch-wlan] agree on WLAN and BT enable GPIOs 90 and 76. Downstream caps PCIe0 at Gen2. Confirm rails and board data on this revision. Test [ath11k][ath] with the [PCIe, MHI and QRTR dependencies][wifi-service] and the [QCA6390 firmware set][firmware] (`amss.bin`, `m3.bin`, `board-2.bin`). |
| Power | [Downstream battery data][battery] identifies MAX77705, PCA9468 and distinct battery, USB and charger temperature channels. The [5G service][battery-service] depends on I²C setup in the touch service and writes charging parameters. Isolate bus setup, verify chip revisions and validate thermal protection before sustained load. Keep the reference current settings out of the server profile. |
| Hangs | [The port reports][hangs] CPU stalls even with deep idle disabled and resets on suspend. Check SSH command execution and a userspace heartbeat alongside ICMP during idle and load. |
| Crash evidence | [Downstream][ram] and [upstream][common] reserve 1 MiB for ramoops at `0x9fa00000` with different record sizes. [The UEFI fork][map] labels the enclosing range ABOOT FV. Verify [retention across warm reset][ramoops] before relying on logs. The [ATD UART][uart] entry establishes neither an accessible connector nor a console. |

See [the reproducible downstream comparison](lineage-dt.md) for the two
merged EUR references, verified bus paths, outstanding warnings and the
limits of the MAX77705 implementation already present in mainline.

## Downstream fallback and reuse

[LineageOS board settings][device] plus [common settings][common-board] select `vendor/kona-perf_defconfig`, `vendor/samsung/kona-sec-common.config` and [`vendor/samsung/r8q.config`][config]. They describe Android boot header v2, a DTB in boot and separate DTBO. Check the original image before packaging. The [4.19.325 kernel][kernel] has [Samsung charging support][charging] and a vendor WLAN stack. Verify dependencies on [Android firmware and daemons][android-fw]. [systemd v257][sd257] warns about kernels below 5.4 and [v258][sd258] requires at least 5.4.

Preserve per-file terms. The [r8q-arch repository license][license] is GPLv3. Its [board DTS][arch-wlan] declares GPL-2.0-only. The LineageOS board makefiles carry Apache-2.0 headers. Track patches individually and keep firmware and device-specific data outside source control. The [Samsung source portal][samsung] returned HTTP 403 during this review. A source archive matching the stock build remains unverified.

The [older AUCB comparison](lineage-dt.md#compare-a-historical-419113-source-tree)
shows why a matching 4.19.113 release and a matching subset of configuration
flags are insufficient. The two downstream trees disagree on fixed
reservations and WLAN memory requirements. Do not transfer their memory
maps to the upstream tree.

[variant]: https://wiki.lineageos.org/devices/r8q/variant1/
[variant-data]: https://github.com/LineageOS/lineage_wiki/blob/e3b096394e48312cc297a5635c23c72631affac4/_data/devices/r8q_variant1.yml
[install]: https://wiki.lineageos.org/devices/r8q/install/variant1/
[models]: https://github.com/LineageOS/android_device_samsung_r8q/blob/7ef03ed1197a932ecb0c11924ceae2766552d137/libinit/libinit_samsung_r8q.cpp
[selector]: https://github.com/LineageOS/android_device_samsung_r8q/blob/7ef03ed1197a932ecb0c11924ceae2766552d137/libinit/libinit_variant.cpp
[overlays]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/Makefile
[min]: https://github.com/LineageOS/android_device_samsung_r8q/blob/7ef03ed1197a932ecb0c11924ceae2766552d137/android-info-extra.txt
[ota]: https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/releasetools.py#L37-L43
[check]: https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/recovery/recovery_updater.cpp#L22-L47
[first]: https://github.com/torvalds/linux/commit/6657fe9e9f23b1c61d0bcc14a3af732f92fdc19b
[common-change]: https://github.com/torvalds/linux/commit/194c7636faf8bab8deea3800e168b23319a9c198
[gpio-fix]: https://github.com/torvalds/linux/commit/42e56b53a1919dbbd78e140a9f8223f8136ac360
[board]: https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250-samsung-r8q.dts
[common]: https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250-samsung-common.dtsi
[pcie]: https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L2131-L2212
[nura-pkg]: https://gitlab.nura.eco/nura/pmaports/-/blob/4bf0ad88b7732a09f23a25135e56da23ca39eb6c/device/testing/linux-postmarketos-qcom-sm8250/APKBUILD
[nura-dts]: https://gitlab.nura.eco/soc/qualcomm-sm8250/linux/-/blob/b483ab5235518cada49a23867023f47ded7aae94/arch/arm64/boot/dts/qcom/sm8250-samsung-r8q.dts
[nura-common]: https://gitlab.nura.eco/soc/qualcomm-sm8250/linux/-/blob/b483ab5235518cada49a23867023f47ded7aae94/arch/arm64/boot/dts/qcom/sm8250-samsung-common.dtsi
[nura]: https://wiki.nura.eco/wiki/Samsung_Galaxy_S20_FE_5G_(samsung-r8q)
[defconfig]: https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/configs/defconfig
[dtb]: https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/Makefile#L284
[prereqs]: https://github.com/sitsirK/r8q-arch/blob/a9fc9b6a6e9633e52fb20c6bbac5e98c8f9d214f/PREREQUISITES.md
[arch-install]: https://github.com/sitsirK/r8q-arch/blob/a9fc9b6a6e9633e52fb20c6bbac5e98c8f9d214f/INSTALLATION.md
[mu-status]: https://github.com/Project-Silicium/Mu-Silicium/blob/96d84defd36bc14748b9d5655cdb9aa9ac7e8035/Status.md?plain=1#L3212-L3235
[mu-fork]: https://github.com/sitsirK/Mu-Silicium/blob/142ef5d2f71e175ab9fee43d8e606f5cce56e789/Platforms/Samsung/r8qPkg/r8q.fdf#L98-L103
[mu-binaries]: https://github.com/sitsirK/Mu-Silicium/blob/142ef5d2f71e175ab9fee43d8e606f5cce56e789/.gitmodules
[down-wlan]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-r00.dtsi#L85-L99
[arch-wlan]: https://github.com/sitsirK/r8q-arch/blob/a9fc9b6a6e9633e52fb20c6bbac5e98c8f9d214f/dts/sm8250-samsung-r8q.dts#L301-L351
[ath]: https://wireless.docs.kernel.org/en/latest/en/users/drivers/ath11k.html
[wifi-service]: https://github.com/sitsirK/r8q-arch/blob/a9fc9b6a6e9633e52fb20c6bbac5e98c8f9d214f/rootfs/etc/systemd/system/r8q-wifi.service
[firmware]: https://kernel.googlesource.com/pub/scm/linux/kernel/git/firmware/linux-firmware.git/+/refs/tags/20250211/WHENCE
[battery]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/drivers/battery-data-r8q-common.dtsi#L103-L180
[battery-service]: https://github.com/sitsirK/r8q-arch/blob/a9fc9b6a6e9633e52fb20c6bbac5e98c8f9d214f/rootfs/etc/systemd/system/r8q-battery.service
[hangs]: https://github.com/sitsirK/r8q-arch/blob/a9fc9b6a6e9633e52fb20c6bbac5e98c8f9d214f/INSTALLATION.md?plain=1#L383-L465
[ram]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/common/kona-sec-memory-common.dtsi#L32-L39
[map]: https://github.com/sitsirK/Mu-Silicium/blob/142ef5d2f71e175ab9fee43d8e606f5cce56e789/Platforms/Samsung/r8qPkg/Library/MemoryMapLib/MemoryMapLib.c#L19-L22
[ramoops]: https://docs.kernel.org/admin-guide/ramoops.html
[uart]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/common/kona-sec-uart-common.dtsi#L13-L33
[device]: https://github.com/LineageOS/android_device_samsung_r8q/blob/7ef03ed1197a932ecb0c11924ceae2766552d137/BoardConfig.mk
[common-board]: https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/BoardConfigCommon.mk#L52-L79
[config]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/configs/vendor/samsung/r8q.config
[kernel]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/Makefile#L1-L5
[charging]: https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/configs/vendor/samsung/kona-sec-common.config
[android-fw]: https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/proprietary-files.txt#L650-L660
[sd257]: https://github.com/systemd/systemd/blob/v257/README#L45-L53
[sd258]: https://github.com/systemd/systemd/blob/v258/README#L51-L56
[license]: https://github.com/sitsirK/r8q-arch/blob/a9fc9b6a6e9633e52fb20c6bbac5e98c8f9d214f/LICENSE
[samsung]: https://opensource.samsung.com/uploadSearch?searchValue=SM-G780G
