# SM-G780G/DS physical bring-up

This log covers one ZTO handset, board revision 6, Kona 2.1, Samsung
Android 12 `G780GXXS3CVJ1`. It records the results of actual reads and
separates the remaining installation work. The [unlock log](recovery.md#distinguish-permission-from-an-actual-unlock)
covers the owner-confirmed wipe and online setup. Keep all raw data private.

## Original release and Download Mode

On 2026-12-29 the workstation retrieved BL, AP, CP and CSC for
`G780GXXS3CVJ1/G780GOWO3CVI1/G780GXXS3CVJ1` from Samsung using
[samloader 3.0.0](https://github.com/topjohnwu/samloader-rs/releases/tag/3.0.0).
Use the exact model and region. Save the four originals and SHA-256
inventory in a restricted directory. Recheck [rollback and restore
requirements](recovery.md#prepare-a-stock-restore-kit) for each device.
All four MD5 footers matched. The OWO CSC has a three-line RBS build
record between the tar padding and checksum. The byte count describes
the tar alone. The checksum covers both the tar and record.

On the unlocked phone, ADB rebooted to Download Mode. The USB ID changed
from `04e8:6860` to `04e8:685d` on the same port. A filtered `samloader
detect --json` confirmed `SM-G780G`. This response includes a private
identifier. Do not put the response in a report. The process had access
to just that USB node in a disposable, read-only container with no
network or additional capabilities. No host USB permissions were changed.

The [dump-pit command](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/samloader/src/commands/pit.rs)
read the partition table and closed the session with a normal reboot.
There was no image transfer, repartitioning or erase. The first Android
USB enumeration took about 41 seconds after disconnection. The port
cycled again before ADB stabilized. Wait for `sys.boot_completed=1` and
a fresh probe. The phone remained `0 / unlocked / orange` with the
same layout, OEM permission, warranty bit and Wi-Fi association.
No button press was needed for the return. The Knox Guard service log
reported `Prenormal` during setup and later `Checking`. A log entry
cannot attest the current Download Mode locks or replace an inspection
of an actual rejection.

Given the [original private locked probe and CSC](recovery.md#read-a-csc-partition-table-without-applying-it)
and a separate private 16 KiB read, compare every byte of the table.
This command is offline.

```sh
umask 077
python3 tools/inspect_pit.py .local/device/before.json "${CSC_FILE:?}" \
    --sha256 "${CSC_SHA256:?}" --download-pit "${PHONE_PIT:?}" \
    >.local/device/partition-comparison.json
```

The 28-byte header and all 87 entries of 132 bytes matched. The next
512 bytes differed. The phone returned 4,360 further bytes of zero
padding. Ten of the twelve named capacities matched the 4 KiB UFS
hypothesis. USERDATA has a zero block count even on the phone. XBL
appears twice with distinct IDs and unit fields 1 and 2. Leave both
alone. The report still returns **exit 2**. Never send the PIT back.

| Name | PIT ID | Unit field | Reported count | Android capacity in KiB |
| --- | ---: | ---: | ---: | ---: |
| DTBO | 22 | 0 | 2,560 | 10,240 |
| BOOT | 23 | 0 | 16,384 | 65,536 |
| RECOVERY | 24 | 0 | 20,189 | 80,756 |
| VBMETA_SAMSUNG | 27 | 0 | 16 | 64 |
| USERDATA | 36 | 0 | 0 | 237,370,348 |
| VBMETA | 66 | 3 | 16 | 64 |

These observations apply to this build and unit. A PIT ID does not
identify a Linux block node. The archive inventory also flagged shared
image names, protected data, userdata and an embedded PIT. **No restore
was tested.** In particular the complete archives are unsuitable as
input for a selective write.

## Boot and reserved memory

The [offline AP comparison](hardware.md#read-the-two-inputs-directly-from-an-ap-archive)
uses selection indices read from the phone. BOOT uses v2, 4,096-byte
pages, an uncompressed 53,477,388-byte Linux 4.19.113 Image, an 809,682-byte
ramdisk and four concatenated DTBs. The kernel configuration matches
the live stock configuration. The recovery image contains the same
kernel and DTB set. Its embedded overlay table matches the DTBO
partition image's table.

| Input or check | Physical release result |
| --- | --- |
| DTB index 0 | SoC cells `356 131073`, 528,520 bytes |
| DTBO index 3 of 12 | Board cells `8 6` |
| Merged DT | 29 fixed regions, 13 dynamic requests, zero unparsed regions |
| Fixed bytes in the merged tree outside the experimental 6.18.70 map | 207,499,264 |
| Same difference after excluding nodes tagged `no-ship` | 26,095,616 |
| Downstream UFS wiring test | Controller, PHY and regulator references resolved |

The discrepancy includes HDM at `0x9fb00000` and a range from
`0xb0100000` to `0xb0400000` used for TIMA and RKP. Keep the original
DTB set and DTBO together for initial bring-up. An offline merge cannot
determine the final reservations after bootloader fixups. A successful
wiring test says nothing about I/O on the physical UFS.

The [AOSP AVB tool](https://android.googlesource.com/platform/external/avb/+/refs/tags/android-15.0.0_r1/README.md)
verified the embedded signatures and payload hashes of BOOT, RECOVERY
and DTBO. Both copies of VBMETA matched. The calculated SHA-256 vbmeta
digest agreed with Android before and after unlocking. The signed
metadata in the two regional images, PRISM and OPTICS, verified but the
data hash trees failed verification on both sparse files and again after
independent expansion with Android simg2img. Leave them
intact. An embedded key alone cannot prove vendor provenance. No change
to verification policy or bootloader components was made.

## Prepare the private wireless profile

The [provisioner](../tools/provision_wifi.py) accepts a WPA2-Personal
network name and passphrase at hidden prompts. Run it in a private
terminal. It creates a single mode 0600 profile in a directory owned
by the operator with mode 0700. It refuses terminal echo fallback,
existing destinations and symlinks at the final directory or file.

```sh
umask 077
mkdir -m 700 .local/phone-identity
python3 tools/provision_wifi.py .local/phone-identity
```

An isolated caller can use `--stdin` with two newline-terminated lines
from a private pipe. Never use command-line secrets, tracing or public
build inputs. The generated file contains a reversible network name and
a PSK that grants network access. Keep the entire file private, including
after the handset is provisioned. Only transfer it to the identified
device over an authenticated connection. Generating the profile does
not exercise the radio, association, DHCP or reconnection.


## Native work

The [private build](native-build.md) targets this firmware and board
revision. The [serial console](native-usb.md) is the first test channel,
independent of networking and the target root filesystem.
The [subsequent physical boots](physical-boot.md) verified the signed
pair by readback, measured the unknown USERDATA extent on Linux and
started Debian on the phone itself.
