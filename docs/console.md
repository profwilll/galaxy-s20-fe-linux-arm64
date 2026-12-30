# The project hub on the phone and over SSH

The optional console adds a local terminal to the [native Debian
server](server.md). It was tested on one **SM-G780G/DS**, board revision
6, with the CVJ1 boot chain and the project's 4.19.325 kernel. The
server, network and tmux sessions continue running when the display
is off. The user interface is in Brazilian Portuguese.

## Open a project

1. Open the saved SSH host in Termius with Tailscale active. A fresh
   interactive `operator` login opens **Projetos**. From an existing
   shell on the S20, run `hub`.
2. Select a project number and press Enter. Choose **Terminal** to
   start Bash in the checkout, **Git** for its status, or one of the
   installed development clients. A dot marks a running session.
3. Press `Ctrl-b`, release both keys and press `d` to detach. Reopen
   the same project and tool from either device to resume. Type
   `exit` in Bash to end that shell. Use `0` in the menus to go back
   and return to the administrative prompt.

Choose `p` at the top level or run `hub pin` in a trusted SSH terminal.
Enter a new six-digit PIN twice. Input is hidden. On the S20, tap once
to wake the display, enter the PIN and tap a project. The first touch
only wakes a sleeping screen. **Voltar** leaves the project running.
The keyboard includes arrows, Ctrl, Esc, Tab, symbols and accents. Hide
it to show more output, switch between 60 and 80 columns or use
**Histórico** to page through tmux history.

The padlock immediately detaches the local terminal and blanks the
panel. Three minutes without a touch have the same effect. Terminal
output alone does not extend the timeout. The locked screen goes dark
after 35 seconds. Changing the PIN over SSH invalidates an unlocked
screen. Five failed attempts start a delay that increases up to five
minutes. The PIN protects local interaction only. The unlocked bootloader
and unencrypted storage still require physical custody.

## What runs on the server

The [menu](../src/console/hub.py) lists ordinary Git checkouts immediately
under the `agent` account's `~/work`. Linked directories, hidden staging
directories and worktrees with a `.git` file are excluded. The optional
`npm run dev` entry appears for a nonempty development script. Review the
script and its network bindings before starting it. Selecting an entry
can execute project code or consume provider usage. Listing projects
does neither.

| Command on the S20 | Result |
| --- | --- |
| `hub list` | List the local project directory names. |
| `hub open NAME shell` | Open or resume Bash. A local `.venv/bin` goes first on PATH if present. |
| `hub open NAME git` | Show the short Git status, then offer a shell. |
| `hub open NAME codex` | Start Codex with workspace writes and on-request approvals. |
| `hub open NAME copilot` | Start the installed GitHub Copilot client. |
| `hub open NAME dev` | Run the project's development script when available. |

The [SSH login snippet](../config/phone/90-r8q-hub.sh) only handles
interactive operator logins with an SSH terminal. Remote commands
and file transfers bypass it. The [launcher](../config/phone/hub)
drops into the development account. The [tmux service](../config/phone/r8q-terminal.service)
owns the project processes, with a shared CPU quota of three cores and
a memory limit of 3 GiB. Every project and action pair has its own tmux
session. Simultaneous viewers share input and output. Closing the client
preserves a session. **Rebooting ends it.** Save files and checkpoint
long tasks before a restart.

## Supabase accounts

