# Migrating a development hub

## Current handset

The [project hub and touch console](console.md) share a tmux server with
interactive SSH. The physical SM-G780G/DS holds 14 local Git checkouts
on UFS, including this repository. A private comparison verified the
branch, commit, expected upstream and clean working tree of each copy.
One checkout required a private Git bundle to carry a local commit.
Uncommitted workstation edits and local application environments stayed
on the source. There is no automatic two-way synchronization.

Six Node projects received fresh ARM64 installs from their lockfiles,
with lifecycle scripts disabled. Two Python projects use separate virtual
environments. Dependency checks and selected offline tests ran on the
phone. Native components included SWC, esbuild, sharp, libSQL, a solver,
PDF processing and OCR. A LaTeX build produced a 20-page document in
temporary storage. These checks do not cover every application integration,
Android builds, desktop capture or access to production data.

For another installation, authenticate Git on the target and clone
reviewed repositories into `~/work` as `agent`. Check each branch and commit
against the intended source. Inspect each lockfile and build backend before
installing dependencies. Never use an unrestricted home-directory copy
to transfer development credentials. Leave scheduled jobs on a single
host until their state and recovery procedure have been validated.

## Earlier milestones and migration planning

The [native installation](server.md) now runs the ARM64 development
clients. On 2026-12-29 the physical handset published a tested change
to this repository and ran the provisioning tests with an authenticated
Codex session. Vercel, Supabase and AI Memory passed isolated client
checks. The phone also completed a separate
[Vercel login and identity check](server.md#optional-provider-logins-on-the-phone).
The workstation still owns its existing schedulers and services.
The comparison below records the earlier migration planning and lab
baseline. A separate [physical ARM64 workload](native-workload.md)
compiled TypeScript, stored the result with libSQL and retrieved it
through Python and FastAPI on the phone.

Re-run `python3 tools/host.py --projects /path/to/projects` privately. The tool
looks at immediate Git folders, tests marker existence and reports counts,
known tools and selected service states. It skips linked directories and this
checkout. It does not read application environments, Git remotes, Wi-Fi
profiles, account tokens or the contents of other repositories. Keep the JSON
local. Finding a binary on PATH does not validate a login or remote provider.

## Review project dependencies privately

An optional second pass reads **only** top-level `package.json`,
`package-lock.json` and `pyproject.toml` files inside immediate Git
directories. It checks a few other names for existence. Run with Python
3.11+ in a trusted local workspace. No commands from projects run.

```sh
umask 077
mkdir -p .local/host
python3 tools/project_audit.py --projects /path/to/projects >.local/host/projects.json
```

The default output contains no directory names, package names, version
ranges, scripts or URLs. Use `--names` only for a private migration list.
Rows are numbered in directory name order and can change between runs.
Linked projects are skipped. Linked manifests, malformed input, files
over 8 MiB and unsupported locks need review. Keep both reports private.

* Check `root_excluded` and `excluded_other` first. These flag explicit
  platform conflicts for Linux, arm64 and glibc. Revisit any
  `npm-shrinkwrap.json`, workspaces, links and missing locks manually.
* [Lockfile metadata](https://docs.npmjs.com/cli/v10/configuring-npm/package-lock-json/)
  describes installed locations. Counts include development entries
  and repeated versions. `excluded_optional` counts entries with an
  explicit optional flag. `mentions_arm64` includes other operating
  systems. Neither establishes a working replacement.
* The [npm platform selectors](https://github.com/npm/cli/blob/v10.9.4/node_modules/npm-install-checks/lib/index.js#L25-L78)
  can exclude packages explicitly. A matching selector says nothing
  about native artifacts, engine versions or whether an installation
  script is safe. Inspect those before enabling any scripts.
* Review [Python metadata](https://packaging.python.org/en/latest/specifications/pyproject-toml/),
  actual locks, build backends and wheel availability separately.
  Missing or dynamic dependencies can require inspecting additional files.
  The scanner does not parse requirement strings or resolve versions.

The initial workstation pass found six v3 npm locks. Among 2,993 non-root
entries, 381 had platform selectors. All 341 exclusions were explicitly
optional and 16 entries declared install scripts. No root manifest excluded
the target. The two declared root Node version ranges allowed the lab
version on manual review. Both Python manifests allowed Python 3.13 and
listed 16 direct dependencies in total. These are aggregate observations.
This initial inventory did not install applications or sign in to services.

The [native package tests](lab.md#test-native-development-packages-offline)
cover specific prebuilt artifacts. Before moving a project, match its
lock's integrity fields against the archive pins. Check the target
runtime's full dependency graph and run tests against a disposable copy
without real account access. For Python, the tested versions form a
synthetic environment. Resolve separate wheel sets when application
constraints differ. No virtual environment or npm cache from a production
project is part of the guest.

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
4. Restore one workload into an isolated directory,
   [verify checkpoints](native-checkpoint.md) and
   compare outputs. Confirm the original remains the only active scheduler
   until an approved switchover. Roll back by stopping the guest instance.
5. Rotate any credential that may have appeared in a log. Check lease
   expiration, backup retention and recovery from revocation before relying
   on an unattended worker.
