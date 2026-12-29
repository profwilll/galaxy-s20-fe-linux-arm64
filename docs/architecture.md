# Architecture and decisions

The service target is a single SM-G780G/DS development host. The workstation
must remain able to build, observe and recover it independently. The public
repository contains source, package locks, experiments and reproducible tests.
Individual machines hold their own state, accounts and private artifacts.

```mermaid
flowchart LR
    W[Linux workstation] --> B[Unprivileged cross-build]
    B --> K[Raw arm64 Image]
    B --> D[Upstream and headless DTBs]
    B --> I[Diagnostic initramfs]
    B --> R[Debian arm64 base]
    K --> Q[QEMU virt with its own DT]
    I --> Q
    R --> Q
    Q --> S[Disposable server tests]
    W --> A[USB and stock Android observations]
    D --> C[Offline comparison with board evidence]
    A --> C
    C --> H[CVJ1 downstream kernel and stock DTBs]
    H --> T[USB rescue on the handset]
    T --> F[Native Debian on UFS]
    R --> F
```

### 1. Separate the upstream lab and the running handset

The [merged CVJ1 tree](physical.md) exposed differences in reserved
memory. The [physical boot](physical-boot.md) therefore used the
downstream board drivers and unmodified Samsung DTB set. The upstream
kernel remains the longer-term porting target. Review the downstream
kernel's age before exposing services.

Use the pinned [Linux build](build.md) for the ARM64 server and virtual
tests. It has a board description, UFS and USB support for the family and
can supply the namespaces, cgroups and TUN required by the profile.
The [observed stock kernel](hardware.md) omits several of those features.
It supplied working power management and Wi-Fi under Android.
Keep its downstream implementation as the reference for board wiring,
charger policy and firmware dependencies.

### 2. Separate hardware identification from boot packaging

The [research record](research/kernel.md) covers the exact variant, the
related 5G port, bootloader requirements, the downstream Android header
format and upstream device trees. No observed A/B recovery route exists.
A writable Android partition, a working EFI stub or a shared codename
cannot establish a safe boot path. Preserve the known stock recovery
and bootloader chain while investigating firmware and device tree selection.
Do not assume a PC-style firmware menu or a temporary fastboot boot command.

The first hardware objective is a supervised, **diskless** diagnostic boot.
Even that could require unlocking and writing a boot partition. The
[restore checklist](recovery.md) and specific owner authorization come
first. Require an observable console or retained crash evidence, a verified
memory map and a thermal and charging safety review. The current diagnostic
init does not manage the battery. A missing console must never be treated
as a successful boot. No phone boot image is generated.

### 3. Keep operating system installation separate

Debian 13 arm64 minbase provides systemd and a signed package archive.
A foreign first stage and an offline ARM64 second stage avoid running
target binaries in a privileged host chroot. The [lab](lab.md) builds
a file-backed ext4 **virtual** disk. This choice leaves the real root
location and filesystem open. A hardware installation must preserve
board-specific data, independently back up recoverable state and verify
storage and reset behavior before accepting persistent writes.

The candidate profile separates infrastructure and workloads.

| Function | Responsibility | Failure signal |
| --- | --- | --- |
| systemd and persistent journal | Start services, bound job resources and retain recent evidence | Failed units or lost previous boot records |
| Operator and tmux | Public-key remote shell, repository and terminal sessions | Rejected valid key, accepted unauthorized key or lost session |
| Tailscale and OpenSSH | Private network access and separate host/user verification | Missing TUN, lost peer route, stale identity or no remote command progress |
| Per-job service | Isolated non-root identity, persistent checkpoint and bounded retry | Repeated restart, OOM event or unchanged checkpoint |
| Health timer and pstore | Memory, CPU, sensors, power and crash data when available | Stale sample or absent records after a known test crash |

### 4. Commission the server in stages

Do not enroll accounts during hardware bring-up. Keep test keys disposable,
production credentials off the lab disks and the Lenovo as the sole owner of
existing scheduled jobs. See the [migration plan](hub.md).

1. Confirm the [physical identity and restore path](recovery.md), firmware
   provenance, transport permissions and post-change rollback constraints.
2. Verify the kernel can start on the exact board with no writable root.
   Confirm RAM reservations, storage enumeration, timers and early logs.
3. Demonstrate independent USB diagnostics, thermal sensor plausibility,
   charger protections and controlled shutdown. Resolve missing sensors
   and unexplained heating before load testing.
4. Validate a separately approved storage plan. Exercise sync, remount,
   cold starts, restart after interruption, filesystem checks and restoration
   of a test backup. Measure sustained I/O, temperature and power externally.
5. Validate Wi-Fi association after cold starts, reconnection after an access
   point outage and independent SSH recovery. Exercise long idle and load
   intervals, including real remote commands and checkpoint progress.
6. Start with disposable repositories and minimum-scope accounts. Test a real
   sandboxed task, revocation, storage exhaustion and operator recovery.
   Compare results to the workstation before transferring a workload.
7. Require a supervised extended run covering power changes, network loss,
   log rotation and a controlled job failure. Set workload-specific acceptance
   limits from measured hardware and manufacturer guidance before unattended use.

Use the [validation record](validation.md) to distinguish completed checks
from these commissioning requirements. A clean VM shutdown cannot establish
that physical storage, battery protection or restart after loss of power works.
