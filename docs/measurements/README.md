# Supervised ARM64 client measurements

These [virtual server results](../validation.md#extended-supervised-agent-runs)
come from QEMU 10.0.13 with two emulated Cortex-A76 cores, 1,536 MiB
guest RAM, a disposable Debian 13 ext4 disk per run and a local scripted
provider. QEMU supplies the device tree. **No handset ran this kernel.**
The trial windows overlap and use different CPU quotas. They cannot be
added to claim a longer continuous run or compared as a speed benchmark.

| Report | Guest and test controller revision | Requested minutes | Builder CPU quota | Builder memory limit |
| --- | --- | ---: | ---: | ---: |
| [16 hours](board-16h.json) | [4f82c0f](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/4f82c0f6e51dfda49f4da32d170919725e7d2ac9) | 960 | 1.45 | 2,800 MiB |
| [65 minutes](board-65min.json) | [84be92d](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/84be92d0cc99142910157003905e136a94f65134) | 65 | 1.08 | 2,650 MiB |
| [12 hours](board-12h.json) | [e2ee6e2](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/e2ee6e2bff813df92920d1c2dabf29b94de7c86e) | 720 | 1.19 | 2,800 MiB |

The first revision predates the [counter durability changes](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/7ebee7a).
All three used the read-only agent task. The workspace editing test
used a separate [job and protocol](../validation.md#verified-edit-and-recovery-after-a-local-commit).
Each release string was checked over SSH on first startup, after reboot
and after starting a new QEMU process from the same disk. Both long runs
used the experimental Image with SHA-256
`779c44d8ca41fc992ae53bf89728cf2b3d9749e31274ba5930f325e24e27a444`.
The [base artifact hashes](../../lab/reproduction.sha256) cover the
standard kernel and package inventory. Raw disk hashes are installation
specific.

## Reproduce a measurement

Follow the [build](../build.md) and [client](../lab.md) instructions,
including Node 22 and npm 10. In a clean checkout at the desired revision
prepare the builder, verified kernel sources, base kernel, initramfs,
rootfs and board kernel before running the example. Use one checkout
and work directory per concurrent test. Adjust the three parameters for
the selected row. Allow extra time for staging, startup and shutdown.

```sh
(
    set -eu
    umask 077
    log=$(mktemp .local/work/board-client.XXXXXXXX)
    printf '%s\n' "$log"
    LAB_CPUS=1.19 LAB_MEMORY=2800m make verify-artifacts vm-board-clients MINUTES=720 >"$log" 2>&1
)
```

Use the [summary reader at e2ee6e2](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/blob/e2ee6e2bff813df92920d1c2dabf29b94de7c86e/tools/soak_report.py)
or its unchanged successor, including for the older revision that lacks
`--hourly`. Set `LOG` to the complete private file printed above. The
following command prints a restricted summary. Review any output before
sharing it. Raw logs, test keys and installed disks stay private.

```sh
python3 tools/soak_report.py --require-board --hourly "${LOG:?}"
```

## Interpret the fields

- `cold.duration_s` uses the host monotonic clock after service readiness
  on the third boot. Each nominal minute adds one SSH observation. The
  cold baseline contributes to `cold.observations` and the aggregate RAM
  statistics. Hourly groups exclude that baseline.
- For both counters, subtract the third initial value from the final
  count to recover the cold-window advance. The canary is an independent
  small job. Its checkpoints are separate from agent completions.
- `agent_ms` measures each new task once on the guest clock, excluding
  the pause between tasks. `ram_us` measures the fill and readback of
  4 MiB. Percentiles use nearest ranks. Recompute overall percentiles
  from the original samples. Averaging block percentiles would be wrong.
- `min_available_kib` and `max_available_kib` refer to the whole guest.
  The agent peaks are cumulative within that boot. The
  [cgroup counters](https://docs.kernel.org/admin-guide/cgroup-v2.html)
  for CPU use, throttling and memory events are differences over the
  observation window. CPU use and throttling do not sum to elapsed time.
- For `hourly`, each row ends at `end_minute` and spans `minutes`
  following the previous endpoint. Row totals for progress, CPU and
  throttling sum to their corresponding `cold` fields. The last five
  minutes of the 65-minute run form a partial row.

The summaries preserve numerical evidence and internal consistency.
They cannot independently prove the origin of a log, temperature,
power consumption, client isolation, remote model quality or physical
network uptime.
