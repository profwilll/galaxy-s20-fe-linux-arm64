# Galaxy S20 FE Linux ARM64

An experimental headless Linux port for the **Samsung Galaxy S20 FE SM-G780G/DS** (Snapdragon 865, `r8q`). The goal is a small, remotely managed development server with SSH, Tailscale and a supervised agent runtime.

**Bring-up only.** No validated phone image is available. Keep the stock installation intact. A shared codename does not establish compatibility with other models.

New project code is MIT licensed unless a file states otherwise. Upstream kernels, firmware, device trees and packages retain their own licenses. No Samsung firmware, device identifiers, user data or credentials belong in this repository.


Start with the [hardware record](docs/hardware.md),
[kernel research](docs/research/kernel.md), [stock recovery guide](docs/recovery.md)
and [lab builds](docs/build.md). The stock Android probe and the optional
temporary memory check are the only phone-facing tools in this repository.
