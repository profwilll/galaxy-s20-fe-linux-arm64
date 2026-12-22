# Migrating a development hub

Re-run `python3 tools/host.py --projects /path/to/projects` privately. The tool
looks at immediate Git folders, tests marker existence and reports counts,
known tools and selected service states. It skips linked directories and this
checkout. It does not read application environments, Git remotes, Wi-Fi
profiles, account tokens or the contents of other repositories. Keep the JSON
local. Finding a binary on PATH does not validate a login or remote provider.

## Source and target

The reference host is Ubuntu 26.04.1 LTS x86-64 with systemd, OpenSSH,
Tailscale, Docker, Node 22, Python 3.14, Android platform tools and native
development clients. The guest uses Debian 13 ARM64, Python 3.13 and no
graphical session. The guest is not a mirror of the source filesystem.
Reinstall software from its publisher, rebuild native dependencies and give
each machine its own credentials.

| Capability | Guest approach | Boundary |
| --- | --- | --- |
| Git, GitHub, Python, tmux | Debian git, gh, python3-venv and tmux | New SSH identity and `gh auth login` only on a trusted installation. Recreate Python environments from project locks and run their tests. |
| Node applications | [Node ARM64 22.23.3](https://nodejs.org/dist/v22.23.3/) with bundled npm | Reinstall from lockfiles. Check native dependencies such as esbuild, sharp and SQLite. Never copy x86-64 node_modules. |
| Codex and Copilot | Optional [Codex](https://github.com/openai/codex) 0.179.0 and [GitHub Copilot CLI](https://github.com/github/copilot-cli) 1.0.92 platform packages | Linux ARM64 clients use a remote model. Version output cannot establish account access, sandbox support or task completion. |
| AI Memory | Optional [2.6.0 Linux AArch64 release](https://github.com/akitaonrails/ai-memory/releases/tag/v2.6.0) | The source binary is x86-64. Keep private indexes and MCP credentials on the source until a separate restore test. |
| Vercel | Optional [native arm64 CLI](https://registry.npmjs.org/@vercel%2fvc-native-linux-arm64/69.7.0) 69.7.0 | Replaces the 64.7.0 CLI in the guest only. Verify before enabling project access. No deployments or environment pulls. |
| Supabase | Optional [CLI 3.1.0 Linux ARM64](https://github.com/supabase/cli/releases/tag/v3.1.0) | Keep existing Postgres data and Docker stacks on the host. Recheck per-image ARM support and RAM before local services. No project linking or database changes. |
| API routers and MCP | Reinstall compatible Node/Python tools after reviewing native modules, state locations and access rules | Keep OmniRoute and the existing connectors on the source until separately provisioned. Never copy a whole CLI profile. |
| Python jobs and timers | Per-job isolated systemd template, bounded local journals and checkpointed work | Validate in dry-run mode. Keep existing monitors and notifications on one machine to prevent duplicates. |
| Storage and recovery | Fresh ARM64 datasets, application-level backups and a restore drill | Keep cloud drive credentials, writable mounts, emulator, large containers, browser workloads, Android SDK/NDK and firmware tooling on the host initially. |

[Offline client checks](lab.md#other-local-client-checks) exercise only
synthetic local projects and preferences. The Supabase 3.1.0 test generates
an empty SQL file. It never applies a migration. The AI Memory test uses
only random data. No existing database, local account or workspace is
mounted into these tests.

A development shell with external model access has a different resource
profile from local model inference. No NPU, GPU, resident model, full Android
build or Docker-in-guest capability is claimed. Use the source workstation for
cross-compilation, recovery and heavy integration tests.

## Cutover checklist

1. Validate power, thermal control, system time, networking, persistent storage
   and a local recovery channel. Close the recovery gate before flashing.
2. Enroll a new machine in a restricted tailnet policy using the
   [Linux setup guide](https://tailscale.com/docs/install/linux). Never reuse a
   machine state file. Keep SSH limited to the intended interfaces and users.
3. Authorize a test account with minimal scope and a disposable repository.
   Confirm command execution, network policy and sandbox behavior. Grant
   provider access separately. Keep secrets in protected, per-service
   credentials outside the source tree.
4. Restore one workload into an isolated directory, verify checkpoints and
   compare outputs. Confirm the original remains the only active scheduler
   until an approved switchover. Roll back by stopping the guest instance.
5. Rotate any credential that may have appeared in a log. Check lease
   expiration, backup retention and recovery from revocation before relying
   on an unattended worker.
