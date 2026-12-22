# Boot and failure diagnostics

## Before a hardware boot

Save a private [hardware report](hardware.md), the exact Git commit,
kernel configuration, device tree, hash manifests, build logs and the
[stock recovery checklist](recovery.md). Rehearse the two physical modes.
Keep the recovery computer powered. Remove any identities from shared reports,
including console dumps, network addresses and USB serials.

Start with the two diskless tests after `make kernel`.

```sh
make early
make pstore
```

The normal [early init](../kernel/init) emits `R8Q_EARLY_START`, identifies
the board family, checks for selected devices and runs a fixed-size memory
test. It distinguishes an unavailable pstore filesystem from a failed mount.
`R8Q_EARLY_OK` describes the memory test only. The QEMU harness also checks
the board, architecture and pstore mount. A mounted filesystem can be empty
even when persistence is broken.

The [separate virtual crash test](../lab/pstore.py) runs the same Linux
Image on QEMU virt without disks or network. The last MiB of the VM's 896 MiB
RAM is excluded from normal allocations. The harness reads the record, console,
ftrace and pmsg sizes from the compiled headless DTB. It uses a virtual address
range specific to the guest. See the [Linux ramoops documentation](https://docs.kernel.org/admin-guide/ramoops.html).

1. A dedicated [test init](../lab/pstore-init) checks PID 1, the QEMU compatible
   string, a test flag and a registered ramoops backend.
2. It writes a console marker and exits with status 7. This deliberately
   panics the **guest** kernel. A two-second panic timeout restarts the VM.
3. A second boot mounts pstore read-only. Both the previous panic text and
   console marker must be present. The host checks for precisely one expected
   panic, two starts and the final markers. It aborts a loop or timeout.
4. Expect `R8Q_PSTORE_TEST_OK`. Review `.local/work/pstore.log` privately.
   The crash-only archive is `.local/work/pstore.cpio.gz`. Never boot this
   archive on a handset. It is separate from `early.cpio.gz`.

This establishes the capture path during one emulated warm reset. On r8q the
reserved area is at a different address. The boot chain may overwrite it or
reset memory. The stock Android shell could see the ramoops node but could
not read pstore. Never rely on RAM retention after a power loss. Before any
real kernel experiment, resolve the conflicting memory maps in the
[board notes](research/kernel.md) and arrange an independent observation
channel. A console reported by a kernel source file does not establish
physical access to a UART or its signal voltage.

## Recover from a missed heartbeat in a diskless VM

A [service watchdog](lab.md#recover-a-stalled-agent-and-bound-repeated-failures)
needs PID 1 to run. To test recovery when userspace stops making progress,
a separate QEMU fixture arms an emulated **Intel 6300ESB** PCI timer. This
device serves only as a test double. It is absent from the r8q board
profile. For the actual Qualcomm timer and driver side effects, read
[the power comparison](research/kernel.md#cpu-idle-and-hardware-watchdog-comparison).

After `make kernel`, use the two targets below. Do not install the resulting
archive, run its init on a host or attach storage to this test.

```sh
make timer-kernel
make vm-timer-reset
```

1. A separate [kernel fragment](../kernel/timer-lab.config) and
   [initramfs](../tools/timer-reset) are used with QEMU virt, 896 MiB
   RAM, no disks and no network. The [launcher](../lab/vm.py) specifies
   [reset on timeout](https://www.qemu.org/docs/master/system/qemu-manpage.html)
   and a local QMP socket inside the build container's temporary directory.
2. [Guest init](../lab/timer-init) checks PID 1, the emulated board,
   the boot argument, kernel suffix and the sole timer's PCI IDs,
   driver identity, eight-second timeout and inactive state. It requires
   a registered pstore backend. Initially the driver must report a zero
   boot status and no previous console record. The guest sends just one
   heartbeat, writes its final marker to the kernel log and keeps the
   timer open until it expires.
3. The [observer](../lab/timer_reset.py) negotiates
   [QMP](https://www.qemu.org/docs/master/interop/qmp-spec.html) and
   receives [WATCHDOG followed by RESET](https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html#event-WATCHDOG).
   It sends no reset command. It aborts on a repeated event or timeout.
4. [QEMU's timer](https://github.com/qemu/qemu/blob/v10.0.13/hw/watchdog/wdt_i6300esb.c#L183-L207)
   latches a reset flag. On the second boot, the
   [Linux PCI driver](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/watchdog/i6300esb.c#L270-L285)
   translates it to [WDIOF_CARDRESET](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/include/uapi/linux/watchdog.h).
   The driver keeps its PCI reference separately and [does not set a
   watchdog parent](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/watchdog/i6300esb.c#L289-L322).
   The fixture checks its PCI binding and the watchdog class independently.
   The guest must report 32, read back the previous console marker and
   power down. The host requires two starts with no kernel panic and
   a final QMP guest shutdown event. Expect `R8Q_TIMER_RESET_OK`.

Before attaching the PCI timer the launcher boots once without it. The
expected `R8Q_TIMER_DEVICE_MISMATCH` is the negative control. Arming the
timer during that run or omitting the marker fails the test.

This experiment does not measure Qualcomm timer operation, recovery from
a physical CPU stall or restart when USB power returns. The host bounds
VM execution. A real board would require independent supervision and
a verified recovery route.

## Inspect driver bindings without a root disk

After `make board-kernel`, run `make vm-bindings`. This creates a separate
`bindings.cpio.gz` and uses the experimental board kernel on QEMU virt.
The [test init](../lab/bindings-init) requires a QEMU compatible string,
a test argument, PID 1, the separate kernel suffix and no virtio root disk.
The VM has its own four-node list. It never receives a Samsung DTB.

The [read-only observer](../src/bindings) consumes a trusted node table
on standard input. It checks the root compatible list, the primary compatible
of each node and the status of its ancestors. For each active node it
compares the target of each bus device's `of_node` link with the actual
node in `/sys/firmware/devicetree/base`. It then checks for a
[driver link](https://docs.kernel.org/driver-api/driver-model/binding.html).
Only the paths from the input table and the classifications appear in
the report.

| Result | Meaning at the time of the observation |
| --- | --- |
| `missing`, `mismatch`, `disabled` | The node is absent, the primary compatible differs or cannot be read, or the node or an ancestor is inactive. |
| `unseen` | No accessible bus link points to this DT node. Some subsystems do not expose one. |
| `unbound`, `bound` | One bus device points to this node and lacks or has a driver link. |
| `multiple N M` | N bus devices point to the node and M have driver links. Linux can [reuse a parent's firmware node](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/drivers/tty/serial/serial_base_bus.c#L64-L81). |

The [generator](../lab/bindings.py) also writes
`.local/work/board-kernel/r8q.nodes` from the same 25 paths used by the
[compiled alias audit](build.md#experimental-board-driver-build). A future
trusted Linux environment could run `sh src/bindings < r8q.nodes` with
BusyBox ash or Debian dash and access to sysfs. The family declaration
cannot distinguish target variants or confirm the retail model. A link can
appear while probing. Capture again once devices settle and test actual
functions separately. No physical binding report has been obtained.

## USB serial diagnostics without a root disk

```sh
make usb-kernel
make early-usb
```

The [test init](../lab/early-usb-init) requires the virtual board, the
USB lab kernel, an explicit test flag, a dummy controller and no VirtIO
root disk. It uses [configfs](https://docs.kernel.org/usb/gadget_configfs.html)
to create one [serial function](https://docs.kernel.org/usb/gadget_serial.html)
on the internal controller. The simulated device writes a health report to
`ttyGS0`. The simulated workstation reads it from `ttyACM0` with a timeout.
Both ports run in raw mode. The guest compares the complete JSON line
byte for byte, closes the ports, detaches and waits for the host device
node to disappear. It repeats the process on the same boot.

The [controller](../lab/early_usb.py) requires both transfers in order, newer
uptime on the second one and a successful memory test in each. Expect
`R8Q_EARLY_USB_ACCEPTED`. The test uses no login, network, real USB device
or firmware. Its archive `early-usb.cpio.gz` is separate from the normal
early image. An actual phone implementation still needs a working DWC3
controller, correct port role and PHY, approved USB identifiers, an
independent host receiver and verified electrical behavior. No hardware
controller is selected by this experiment.

## Offline CPU temperature checks

Both `make dtb` and `make kernel` inspect the headless DTB. The
[thermal test](../tests/thermal.py) resolves phandles, the numeric references
between nodes in the compiled tree. It checks the eight CPUs against the
three [SM8250 frequency domains](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L6266-L6300)
and checks the twelve [CPU sensor zones](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L6301-L6816).
Cores 0 to 3 each have one zone. Cores 4 to 7 have separate top and bottom
zones. Both passive trips in each zone must reference the expected CPU
cooling group. The two passive trip values must precede the critical trip.
The test does not set or recommend operating temperatures.

The reference DTB passed. The [negative checks](../tests/thermal-negative.sh)
disabled the sensor, replaced a cooling target and changed a critical trip
to passive on separate temporary copies. Each change failed the test.
The original file's SHA-256 remained unchanged. The kernel tests also require
built-in CPU frequency control, thermal framework, Qualcomm TSENS and the
SPMI temperature alarm.

For real commissioning, inventory the [thermal sysfs entries](https://docs.kernel.org/driver-api/thermal/sysfs-api.html),
check sensor names and sample freshness, and correlate cooling activity with
observed frequency changes and an external instrument. Verify the
[power supply readings](https://docs.kernel.org/power/power_supply_class.html)
and charging safeguards independently. The battery, USB connector and
charger are separate from the CPU zones. Missing battery telemetry, unclear
units or a sensor stuck at a fixed value need investigation before a load
test. Never force trips, write to charging registers or disable a cooling
device to test the monitor.

## Once a trusted Debian system boots

Use the first working channel to review evidence before repeated reboots.
The [systemd profile](lab.md) keeps bounded journals and requests external
pstore archiving while retaining the original records during bring-up.

```sh
systemctl --failed
journalctl --list-boots
journalctl -k -b
journalctl -b -1 -p warning
journalctl -b -u r8q-health.service -u 'r8q-job@*'
systemctl list-timers r8q-health.timer
systemctl status systemd-pstore.service
ls -l /sys/fs/pstore /var/lib/systemd/pstore
```

Some queries need administrator access. Empty pstore and a missing previous
journal are inconclusive. Journal storage may not have been available.
An abrupt hang can stop CPUs before a panic. Capture time from the observer
alongside remote uptime and job checkpoints.

| Observation | Investigate first |
| --- | --- |
| No early marker | Verify boot-chain acceptance and console routing. Check kernel/DTB pairing. Return to the rehearsed recovery path. |
| Memory test succeeds but UFS is absent | Check UFS PHY, clocks, regulators and power domain. Avoid formatting and automatic repair. |
| USB works but Wi-Fi is absent | Inspect PCIe power, board data and ath11k logs. Preserve the USB channel. |
| SSH accepts a connection but cannot execute a command | Compare heartbeat, load, thermal readings and process progress. ICMP alone cannot rule out a stalled CPU. |
| Job restarts repeatedly | Inspect exit code, cgroup memory events, disk space and dependencies. Keep the retry cap. |
| Resets, charging faults or unexplained heat | Stop the test. Return to the known boot path and check the charging stack before adding load. |

## Distinguish battery draw from wall power

The [Linux power sampler](../tools/energy.py) needs Python 3.11+ and
read access to the local [power supply class](https://docs.kernel.org/power/power_supply_class.html).
Run it as an ordinary user on the Linux host being measured. It reads
a small set of public attributes without recording device names, battery
serials or network identifiers. Device-scoped peripherals are excluded.
It does not control charging, frequency limits or power sources.

```sh
python3 tools/energy.py
# For a 10-minute observation, keep output outside Git.
(umask 077; mkdir -p .local/work && python3 tools/energy.py --samples 11 --interval 60 >.local/work/energy.json)
```

A single snapshot shows available readings. With multiple observations,
the sampler estimates mean **battery** discharge in microwatts only for
one present battery reporting discharging, with recognized external
supplies offline, a measured decrease in `energy_now` and continuous
sampling. It uses the actual elapsed time including suspend. A gap above
1.5 intervals, a counter increase, ambiguous supply status or unresolvable
drop suppresses the estimate. Charge in microampere-hours and percentage
cannot substitute for energy in microwatt-hours. Readings are sequential,
so a brief change between samples can escape observation.

A plugged-in computer can report zero battery power while the CPU runs.
To compare the complete Lenovo and Galaxy systems, measure input energy
with the same external meter at the wall, including each power adapter.
Hold the workload, network conditions, observation period and initial
and final charge state as close as possible. Compare watt-hours at idle
and per completed task across repeated trials. Record failures, backlog and
temperature alongside the energy readings. These values remain unknown
for the phone running native Linux.

## Analyze the optional stock observation

```sh
python3 tools/summary.py --samples 61 --interval 60 <.local/stock-hour.jsonl
```

The [summarizer](../tools/summary.py) checks sample order, requested timing
within three seconds, continuity of uptime and a verified 4 MiB check per
record. It reports ranges, coverage and the nearest-rank 95th percentile.
Exit 1 means an incomplete or inconsistent trace. Exit 2 means an unavailable
or missing link observation. Android Wi-Fi association and USB power are
sampled indicators. These observations cannot establish packet delivery,
network continuity between samples or charging control by another kernel.
