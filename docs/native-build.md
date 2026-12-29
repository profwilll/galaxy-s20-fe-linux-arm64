# Native bring-up artifacts for ZTO CVJ1

These are private build instructions for an unlocked **SM-G780G/DS**
on the [observed Android 12 firmware](physical.md). Keep Samsung recovery,
DTBO, UFS layout, modem, bootloader and calibration data intact. The
tools below have no device transport. Review [recovery](recovery.md)
before an experiment. An offline build cannot establish that the
bootloader accepts a development key or that a restore will work.

## Kernel

The upstream 6.18.70 memory map leaves some stock reservations
uncovered. This experiment uses Samsung's downstream board support from
[LineageOS at 9ac73d6](https://github.com/LineageOS/android_kernel_samsung_sm8250/tree/9ac73d6d2540da4708564b26e6e8a800136523e4)
with Debian as its intended userspace. The goal is to keep a working
UFS, DWC3, QCA6390 and MAX77705 driver set during bring-up. Reassess
the kernel for long-term service. [systemd 257](https://github.com/systemd/systemd/blob/v257/README)
recommends 5.4 or newer and marks 4.19 as old. No broad kernel or
firmware upgrade is implied.

Use the [project builder](build.md) and Android NDK 27.1.12297006
for x86-64 Linux. Point `ANDROID_NDK_ROOT` at its existing installation.
The cross-build expects Clang 18.0.2. The first command uses the network
for public inputs. The build runs with two CPUs, a memory limit, no host
devices and the source tree mounted read-only.

```sh
umask 077
tools/phone-sources
tools/kona-build
```

The fetcher checks out the exact revision, checks the existing board
manifest and pins the AOSP scripts to `android-15.0.0_r1`. It uses signed
Debian trixie package indexes for ARM64 inputs and checks their SHA-256
values. If a superseded package is missing, locate the exact version in
[a Debian snapshot](https://snapshot.debian.org/) and verify the existing
pin. Keep the archive cache in `.local/sources/target-debs`.

The wrapper applies local changes in temporary files mounted over the
corresponding source paths inside the build container.

* The [MAX77705 change](../kernel/kona-max77705.patch) reads version
  registers in place of an automatic controller firmware update during
  probe. It leaves the charger, fuel gauge and thermal drivers enabled.
  The [config](../kernel/kona-debian.config) also removes the forced
  grip-sensor upgrade. Check the actual charge path on hardware.
* Enabling fanotify exposed an undeclared `old_memcg` in
  `fanotify_alloc_event`. The [one-line declaration](../kernel/kona-fanotify.patch)
  matches the allocation accounting in this tree's inotify implementation.
* The first [hardware trial](native-debian.md#radio-bring-up) reached
  WLAN FW_READY and failed the host probe with IPA unavailable.
  The [WLAN change](../kernel/kona-wlan.patch) lets qcacld use the
  existing WLAN SMMU domain when the packet offload component is absent.
  The [Kbuild invocation](../tools/kona-make) sets
  `CONFIG_IPA_OFFLOAD=n` explicitly and keeps
  `CONFIG_ENABLE_SMMU_S1_TRANSLATION=y` and `CONFIG_SMMU_S1_UNMAP=y`.
  These qcacld options come from Make variables. The build checks the
  actual compiler flags for both the CDS and HDD objects. The kernel
  `.config` alone cannot distinguish these builds. The IPA platform
  driver remains compiled in and the phone services do not request its
  firmware.
* The [station address change](../kernel/kona-wlan-id.patch) preserves
  the locally administered bit on the first provisioned station address.
  Before this change the driver read the private table and then cleared
  that bit in the table itself. See [the hardware test](native-debian.md#stable-wireless-identity).
* The [procfs change](../kernel/kona-procfs.patch) uses the PID
  namespace owner's user namespace for both the kernel mount and the
  subsequent userspace mount. It retains the capability check. Compare
  the [board source](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/fs/proc/root.c#L105-L126)
  with [upstream 4.19](https://github.com/torvalds/linux/blob/v4.19/fs/proc/root.c#L82-L96).
  On this port, creating a user namespace and a PID namespace together
  caused a second procfs mount to fail with `EBUSY`. Separate namespace
  creation and fork worked. After the change the real Codex sandbox
  created a private procfs, with seccomp and no-new-privileges active.
* In this 4.19 tree, the generic nftables NAT and masquerade options
  need the IPv4 and IPv6 chain and expression implementations as well.
  The [fragment](../kernel/kona-debian.config) enables both families,
  counters and limits. The packer verifies the embedded kernel config.
  Test actual Tailscale health and firewall chains after boot.

The build checks devtmpfs, cgroup PID and CPU controllers, TUN, ext4,
ramdisk support, pstore, DWC3, ACM, QCA6390, UFS and battery drivers.
Firmware requests use the kernel's filesystem loader without a legacy
Android userspace fallback. The output is under
`.local/work/physical/kona`. Use its **raw Image** for this boot format.
Keep the generated DTBs for comparison only.

## RAM rescue

Create a private identity for this operator connection. Do not import
a workstation login key, SSH agent socket, password or production token.
Use a new directory if an earlier experiment already exists.

```sh
umask 077
identity=.local/phone-identity
output=.local/phone-output
install -d -m 700 "$identity" "$output"
ssh-keygen -t ed25519 -C r8q-operator -f "$identity/operator"
tools/rescue-build "$identity/operator.pub" "$output"
```

The isolated [ramdisk build](../tools/rescue-make) receives only the
operator public key and a random deployment UUID. Keep that UUID for
the staged root filesystem. The resulting gzip archive contains static
ARM64 BusyBox and diagnostic tools, a loopback-only Dropbear service
and its runtime libraries. No firmware, network profile or private key
is part of the ramdisk. A new ephemeral host key is generated in memory.
Use [the physical console](native-usb.md) to inspect the first boot.

[PID 1](../kernel/r8q-init) records milestones in the kernel log,
mounts pstore read-only and samples the battery, thermal zones, CPU and
memory in RAM. It attempts to return to Samsung Download Mode if ACM
setup exhausts its retries without a tty on the expected firmware. No
software fallback can run before PID 1. Keep the physical button route.

The [root selection](../kernel/r8q-root) checks the CVJ1 boot arguments,
overlay, UFS controller, by-name evidence, block size, start, size and
the exact ext4 UUID. A read-only mount without journal replay checks
a matching marker, public key and Debian init before the first writable
mount. Stock userdata has no such deployment. The first test should
stay in the ramdisk with no data mount.

## Development-signed boot pair

Place unmodified `boot.img`, `dtbo.img`, `recovery.img`, `vbmeta.img`
and `vbmeta_samsung.img` from the exact [original release](physical.md)
in a private stock directory. The [packer](../tools/phone_boot.py) pins
the five digests and repeats signature and payload checks on boot,
recovery and DTBO. It requires a byte-identical reconstruction of the
original boot header and payload before substituting a kernel or ramdisk.

Generate the signing key once in a restricted directory. Back up the
key privately. Never check in a development key, an image, extracted
Samsung data or the operator's public key.

```sh
(
    set -eu
    umask 077
    test ! -e "$identity/avb.pem" && test ! -L "$identity/avb.pem" || exit 1
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out "$identity/avb.pem"
)
python3 tools/phone_boot.py --aosp .local/sources/aosp-r8q \
    --stock "${STOCK_DIR:?}" --kona .local/work/physical/kona \
    --rescue "$output/rescue.cpio.gz" --operator "$identity/operator.pub" \
    --key "$identity/avb.pem" --output "$output/candidate"
(cd "$output/candidate" && sha256sum -c SHA256SUMS)
```

The [AOSP v2 header tools](https://android.googlesource.com/platform/system/tools/mkbootimg/+/refs/tags/android-15.0.0_r1/)
round-trip the complete original four-tree set. CVJ1 reports Android 12
for the running OS and 11.0.0 in the boot header. Retain the original
header fields and the original marker. No Samsung signature is copied
onto the new payload. The ARM64 Image header, embedded configuration,
runtime size and payload size must fit the original envelope. The checks
cannot model bootloader relocations.

The [AVB tool](https://android.googlesource.com/platform/external/avb/+/master/README.md)
signs the new BOOT and VBMETA with a dedicated development key.
Both signatures, both public keys and the BOOT payload hash must verify.
The packer requires the new boot descriptor to match the signed BOOT
footer and all 18 remaining descriptors to match the original individually.
Flags and rollback indexes remain zero as observed on CVJ1. VBMETA_SAMSUNG
is separate and remains untouched. The pair carries no manufacturer
endorsement. Keep the bootloader unlocked. A device rejection is a reason
to collect evidence and review compatibility.
