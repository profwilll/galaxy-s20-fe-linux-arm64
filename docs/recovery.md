# Stock recovery and first-boot safety

**Keep firmware and partition writes out of the rehearsal.** Physical entry into stock
Recovery and Download Mode has been observed on one confirmed SM-G780G/DS.
The owner has since unlocked that handset. An actual restore remains
unverified. Recovery here means
restoring a bootable, Samsung-signed OS at a permitted revision. The original
build, user data and hardware trust state may be impossible to restore.

## Identify the target before making a change

| Check | Evidence on 2026-12-22 | Consequence |
| --- | --- | --- |
| Hardware | ADB reports `SM-G780G`, `r8q`, `kona`, `SM8250` and dual standby. The test unit's owner confirmed the **SM-G780G/DS** label | Check the label on each handset. [LineageOS variant 1](https://wiki.lineageos.org/devices/r8q/variant1/) lists both designations. Exclude G780F and the [G781 family](https://wiki.lineageos.org/devices/r8q/variant2/) even when the codename matches. |
| Stock firmware | ZTO, Android 12, PDA and bootloader `G780GXXS3CVJ1`, security patch 2022-10-01 | [Samsung's ZTO record](https://doc.samsungmobile.com/SM-G780G/ZTO/doc.html) links to the [build history](https://doc.samsungmobile.com/SM-G780G/018618210421/eng.html). Its newest listed build at review was `G780GXXSHEYJ1`, Android 13, released 2025-12-01 with patch 2025-10-01. Recheck availability and rollback compatibility before use. |
| Boot state | `ro.boot.flash.locked=1`, vbmeta state `locked`, Verified Boot `green`, OEM unlock allowed `0`, warranty bit reported `0` | [Android boot states](https://source.android.com/docs/security/features/verifiedboot/boot-flow) explain the locked, verified boot. These properties do not establish whether the OEM unlock option will be available or whether Knox Guard permits changes. |
| Storage | Separate `boot`, `dtbo`, `recovery`, `vbmeta`, `vbmeta_samsung`, `super` and `userdata`. No alternate boot slot observed. | Keep a recovery route independent of Android, the experimental root filesystem and Wi-Fi. Do not depend on A/B fallback or temporary Fastboot boot. |

The [variant 1 install guide](https://wiki.lineageos.org/devices/r8q/install/variant1/)
requires the newest stock **Android 13** firmware for the LineageOS path.
The observed Android 12 build fails that prerequisite. Check the requirements
of each Linux kernel and device tree separately. An official update can raise
the minimum permitted bootloader revision permanently. **Do not update
automatically.** [Samsung documents rollback fuses and the separate, irreversible
Knox Warranty Bit](https://docs.samsungknox.com/admin/fundamentals/whitepaper/samsung-knox-mobile-security/system-security/hw-backed-security/).
Booting an unofficial kernel can trip the bit and disable Knox-dependent
features even after a successful stock restore.

## Rehearse physical access without writing

See [the recorded rehearsal](validation.md#physical-mode-rehearsal-and-two-returns-to-android).
The test workstation could observe the Download Mode USB device but its user
lacked permission to write to that device node. No permissions were changed.
Do not publish a permissive udev rule or run an unreviewed flasher as root.

Arrange a supervised maintenance window with a working screen, buttons, charged
battery, stable host power and a known data cable. Close all flashing tools.
Keep the device identifiers, photos of screens, raw logs and firmware outside Git.
Use the [model-specific button combinations](https://github.com/LineageOS/lineage_wiki/blob/e3b096394e48312cc297a5635c23c72631affac4/_data/devices/r8q_variant1.yml).

1. **Stock recovery.** Power off. Connect to a running PC by USB, then hold
   Volume Up and Side/Power. Inspect the menu. Use the volume keys to highlight
   **Reboot system now** and Power to confirm [as described by Samsung](https://www.samsung.com/au/support/mobile-devices/exit-out-of-safe-mode-or-android-recovery/).
   Avoid wipe, update and sideload choices. Verify normal Android boot and ADB.
2. **Download Mode.** Power off and disconnect the cable. Hold both volume
   keys while connecting USB to the PC. Release them at the warning. Use only
   the short press marked **Continue** if unambiguous. Never hold Volume Up
   at this prompt or choose **Device unlock mode**. Cancel if the options differ.
3. Record the displayed product, binary status, OEM lock, FRP, KG/RMM,
   warranty and rollback information (RP SWREV where shown) privately. Missing
   or conflicting fields require investigation. Verify USB enumeration with
   `lsusb`. ADB usually disappears here. An optional [samloader detect](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/samloader/src/commands/detect.rs#L42-L73)
   check may print a serial number. Successful detection alone cannot prove
   that writing will work.
4. Only while **idle**, [hold Volume Down and Side/Power for about seven
   seconds](https://www.samsung.com/au/support/mobile-devices/exit-out-of-safe-mode-or-android-recovery/)
   to restart. Never interrupt an active transfer. Confirm Android and ADB
   return. If either mode is inaccessible, defer the experiment.

### Optional observer for a supervised rehearsal

On a Linux host use `python3 tools/usb_watch.py` for one sample, or
`python3 tools/usb_watch.py --seconds 600` for changes over ten minutes.
This reads only Samsung USB vendor/product IDs from sysfs. It never opens a
transport, requests a reboot or invokes a flashing program. Unplug unrelated
Samsung devices first. More than one matching device makes the observation
ambiguous. USB enumeration alone cannot identify the screen or prove that
recovery works. Match transitions to the visible menus. Check normal Android
afterward with [the probe](hardware.md).

After normal Android boot, wait for ADB to reconnect. It can disconnect and
return more than once during startup. For a locked stock rehearsal compare
two separate private reports made with the same tool version.

```sh
umask 077
python3 tools/phone.py probe >.local/device/after.json
python3 tools/compare_probes.py .local/device/before.json .local/device/after.json
```

Save `before.json` using [the probe](hardware.md) **before** the rehearsal.
The comparison checks the allowlisted properties, kernel options and both
partition maps. It excludes transient observations such as battery level.
It cannot compare partition contents or establish the integrity of an image.

### Distinguish permission from an actual unlock

On 2026-12-29 a second supervised session used the same SM-G780G/DS,
ZTO, `G780GXXS3CVJ1`. After authorization, the stock Developer options
screen offered **Desbloqueio de OEM**. Confirming **Ativar** changed
`sys.oem_unlock_allowed` from 0 to 1. The device still reported
`1 / locked / green` for the flash lock, vbmeta device state and Verified
Boot. A return through `reboot,lpm` left it in exactly that state. The
owner subsequently saw **Device unlock mode** at the warning screen after
holding both ends of the volume rocker *before* connecting USB to the
powered-off handset. The warning screen itself did not enumerate as
Download Mode on this host.

The [device-specific guide](https://lineageos.github.io/lineage_wiki/devices/r8q/install/variant1/)
separates the OEM switch, physical confirmation, wipe, online setup and
later custom image installation. **The physical confirmation erases user
data.** Check accounts and recovery first. A short press for Continue
enters a different mode. Follow only the labels on the handset. The
Android 13 firmware requirement in that guide applies to installing
LineageOS. This project did not use an OTA to enable the OEM switch.

The owner held Volume Up at the labelled warning, confirmed the reset,
completed stock setup with Wi-Fi, enabled debugging and accepted the
workstation RSA prompt again. USB ID `04e8:6860` appeared before ADB was
available. ADB then reported `unauthorized` until approval. The new probe
returned `0 / unlocked / orange`, `sys.oem_unlock_allowed=1` and a warranty
bit of 0. Developer options showed a checked, read-only OEM control with
**Gerenciador de inicialização já desbloqueado**. Verity stayed enforcing.
The only changes in the allowlisted properties were the four lock and
permission fields. Both partition maps and the sampled kernel configuration
matched. This observation precedes any custom binary. Do not infer the
future Knox state from this sample.

Keep the original locked probe. Take a separate probe each time normal
Android and authorized USB debugging become available again.

```sh
umask 077
python3 tools/phone.py probe >.local/device/current.json
python3 tools/unlock_state.py .local/device/before.json .local/device/current.json
```

Exit 0 requires a consistent `0 / unlocked / orange` tuple and permission 1.
Exit 2 means locked, inconsistent readings or missing permission. Exit 1
means the files cannot be compared. An absent or unsupported value needs
review. The comparison checks the model, firmware, board selection and
partition maps. Two identical models cannot be distinguished by these
reports. Check physical custody, FRP, KG and the Download Mode screen
separately. No result proves a wipe, VaultKeeper acceptance, availability
of a restore or permission to write. See the [AOSP boot
states](https://source.android.com/docs/security/features/verifiedboot/boot-flow).

## Prepare a stock restore kit

1. Confirm account ownership and access to Google and Samsung credentials
   off-device. With owner agreement, remove Google accounts through Android
   before unlocking to avoid [Factory Reset Protection](https://support.google.com/android/answer/9459346?hl=en).
   Resolve missing OEM controls, management restrictions or [Knox Guard locks](https://docs.samsungknox.com/admin/knox-guard/)
   with the provider or Samsung. Stop if eligibility remains uncertain.
2. Obtain an unmodified **full** Samsung release for the exact model, region,
   storage layout and allowed rollback revision through Samsung or its service
   channel. Save the source, AP/BL/CP/CSC versions, package sizes and SHA-256
   digests privately. Confirm a recovery path for the revision that will exist
   **after** any proposed update. Recheck on-device before every write.
3. Inspect all archives on the host. The [LineageOS firmware updater](https://wiki.lineageos.org/devices/r8q/fw_update/variant1/)
   points custom-recovery users to a [DBT build](https://github.com/ata-kaner/samsung-kona-firmware/blob/e5f688def9d3be353a8352057b12e9f5e7b16612/.github/workflows/check.yml#L17-L18)
   that [removes boot, DTBO, recovery, super, userdata and verification images](https://github.com/ata-kaner/samsung-kona-firmware/blob/e5f688def9d3be353a8352057b12e9f5e7b16612/.github/workflows/check.yml#L97-L103).
   Reject this partial set for stock recovery.
4. For a community Linux transport, review [samloader-rs 3.0.0](https://github.com/topjohnwu/samloader-rs/tree/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2).
   In a private directory containing one release, these checks read local
   archives only. The [MD5 footer check](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/samloader/src/commands/md5.rs)
   detects corruption. Verify provenance independently.

   ```sh
   (
       set -eu
       sha256sum -- ./*.tar.md5
       samloader verify-md5 ./*.tar.md5
       for package in ./*.tar.md5; do
           printf '%s\n' "$package"
           tar -tf "$package"
       done
   )
   ```

**PIT hazard.** The Partition Information Table describes the storage layout.
In the reviewed tool version, the [package scanner](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/odin/src/firmware/package.rs#L228-L236)
can select an embedded `.pit` [automatically](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/odin/src/flash.rs#L262-L265)
and [transmit it before the images](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/odin/src/flash.rs#L542-L555),
even if the user supplies no PIT flag. Stop on any PIT, unexpected partition,
parse failure, checksum failure or size mismatch. Never force, skip checks,
erase NAND, switch sales code, edit archives or write donor EFS, persist or
modem calibration data. Refer uncertain cases to Samsung.

### Additional offline checks

From the repository, point the inventory tool at **four separate local files**
from one release. Keep the files in a private directory and store the output
privately. Double-check shell expansion before proceeding.

```sh
umask 077
mkdir -p .local/device
kit=/absolute/private/stock-directory
python3 tools/inspect_stock.py "$kit"/BL_*.tar.md5 "$kit"/AP_*.tar.md5 \
    "$kit"/CP_*.tar.md5 "$kit"/CSC_*.tar.md5 >.local/device/restore-inventory.json
```

The [inspector](../tools/inspect_stock.py) has no device or network interface.
It streams hashes and reads regular tar headers without extracting members.
It accepts one ordinary md5sum-style footer or the [OWO RBS build
record](physical.md#original-release-and-download-mode) with matching
tar length and build number. It rejects unrecognized
footer layouts, nonstandard tar extensions, links, ambiguous names, path
escapes, duplicate roles and mismatched model or AP/BL names. It flags missing
core images, protected partitions, userdata, embedded PITs and download lists
whose filtering needs review. See [the upstream package reader](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/odin/src/firmware/package.rs)
for the behavior that motivates these checks.

Exit 2 means stop and inspect the report. Exit 0 means **manual review still
required**. The original CVJ1 release flagged four conditions,
including a PIT. Many legitimate archives will be flagged. Leave them unmodified.
Compare every member and its uncompressed size against a trusted partition
map. The inspector cannot establish a Samsung signature, sales region,
anti-rollback acceptance, decompression, image validity or recoverability.
A matching MD5 footer is only a corruption check. Neither exit status grants
write authorization.

If a matching release is available, use the
[optional AP comparison](hardware.md#read-the-two-inputs-directly-from-an-ap-archive)
to review the selected DT and RAM reservations in an offline container.
The comparison has no effect on the restore decision or the blocks above.

### Read a CSC partition table without applying it

The optional [PIT reader](../tools/inspect_pit.py) compares only the lengths
of 12 named entries with one phone's private probe. Use an original, full
`CSC_` archive, its previously recorded SHA-256 and a matching locked, green
stock probe. The reader requires a single uncompressed PIT member. It has no
USB, device or network interface. It reads the archive without unpacking it.
Use the original CSC file path in `CSC_FILE` and its lowercase SHA-256 in
`CSC_SHA256`. Keep the report private.

```sh
(
    set -eu
    umask 077
    python3 tools/inspect_pit.py .local/device/before.json "${CSC_FILE:?}" \
        --sha256 "${CSC_SHA256:?}" >.local/device/size-comparison.json
)
```

The reader uses the 28-byte header and 132-byte entries described by
[Heimdall libpit](https://github.com/LineageOS/android_external_heimdall/blob/a2cfdaa5ed3b95c2aa5cfcd754460109c14c37f2/libpit/source/libpit.h).
Following [samloader-rs](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/pit/src/lib.rs#L99-L138),
the size hypothesis for device type 8 is
[4,096 bytes per block](https://github.com/topjohnwu/samloader-rs/blob/f7cc0e4020e0f1cab00f89e5a4375eebf6c57ed2/pit/src/lib.rs#L201-L211).
A zero count is unknown. The script compares boot, recovery, dtbo, metadata,
cache, super, userdata, vbmeta, vbmeta_samsung, xbl, abl and modem. It refuses
ambiguous target names except for two matching XBL extents on different
UFS units 1 and 2, which it reports as unresolved. The [physical
comparison](physical.md) also checks the full table from Download Mode.
Ambiguities in other names, nonzero name padding
and observed 256 or 512 byte opaque suffixes are reported as warnings. Other
unsupported formats stop parsing. It never interprets the suffix as proof
of a signature.

Exit 2 means a mismatch, warning or unsupported input. Exit 0 means only
that these 12 counts matched the hypothesis. The disposition **always
remains stop**. This check cannot verify offsets, storage LUNs, geometry,
all partition identities, dynamic sizes, release provenance, bootloader
requirements or eligibility. Never copy, remove, repack or apply a PIT
to resolve a discrepancy. See the [negative controls](validation.md#partition-capacity-checks).

## Choose the appropriate recovery path

Every firmware update or write, unlock, wipe, partition change and relock
requires explicit prior owner approval for that operation. Present the exact
device, versions, files, hashes, affected partitions, risks and rollback route.
The [LineageOS pre-install sequence](https://github.com/LineageOS/lineage_wiki/blob/e3b096394e48312cc297a5635c23c72631affac4/_includes/templates/device_specific/before_recovery_install_samsung_qcom.md)
separates enabling OEM unlocking, physically confirming the unlock with a wipe,
rechecking the state after online setup, and writing verification metadata with
another reset. None of those actions is part of the rehearsal.

| Situation | Next action after authorization |
| --- | --- |
| Locked stock Android works | For an approved upgrade use [Samsung OTA or Smart Switch on Windows/macOS](https://www.samsung.com/br/support/mobile-devices/how-to-update-your-samsung-galaxy-phone-or-tablet/). Recheck model, build, rollback and recovery kit after each update. |
| Smart Switch update failed | On the original computer restart Smart Switch. Open **More → Emergency Software Recovery and Initialization**, select the listed failed update and follow its prompts. [Samsung also documents a recovery code for another computer](https://update.kies.samsung.com/SmartSwitchPC_recovery_guide/firmware/emergencyrecovery/). Availability after custom flashing is unproven. |
| Custom boot failed, Download Mode survives | Preserve the failure message and logs. Request a full signed-stock reinstall from Samsung. A community alternative on Linux would require a separately reviewed and approved Download Mode write of one complete matching **BL + stock AP + CP + CSC** set. Expect a wipe. The [Magisk maintainer's Samsung notes](https://topjohnwu.github.io/Magisk/install.html#samsung-devices) distinguish CSC from HOME_CSC and warn against piecemeal restores. No such write has been validated here. |
| No Download Mode, persistent loop, rejected version, lost USB mid-write or unknown state | Stop retrying. Preserve the screen and host error and arrange [authorized Samsung service](https://www.samsung.com/br/support/service-center/). No tested EDL, test-point or serial rescue path is available. |

A factory reset clears user data and cannot reinstall missing boot images.
After restoration, verify two cold boots, charging, storage, Wi-Fi, stock
recovery and the expected versions. Reauthorize ADB locally if needed. Check
the actual lock and [Verified Boot](https://source.android.com/docs/security/features/verifiedboot/device-state)
states. A restored phone may remain unlocked. Never relock a modified or
unverified installation. Treat relocking as a separate destructive decision.
