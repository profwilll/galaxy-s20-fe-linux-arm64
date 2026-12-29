# Debian 13 ARM64 on the phone

The target runs Debian directly as PID 1 after the early ramdisk hands
off to systemd. A working [physical rescue console](native-usb.md) and
a matching UFS layout are prerequisites for testing on this phone.
These build commands only change project-local staging files.

## Assemble the base

Start with a trusted, clean [Debian base](lab.md#build-and-test-sequence)
from this checkout. On a fresh system, `make kernel` and `make rootfs`
supply the original ARM64 second stage. Reuse those files when present.
The physical path consumes the Debian filesystem and package manifest
and removes the four files under `/r8q`. No VM seed or VM service is
installed. Complete the [kernel and rescue build](native-build.md)
before copying the deployment ID.

```sh
umask 077
tools/fetch server
tools/phone-qrtr
install -m 600 .local/phone-output/deployment .local/work/physical/deployment
tools/builder tools/phone-root
(cd .local/work/physical && sha256sum -c root.sha256)
```

The [builder](../tools/phone-root) copies the 5 GiB sparse base to a
private regular file. It sets a fresh filesystem UUID, removes the
newer orphan-file feature and keeps the original package ownership.
It checks ext4 before and after editing, compares the package manifest,
checks the service links and executables, and decompresses the staged
transfer to compare every byte. The [negative checks](../tests/phone-root.sh)
require no machine identity, deployment marker, operator key, Wi-Fi
profile, Tailscale state or existing SSH host key.

On 2026-12-29 the host produced a roughly 341 MiB gzip stream and a
separate 493 MiB development archive. Both amounts describe host files.
A compressed size is never a partition size.

## Boot and access contract

Only after identifying the handset, booting rescue and independently
checking the controller, names, sectors, backing device and mount state
can an operator consider a filesystem replacement. Keep all other UFS
volumes intact. A zero count in the Samsung PIT cannot establish the
size of USERDATA. Preserve the existing recovery image and a separate
stock recovery route. The Linux filesystem will replace encrypted
Android user data. No build or test target performs this step.

The initial deployment must check the entire written image against the
private manifest **before mounting it**. Use a private authenticated
session for the phone's own files. The installation contract is as follows.

* Place only the dedicated operator public key at `/etc/r8q-operator.pub`.
  Use the same public key as the RAM rescue. Owner root, mode 0600.
* Provide this phone's firmware privately under `/usr/lib/firmware`.
  The QCA6390 path uses `qca6390/amss20.bin`, `m3.bin`, the board data
  files and the regulatory file from the exact vendor firmware. Keep the
  matching `wlan/qca_cld/WCNSS_qcom_cfg.ini`. Never substitute another
  phone's calibration data or redistribute the blobs.
* Place the [private network profile](physical.md#prepare-the-private-wireless-profile)
  at `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf`, owned by root
  with mode 0600. Do not paste a password in a shell command.
* Set `/etc/r8q-id` last, using the exact deployment file from the
  rescue build. Sync and unmount cleanly. The UUID and marker identify
  the deployment and carry no secret or proof of authenticity.

The [users service](../config/phone/r8q-users) prepares the SSH login,
sets both home directories to 0700, verifies the effective SSH
configuration and leaves the server identity local to the handset.
The dedicated `operator` key is an **administrator
credential**. [Its sudo policy](../config/phone/r8q-admin) grants full
administration without a password. Keep it private. The `agent` account
is separate and has no sudo policy. The [terminal unit](../config/phone/r8q-terminal.service)
starts an empty tmux session. A reboot recreates an empty session.
Checkpoint real jobs explicitly before expecting them to resume.

The [radio service](../config/phone/r8q-radio) checks the WLAN device
number against sysfs. The downstream
[qcacld driver](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_main.c#L15760-L15820)
requires a three-byte ON request at `/dev/wlan` to load the driver.
wpa_supplicant manages association and rescans. systemd restarts a failed
process and networkd requests an address on the wireless link.
Measure a real disconnection and recovery before relying on it.

Tailscale starts with fresh local state. Enroll this node with its own
identity and check the private network's access rules. Never copy the
workstation's state. Enroll each authorized SSH client's own public key
or use an approved, separately tested tailnet SSH policy. Enrollment,
LAN access, access over the tunnel and access without USB are distinct
checks.

## Power and temperature

The board kernel initially selected `performance` for all three
`qcom-cpufreq-hw` policies. Their observed frequencies were 1,804,800,
2,419,200 and 2,841,600 kHz. The [power unit](../config/phone/r8q-power.service)
checks the board, root device and all three policies before selecting
[`schedutil`](https://docs.kernel.org/admin-guide/pm/cpufreq.html#schedutil).
An idle reading then showed 300,000, 710,400 and 844,800 kHz. Measuring
energy use requires a separate test.

For a plugged-in server the [boot script](../config/phone/r8q-power)
requests an 80% ceiling via Samsung's [battery driver](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/battery_v2/sec_battery.c#L5639-L5681).
It preserves tighter caps. The driver handles the two-point hysteresis.
On a full battery the status changed to `Not charging` with USB power
still present. The cap will not drain a full battery to 80% on command.
No current limit, voltage limit, thermal trip or charger firmware was
modified. Check the charge status on the actual power source. Continuous
use, charge cycling and recovery from an empty battery need separate
observation.

```sh
systemctl is-active r8q-power r8q-health.timer
cat /sys/devices/system/cpu/cpufreq/policy*/scaling_governor
cat /sys/class/power_supply/battery/{batt_full_capacity,capacity,status,health}
r8q-status
r8q-health
journalctl -b -u r8q-health.service -o cat --no-pager | grep '^{' | tail -5
```

Run [r8q-status](../tools/phone_status.py) as `operator` for a
read-only report. It checks the root, active units, radio, time,
tailnet status and the health timer. It returns 1 if a check is
incomplete. Give DHCP, NTP and the first health sample time after
a restart. It includes only fixed check names, flags, selected metrics
and an allowlisted charge state. Tailscale peers, addresses, SSIDs,
machine identities and log lines stay local. The history covers the
most recent 6,000 journal lines for the health service in this boot,
subject to log rotation. A gap over 150 seconds makes a sample stale.
Use a new SSH session from another machine to test actual reachability.

The health samples use millidegrees Celsius for CPU/SoC zones,
tenths of a degree Celsius for battery temperature, and microvolts
for battery voltage. The timer samples about once a minute. Heat
between samples can go unobserved. Journals are private and bounded
by [the journald configuration](../config/etc/systemd/journald.conf.d/60-r8q.conf).

## Development tools

```sh
make clients
tools/builder tools/phone-clients
(cd .local/work/physical && sha256sum -c clients.sha256)
```

The [payload](../tools/phone-clients) includes Node.js, npm, Codex,
Copilot, Vercel, Supabase and AI Memory from the project's ARM64 inputs.
Git, GitHub CLI, Python and tmux belong to the base. Transfer the payload
only to the authenticated target. Check the private digest, inspect the
archive and install the `usr/local` and `opt/clients` trees there under
root ownership. Open a shell with `sudo -iu agent` and attach with
`tmux attach -t hub`. Authorize providers separately. No credential,
production trigger or duplicate job ships with the archive.

Check `systemctl --failed`, `systemctl is-active ssh tailscaled r8q-radio`,
`/usr/local/bin/r8q-health` and the health timer locally. Keep logs and
agent sessions private. Record a real edit, test and commit on the phone,
a reboot without button presses and a second check from an independent
client with the cable disconnected before claiming a working server.

## Radio bring-up

The first [native boot](physical-boot.md) exposed three distinct stages.
Keep the ARM64 tools, wireless data and user credentials separate. A
running systemd unit can be blocked in the kernel while writing to the
radio device. Check the netdev and address as well.

```sh
systemctl show -p ActiveState -p SubState -p NRestarts r8q-qrtr r8q-wlfw r8q-radio
test -d /sys/class/net/wlan0
test "$(cat /sys/class/net/wlan0/operstate)" = up
ip -4 -o addr show dev wlan0 scope global | grep -q ' inet '
```

1. **Service discovery.** The PCIe device reported `17cb:1101`.
   The MHI transport reached mission mode and exposed IPCR, but CNSS
   timed out waiting for firmware readiness. This 4.19 tree has QRTR
   sockets and transports and requires a userspace name server.
   Build [linux-msm/qrtr at 6d950d2](https://github.com/linux-msm/qrtr/tree/6d950d26e50d9ea3607510308fdd653bccc54400)
   with [the pinned wrapper](../tools/phone-qrtr). This is the last
   revision before removal of the daemon. The [name service](../config/phone/r8q-qrtr.service)
   runs before the radio and uses the kernel's local node ID. On the
   phone, `qrtr-lookup` then found service 69, version 1, instance 1,
   on node 7. The kernel immediately reported a WLFW QMI connection.
2. **Firmware indications.** The original DT contains
   `cnss-daemon-support`. The [CNSS host capability code](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/net/wireless/cnss2/qmi.c#L204-L210)
   announces two clients. A boot with QRTR alone timed out twice.
   Subscribing a second client to status notifications immediately
   produced memory-ready and initialization-done indications. The
   [Debian listener](../src/wlfw.py) uses the
   [WLFW v01 message layout](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/net/wireless/cnss_utils/wlan_firmware_service_v01.c#L536)
   with its own client ID. It waits for the local name service, validates
   the announcement and subscribes again after a service departure.
   All board, calibration and regulatory transfers remain with the driver.
   The next boot reached FW_READY during the first five seconds.
3. **Host probe.** The original build then returned `-14` on the host
   probe. The [WLAN probe](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_driver_ops.c#L435-L456)
   can return that value on a difference between WLAN and IPA SMMU
   state. WLAN reported active stage 1 translation. The packet accelerator
   remained offline. A single manual attempt to load the original IPA
   firmware caused a kernel panic. The saved console contained corrupt
   bytes, a failed IPA firmware load, result `-22` and an assertion. The
   exact reason for the firmware load failure is unknown. **Do not start
   IPA on this configuration.** The trial marker returned the device to
   RAM, where SSH worked and ext4 completed journal recovery.
4. **Standalone WLAN.** The [kernel changes](native-build.md#kernel)
   kept WLAN stage 1 translation active without qcacld IPA offload.
   The fourth Debian boot produced a usable `wlan0`, DHCP, DNS, NTP
   and a key-authenticated SSH connection over Wi-Fi. With a second
   session over USB, blocking Wi-Fi for eight seconds removed carrier
   and the address. Unblocking it restored the same association and
   IPv4 in 3.02 seconds. A fresh SSH connection succeeded. This tests
   local radio interruption. Outages at the access point or ISP can
   have different recovery times.

Do not publish system journals or pstore contents. They can contain
device identifiers, network details and memory addresses.

## Stable wireless identity

On two boots the kernel reported that no platform MAC address was set.
The fallback address and IPv4 lease changed between boots. On an
accepted CVJ1 installation lacking its own table, the reviewed
[generator](../tools/phone_wlan_id.py) can create one **on that phone**.
Use it only after checking the board, boot marker and firmware directory.
The directory must belong to root and have mode 0700. Keep a second
session over USB while changing the radio configuration.

```sh
sudo python3 -I tools/phone_wlan_id.py
```

The generator creates a local unicast address and writes a mode 0600
`/usr/lib/firmware/wlan/qca_cld/wlan_mac.bin` through a temporary file
and an exclusive hard link. It refuses an existing table. Never reuse
the generated file on another device. Run the reviewed tool from a
trusted path. For deployment from a workstation supply the script on
standard input to `sudo python3 -I -` over authenticated SSH.

On the next boot the [driver parser](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_cfg.c#L221-L339)
accepted the table. The [station setup](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_main.c#L6386-L6403)
then cleared the local bit. This also changed the address used to derive
the P2P address. The [small driver fix](../kernel/kona-wlan-id.patch)
keeps the primary provisioned address intact. A comparison of all six
bytes with the live interface succeeded after the next kernel update.
DHCP still controls lease assignment. Use the tailnet for a stable
management endpoint.
