# Build the ARM64 lab

The reference host is x86-64 Linux. Use Bash, GNU Make, Git, Python 3.11+,
curl, xz, tar, gzip, liblz4.so.1, a C compiler and Docker Engine. ADB is optional.
On Debian and Ubuntu the LZ4 shared library is in `liblz4-1`. The pinned
builder also includes it for the synthetic AP inspection tests.
Run the commands as an ordinary user with an existing, authorized Docker
installation. Do not add users to a privileged group just to run a build.
Budget several GiB of free space and allow time for cross-compilation.

```sh
make test
make builder
make test-builder lint
make health
make verify-kernel
make dtb
make kernel
```

`make test` uses the host tools. If the device-tree utilities are
unavailable it skips tests requiring them. `make test-builder` runs
the same suite with the pinned tools and no phone access.

The builder targets x86-64 Linux. Its Debian 13 base is pinned by image digest.
The [APT sources](../buildenv/debian.sources) use the Debian and Debian security
[snapshots](https://snapshot.debian.org/) at 20261220T000000Z. Apt requires
the Debian archive signatures and package hashes. Metadata expiration is
disabled only for these two historical sources inside the build image.
The build compares the full installed package list with the
[267 recorded versions](../buildenv/packages.lock) and stops on drift.
Refresh the base, snapshots, package list and measured outputs together
after reviewing changes. Use current, supported packages for a deployment.

The regular build container runs as the caller without networking, extra
capabilities, a Docker socket or ADB. Its source mounts are read-only. The
Debian foreign bootstrap runs in a separate networked disposable container
with no host mounts. No privileged container or host binfmt registration
is needed.

`JOBS=2`, `LAB_CPUS=2` and `LAB_MEMORY=2400m` are the defaults for the offline
builder. Lower the CPU limits if the workstation is busy. Avoid concurrent
kernel targets that share the output directory.

## Compare a reproduction

After `make kernel`, `make early` and `make rootfs`, run `make verify-artifacts`.
This checks the [recorded SHA-256 values](../lab/reproduction.sha256) for
the kernel, both device trees, resolved kernel configuration, early archive,
health utility and the build and guest package manifests. Build from a clean
checkout and investigate any mismatch. Do not overwrite expected digests
just to make the comparison succeed. The reference does not include a raw
filesystem or any key material. See [the measured results](validation.md#reproduction).

## Inputs and outputs

- [Linux 6.18.70](https://cdn.kernel.org/pub/linux/kernel/v6.x/) is pinned in
  [kernel/SHA256SUMS](../kernel/SHA256SUMS). The fetcher checks the archive
  on every invocation and reuses an existing extracted tree. For a pristine
  reproduction use a fresh clone. Run `make verify-kernel` before extraction
  for an additional check of the release signature. It needs GnuPG, gpgv,
  dirmngr, GNU timeout and access to kernel.org. It fetches the detached
  signature, retrieves the stable maintainer key by WKD into an ephemeral
  keyring and checks the uncompressed tar stream with gpgv. The expected
  signing fingerprint is `647F28654894E3BD457199BE38DBBDC86092693E`.
  The script never imports keys into your normal keyring. Independently
  review the [kernel.org signing guidance](https://www.kernel.org/signature.html)
  and release signer when updating either pin. The checksum still applies
  on every build, including builds without a live WKD connection.
- [The build script](../tools/kernel) filters the arm64 defconfig for Qualcomm,
  excludes optional module entries and applies the
  [headless fragment](../kernel/headless.config). Kconfig resolves the result.
  [The checks](../tests/kernel.sh) require early storage, USB, pstore, network,
  systemd and QEMU guest features. Inspect `.local/work/kernel/.config` before
  changing the hardware path.
- `.local/work/kernel/arch/arm64/boot/Image` is a raw kernel with EFI stub.
  `dts/qcom/sm8250-samsung-r8q.dtb` in that directory is a separate upstream
  device tree. See `.local/work/kernel/SHA256SUMS` and `builder.packages`.
  Verify with `(cd .local/work/kernel && sha256sum -c SHA256SUMS)`.
- No Android boot header, AVB metadata, custom UEFI, PIT, CSC, Samsung firmware
  or installable handset image is produced. **Never flash these outputs.**
  Building ath11k is insufficient to power up the Wi-Fi chip, and the upstream
  tree still lacks the required charging path. Review [board evidence](research/kernel.md).

## Verify prebuilt ARM64 releases

```sh
make verify-releases
```

This networked host step retrieves the server and optional client archives.
It performs no installation or phone operation. The [verifier](../tools/verify_releases.py)
compares each local file with [the project digest](../lab/SHA256SUMS) and
an independently retrieved release record.

- For Node.js 22.23.3, `gpgv` checks the [release manifest](https://nodejs.org/dist/v22.23.3/SHASUMS256.txt)
  against its detached signature with an isolated temporary keyring from a
  [pinned Node.js commit](https://github.com/nodejs/release-keys/tree/aa9c60e03ede6da1e133786ee621a6083b3a5e71).
  The keyring digest and signer fingerprint are both fixed in the verifier.
- For [Tailscale](https://pkgs.tailscale.com/stable/) it retrieves the
  vendor's `.sha256` file over HTTPS. For [AI Memory](https://github.com/akitaonrails/ai-memory/releases/tag/v2.6.0)
  and [Supabase](https://github.com/supabase/cli/releases/tag/v3.1.0) it
  compares the digest on exactly one [published GitHub asset](https://docs.github.com/en/rest/releases/assets)
  in the expected stable release. These three metadata checks rely on the
  upstream HTTPS services. They do not verify detached signatures.

A missing digest, API rate limit, unrecognized signer or network error
prevents a successful result. Investigate discrepancies before refreshing any
pin. npm packages have a separate [dependency lock](../lab/npm/package-lock.json)
and are outside this target.

## Optional downstream reference

Run `make reference-dt` to reproduce the
[LineageOS EUR overlay comparison](research/lineage-dt.md). The cached inputs
and all outputs remain separate from the mainline and headless DTBs.

After `make dtb` (or `make kernel`) and `make reference-dt`, run
`make check-board` for the offline verification suite. It uses the local
compiled DTBs, tests corrupted scratch copies, checks CPU thermal references
and exercises synthetic Android boot, DTBO, AP and CSC inputs. The overlay
tests take several minutes. No phone or vendor archive is needed.

## Optional Android-side smoke test

`make health` compiles a static ELF and runs the RAM check via QEMU user mode.
It does not contact ADB. On one authorized, matching stock phone only, run

```sh
python3 tools/phone.py probe
python3 tools/handset_test.py
# Optional low-duty observation for an hour
umask 077
python3 tools/handset_test.py --samples 61 --interval 60 >.local/stock-hour.jsonl
```

The second command rebuilds the ELF from this checkout. It creates a private
temporary directory under `/data/local/tmp`, uploads only the executable,
verifies its digest, runs as the ADB shell user and removes the file and
directory on exit. Keep USB attached. A lost connection or killed host process
can interrupt cleanup. Inspect only the reported test directory after
reconnecting. Do not run this script from an untrusted checkout.

`r8q-health` prints JSON. Unreadable sensors are null. Battery temperature is
in tenths of a degree Celsius, CPU/SoC thermal zones in millidegrees and
voltage in microvolts. `--check` fills and checks 4 MiB of volatile RAM once.
Elapsed microseconds include allocation and verification. Do not interpret
the result as sustainable memory bandwidth. The sample count, host elapsed
time and Android Wi-Fi association indication are added by the test runner.
This cannot verify the mainline drivers or connectivity after a reboot.
Analyze the trace using the [diagnostics guide](diagnostics.md).

## Early diagnostics and the headless DT experiment

Both `make dtb` and `make kernel` produce the upstream DTB and a separate
`.local/work/kernel/sm8250-samsung-r8q-headless.dtb`. The
[GPL-2.0-only derivative](../kernel/sm8250-samsung-r8q-headless.dts) includes
the pinned upstream DTS at build time. Its only changes disable the ADSP, CDSP
and SLPI nodes and remove their firmware-name properties. Keep remote processor
memory reserved. This avoids depending on unredistributed firmware during
early diagnostics. Validate possible power and temperature dependencies
before using it on hardware. PCIe0 stays disabled.

`make initramfs` creates `.local/work/early.cpio.gz`. The kernel's
`gen_init_cpio` fixes timestamps, owners and device nodes without root. The
[init script](../kernel/init) mounts virtual filesystems, attempts read-only
pstore access, checks for UFS, USB controllers and power supplies, emits a
health record on the console and stops. It offers no network service, writable
shell or real root filesystem. Automatic poweroff is for QEMU only. The
kernel and BusyBox are GPL-licensed. Keep this generated archive local.

See the [QEMU crash and recovery test](diagnostics.md) for the separate pstore experiment.

## Experimental board driver build

Use the same builder, source and DTS. The [additional fragment](../kernel/board-lab.config)
produces a distinct `.local/work/board-kernel/` tree. If a reference build
exists the first invocation copies it for an incremental build. The base
artifacts remain available for comparison.

```sh
make board-kernel
make board-audit
make board-early
# With the lab rootfs and the client prerequisites from docs/lab.md
make vm-board-clients MINUTES=60
```

The [static audit](../tools/driver_audit.py) walks only active DT subtrees.
It compares each compatible string, including fallbacks, to literal
Open Firmware aliases in [modules.builtin.modinfo](https://docs.kernel.org/kbuild/kbuild.html#modules-builtin-modinfo).
The contract checks the board identity and 25 selected nodes. Core
infrastructure, name-specific matches, wildcards and nodes such as OPP
tables can have no such alias. A match cannot prove binding, successful
probe, firmware availability, working interrupts or safe power management.

For a local inventory run `tools/builder python3 tools/driver_audit.py --json`.
With a full base build, add `--baseline` to see the unmet requirements.
Exit status 1 is expected for that comparison. Review the
[driver choices](research/kernel.md#board-driver-experiment) and the
[measured differences](validation.md#board-driver-experiment).
The two QEMU targets use the experimental Image with **virt's own DT**.
The server test checks the exact release over SSH after each boot.

## Verify the early ARM64 memory layout

After `make kernel` and `make board-kernel`, run `make vm-handoff`. The
[preflight](../lab/handoff.py) starts QEMU virt with CPUs paused, asks
its [monitor](https://www.qemu.org/docs/master/system/monitor.html)
for `info roms` and quits. It checks both diskless configurations using the
usual initramfs. No guest kernel executes during this test.

* Read the first 64 bytes of each [raw Image](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/kernel/head.S#L57-L73).
  Require the current ARM64 magic, zero reserved fields, a nonzero
  effective size covering the file, a zero text offset, little-endian
  code, 4 KiB pages and the physical placement flag.
* Compare the kernel and initramfs file lengths with the RAM entries
  reported by [QEMU 10.0.13](https://github.com/qemu/qemu/blob/v10.0.13/hw/arm/boot.c#L883-L922).
  Check the kernel base alignment and the DTB buffer size and alignment.
  Account for the loader stub, **effective kernel size**, initramfs and
  DTB buffer inside the same 896 MiB of guest RAM. Reject an unexpected
  entry or any overlap. This test is sensitive to the pinned monitor's
  output format.
* Expect two JSON records and `R8Q_VIRTUAL_LAYOUT_OK`. The DTB in
  these records is generated by QEMU. The board's DTB stays separate.

The [ARM64 boot protocol](https://docs.kernel.org/arch/arm64/booting.html)
also constrains memory attributes, CPU state and firmware behavior.
The checker only covers the listed properties. A virtual address map,
storage capacity and the byte offsets in an Android archive cannot
establish how the Samsung bootloader places anything in RAM. Do not
transfer these addresses to hardware.

## Validate device trees against the kernel's schemas

After the regular builder and board kernel, run

```sh
make schema-builder
make board-schemas
```

The optional [builder extension](../buildenv/schema.Dockerfile) checks
the original Debian package versions plus [nine additional packages](../buildenv/schema-extra.lock).
[dt-schema 2026.12](https://pypi.org/project/dtschema/2026.12/) runs
from a pinned wheel in a temporary directory. The checker processes the
full [Linux binding set](https://docs.kernel.org/devicetree/bindings/writing-schema.html)
and validates the compiled upstream and headless DTBs. It does not try
to build all upstream examples or lint the YAML documents.

The [test](../tools/board_schemas.py) first requires the two known
diagnostics on each original input and confirms that the video codec
is disabled. [Linux 6.18.70](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/arch/arm64/boot/dts/qcom/sm8250.dtsi#L4318-L4349)
lists four power domains, including MMCX. Its [binding](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/Documentation/devicetree/bindings/media/qcom%2Csm8250-venus.yaml#L23-L32)
allows at most three. The test then makes a separate copy of all bindings
and substitutes only the [upstream correction](https://github.com/torvalds/linux/commit/ab128251dace7f234f69a51bbe3d0b40ed9814c6)
for that schema. Both unmodified DTBs must now have no diagnostics.
A third, disposable DTB with an incorrect fourth domain name must produce
the corresponding schema error.

The original kernel sources and binaries stay unchanged. Expect
`R8Q_BOARD_SCHEMAS_ACCEPTED` and five JSON reports under
`.local/work/board-kernel`. Revisit the diagnostic expectations and
[the pins](../lab/dtschema.sha256) when changing either release.
Schema checks can find invalid properties. They cannot check board
identity, bootloader overlay selection or electrical behavior.

## Optional direct local Wi-Fi check

On Linux the ADB phone and the workstation's active `wl*` interface must be
on one private IPv4 subnet. Keep the USB cable attached. Run

```sh
python3 tools/wifi_test.py
```

The tool selects only the local workstation's address, refuses ambiguous
matches, verifies the Android route via `wlan0`, binds its local source
address and sends ten ICMP echoes. The result contains counters and latency.
It starts no listener and needs no incoming firewall change. Client isolation
or an ICMP policy may prevent a reply even if Wi-Fi is working.

## Optional unprivileged runtime check

```sh
make runtime-test
```

Requires the builder, Node 22 and npm 10 on the host, a matching stock
handset with at least 2 GiB free under `/data`, and permission to run local
code via ADB. A local archive of about 553 MiB is staged temporarily under
`/data/local/tmp`. Both the transfer and the extracted files occupy space
until cleanup. No package is installed on Android.

The [bundle builder](../tools/pack-runtime) selects the ARM64 glibc loader,
libraries and executables from the lab dependencies. The [test](../lab/handset-runtime)
runs as the ADB shell user with a clean environment and a disposable home.
Node writes the sum of squares from 1 to 10,000. Python verifies the JSON,
writes and reopens a SQLite database, then checks its integrity. Git commits
and reads the file in a new repository. The remaining tools run version
queries only. The uploader verifies SHA-256 on the phone and cleans up its
own temporary directory on exit. A physical disconnect may require inspection
of the printed directory after reconnecting. Keep USB connected.

This tests selected ARM64 programs under Android's existing Linux kernel.
A working glibc loader here does not establish systemd, privileged access,
a system root, network services or sandbox support. Do not provide account
credentials to this test.

For version queries of the additional provider clients use `make provider-test`.
This separate bundle (about 487 MiB) contains Vercel, Supabase and Copilot.
It uses the same temporary-directory and digest checks. It requests no login,
deployment, remote database access or model response. Run the two profiles
sequentially. With the explicit loader under Android, Copilot's long version
option also tries to execute that loader with a Copilot-specific flag. Its
short `-v` option reports the client version without that extra invocation.
