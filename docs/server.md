# Operating the native Debian server

This guide starts after [the first physical boots](physical-boot.md).
It describes one SM-G780G/DS running Debian 13.8 on UFS with the
[CVJ1 board kernel](native-build.md). Keep the recovery material and
the dedicated operator key on a trusted workstation. The unlocked
bootloader, unencrypted root filesystem and older 4.19 branch make
physical custody and restricted access important. Do not store
production secrets on an unattended test unit.

## Establish a verified management path

1. From a trusted existing session on the handset, get its public
   Ed25519 host fingerprint with
   `sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
   Verify the value over an independent channel when enrolling
   each client. Never accept a changed key without investigating.
2. Start with the dedicated login over the
   [USB console](native-usb.md). Confirm the intended access point
   privately and run `r8q-status`. The time and tunnel checks may
   still be pending. Test a new key-only SSH connection over the
   local wireless network before touching the radio.
3. From the handset, run the following command once and approve
   the link privately in the intended tailnet. The device creates
   its own machine identity. Review the tailnet policy first and
   maintain access only for intended administrators.

```sh
sudo tailscale up --hostname=r8q-debian --accept-routes=false --accept-dns=false --ssh=false
```

This uses [Tailscale as a network interface](https://tailscale.com/docs/reference/tailscale-cli/up).
OpenSSH authenticates clients on both networks. The handset uses
DHCP DNS and advertises no subnet or exit routes. On other clients,
use `r8q-debian` if MagicDNS is enabled, or the node's private tailnet
address. A working ping alone cannot verify SSH. Keep the enrollment URL,
addresses, state files and peer lists private. Plan for key expiration
and access revocation.

The tested hardware uses the native nftables backend. At bring-up an
IPv4 postrouting error revealed missing family-specific NAT support.
Trying an iptables frontend also resulted in a MARK rule error.
With the [new kernel fragment](../kernel/kona-debian.config) and the
original nftables-only userspace, the tunnel installed input, forwarding
and postrouting chains for both IP families and reported no health
alerts. No firewall override was needed. See the
[firewall mode documentation](https://tailscale.com/docs/features/firewall-mode).

## Enroll another client

The `operator` account has full administrative sudo access. Give each
trusted device its own key. On Windows the following PowerShell commands
create a new key at a dedicated path. Keep an existing key intact and
choose a strong passphrase. On a mobile SSH client generate an Ed25519
key in that client's key manager.

```powershell
New-Item -ItemType Directory -Force "$HOME\.ssh" | Out-Null
ssh-keygen -t ed25519 -f "$HOME\.ssh\r8q_s20" -C r8q-windows
Get-Content "$HOME\.ssh\r8q_s20.pub"
```

Transfer **only the public line** to the trusted operator. Verify it
using `ssh-keygen -lf`. Preserve the original login in
`/home/operator/.ssh/authorized_keys`. Append one verified entry per
device. An optional [OpenSSH source restriction](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT)
limits it to that client's two tailnet addresses. Replace the bracketed
fields locally before use.

```text
from="<client-tailnet-IPv4>,<client-tailnet-IPv6>",no-agent-forwarding,no-X11-forwarding ssh-ed25519 <public-key-data> <client-label>
```

Keep `.ssh` mode 0700 and `authorized_keys` mode 0600 under the
operator's ownership. Use `sudo sshd -t`, then test from the
client while the original session is still open. The key file is
read at login. A daemon restart is unnecessary. If a client is
removed or replaced, revoke its line and inspect the corresponding
tailnet membership.

```powershell
ssh -o IdentitiesOnly=yes -i "$HOME\.ssh\r8q_s20" operator@r8q-debian "hostname && whoami"
ssh -o IdentitiesOnly=yes -i "$HOME\.ssh\r8q_s20" operator@r8q-debian
```

For a phone client use host `r8q-debian`, TCP port 22, account
`operator` and its own key. Verify the host fingerprint before
confirming the first connection. Password login, root login and
SSH agent forwarding are disabled.

A Windows client and a second phone running Termius each connected with
their own Ed25519 key over the tailnet. The clients confirmed the
hostname and user. The server independently matched the SSH acceptance
records to the corresponding keys and addresses. The original workstation
login remained usable. Termius also opened the [project menu](console.md)
directly on the S20. Daily use requires neither a workstation relay nor
Android debugging.

### Check the key behind a login

In Termius, assign the new key to the saved host. Start a fresh
connection with Tailscale active. If the project menu appears, type
`0` and press Enter. Run the following commands in the initial `operator`
shell, before switching accounts or attaching to tmux.

```sh
hostname && whoami
r8q-status --ssh
```

The first command should print `r8q-debian` and `operator`. The second
reports the number of keys found by `ssh-keygen`, which ones OpenSSH
has accepted during this boot and which key matches the current
connection. For example, with the workstation key first and another
client's key second, a successful check from the new client can show

```json
{"key_count": 2, "seen_this_boot": [1, 2], "this_login": 2}
```

Positions start at 1 in the current `ssh-keygen -lf` listing of
`authorized_keys`. They can change after editing the file. The
[report](../tools/phone_status.py) matches the client address and port
in [`SSH_CONNECTION`](https://man.openbsd.org/ssh.1#SSH_CONNECTION)
against up to 4,096 recent acceptance records from Debian's
`sshd-session`. It reports only numbers and omits fingerprints, key
comments and network addresses. A missing or ambiguous match gives
`this_login` a value of `null` and returns status 1. This can also
happen after log rotation. Use a fresh login to check again. Keep the
original management path open until the expected key works.

## Base system checks

The minimal Debian filesystem had a dangling `/etc/default/locale`
link. SSH sessions started in ASCII and PAM logged a missing file on
every login. The [image builder](../tools/phone-root) now supplies
[`/etc/locale.conf`](https://manpages.debian.org/trixie/systemd/locale.conf.5.en.html)
with `LANG=C.UTF-8`. A fresh operator login and the agent shell both
reported UTF-8 and handled accented text. The tmux service also uses
UTF-8.

The [handset sysctls](../config/phone/90-r8q.conf) restrict raw
kernel messages and unprivileged BPF. They also enable the kernel's
[link and file protections](https://docs.kernel.org/admin-guide/sysctl/fs.html)
in shared directories. After applying them, verify that root still
has diagnostics and the development account cannot dump the kernel
log. Keep raw logs local. Some board drivers include private metadata
even in routine messages.

```sh
locale charmap
sudo -iu agent locale charmap
sudo dmesg >/dev/null && echo 'Admin diagnostics OK'
sudo -u agent dmesg >/dev/null 2>&1 && echo 'Unexpected kernel log access'
sudo apt-get update
sudo apt-get -s upgrade
```

Review signed Debian updates before installing. A security update on
the phone upgraded 17 packages. The separate Samsung board kernel,
firmware and manually staged ARM64 clients need their own review and
recovery plan.

`r8q-status` reports the presence of Debian's `/run/reboot-required`
marker separately from service readiness. If `reboot_required` is true,
save work, check for active sessions and plan a restart. The report
itself never restarts the server.

## After a restart

```sh
findmnt -n -o SOURCE,FSTYPE /
systemctl is-system-running
systemctl --failed --no-legend
r8q-status
sudo -iu agent tmux has-session -t hub
```

Expect `/dev/sda36 ext4`, a running system, zero failed units and a
true `ready` field after time synchronization and the first sensor
sample. The [report](../tools/phone_status.py) is read-only. Compare
the previous and current boot IDs privately. Confirm that the
original SSH host key is still pinned. Disconnect USB, check
`usb_online` and open **new** management sessions. Reconnect power
for continuous service. See [CPU, charge and temperature](native-debian.md#power-and-temperature).

## Development session

The optional [project hub and local terminal](console.md) provide the
same project sessions over SSH and on the touchscreen. Run `hub` to
reopen the project menu or `hub list` to inspect the available checkouts.
Each project and tool has its own session. A session remains attached
to its running process when a client disconnects.

The dedicated unprivileged account runs a [tmux service](../config/phone/r8q-terminal.service)
under a three-CPU quota, 2 GiB memory high watermark, 3 GiB memory
limit and 256 tasks. To open its original general-purpose shell, leave
the project menu and run the following command.

```sh
sudo -iu agent tmux attach-session -t hub
```

Inside tmux use `Ctrl-b` followed by `d` to detach. A test window ran
the four wireless provisioning tests inside the Codex sandbox after
the SSH session closed. A fresh login confirmed the expected cgroup
and test output. A reboot starts a new empty session. Save work and
[checkpoint jobs](native-checkpoint.md) before restarting.
This service leaves agent loops, production schedules and cloud sync
disabled.

At [`edaca55`](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/edaca550790aa28edf1d5cf1fd5eb36ba7b4e680),
one SSH connection started a test window under `r8q-terminal.service`
and then closed. A second connection released the window with
`tmux wait-for -S` and disconnected. A subsequent login collected the
results. The phone ran the suite in 15.878 seconds with 212 passes
and two skips for device-tree checks that require the builder. All
214 passed in the builder. The following command in the checkout also
passed all eight status tests on the phone, with no live model request.

```sh
codex sandbox -c 'sandbox_mode="read-only"' -- python3 -B -m unittest discover -s tests -p test_phone_status.py -v
```

For the native development trial the account cloned this public
repository and ran a real edit, test, commit and push over Wi-Fi.
Code review and verification used a Git bundle over SSH. The phone
kept its own Git author identity and authenticated directly with
GitHub CLI. The [resulting commit](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/994c267981eae1ac2f14006f5f61f047fcfaa4c7)
creates a private wireless identity on a provisioned handset. The
full suite at that commit ran 200 tests with two builder-only skips
on the phone. All 200 passed in the project builder.

The original minimal root lacked a C compiler and Make. Install the
development packages from signed Debian 13 repositories on the
handset. Review the proposed transaction. The following commands
belong in the `operator` session.

```sh
sudo apt-get update
sudo apt-get install --no-install-recommends build-essential ripgrep less jq python3-dev python3-pip pkg-config
```

Use the [ARM64 client payload](native-debian.md#development-tools).
In the `agent` session, request each login separately and follow
the official confirmation prompts privately. Review requested
permissions and use the smallest account scope practical. On this
headless setup the two local credential files had mode 0600 and
their directories had mode 0700. Never copy profiles between machines.

```sh
umask 077
gh auth login -h github.com -p https -w
gh auth setup-git --hostname github.com
codex login --device-auth
cd ~/work
git clone https://github.com/profwilll/galaxy-s20-fe-linux-arm64.git
cd galaxy-s20-fe-linux-arm64
make test
```

## Codex sandbox checks

On this kernel a Debian 13 binary build of Bubblewrap
`0.12.0-1~deb13u1` required Linux 5.10 features. An isolated trace
showed `openat2` returning `ENOSYS`. Building the same source for
4.19 still exposed the separate procfs ownership issue. The working
combination used the [procfs fix](native-build.md#kernel) and the
bundled sandbox in the pinned ARM64 Codex CLI. The optional system
Bubblewrap package was absent on the final test installation.

```sh
codex sandbox -c 'sandbox_mode="read-only"' -- sh -c 'grep -E "^(NoNewPrivs|Seccomp)" /proc/self/status'
codex sandbox -c 'sandbox_mode="workspace-write"' -- python3 -B -m unittest discover -s tests -p test_phone_wlan_id.py
```

The first command showed no-new-privileges and seccomp filtering
active. A write to a disposable file in the checkout was denied
in read-only mode. The four tests create temporary directories and
require a writable workspace. An authenticated live model ran the
same four tests in a single shell action with exit code zero.
The following test uses the signed-in account and can consume usage.
Review the checkout first. Use the [official headless login](https://developers.openai.com/codex/auth/)
and [non-interactive mode](https://developers.openai.com/codex/noninteractive/).

```sh
codex exec --ephemeral --sandbox workspace-write \
  'Run python3 -B -m unittest discover -s tests -p test_phone_wlan_id.py and report the result. Do not edit files.'
