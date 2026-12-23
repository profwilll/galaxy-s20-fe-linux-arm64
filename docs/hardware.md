# SM-G780G/DS hardware record

First collected immediately before [the first probe commit](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/6c6dcdc)
on 2026-12-22. The owner confirmed the **SM-G780G/DS** label for this unit.
Android exposes `SM-G780G` without a retail suffix. Two slots and dual
standby are consistent with the physical designation. Verify the label
independently for every additional unit.

## Repeat the read-only probe

Use a recent Android SDK Platform Tools release, a local ADB server and one
authorized USB handset. Keep local reports private.

```sh
umask 077
mkdir -p .local/device
python3 tools/phone.py probe > .local/device/report.json
```

The tool pins an ADB transport, queries selected properties, reads block names
and sizes, filters Wi-Fi status on-device and reports selected kernel options.
Exit 0 indicates a candidate, 1 a transport failure and 2 conflicting or missing
identity data. Check `model_mismatches` and all null fields. Absent read access
does not imply absent hardware. This command never changes device settings.
An identity match cannot authorize a write.

| Subsystem | Stock Android reading |
| --- | --- |
| Board | SM-G780G across product, vendor and boot properties, `r8qxx`, `r8q`, `kona`, SM8250, SoC ID 356 revision 2.1 |
| Selection | `ro.boot.revision=6`, DTB index 0, DTBO index 3. The DT board ID could not be read as shell. Overlay index and board revision are different quantities. |
| CPU | AArch64, CPUs 0–7. Frequency policies 0, 4 and 7 report maxima 1804800, 2419200 and 2841600 kHz. |
| Memory | 7,806,028 KiB visible RAM and 4,194,300 KiB swap |
| OS | Android 12 API 31, patch 2022-10-01, Linux 4.19.113-24784831, enforcing SELinux, ZTO, PDA and bootloader G780GXXS3CVJ1 |
| Protection | Bootloader locked, verified boot green, verity enforcing, OEM unlock allowed 0, reported warranty bit 0. KG/RMM properties unavailable. |
| Network | Associated under stock Android. `cnss_pci` driver and QCA6390 firmware directory present. No SSID, addresses or firmware contents collected by the probe. |
| Power | `max77705-charger` and `max77705-fuelgauge` sysfs entries, USB power. At one observation 30.0 °C battery temperature and 100% charge. |
| Debug | Stock DT exposes a `ramoops@9FA00000` node. Shell cannot list pstore or read protected DT properties. No UART or retained crash log verified. |

## Read the idle policy on a future stock probe

The optional `idle` object in the same private report comes from
[fixed sysfs reads](../src/idle). The original Galaxy measurements
predate these fields. Run the probe from a complete checkout so the
helper is present. It sends no settings or files to the device.

