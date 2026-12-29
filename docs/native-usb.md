# Physical USB console

The physical test uses one [CDC ACM gadget](https://docs.kernel.org/usb/gadget_configfs.html)
on `a600000.dwc3`. No IP address, forwarding or USB storage export is
needed on the workstation. Keep the port on the same cable throughout
the test. Before reboot, obtain its topology path from ADB's `usb:`
field privately. Leave the device serial out of reports.

Start a read-only observer in a private directory. Replace the port with
the one seen during the stock probe.

```sh
umask 077
port=1-3.2
python3 tools/usb_watch.py --port "$port" --seconds 600 >.local/console-observations.jsonl
```

The observer follows the original port. It reports Samsung enumeration
changes and the native gadget at `1d6b:0104`. The ramdisk requests
`r8q` and `r8q bringup`. On the physical device the first monitor
reported `other` despite a working ACM interface. The
[Samsung composite driver](https://github.com/LineageOS/android_kernel_samsung_sm8250/blob/9ac73d6d2540da4708564b26e6e8a800136523e4/drivers/usb/gadget/configfs.c#L400-L408)
overrides both strings at bind time. The tools now accept the observed
`SAMSUNG` and `SAMSUNG_Android` pair with class 02 and two interfaces.
An unrelated device stops the observation. Without a port the observer
still watches Samsung devices exclusively. USB IDs, strings and class
do not authenticate the peer.

## Distinguish enumeration from a shell

```sh
python3 tools/usb_serial.py "$port" --status
```

A response reports just the existence of the `sda36` sysfs node, the
`wlan0` interface and the readability of the battery temperature. A zero
for the radio is expected before the WLAN driver loads. No sensor value,
partition contents or identifying data cross the link in this exchange.
The proxy checks that a single ACM device belongs to this port and
verifies the character device number before touching the terminal.
The first request after a hangup sometimes timed out. On a status timeout
the proxy closes the tty, waits and makes one fresh status query.
It sends CONNECT only after a valid reply and never repeats CONNECT
or the remote command. Reuse a single OpenSSH control socket inside
a mode 0700 directory during lengthy transfers.

For a shell, use OpenSSH with an independently generated operator key.
The rescue daemon listens only on loopback, refuses passwords and
disables local and remote port forwarding. In Debian the same link
reaches the system SSH daemon. Only the operator account may log in.
The [relay](../src/usb-link.c) receives no target address or command
from the USB peer. It sends a length before each block going to the
workstation. A zero length ends the stream because serial close alone
does not reliably signal SSH EOF.

Use a dedicated host key file for each independently trusted rescue
boot. Rescue generates a key in RAM. Debian keeps its own host keys
across restarts. Accept an initial key only with physical control of
the cable and a verified boot sequence. Investigate any change during
a session. Keep strict checking for subsequent connections.

```sh
identity=.local/phone-identity
ssh -F /dev/null -T -i "$identity/operator" -o IdentitiesOnly=yes \
    -o BatchMode=yes -o ForwardAgent=no -o ServerAliveInterval=15 \
    -o "UserKnownHostsFile=$identity/rescue-hosts" \
    -o StrictHostKeyChecking=accept-new \
    -o "ProxyCommand=python3 tools/usb_serial.py $port" \
    root@r8q-rescue 'uname -r && /bin/r8q-health'
```

On the Debian side use a separate known-hosts file and
`operator@r8q-debian`. If you generated the permanent SSH server key
on the handset during staging, pin its public part through the authenticated
rescue channel before the first Debian boot. Use strict checking from
the first connection. Never replace the machine's SSH configuration,
overwrite another key file or publish the contents of these files.

## Scope of the checks

The [PTY tests](../tests/test_usb_serial.py) connect the host proxy and
the compiled C relay to a loopback socket. They check binary data in
both directions, including partial records, modem noise, explicit EOF,
multiple tty devices, an unexpected product and a missing listener.
An isolated ARM64 userspace check authenticated to the packaged Dropbear
daemon with a disposable Ed25519 identity. Re-exec fell back under
user-mode emulation. These checks exclude the Samsung controller, cable,
bootloader, kernel and actual UFS access.
