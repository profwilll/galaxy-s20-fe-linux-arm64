# First native boots on the SM-G780G/DS

On 2026-12-29 one **ZTO CVJ1, board revision 6** booted a development
kernel and Debian directly on the Snapdragon 865. The original AP
bootloader still starts the phone. Android userspace does not run.
The following measurements apply to that one handset. There is no
general-purpose installer or tested full restore.

## From Download Mode to the first shell

1. Complete the [Samsung unlock and reset](recovery.md#distinguish-permission-from-an-actual-unlock)
   and verify the actual state after online setup. Check the exact
   [firmware, partition table and memory reservations](physical.md).
   Obtain the owner's permission and agree on the targets and recovery
   route before making changes. A modified boot can trip the Knox fuse.
2. Use the [downstream kernel and private ramdisk](native-build.md).
   Preserve the four stock DTBs and the separate original DTBO partition.
   The upstream virtual-board images are unsuitable for this operation.
   Build and verify a new AVB image pair with a dedicated signing key.
   The first boot used a 47,400,976-byte raw Image, a 3,807,127-byte
   compressed rescue archive and all 1,580,275 original DTB bytes.
3. On the unlocked device the final stock probe checked the original
   VBMeta digest, build, board, USB port, boot state, account count,
   battery health and temperature. `adb reboot download` entered
   Download Mode. The same physical port enumerated at `04e8:685d`.
   The tool independently reported the expected model, release, region
   and storage class. Keep its device identifiers private.
4. The operator supplied two explicit partition mappings to
   [samloader 3.0.0](https://github.com/topjohnwu/samloader-rs/releases/tag/3.0.0)
   in one session with size checks and normal reboot. The process saw
   only the verified USB node and a temporary directory with the two
   verified raw images. It read the device PIT. No PIT, firmware tar,
   erase, CSC selection, AVB flag override or repartition was supplied.

| Order | PIT name and ID | Observed Linux node | Verified image length |
| ---: | --- | --- | ---: |
| 1 | VBMETA, 66 | sdd25 | 65,536 |
| 2 | BOOT, 23 | sda23 | 67,108,864 |

5. After the USB disconnect, the [physical ACM gadget](native-usb.md)
   enumerated about 33 seconds later. The first status reply indicated
   a userdata node, no wlan0 and a battery temperature sensor. SSH over
   ACM reached Dropbear in the ramdisk with a dedicated key.
6. The kernel reported `4.19.325-cip136-st20-r8q-debian+`, `aarch64`,
   eight online CPUs, 7,757,264 KiB RAM, 86 thermal zones, battery
   health Good and a working USB power indication. The command line
   confirmed CVJ1, DTB 0, DTBO 3 and `1d84000.ufshc`. The kernel log
   contained PID1, UFS_MATCH, RESCUE, ACM_READY and SSH_START. Initial
   mounted SCSI volumes numbered zero. The first boot showed warnings
   in IRQ startup and deferred probe handling. Sensor enumeration alone
   does not establish safe continuous operation.
7. The complete BOOT and VBMETA SHA-256 readbacks matched the private
   build manifest. RECOVERY and DTBO still matched the original release.
   Preserve these four comparisons privately. A successful transfer
   alone cannot establish a successful boot.

## From the ramdisk to the internal UFS

The initial installation deliberately replaced encrypted Android user
data. The PIT's zero count for USERDATA could not provide the capacity.
The running Linux kernel provided three independent ways to check it.

| Physical observation | Value on this handset |
| --- | --- |
| Partition | `/dev/sda36`, partition 36, PARTNAME userdata |
| Controller and logical block | `1d84000.ufshc`, 4,096 bytes |
| Start and length from sysfs, in units of 512 bytes | 24,930,304 and 474,740,696 |
| Size via blockdev | 243,067,236,352 bytes |
| Final ext4 block count after expansion | 59,342,587 blocks of 4,096 bytes |

Do not reuse these numbers on another device. Check the sysfs device
number against the open target, boot and recovery names, partitions,
holders, mount namespace, swap, power and health immediately before
installation. See [the independent layout checks](../kernel/r8q-root).

* The host transferred the [pristine Debian image](native-debian.md)
  through authenticated SSH to a private file on the phone's RAM-backed
  `/run`. Both compressed and expanded SHA-256 values matched the host.
* The operator streamed the expanded file to **only** the confirmed
  userdata block device. BusyBox dd used 5,120 full 1 MiB records with
  fsync. After sync and flushing that device's buffers, a complete
  readback of those 5,120 records matched the original expanded hash.
  The ext4 UUID matched the deployment file before the first mount.
* On the mounted root, the operator installed and checked the phone's
  firmware, dedicated public login key and private mode 0600 wireless
  configuration. The hardware clock started in 2019. Use a trusted
  current time for provisioning and initialize the systemd clock epoch
  and timesync clock file. Check actual NTP synchronization once online.
* With dev, proc and sys bound beneath the new root and a temporary
  tmpfs for its run directory, the operator verified the ARM64 Debian
  binaries with chroot. The two local account setup scripts ran on
  the handset, with a temporary empty marker only during preflight.
  The permanent SSH host key was generated there. Its public part was
  pinned over the authenticated rescue channel. All nested mounts were
  removed before activation.

## Trial and fallback

The [trial launcher](../config/phone/r8q-trial) is optional. The first
experiment used it to preserve a return to RAM after an unsuccessful
Debian boot. The following staging operations refer to paths **inside
the verified handset root**. Applying these changes to the workstation
would break its boot.

1. Confirm that `/usr/sbin/init` points to `../lib/systemd/systemd`
   and the expected systemd binary is executable. Stage another such
   symlink at `/usr/sbin/.r8q-original-init`. Install the launcher at
   `/usr/local/libexec/r8q-trial` with root ownership and mode 0755.
2. Keep an independent mode 0600 copy of the deployment file at
   `/etc/.r8q-trial-id`. Create the relative symlink
   `/etc/.r8q-trial-link` pointing to `.r8q-trial-id`.
3. Atomically replace the init symlink with a relative link to
   `../local/libexec/r8q-trial`. Set the regular `/etc/r8q-id` file
   last. Sync and unmount. Remount read-only with noload to check the
   two init paths, both markers, public key and profile mode. Unmount.
4. Reboot normally. The ramdisk checks the volume and switches root.
   The launcher atomically changes the marker to a symlink and restores
   the stock Debian init link before executing systemd as PID 1. On
   the next boot the ramdisk refuses a symlink marker and stays in RAM.
   A failure before this launcher executes can still require the buttons
   or Download Mode. Preserve a separate recovery route.
5. Confirm the SSH host key, admin login, real ext4 root, normal init
   symlink and an exact match between the trial file and the filesystem
   UUID. To accept a trial, replace the marker symlink atomically with
   the matching regular file. Sync, then test another unattended boot.

The first trial boot reached Debian 13.8, systemd 257.13, SSH as
`operator`, a separate `agent` account and its empty tmux session.
The workstation saw `/dev/sda36` mounted as the phone's root. Online
`resize2fs` grew that filesystem to fill the partition. The next boot
confirmed a 223 GiB filesystem with the same SSH host key. Linux reported
no active hardware console with `console=null`. BusyBox 1.37 continued
after the console warning. The separate ACM channel worked.

The initial Wi-Fi failures and the subsequent automatic return to RAM
are recorded in the [radio log](native-debian.md#radio-bring-up).

## Unattended server

Subsequent tests on the same handset established the following sequence.
The numbers refer to full Debian boots. They exclude Download Mode and
the two early RAM rescue sessions.

| Boot | Evidence |
| --- | --- |
| 4 | Disabling qcacld IPA offload while retaining SMMU translation allowed association, a DHCP lease, DNS, NTP and key-only OpenSSH over Wi-Fi. The operator replaced the one-boot marker with the regular deployment file, verified its mode and contents, and synced. |
| 5 | A normal reboot returned to the internal ext4 root. The WLAN fallback MAC and DHCP address had changed. A new tailnet node joined. With USB physically removed, the port disappeared and the handset reported `not attached`, `Discharging` and `usb_online=0`. New SSH sessions succeeded independently over Wi-Fi and Tailscale. |
| 6 | A reboot requested over the tunnel returned with the same tailnet address, host key and two newly authorized application sessions. The driver read the private address table and changed the local bit. Two remaining issues were a procfs mount error in the Codex sandbox and missing nftables NAT support. |
| 7 | A verified [kernel update](native-build.md#kernel) fixed all three issues. The new boot image retained the previous ramdisk and original four DTBs byte for byte. The running config and both modified partition readbacks matched the build. RECOVERY and DTBO retained their original hashes. The trial was accepted. |
| 8 | An ordinary Tailscale-initiated reboot required no buttons. A new SSH connection using the previous LAN lease succeeded at 13 seconds of kernel uptime. Another over the previous tunnel address succeeded at 21 seconds. The two boot IDs differed. No USB console was opened. The power unit, tmux session, NTP and service logins returned. |
| 9 | After [61 successful SSH probes in one hour](native-observation.md), the operator requested a normal Debian restart to load the updated D-Bus daemon. Fresh SSH commands over the LAN and Tailscale succeeded at 12.47 and 21.24 seconds of kernel uptime respectively. Both reached the same new boot with the original server key. The [service checks](native-observation.md#after-the-measurement) passed after clock synchronization. A [Git and SQLite checkpoint](native-checkpoint.md) survived the restart and the operator verified the GitHub, Codex and Vercel logins. |

For the seventh boot the Debian operator used `systemctl reboot --reboot-argument=download`
on the identified CVJ1 device. The same USB port reported the Samsung
download interface 5.77 seconds after monitoring began. The isolated
transport verified the model, release, region and capacity again. An
initial read of the host's mode 0600 images from a container without
capabilities failed before transfer. Staging the two files in a
private, disposable tmpfs and checking both digests inside the container
resolved this without widening access to the host files. The same two
explicit partition mappings were used. The ACM interface appeared
32.56 seconds after the Download Mode disconnect.

On boot 7 a second eight-second radio block removed the IPv4 address.
Association and IPv4 returned within 3.08 seconds of unblocking. Both
SSH paths worked and the tunnel reported zero alerts. Independently,
terminating the supplicant's main process triggered one systemd restart.
After 19 one-second polling iterations the new process had carrier and
an IPv4 lease. No one manually reconnected the network. These checks
do not establish recovery after a fully depleted battery or a router
change. See the [operating guide](server.md) for the development tests.