With [Supabase CLI](https://supabase.com/docs/reference/cli/supabase-login)
installed, use `s` on the main menu and choose a number. Alternatively,
run `hub supabase 1` or `hub supabase 2`. For each sign-in, check the
account in the browser, complete the approval and enter the verification
code in the waiting terminal. The hub checks identity in a new process.
Keep links, codes and account output private.

Within a project, choose `s` to change the default for **new sessions**
or use `hub conta NAME 2`. Run `hub conta NAME` to check it. A directory
without a preference defaults to account 1. The touchscreen shows a
number only for an explicit preference. Use `sb1 whoami` or `sb2 whoami`
as `agent` to select a single call, including in an older shell.
Changing this setting does not link a database or provide application
environment variables.

For the tested [3.1.0 CLI](https://github.com/supabase/cli/tree/v3.1.0/apps/cli),
the hub sets `SUPABASE_NO_KEYRING=1`, clears an inherited
`SUPABASE_ACCESS_TOKEN` and sets `SUPABASE_HOME` to `~/.supabase` or
`~/.supabase-2`. Both directories have mode 0700. The CLI token files
had mode 0600. Project preferences live in `~/.config/r8q/accounts.json`.
Both profiles are accessible to the same Linux user. Use this arrangement
only for trusted projects and accounts.

## Install or verify an existing server

Start from a [verified SSH login](server.md#establish-a-verified-management-path).
Keep it open for recovery. The server must already have `operator`, `agent`,
the native root on UFS, the CVJ1 kernel, the development clients and the
running `r8q-terminal` service with its `hub` session. Check that no
desktop, compositor or other program owns the display. On the S20 install
the Debian build and runtime dependencies.

```sh
sudo apt-get update
sudo apt-get install --no-install-recommends build-essential pkg-config \
  libdrm-dev libvterm-dev python3-pil fonts-dejavu-core fonts-dejavu-mono \
  tzdata tmux
sudo -iu agent tmux has-session -t =hub
```

On a trusted Linux workstation, prepare a private OpenSSH configuration
for `r8q-debian` with the operator identity and a verified host key.
The configuration must be a regular file owned by the caller with mode
0600. From this checkout, review [the installer](../tools/phone-console)
and use the path to that file. A relative path is resolved from the
repository root.

```sh
tools/phone-console --install .local/physical/ssh.conf
tools/phone-console --check .local/physical/ssh.conf
```

Both modes stage listed files under a temporary directory in `/run`,
compile the display and terminal library on ARM64 and check the service
unit. Installation runs the synthetic screen tests before replacing
files. It installs the modules in `/usr/local/lib/r8q`, the launchers
`hub`, `sb1` and `sb2` in `/usr/local/bin`, the login snippet in
`/etc/profile.d` and the console unit in `/etc/systemd/system`. It enables
and restarts only the panel service. Reinstalling relocks the display.
Verification compares installed contents and permissions, exercises the
renderer with temporary data and checks the services. Neither mode
flashes the device, enrolls a PIN, clones projects or authorizes accounts.

### Workstation shortcut

If the command name is free, install the optional wrapper on the workstation.
Set `R8Q_SSH_CONFIG` to the absolute configuration path for a non-default
checkout location. Keep the private key on the workstation.

```sh
mkdir -p "$HOME/.local/bin"
install -m 0700 tools/phone-hub "$HOME/.local/bin/s20"
export R8Q_SSH_CONFIG="$PWD/.local/physical/ssh.conf"
s20 list
s20
```

The default path is `~/Projetos/galaxy-s20-fe-linux-arm64/.local/physical/ssh.conf`.
`s20 pin`, `s20 supabase` and `s20 supabase2` open interactive setup.
`s20 status` reads the health report and `s20 ssh` opens an operator shell.

## Hardware path and recovery

The [service](../config/phone/r8q-console.service) opens DRM, backlight
and read-only input descriptors before dropping supplementary groups
and switching the renderer to `agent`. The local terminal gets a PTY.
The renderer uses [atomic KMS](https://docs.kernel.org/gpu/drm-kms.html)
with two XRGB8888 buffers on DSI-1, a 1080 × 2400 mode at 60 Hz,
libvterm for UTF-8 terminal state and Pillow for drawing. Touch uses
the [Linux type B protocol](https://docs.kernel.org/input/multi-touch-protocol.html)
and the controller's reported axis ranges. A second finger cancels a tap.

While active, the service inhibits logind's normal power-key handling
and treats a short press as a screen toggle. Prefer a tap to wake the
panel. If the service stops, logind's power policy applies again. Firmware
button combinations and the [recovery path](recovery.md) are unchanged.
If the screen is unusable, connect by SSH and inspect the service
privately. A command-only login works even if menu startup fails.

```sh
ssh operator@r8q-debian 'systemctl is-active r8q-console r8q-terminal ssh'
ssh operator@r8q-debian 'sudo journalctl -u r8q-console -n 20 --no-pager'
```

To return to headless operation, run `sudo systemctl disable --now r8q-console`
from the operator shell. To disable automatic menu entry separately, move
`/etc/profile.d/90-r8q-hub.sh` outside `/etc/profile.d` and test a new login
before closing the first. Leave tmux and SSH running. Neither step deletes
projects, sessions, the PIN verifier or CLI profiles.

## Native verification

On 2026-12-30 the [tested implementation](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/581940e36db65c242522e4b34029b80a97f46e31)
passed `make lint` and all 229 tests in `make test-builder`. The workstation
ran `make test` with two device-tree tests skipped. The physical handset
used Debian 13.8, libdrm 2.4.124, libvterm 0.3.3, Pillow 11.1 and tmux 3.5a.

- The owner confirmed two calibration targets, PIN unlock and project
  selection on the physical panel. A separate phone opened the SSH menu
  in Termius using its own key.
- Both installer commands above succeeded. The four [offline screen tests](../tests/console-ui.py)
  passed on ARM64. The renderer ran as `agent` with zero effective
  capabilities. The screen blanked after inactivity and SSH remained up.
- In a separate temporary checkout, synthetic touch events drove the real
  PTY and tmux client. The keyboard entered a command, the terminal
  resized, history mode closed on detach and the shell survived reattachment.
  Another SSH test verified that a shell variable survived reconnection.
- The service was enabled and restarted independently. This test did
  not power-cycle the phone. The earlier [reboot observations](native-observation.md)
  cover the underlying server.