* `idle.sleep_disabled` is the vendor low-power module's boolean value
  at sampling time. The name refers to a specific
  [downstream policy switch](research/kernel.md#idle-policy-also-depends-on-userspace).
  A missing or unreadable attribute yields `null`.
* `idle.cpus` covers readable states 0 through 3 on CPUs 0 through 7.
  Unreadable attributes are null, completely empty rows are omitted
  and absent CPUs or states remain unknown. Indices identify directories.
  Avoid mapping a number to a power mode without checking that driver.
* [CPUIdle statistics](https://docs.kernel.org/admin-guide/pm/cpuidle.html)
  include the usage count, cumulative time reported by the kernel,
  advertised exit latency, target residency and the per-state disable
  flag. The three time values use microseconds. Counters are read
  sequentially. Compare snapshots only within a known uninterrupted
  boot and treat resets or missing records as inconclusive. A kernel
  request does not prove that firmware reached a particular rail state.

The shell filter and report parser passed missing-file, nonnumeric,
out-of-range and fake ADB tests. A separate Linux workstation run read
16 rows for four logical CPUs. This verifies the reader on Linux.
Samsung SELinux access, actual idle policy, power use and wake behavior
on the SM-G780G/DS still require measurement.

## Storage

UFS controller `1d84000.ufshc`, file-based encryption, F2FS on `/data`.
The kernel's `/proc/partitions` and the by-name links yielded these examples
twice. They document **one** layout. Never use these paths as write targets.
Reported sizes are KiB. The main LUN reports 249,835,520 KiB, consistent
with the 256 GB class. Other LUNs were visible.

| Name | Observed node | KiB |
| --- | --- | ---: |
| xbl | sdb1 | 4096 |
| abl | sdd8 | 4096 |
| dtbo | sda22 | 10240 |
| boot | sda23 | 65536 |
| recovery | sda24 | 80756 |
| vbmeta_samsung | sda27 | 64 |
| metadata | sda28 | 32768 |
| super | sda29 | 10051584 |
| cache | sda32 | 614400 |
| userdata | sda36 | 237370348 |
| vbmeta | sdd25 | 64 |

`lpdump` showed system, vendor, product and odm inside dynamic partitions.
Two logical metadata slots do not establish A/B boot support. The names
`boot` and `recovery` were unsuffixed and no slot suffix was reported.
Do not treat cache as an available ESP or userdata as an empty disk.

Two reported units had the same capacity of 8,192 KiB. The
[UFS checks](research/ufs.md) cover controller and regulator wiring,
Linux enumeration on synthetic media and the limits of a comparison
based on selected partition sizes. No native UFS capture exists for
this handset.

## Implications

Stock IKCONFIG shows UFS, F2FS, ext4, TUN, USB NCM, namespaces, seccomp and
ramoops built in. DEVTMPFS, CGROUP_PIDS, USER_NS and VETH are disabled. Android
also restricts `/dev/tun`. A Linux server would need its own init, permissions
and resource controls even if a vendor kernel were retained. See the
[kernel evidence](research/kernel.md) and [recovery gate](recovery.md).

### Stock board and charging configuration

A third USB probe reproduced the partition map. The stock configuration
selects `MACH_R8Q_EUR_OPEN`, with the USA, Korea and China options
disabled. This is a board build family. The phone's sales code still reads
`ZTO`. The board revision is 6, the DTB index 0 and the DTBO index 3.
The [downstream Makefile](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/Makefile#L15-L27)
lists multiple EUR overlays. The [r06 source](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-eur-overlay-r06.dts#L13-L20)
declares board ID `<8 6>`. The [r03 source](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-eur-overlay-r03.dts#L13-L20)
declares `<8 3>`. An index is meaningful only within its particular image.
Neither the live board ID nor model property in the device tree could be read
from the stock ADB shell. Check the exact stock DTBO table before selecting
any overlay or importing GPIO assignments.

`CNSS2`, `CNSS_QCA6390`, `MFD_MAX77705`, `CHARGER_MAX77705`,
`CHARGER_PCA9468`, `FUELGAUGE_MAX77705`, `MUIC_MAX77705` and
`CCIC_MAX77705` were built in. These selections and the power-supply entries
are evidence for investigating the downstream stack. A compiled driver by
itself cannot establish which chips are populated or which mode is active.
The saved configuration also enables IIO, QCOM_SPMI_ADC5, BATTERY_SAMSUNG
and BATTERY_SAMSUNG_V2. See the [charging sensor comparison](research/lineage-dt.md#trace-charging-temperature-inputs)
before interpreting reported temperatures or choosing a battery driver.

### Check the observed overlay index offline

If a trusted, **exact-build** AP image becomes available locally, use only
a private copy of its uncompressed `dtbo.img`. Preserve the package and its
hash. Never infer the index from the filename. The Android
[DTBO partition format](https://source.android.com/docs/core/architecture/dto/partitions)
stores a table. The [bootloader selection](https://source.android.com/docs/core/architecture/dto/multiple)
reports zero-based indices. The example below uses index 3 observed on this
specific build. Repeat for every reported index when there is more than one.

```sh
make builder
# Synthetic tests without any firmware
tools/builder python3 tests/dtbo.py
# Optional private input in .local/sources/dtbo.img
tools/builder python3 tools/inspect_dtbo.py /sources/dtbo.img --index 3
```

The [reader](../tools/inspect_dtbo.py) accepts plain Android DT table v0 images
up to 64 MiB with at most 256 entries. It checks the table and tree bounds,
then passes the selected flattened tree to `fdtget` via stdin. It reports the
entry ID and revision separately from root `qcom,board-id` cells. The tests
include a synthetic entry whose index is 3 and whose board cells are 8 and 6.
This is an example of independent fields. The exact Samsung image has yet to
be examined. No result selects a boot image or authorizes a write.

### Check the boot image layout offline

The [LineageOS common board definition](https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/BoardConfigCommon.mk#L52-L79)
suggests an [Android boot header v2](https://source.android.com/docs/core/architecture/bootloader/boot-image-header).
This remains a hypothesis for the Samsung firmware. The
[reader](../tools/inspect_boot.py) uses the
[AOSP packed layout](https://android.googlesource.com/platform/system/tools/mkbootimg/+/refs/heads/main/include/bootimg/bootimg.h)
and [page arithmetic](https://android.googlesource.com/platform/system/tools/mkbootimg/+/refs/heads/main/unpack_bootimg.py).
It checks the declared kernel, ramdisk, second stage, recovery overlay and
DTB spans against the input and supplied capacity. It handles
[concatenated FDTs and plain v0 tables](https://source.android.com/docs/core/architecture/bootloader/dtb-images).
It reports the selected tree hash and any root board ID cells. No kernel
command line, board name or payload is exported.

Use the matching uncompressed `boot.img` locally. The example uses the
observed **DTB** index 0 and 65,536 KiB boot partition. The separate
**DTBO** index 3 belongs to the overlay image above. Repeat the probe and
use the correct inputs for each build. Never mix a tree and an overlay
from different releases.

```sh
make builder
tools/builder python3 tests/boot.py
# Optional private copy in .local/sources/boot.img
tools/builder python3 tools/inspect_boot.py /sources/boot.img --dtb-index 0 --partition-kib 65536
```

The maximum input is 128 MiB. The test fixtures contain synthetic headers
and device trees built with dtc. The reader reports bytes following the last
aligned section without interpreting them. It cannot verify provenance,
signatures, load addresses, bootloader selection or hardware compatibility.
A parsing failure requires investigation, never an edited boot image.

### Rehearse a private DTB and DTBO comparison

Once both raw images have been obtained from the **same verified release**,
compare the selected pair and the lab DTB. The [comparison](../tools/stock_map.py)
reads the offsets relative to the DTB section and the separate DTBO table.
It materializes only the selected trees and merged result in the disposable
builder's /tmp filesystem. The report contains hashes, header metadata, counts
and ranges. Keep it private. This tool deliberately supports only the
reviewed Qualcomm ID cells (356, 131073), an overlay board ID pair starting
with 8, a standard fragment overlay and the formats above. These filters are
specific to the laboratory evidence. A match cannot establish retail identity.

```sh
# Reproduce the comparison without any phone images
make dtb
make reference-dt
make memory-map
tools/builder python3 tests/stock_map.py

# Optional. Place both local, uncompressed inputs under .local/sources/
# Check all four arguments against a fresh report for that exact release.
umask 077
mkdir -p .local/device
tools/builder python3 tools/stock_map.py /sources/boot.img /sources/dtbo.img \
    /work/kernel/sm8250-samsung-r8q-headless.dtb \
    --dtb-index 0 --dtbo-index 3 --boot-kib 65536 --dtbo-kib 10240 \
    >.local/device/stock-ranges.json
```

The [integration test](../tests/stock_map.py) wraps the two open-source
EUR overlays and Kona 2.1 tree in synthetic Android headers. The fourth
entry contains r06 by construction. With both a plain table and a sequence
of concatenated DTBs, the resulting SHA-256 matched the directly merged
[reference](research/lineage-dt.md#static-ram-reservations) and the
range differences matched exactly. The test rejects incorrect capacities,
indices, base IDs and ordinary trees presented as overlays. The source
images remain unchanged. The tests have yet to cover any Samsung package.
Neither the tool nor libfdt reproduces the bootloader's runtime fixups.
Retain the [recovery hold](recovery.md) regardless of the result.

### Read the two inputs directly from an AP archive

For a privately held, unmodified Samsung AP archive, the [AP reader](../tools/stock_ap.py)
can reuse the same comparison without making persistent copies of the
partition images. First inventory the **whole kit** with the
[stock inspector](recovery.md#additional-offline-checks). Review every warning.
Confirm the AP build, the full archive SHA-256 from the private inventory,
the two capacities and the boot indices for **that exact release**. A package
from a newer revision does not describe the current bootloader selection.

Keep the AP file in the private `.local/sources/` folder while testing. The
example assumes the original filename begins with `AP_G780GXXS3CVJ1_`.
Set `AP_NAME` to that basename and `AP_SHA256` to the expected 64 lowercase
hex digits before running. Run in a trusted checkout with the pinned builder.

```sh
(
    set -eu
    umask 077
    mkdir -p .local/device
    tools/builder python3 tools/stock_ap.py "/sources/${AP_NAME:?}" \
        /work/kernel/sm8250-samsung-r8q-headless.dtb \
        --build G780GXXS3CVJ1 --sha256 "${AP_SHA256:?}" \
        --dtb-index 0 --dtbo-index 3 --boot-kib 65536 --dtbo-kib 10240 \
        >.local/device/ap-ranges.json
)
```

The reader hashes and checks tar headers on the same open file. Only root
members `boot.img` and `dtbo.img` are decoded, each either plain or with a
`.lz4` suffix. The pinned [liblz4 frame API](https://github.com/lz4/lz4/blob/v1.10.0/lib/lz4frame.h)
must consume exactly one [standard frame](https://github.com/lz4/lz4/blob/v1.10.0/doc/lz4_Frame_format.md)
within the declared partition capacity. Legacy, skippable, concatenated and
trailing frames fail this check. A temporary directory on the builder's
tmpfs holds only the selected trees and merged result. Stop on any error.
The AP digest detects changes relative to a recorded file. The reader
cannot verify origin, Samsung signatures, storage layout, rollback policy
or the remaining kit. No partition image is written or sent to a device.

### Resolve WLAN identity before selecting board data

The optional `observations.wlan_pci_id` field in [the probe](../tools/phone.py)
checks the [PCI sysfs vendor and device numbers](https://docs.kernel.org/PCI/sysfs-pci.html)
behind `wlan0`. It accepts only a pair of four-digit hexadecimal numbers.
These are product IDs shared by devices of a type. No MAC, network name,
serial, bus address or radio calibration is requested by this check. A
missing value means the link or attribute could not be read. The original
physical session predates this field. The new parsing tests use fake ADB.

The downstream [Kona tree](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/vendor/qcom/kona.dtsi#L4756-L4767)
declares `qcom,cnss-qca6490`. The [R8Q configuration](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/configs/vendor/samsung/r8q.config)
selects CNSS_QCA6390. The [platform probe](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/net/wireless/cnss2/main.c#L2877-L2946)
starts from the DT match. The [PCI probe](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/net/wireless/cnss2/pci.c#L4986-L4994)
then assigns the enumerated device number. The
[downstream IDs](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/net/wireless/cnss2/bus.h#L14-L19)
and [Linux ath11k names](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/net/wireless/ath/ath11k/pci.c#L28-L43)
map as follows.

| PCI pair | Downstream CNSS | Linux 6.18 ath11k |
| --- | --- | --- |
| `17cb:1101` | QCA6390 | QCA6390 |
| `17cb:1103` | QCA6490 | WCN6855 |

Do not infer the actual endpoint from the compatible string or a directory
name alone. Even a confirmed pair still requires the hardware revision,
correct per-board data, regulatory support and validated power sequencing.
