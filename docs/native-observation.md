# Checking an unattended handset over SSH

Use this test after the [first physical boots](physical-boot.md) and
[client enrollment](server.md). It measures access from another machine.
The phone's own health timer can keep working during a network outage,
so the two measurements answer different questions.

## One hour on the installed SM-G780G/DS

On 2026-12-29 the workstation opened 61 fresh OpenSSH connections over
Tailscale to the phone on [Debian boot 8](physical-boot.md#unattended-server).
All 61 completed the probe. The phone retained the same boot ID, the
radio service reported zero restarts each time and the tunnel had no
health alerts at the final check. The handset used Wi-Fi with USB power.
The [battery-only test](physical-boot.md#unattended-server) was a separate
experiment on boot 5.

| Observation | New SSH connections | Handset health timer |
| --- | ---: | ---: |
| Samples | 61 | 58 |
| First and last kernel uptime (s) | 67–3,667 | 75–3,665 |
| Longest interval between samples (s) | 60.000 | 65 |
| Online CPUs | 8 | 8 |
| Available memory (KiB) | 6,085,196–6,201,056 | 6,021,920–6,204,288 |
| Highest CPU/SoC reading per sample (°C) | 38.4–48.4 | 41.5–52.3 |
| Battery temperature (°C) | 36.7–38.3 | 36.7–38.3 |
| Battery voltage (V) | 4.320–4.324 | 4.319–4.324 |

The workstation scheduled probes over 3,600.000 seconds. The phone
timer runs independently at approximately one-minute intervals. Its
column includes journal samples in the same kernel uptime window.
Those two streams miss different peaks. A separate reading at 841
seconds of uptime, after package updates, reached 53.9 °C. None of
these figures bounds the temperature between samples.

The battery began full and reported 100% and `Not charging` throughout
the SSH survey. The 80% ceiling was still set at the end. This did not
test the start of recharging or the duration of battery-only operation.
The hour included [two development builds](native-workload.md), Debian
package updates and the idle-state experiment below. It was not a
controlled heat or power benchmark.

The first survey used a private script and pinned SSH configuration.
The public observer adds explicit CVJ1 and root checks and takes its
baseline from the first complete reply. On this run the baseline was
also checked against the boot ID recorded immediately after restart.
The report command processed the original 61 records. A separate live
run of the published collector completed two checks 60 seconds apart.

### After the measurement

Debian had marked a restart pending for `dbus`. The phone rebooted
after the hour ended. A separate SSH attempt timed out during that
transition. The next pinned connection over Tailscale returned a new
boot ID at 21.50 seconds of kernel uptime. An independent LAN login
confirmed the same new boot ID. The original host key and the three
operator public keys remained in place.

The first readiness check still lacked time synchronization. At
49.69 seconds NTP reported synchronized. The next check passed all
ten service and ten readiness checks, with zero failed units and no
pending reboot. The administrative and agent shells both used UTF-8.
The kernel restrictions, charge cap, three CPU frequency governors
and separate Codex and GitHub logins survived the restart. The terminal
service created a fresh `hub` session.
The temporary idle-state override described below reverted to the
kernel default as expected.

## Repeat a bounded test

Use a trusted workstation with Python 3 and OpenSSH. Configure the
private `r8q-debian` alias for the phone's **tailnet address** and
its independently verified host key. Keep the private client identity
on the workstation. The SSH configuration must be a regular file owned
by the caller with mode 0600. Start from the root of this repository.

```sh
umask 077
mkdir -p .local
survey=$(mktemp -d .local/ssh-observation.XXXXXXXX)
python3 tools/phone_observe.py --ssh-config .local/physical/ssh.conf
python3 tools/phone_observe.py --ssh-config .local/physical/ssh.conf \
  --minutes 60 >"$survey/samples.jsonl"
python3 tools/phone_observe.py --minutes 60 --report <"$survey/samples.jsonl"
```

Review the single check first. The [observer](../tools/phone_observe.py)
runs in the foreground. It sends no password, starts no daemon and
does not change any service. Each attempt opens a new SSH connection
with multiplexing disabled. Attempts start one minute apart using
the workstation's monotonic clock. Sixty minutes includes the first
and last observations, giving 61 attempts. The per-attempt deadline
is 24 seconds. A failed connection, failed service check or malformed
reply leaves a failed observation in the time series. There is no
automatic retry to mask a failure.

The check expects the CVJ1 kernel command line, internal root, systemd,
the radio service, an active wireless link, power service, health timer
and Tailscale. It compares the boot identifier in memory, checks the
radio restart count and records selected numeric fields from
`r8q-health`. The observer discards raw SSH errors and device identifiers.
Keep local files private. Review any data before publishing it.

For an experiment on this unit, a battery reading of 42 °C, a CPU/SoC
zone at 82 °C or a battery health flag other than `Good` stops the
observer for review. These are test cutoffs. The observer cannot control
or protect the charger. The report exits unsuccessfully for a truncated
series, failed attempt, cut-off, non-running system, boot change,
non-increasing uptime, change in the radio restart counter or an attempt
starting more than two seconds off schedule. A passing report covers
sampled instants. It cannot exclude brief interruptions between them.

## Idle states and the eighth Debian boot

The [Kona board configuration](research/kernel.md#idle-policy-also-depends-on-userspace)
disables low-power state selection early in boot. On the tested kernel
the command line included `lpm_levels.sleep_disabled=1`. The driver was
`msm_idle` with governor `qcom`. All eight `state1` directories reported
`C1` with `disable=0`, but none showed an entry. A separate gate in the
[Qualcomm driver](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/cpuidle/lpm-levels.c#L670-L690)
checks the global parameter.

The measured trial changed only that runtime parameter to `N` for 30
seconds after confirming all eight rail-collapse policies were enabled.
The [Kona post-boot script](https://github.com/LineageOS/android_device_samsung_sm8250-common/blob/54e65dd2285e7135e9f26782f902eb7d27dd992a/init/init.qcom.post_boot.sh#L5681-L5689)
uses the same value. All eight C1 entry counters advanced, with 219.16
CPU-seconds summed across the cores. The kernel reports each CPU's
[idle time](https://docs.kernel.org/admin-guide/pm/cpuidle.html) in
microseconds. These counters cannot establish physical rail state
or energy savings. SSH remained usable. The trial restored `Y`,
then a second temporary test selected `N` at 721 seconds of uptime.
This was a runtime change on one phone. It did not edit the boot
image, initiate system suspend or change the thermal limits.

```sh
cat /sys/module/lpm_levels/parameters/sleep_disabled
cat /sys/devices/system/cpu/cpuidle/current_driver
cat /sys/devices/system/cpu/cpuidle/current_governor_ro
cat /sys/devices/system/cpu/cpu?/cpuidle/state1/usage
```
