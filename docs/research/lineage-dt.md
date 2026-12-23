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

### Trace charging temperature inputs

Run `make board-kernel downstream-history board-sensors` in a prepared
[builder](../build.md). The [offline checker](../../tools/charge_sensors.py)
compares five compiled files. It resolves phandles within each file and
checks the two thermal monitor links separately from the battery consumer.
Success means the known gap is still present. Revisit the checks when
adding any power hardware. Nothing in this test accesses physical sensors.

The [Samsung common tree in Linux](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250-samsung-common.dtsi#L5-L7)
includes PM8150. Our compiled headless tree has only SPMI addresses 0 and
1 under the controller at 0xc440000. Its ADC at address 0 cannot satisfy
the downstream references to address 4. The separate upstream
[PM8150L description](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/pm8150l.dtsi#L41-L100)
defines ground, a reference voltage and die temperature on its ADC and
leaves its thermal monitor disabled. Including that file alone would
still leave the board channels unspecified.

Both LineageOS candidates and both [historical overlays](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-eur-overlay-r06.dts#L11413-L11415)
give the same [battery input list](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/drivers/battery-data-r8q-common.dtsi#L447-L459).
All four entries select the same ADC provider at SPMI address 4, offset
0x3100. They reference **three** distinct channels.

| Battery consumer name | ADC channel | Additional evidence in the compiled trees |
| --- | --- | --- |
| `adc-temp` | 0x52 | Shares the input and conversion table with wireless charging |
| `adc-chg-temp` | 0x4f | Both `chg_thm` and `pa_therm2@4f` use this number |
| `adc-wpc-temp` | 0x52 | The WPC thermal zone uses the monitor at offset 0x3500 |
| `adc-usb-temp` | 0x4d | USB uses that monitor too. Both `usb_thm` and `camera_flash_therm@4d` use this number |

The [inherited nodes](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/vendor/qcom/kona-mtp.dtsi#L353-L386)
and the [board nodes](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/drivers/battery-data-r8q-common.dtsi#L24-L55)
illustrate why names alone cannot identify thermistors. The WPC pin state
uses `gpio5` while channel 0x52 is named `ADC_GPIO1_PU2` in the
[ADC header](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/include/dt-bindings/iio/qcom,spmi-vadc.h#L165-L174).
These labels belong to different interfaces. Do not derive GPIO settings
from their numbers. Both [thermal zones](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-pm-common.dtsi#L250-L268)
select the [user_space governor](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-pm-common.dtsi#L291-L319).
A headless Linux system would need to account for the policy implemented
outside the kernel.

#### The ADC values have different meanings

1. The stock configuration includes `CONFIG_BATTERY_SAMSUNG=y` and
   `CONFIG_BATTERY_SAMSUNG_V2=y`. With this first switch, the reviewed
   [downstream ADC5 driver](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/iio/adc/qcom-spmi-adc5.c#L904-L942)
   declares these three channels as voltages. The battery driver reads
   [processed IIO values](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/battery_v2/sec_adc.c#L63-L75)
   and uses [per-input conversion tables](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/battery_v2/sec_adc.c#L279-L370).
   [Direct charging](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/battery_v2/sec_battery.c#L4050-L4062)
   has a separate conditional path through a charger property.
2. The non-factory code can [estimate battery temperature using USB temperature](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/battery_v2/sec_battery.c#L3936-L3953)
   when a WPC reading is invalid. It applies this [before storing the result](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/battery_v2/sec_battery.c#L4174-L4180).
   This does not establish which code ran on the stock test unit or
   whether a fallback occurred. Treat its battery readings as reported
   values without independent calibration.
3. Linux 6.18.70 names the same [numeric inputs](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/include/dt-bindings/iio/qcom,spmi-vadc.h#L165-L170)
   as 100 kΩ pull-up channels. Its [ADC5 driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/iio/adc/qcom-spmi-adc5.c#L548-L557)
   selects temperature conversion for all three. Applying the Samsung
   voltage tables to these processed temperatures would be a unit error.

Before enabling a consumer, verify the exact PCB and stock overlay, pin
multiplexing, physical sensor placement, transfer functions and failure
handling. Confirm the units at every interface and compare against an
independent instrument. Preserve independent hardware protections. A
successful CPU TSENS check offers no evidence about battery protection.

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

## Compare a historical 4.19.113 source tree

A [third-party source mirror](https://github.com/ASKSAP/android_kernel_samsung_r8q/commit/f823c51ab5fc1ebeb5d504b35878c769896d6780)
attributes its [4.19.113 tree](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/Makefile#L1-L5)
to G780GXXU1AUCB. The repository description also uses a conflicting
5G label. Treat this as a historical reference with unverified provenance.
The handset's actual build is **G780GXXS3CVJ1**. Do not install or seek a
downgrade to the earlier release.

After `make builder`, run `make downstream-history`. It builds the
LineageOS reference above, then fetches a separate sparse checkout with
[65 pinned files](../../kernel/aucb.sha256) and a checked camera include
link. The camera description is a dependency of the historical Kona
base. No camera software runs. This second set already contains flattened
overlay sources including their symbol and relocation tables. The test
compiles those two files directly with dtc, then applies each one to
**its own tree's** Kona v2.1 base. It never mixes the kernel trees.

* The [historical EUR list](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/samsung/r8q/Makefile#L28-L38)
  contains revisions 00 through 07. The two selected overlays are
  distinct but again produce identical merged files within that source
  tree. Their SHA-256 differs from the LineageOS output.
* The [historical WLAN node](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/vendor/qcom/kona.dtsi#L4708-L4718)
  carries a QCA6490 compatible, while the [build configuration](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/configs/vendor/r8q_eur_open_defconfig#L2284-L2292)
  selects QCA6390. The WLAN enable GPIO remains 90. Unlike the newer
  reference the historical WLAN node lacks `qcom,bt-en-gpio`. The
  Bluetooth node itself still references GPIO 76. Do not infer radio
  identity or a complete power sequence from those observations.
* The merged candidates agree on the UFS path, both charger addresses,
  the tested interrupt wiring and the four ramoops sizes. The
  [negative controls](../../tests/reference-negative.sh) also check that
  an unexpected Bluetooth cross-reference on the older WLAN node fails
  the historical test.

### How reserved memory changed

[The comparison](../../tools/reference_delta.py) writes
`.local/work/downstream-delta.json`. It compares the unions of fixed
intervals and records differences in dynamic requests separately. It
requires each revision pair to give the same result. These ranges are
exclusive to one of the two merged downstream trees.

| Source | Start inclusive | End exclusive | Description |
| --- | --- | --- | --- |
| AUCB | `0x90a00000` | `0x94a00000` | Additional [CDSP secure heap](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-eur-overlay-r06.dts#L8335-L8344) |
| AUCB | `0x9fb00000` | `0x9fb01000` | [HDM](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-eur-overlay-r06.dts#L8190-L8198), immediately above ramoops |
| AUCB | `0xb0200000` | `0xb0400000` | [RKP](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-eur-overlay-r06.dts#L8176-L8185) |
| LineageOS | `0x80880000` | `0x80894000` | XBL/UEFI log |

The historical tree has 29 fixed reservations. Its three exclusive
ranges total 69,210,112 bytes. The newer tree has 28 fixed reservations
and 81,920 exclusive bytes. Both contain 13 dynamic requests. The
one changed request is the reusable WLAN region, [24 MiB in AUCB](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/vendor/qcom/kona.dtsi#L569-L576)
and 28 MiB in the LineageOS reference.

The [173 MiB RDX reservation](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/boot/dts/samsung/r8q/kona-sec-r8q-eur-overlay-r06.dts#L8155-L8160)
has `no-ship` in both trees. In the earlier source, ARM64
[scans reserved memory](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/mm/init.c#L588-L599)
during early initialization. The [EUR configuration](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/arch/arm64/configs/vendor/r8q_eur_open_defconfig#L5961-L5971)
selects [Samsung's debug reset code](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/drivers/samsung/debug/Makefile#L21-L26).
A [later initialization step](https://github.com/ASKSAP/android_kernel_samsung_r8q/blob/f823c51ab5fc1ebeb5d504b35878c769896d6780/drivers/samsung/debug/sec_debug_user_reset.c#L465-L512)
looks up this region and may release it if debugging is disabled.
This code requires the node to have survived bootloader changes.
A possible release during Linux initialization cannot establish that
the range is free at entry. Neither source tells us what the stock
bootloader hands off to this particular device.

### Check a saved stock configuration

Run this after the source fetch, on the workstation, with a private
[stock report](../hardware.md#repeat-the-read-only-probe).

```sh
python3 tools/compare_config.py .local/device/after.json
```

[The script](../../tools/compare_config.py) checks the expected defconfig
digest and compares only the probe's selected switches, without ADB.
It requires a matching-model report with locked, green verified boot.
Unknown or changed switches return status 2. A full match only covers
the inspected switches. Kernel patches, hardware, firmware, module ABI,
power control and final memory layout remain separate checks.
