# Upstream sources and licensing

The [MIT license](LICENSE) covers original project work unless a file carries
another license. The [headless board file](kernel/sm8250-samsung-r8q-headless.dts)
uses [GPL-2.0-only](LICENSES/GPL-2.0-only.txt). The license text is the
`License-Text` section from the verified Linux 6.18.70
[GPL file](https://github.com/gregkh/linux/blob/faea3d7bf80f735e5d82e7aff9702cf9001fdb07/LICENSES/preferred/GPL-2.0).
No project license changes the terms of upstream code, packages or firmware.

| Source | Use and traceability |
| --- | --- |
| Linux stable | [Release digest](kernel/SHA256SUMS), [signature check](tools/verify-kernel) and [source review](docs/research/kernel.md). The board file includes the original GPL-2.0-only r8q tree and disables three DSPs. The downloaded upstream tree remains unmodified. |
| Board schemas | [dt-schema 2026.12](https://pypi.org/project/dtschema/2026.12/) under its BSD license and a separate [Linux SM8250 Venus binding](https://github.com/torvalds/linux/commit/ab128251dace7f234f69a51bbe3d0b40ed9814c6) under GPL-2.0 or BSD-2-Clause. [Local comparison only](docs/build.md#validate-device-trees-against-the-kernels-schemas), with [pinned hashes](lab/dtschema.sha256). |
| LineageOS / Samsung Qualcomm | [160 recorded input hashes](kernel/lineage.sha256) and [source commit and merge method](docs/research/lineage-dt.md). Only checksums and build instructions are tracked. Keep the original files and their license headers together when reviewing them locally. |
| Historical AUCB mirror | [65 input hashes](kernel/aucb.sha256) and a [pinned source comparison](docs/research/lineage-dt.md#compare-a-historical-419113-source-tree). The mirror attributes the tree to a previous release. Provenance remains unconfirmed. Only hashes and analysis are distributed. Preserve the original file licenses and notices in local copies. |
| r8q-arch and Mu-Silicium | [Pinned references and limits](docs/research/kernel.md#what-to-reuse-from-the-5g-port). Used for comparison. This project does not bundle their installers, UEFI binaries or charge-control services. |
| Debian | [Builder packages](buildenv/packages.lock), [ARM64 input digests](lab/debian.sha256) and [snapshot selection](docs/lab.md). Consult each package's copyright file under `/usr/share/doc`. The builder, BusyBox archive and guest disks remain local. |
| Handset console | The [optional terminal](docs/console.md) links against Debian's libdrm and libvterm. It renders with Pillow and the system DejaVu fonts and attaches to tmux. These packages, fonts and generated binaries stay on the handset. Refer to the installed Debian copyright files for the individual licenses. |
| Qualcomm IPC Router | [linux-msm/qrtr at 6d950d2](https://github.com/linux-msm/qrtr/tree/6d950d26e50d9ea3607510308fdd653bccc54400) supplies the 4.19 userspace name service and lookup tool. The [build wrapper](tools/phone-qrtr) checks the source archive and retains the BSD license for the handset. The [WLAN listener](src/wlfw.py) uses the existing Linux QIPCRTR socket API and the pinned kernel's WLFW message definitions. |
| Wireless regulatory data | [Debian package](https://packages.debian.org/trixie/wireless-regdb) pinned by [digest](lab/regdb.sha256) and checked against the [signed snapshot](tools/verify-regdb). The emulated Wi-Fi profiles copy the upstream data, signature and ISC notice into disposable VMs. No radio firmware is supplied. |
| UFS and GPT | [QEMU UFS device source](https://github.com/qemu/qemu/tree/v10.0.13/hw/ufs) in the pinned Debian emulator and the [UEFI GPT layout](https://uefi.org/specs/UEFI/2.10/05_GUID_Partition_Table_Format.html) inform the [storage test](docs/research/ufs.md). The synthetic Python fixture is original project code. No device images or emulator code are vendored. |
| PIT layout | [Heimdall and samloader-rs references](docs/recovery.md#read-a-csc-partition-table-without-applying-it) inform a read-only Python comparison. The repository includes synthetic tests only. No upstream partition table or flasher is bundled. |
| LZ4 | The offline AP reader calls the [liblz4 1.10.0 frame API](https://github.com/lz4/lz4/blob/v1.10.0/lib/lz4frame.h) from the pinned Debian environment. See the [library license](https://github.com/lz4/lz4/blob/v1.10.0/lib/LICENSE). No library code is included. |
| Tailscale | [Go module pins](lab/tailnet/go.mod), [checksums](lab/tailnet/go.sum) and the [upstream BSD license](https://github.com/tailscale/tailscale/blob/v1.104.5/LICENSE). The local controller uses the upstream integration test library. Keep dependency notices with locally built tools. |
| Node native bindings | [Pinned npm artifacts](lab/native.json) with the license labels reported by the registry and SHA-512 digests. The lab downloads the original packages on demand and keeps them in a local cache. The [tests](lab/guest/native-check.cjs) use synthetic inputs only. |
| Python packages | [Pinned PyPI wheels](lab/python.lock) for Python 3.13 and Linux ARM64 with SHA-256 digests. Short license labels describe package metadata. Review the full wheel notices, including bundled native libraries, before any redistribution. No wheels or generated environments are published. |
| Node.js and optional clients | [Source URLs](tools/fetch), [release digests](lab/SHA256SUMS), [metadata and signature checks](docs/build.md#verify-prebuilt-arm64-releases), [npm lock](lab/npm/package-lock.json) and [migration limits](docs/hub.md). No client, service account, model or provider content is redistributed. |

For each upstream change, record the source commit or release, any patch,
the applicable file license and how the result was tested. Review firmware
provenance and redistribution rights separately. Keep private data, device
calibration, vendor images, diagnostic dumps and generated executables out of
Git. This repository publishes source and measurements only.