git status --short
```

The native Supabase CLI initialized a disposable local project and
created an empty migration. Vercel CLI persisted a telemetry preference
in an isolated home. AI Memory wrote, read and searched synthetic
content using a temporary loopback server with its watcher disabled.
The test stopped that server. No application was linked or deployed
and no database migration was applied. TLS connectivity and these
local checks alone cannot establish access to a provider account.

## Optional provider logins on the phone

Decide which accounts belong on this handset before signing in.
The operator has administrative access and the filesystem is
unencrypted. Use an interactive SSH session with a verified host key.
Start a private shell as the development account, outside any checkout.

```sh
sudo -iu agent
cd "$HOME"
umask 077
```

Run the commands for each intended provider separately. For
[Vercel](https://vercel.com/docs/cli/login), check the device code
on the verification page and approve the session in a trusted browser.
Use a fresh [identity check](https://vercel.com/docs/cli/whoami) to
verify that the client can reach the account.

```sh
vercel login
vercel whoami --non-interactive
```

For [Supabase](https://supabase.com/docs/reference/cli/supabase-login)
with the hub installed, use the [separate login directories](console.md#supabase-accounts).
Open the fresh CLI link in a trusted browser, verify the intended
account and type any verification code directly into the waiting SSH
terminal. Keep the login link, codes, tokens and account output private.

```sh
hub supabase 1
sb1 whoami
```

On the handset two independent CLI logins persisted across fresh
processes. Identity and project listing succeeded separately for each.
These checks cover account access. Application API availability,
quotas and database permissions need independent checks.

On the SM-G780G/DS, Vercel CLI 69.7.0 completed device authorization
and a separate SSH session returned the account name. The same check
passed after the [maintenance restart](native-observation.md#after-the-measurement).
The credential file had mode 0600 inside a directory with mode 0700.
These account checks do not require project linking, downloads of
environment variables, deployments or database writes.
