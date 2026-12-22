# Contributing

Start with the [hardware record](docs/hardware.md), [build](docs/build.md)
and [recovery guide](docs/recovery.md). Issues and focused pull requests are
welcome. English and Portuguese reports are both useful.

- Keep the model boundary explicit. Test an incompatible variant and absent
  data wherever target selection matters. Do not use a codename as authority
  for a write.
- Label each result as a host, QEMU, stock Android or native handset test.
  Record the model, firmware generation, board revision if available, exact
  commit, commands and observed result. Include an independent recovery plan
  for changes affecting boot, power or storage.
- Run `make test`, `make lint` and the relevant lab targets before submitting.
  After `make builder`, `make test-builder` runs the full unit suite with
  the pinned device-tree tools. A host without those tools can skip
  individual tests. Use behavioral tests through executable interfaces.
  Never require physical devices or production accounts in CI.
- Preserve upstream attribution, SPDX notices and patch provenance. New work
  follows [LICENSE](LICENSE) unless a file specifies its own terms. DTS changes
  in this project follow GPL-2.0-only. Do not submit proprietary blobs or
  firmware, system images, raw partitions or copied OS trees.
- Keep personal paths, serials, IMEI, MAC addresses, SSIDs, IPs, user content,
  tokens, keys, pstore records and raw logs out of contributions. Review
  `git diff --cached` before committing. Share only minimal redacted excerpts.
- No unattended flashing, security bypass, implicit repartitioning, thermal
  protection changes or hardware writes in ordinary build and test paths.

For sensitive issues use the repository's private vulnerability reporting
feature if available. Do not post credentials or private device data in a
public issue.
