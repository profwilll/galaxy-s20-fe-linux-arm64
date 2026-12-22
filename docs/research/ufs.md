# UFS on the SM-G780G/DS

## What a capacity match can establish

The [stock Android probe](../hardware.md#storage) observed four whole-disk
entries and 24 selected partition sizes. Two disks reported **8,192 KiB**
each. The report includes two partitions on one of those disks and no
selected partitions on the other. Filtering by known names can hide
partitions. Linux may enumerate SCSI disks in another order.

The [numeric observer](../../src/ufs) reads sysfs on Linux. It follows the
SCSI device link to the host and accepts one host with the
[Qualcomm platform driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/ufs/host/ufs-qcom.c#L2307-L2317) or
[PCI UFS driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/ufs/host/ufshcd-pci.c#L681-L710).
It reads logical unit numbers, logical block sizes, capacities, partition
numbers and extents. It omits serials, filesystem contents, names, GUIDs,
and partition labels. It never opens a block device. Its scope covers
`sd[a-z]`, logical units 0–7 and ordinary partitions numbered 1–128.
Empty output, a failed command or a missing end marker requires investigation.

On an independently approved **future** Linux boot, capture the standalone
output of `src/ufs` through a trusted console to a private workstation file.
The initial Android report does not include such a capture. Do not boot an
image or change the phone just to run this test.

```sh
# On the workstation, with two existing private inputs
python3 tools/ufs.py .local/device/before.json .local/device/ufs.txt
```

The [comparison](../../tools/ufs.py) checks for overlapping, unaligned and
out-of-bounds extents. It compares the stock capacities in KiB to Linux
[512-byte sector counts](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/block/partitions/efi.c#L719-L739),
including on media with 4 KiB logical blocks. It counts complete one-to-one
assignments using the capacities, partition numbers and selected sizes.
It does not assume that Android and Linux assign the same disk letters.

* Zero assignments or a different number of disks indicates a discrepancy.
  Multiple assignments leave ambiguity. Both conditions exit 2.
* One possible assignment exits 0. It still leaves starts, hidden entries,
  labels, identity, contents, the complete GPT and the
  [PIT comparison](../recovery.md#read-a-csc-partition-table-without-applying-it)
  unverified. No mapping of write targets is returned. Never use the
  result to authorize an installation.

## Controller and supply checks

After the [builder setup](../build.md), run these commands in the same
checkout. The downstream sources are optional inputs for this comparison.

```sh
make kernel
make board-kernel
make downstream-history
make board-ufs
```

The [compiled-tree test](../../tests/ufs-wiring.sh) follows phandles within
each DTB and compares the upstream derivative with the four
[downstream candidates](lineage-dt.md). The host uses the register range
at `0x1d84000`, SPI 265 high level, two lanes per direction and a PHY
at `0x1d87000`. All five trees agree on the following **regulator
constraints**. The entries describe the compiled configurations.

| Supply | PM8150 rail | Minimum µV | Maximum µV |
| --- | --- | ---: | ---: |
| VCC | L17 | 2,496,000 | 3,008,000 |
| VCCQ | L6 | 1,200,000 | 1,200,000 |
| VCCQ2 | S4 | 1,800,000 | 1,920,000 |
| PHY analog | L5 | 880,000 | 880,000 |
| PHY PLL | L9 | 1,200,000 | 1,200,000 |

The [upstream board](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250-samsung-common.dtsi#L189-L205)
and [downstream reference](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/vendor/qcom/kona-mtp.dtsi#L65-L94)
request maximum loads of 800,000 µA for each of VCC, VCCQ and VCCQ2.
Matching regulator constraints cannot establish actual voltage, current
or sequencing. The [LineageOS platform driver](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/scsi/ufs/ufshcd-pltfrm.c#L212-L231)
also reads a narrower VCC consumer range of 2,504,000–2,950,000 µV
and a low-voltage flag. The UFS core
[requests the upper value initially](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/scsi/ufs/ufshcd.c#L11154-L11168).
During [device detection](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/scsi/ufs/ufshcd.c#L10677-L10686)
it can [change that request](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/scsi/ufs/ufshcd.c#L9728-L9761)
when the flag is present and the descriptor reports UFS 3.0 or newer.
The function includes a sleep transition and a VCC cycle. The
[Linux 6.18.70 path](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/ufs/core/ufshcd.c#L9308-L9335)
sets load and enables the regulator. Do not copy downstream properties
or try to reproduce that transition without understanding the hardware.

The [downstream controller and PHY](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/vendor/qcom/kona.dtsi#L3031-L3079)
also describe an extra ICE region and the controller lists an ICE clock.
The [upstream description](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L2507-L2594)
uses different resources and a PHY range of 4 KiB instead of 3,584 bytes.
Review the power domains, reset path, interconnect, reference clock,
regulators and logs on the exact firmware before depending on native UFS.
Storage enumeration says nothing about access to existing Android user data.

## Reproduce virtual discovery

After `make kernel`, run the following without a phone, a stock image or
an existing virtual root filesystem.

```sh
make ufs-kernel
make vm-ufs
```

This uses the [QEMU UFS model](https://www.qemu.org/docs/master/system/devices/ufs.html)
on PCI and the [Linux UFS subsystem](https://docs.kernel.org/scsi/ufs.html).
The extra driver is confined to [a lab kernel](../../kernel/ufs-lab.config).
An isolated [initramfs](../../lab/ufs-init) checks the guest family, release
and test flag. A control boot must find no UFS controller. The next
boot uses four **temporary, synthetic** files with read-only QEMU backends.
The [generator](../../lab/ufs_lab.py) makes empty volumes with protective
MBRs and primary and backup GPTs following the
[UEFI layout](https://uefi.org/specs/UEFI/2.10/05_GUID_Partition_Table_Format.html).
There are no filesystems or Samsung images. The fixture never accepts
a drive path from the operator.

Linux must find all seven synthetic partitions. The controller verifies
the starting sectors and lengths, runs the ambiguity and one-block
mismatch checks, then reports `R8Q_UFS_GEOMETRY_OK` and
`R8Q_UFS_UNCHANGED`. The numeric fixture output in
`.local/work/ufs-synthetic.txt` is for testing only. The host compares
all four backing files to freshly generated bytes using SHA-256.
The test prints two additional notices when it sees the limitations
observed with QEMU 10.0.13. A failed query of the [connected lane
counts](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/include/ufs/unipro.h#L116-L129)
prevents determining the maximum power mode. A refused
[timestamp attribute](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/ufs/core/ufshcd.c#L8891-L8916)
shows that controller initialization may attempt management writes
before userspace. The timestamp call is conditional on the reported
UFS version and device quirks. Nothing here establishes which path
the phone would take. Read-only image backends and an init that
never mounts the media cannot make a physical boot free of side
effects. This test cannot validate the Qualcomm PHY, power sequencing,
throughput, encryption, write integrity or media endurance.
