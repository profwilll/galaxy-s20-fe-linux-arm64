# A physical ARM64 build from TypeScript to FastAPI

This check exercises a development workflow on a running
[Debian handset](server.md). It uses the project's synthetic data,
[npm pins](../lab/native.json) and [wheel hashes](../lab/python.lock).
It leaves application repositories, sessions and provider accounts
alone. It needs a reachable handset with its own Debian install and
ARM64 Node.js, npm and Python venv support.

Use a trusted checkout on the workstation, with the project builder
already available. Prepare a private OpenSSH configuration for
`operator@r8q-debian` under `.local`. Specify the appropriate
`IdentityFile`, `IdentitiesOnly yes` and a `UserKnownHostsFile`
containing the [independently verified host key](server.md#establish-a-verified-management-path).
Keep the configuration at mode 0600. Do not use a new or unverified
host key for the transfer. Review the scripts before granting them
access to the administrative account.

```sh
umask 077
python3 tools/native_packages.py --fetch
python3 tools/native_packages.py --fetch --python
tools/phone-workload .local/physical/ssh.conf
```

Only the first two commands can fetch missing public packages. The
[runner](../tools/phone-workload) verifies both caches offline and
streams their staged contents and the two test files over SSH. It
checks the CVJ1 kernel, internal root, permanent marker and battery
before asking systemd to run a temporary service. It refuses to start
at a reported battery temperature of 40 °C or higher. That test policy
does not replace the board's thermal protections.

The service has a dynamic unprivileged account, hidden home directories,
a private temporary filesystem view and a private network. It checks
for loopback, absence of the phone's two network interfaces and an
empty IPv4 route table. The original handset also showed its four
inactive default kernel tunnel interfaces in the private namespace.
CPU time is capped at two cores, memory at 2 GiB and runtime at six
minutes. The service and private working directory are disposable.
There is no system-wide package install or persistent listener.

1. The [Node test](../tests/phone_packages.cjs) checks the first nine
   tarballs again, creates a lockfile and runs `npm ci` offline with
   lifecycle scripts disabled. It compares the lockfile, transforms
   TypeScript with Next.js SWC, minifies it with esbuild, parses it
   with Rollup and executes the generated JavaScript. The native
   libSQL binding writes the result to a file and closes it.
2. The [Python test](../tests/phone_packages.py) builds a venv from
   the 27 pinned distributions with hashes required and the index
   disabled. It runs `pip check`, loads the binary psycopg extension
   and checks JPEG support. A FastAPI handler opens the Node-created
   database read-only, runs SQLite integrity checks and reads one row.
   An in-process HTTPX request must return status 200 and
   `{"total":42}`. No external server or database is contacted.

On 2026-12-29 the SM-G780G/DS completed the first run in 38 seconds
and a second run with the read-only file URI tests in 33 seconds.
Both elapsed times include staging and transfer from the workstation.
They describe two integration checks over the private tunnel. They
cannot estimate compilation throughput or guarantee that an entire
application's dependency tree will work.
