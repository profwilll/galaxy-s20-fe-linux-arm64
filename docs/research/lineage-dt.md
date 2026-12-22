# Reproduce the downstream board comparison

Use this as **offline source evidence** for the LTE SM-G780G/DS. It neither
identifies the stock overlay nor produces an installable device tree. See the
[hardware observations](../hardware.md) and [kernel selection](kernel.md).

## Inputs and method

```sh
make builder
make reference-dt
```

The [fetcher](../../tools/fetch-reference) requests a partial clone of
[LineageOS android_kernel_samsung_sm8250 at 9ac73d6d](https://github.com/LineageOS/android_kernel_samsung_sm8250/tree/9ac73d6d2540da4708564b26e6e8a800136523e4).
Use a Git version with sparse-checkout support and access to public GitHub.
The sparse checkout materializes the [160 pinned inputs](../../kernel/lineage.sha256),
including the Linux input header linked from dt-bindings. It runs no upstream
build scripts. The original files, including Samsung panel descriptions needed
by the includes, retain their individual license notices. They stay in the
private build cache. No OEM firmware or binary DT is distributed.

The [offline build](../../tools/lineage-dt) uses the C preprocessor with
`__DTS__`, dtc with symbols and four-byte alignment and the standard
fdtoverlay tool. It applies each overlay independently to a fresh base.
The [downstream makefile](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/Makefile.common#L14)
also names Kona v1 and v2.0. This experiment selects v2.1 from the observed
SoC revision and reads the resulting `qcom,msm-id`. The two
[EUR overlays](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/Makefile#L16-L28)
test the difference between a revision and a table index. The source trees
and toolchain may differ from Samsung's factory build.

## What was measured

On the reference host, the r03 and r06 overlay files had different hashes and
different root ID cells. After applying each to the same Kona v2.1 base, the
two merged outputs matched byte for byte. The merged root retained the base
`<0 0>` board ID. The input overlays carried `<8 3>` and `<8 6>`. Standard
libfdt applies fragments. This test did not simulate Samsung's selection
logic, DTBO order or bootloader fixups.

[The checks](../../tests/reference.sh) resolve symbol paths and phandles in
each merged file. A symbolic name or match in a source file alone can miss
an override in a later include. Examine `.local/work/reference/*.warnings`,
the dependency lists and `SHA256SUMS` when reproducing the result.

| Area | Both merged references | Decision for Linux 6.18.70 |
| --- | --- | --- |
| CPU and storage | SoC ID 356, version 0x20001. UFS enabled at 0x1d84000 | Matches the probed controller address. Verify clocks, PHY and storage readout before any write. |
| Wireless | TLMM 90 for WLAN, TLMM 76 for the companion radio. Both digital supplies refer to PM8150 S6. WLAN uses root complex 0. PCIe0 target speed 2. | Preserve the [WLAN identity uncertainty](../hardware.md#resolve-wlan-identity-before-selecting-board-data). Keep PCIe0 disabled until its supply chain, reset, wake, coexistence and board data are verified. |
| Power | GENI I²C at 0x980000. MAX77705 at 0x66 and PCA9468 at 0x57. The companion IRQ names PM8150L GPIO 11 and an SPMI interrupt. | [Upstream i2c0](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L1367-L1388) is disabled. Keep charging and direct charging out of the lab kernel. |
| Crash logs | 1 MiB at 0x9fa00000, with four 256 KiB regions for dmesg records, console, pmsg and ftrace | [Upstream](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250-samsung-common.dtsi#L47-L54) specifies 16 KiB records. Verify bootloader reservations and warm-reset retention separately. |

### Charger constraints

The downstream [companion definition](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/drivers/eif_r8q_common.dtsi#L137-L154)
and [direct charger definition](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/drivers/battery-data-r8q-common.dtsi#L88-L99)
depend on the vendor battery stack. The mainline tree includes an
[MFD driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/mfd/max77705.c)
and a [separate charger driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/power/supply/max77705_charger.c#L456-L500).
The [binding](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/Documentation/devicetree/bindings/power/supply/maxim,max77705.yaml)
requires monitored battery data. The [probe](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/power/supply/max77705_charger.c#L566-L630)
initializes the chip and can write registers. Do not enable the driver as a
passive sensor. Review Type-C handling, battery identification, fuel gauge,
thermal protection, PMIC interrupt routing and direct-charger arbitration
with the actual board and Samsung sources. Do not copy current or voltage
settings from other models.

### Warnings and limits

DTC 1.7.2 reported 72 warnings on the base and 309 and 311 on the two
standalone overlays. After merging, a separate dtc pass reported 251 on
each full tree. Both merged files had SHA-256
`8aef5fbc04298c9c151634c06bebacf9d989252df1fdfd64a32e90052dffe8fc`.
A [negative test](../../tests/reference-negative.sh) changed the board ID
and the WLAN enable GPIO on scratch copies. The checks rejected both.
For example, an unmerged fragment lacks the I²C parent's address and size
cell context. The merged I²C parent declares one address cell and zero size
cells. A warning about missing interrupt cells on MAX77705 remains after
merging. Warnings are preserved for review. Matching outputs and passing
property tests do not validate a schema, electrical design or physical chip.
Keep these files separate from the mainline board description.

## Static RAM reservations

Run these in order. The comparison uses the two merged references above
and the project headless DTB. It reads local DTBs only.

```sh
make dtb
make reference-dt
make memory-map
```

The [comparison](../../tools/memory_map.py) reads the DTB
[reservation block](https://devicetree-specification.readthedocs.io/en/latest/chapter5-flattened-format.html)
and enabled [reserved-memory children](https://devicetree-specification.readthedocs.io/en/latest/chapter3-devicenodes.html#reserved-memory-node).
It uses the address in `reg`, even if the node name suggests another
address. It treats the upper endpoint as exclusive, merges overlapping
reservations before subtracting and reports differences in both directions.
It compares fixed `no-map` and `reusable` coverage separately. Nodes that
request a size without an address stay in a separate dynamic inventory.
The [tests](../../tests/test_memory_map.py) include a reservation above
4 GiB, partial overlaps, disabled nodes and a randomized comparison with
byte-level set subtraction.

The two downstream inputs gave the same report. The headless tree had 20
fixed reservations and zero dynamic requests under this node. Each merged
reference had 28 fixed entries and 13 dynamic requests. The comparison
found two ranges exclusive to mainline totaling 15,613,952 bytes, and
ten exclusive to the reference totaling 205,479,936 bytes.

| Start inclusive | End exclusive | Downstream node or purpose |
| --- | --- | --- |
| `0x80603000` | `0x80700000` | XBL/AOP. The node name starts at 0x80700000 but its reg starts earlier. |
| `0x80880000` | `0x80894000` | XBL/UEFI log |
| `0x85e00000` | `0x86200000` | Part of removed_region |
| `0x8681c000` | `0x86900000` | Part of removed_region |
| `0x90500000` | `0x90a00000` | Part of cdsp_secure_heap |
| `0x9e300000` | `0x9e400000` | dfps_data_region |
| `0x9f000000` | `0x9fa00000` | SEC debug and persistent log immediately below ramoops |
| `0xa0001000` | `0xa0002000` | KASLR region |
| `0xb0100000` | `0xb0200000` | TIMA region |
| `0x100000000` | `0x10ad00000` | sec_debug_rdx_bootdev, marked `no-ship` |

The last 173 MiB have a vendor-specific
[`no-ship` flag](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/common/kona-sec-memory-common.dtsi#L13-L53).
Excluding this one entry as a sensitivity check leaves **24,076,288 bytes**
of downstream-only coverage. The commercial bootloader's handling of this
flag is unknown. The two mainline-only intervals are
`[0x88400000, 0x89200000)` and `[0x9031c000, 0x90400000)`. Both trees
reserve the same ramoops interval. Only the mainline DTB marks that node
`no-map`. Review the policy as well as the sizes before relying on retention.

The output in `.local/work/memory-map.json` includes the input digests.
`R8Q_MEMORY_REVIEW_REQUIRED` means the comparison finished. It cannot
account for bootloader edits, firmware memory ownership, actual RAM banks,
dynamic allocations or the final UEFI memory map. The total is a static
difference, not a measurement of available or corrupted RAM. Before a
physical test, reconcile these ranges against the selected stock trees and
the boot chain's final handoff. Check the locations and sizes of the kernel,
initramfs and DTB against that evidence. Never import the union of the
ranges as a workaround or reclaim a region because a DSP is disabled.
