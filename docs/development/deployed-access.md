# Deployed HTTPS, access and recovery

Use one configured `https://HOSTNAME:8443` backend URL on every client, including the backend workstation. The client service's authenticated loopback API is a separate local ownership boundary; its private discovery token is never a backend key and must not be sent to remote devices. Both the client-service API and backend HTTP listener bind only to loopback. Only Tailscale Serve exposes backend intake over verified HTTPS on the tailnet.

## Certificate and listener plan

Before adding the mapping, privately save `tailscale serve status --json`, confirm the selected port is absent, check host listeners, verify no Funnel is enabled and record all existing mappings. Add only the selected port's proxy; never reset Serve or replace an existing listener. For the neutral installed backend port:

```sh
tailscale serve --bg --https=8443 http://127.0.0.1:18080
```

Compare every pre-existing mapping after the change. Rollback removes only this port with `tailscale serve --https=8443 off`; do not disable an unrelated service. The workstation client keeps the same normal HTTPS URL during outages. A locally routed request to the workstation's own tailnet address establishes self-access only; a second authorized device must independently submit directly to the same HTTPS hostname/API, without SSH forwarding, and have its resulting note and permanent receipt verified.

Tailscaled owns Serve certificate issuance, keys and automatic renewal. No application certificate/key export or renewal timer is needed. Clients use ordinary trust-chain and full-hostname verification; never use a trust-all client or an insecure proxy target to hide a failure. Check hostname/SAN and current validity, keep tailscaled and the application-owned runtime updated, and inspect tailscaled/Serve status when certificate acquisition or renewal fails. Repair the certificate/service while retaining the same configured endpoint and accepted client queue, then Retry. Current certificate validation does not establish that a later renewal has already occurred. See [Serve](https://tailscale.com/docs/features/tailscale-serve) and [certificate lifecycle](https://tailscale.com/docs/how-to/set-up-https-certificates).

Tailscale enforces device authorization and revocation; there are no application client keys or separate revocation system. Existing tailnet access rules also apply to Serve. A successful authorized request, a rejected certificate, an inaccessible LAN address and an actually denied unauthorized/revoked device are different observations. Do not revoke a working owner device or edit global policy to manufacture a result. Use an explicitly approved test source and bounded request; if that source is unavailable, keep the corresponding acceptance gate open.

For a specifically approved disposable native-identity test, keep the same userspace engine alive across a verified baseline GET, owner/admin removal of only its exact Machines record and one bounded fresh GET. Confirm a contemporaneous authorized request to the same intake succeeds. The revoked phase must have no host-network fallback, reauthentication, restart or new identity; retain exact private source/removal evidence and report native guard/cleanup failures separately from completed request results. A timeout alone is insufficient. An exit or guard contract must not be silently changed after observing a result; any engineering reassessment must state the original rule, ordered evidence, uncertainty and accepted scope explicitly. See the [actual bounded observation](deployed-access-evidence.md#bounded-revoked-source-observation-and-explicit-reassessment).

## Direct backend write boundary

The backend user unit requires `ProtectSystem=strict`, `ProtectHome=read-only`, `ReadOnlyPaths=/run/user`, `NoNewPrivileges=yes`, and exactly two `ReadWritePaths`: the configured Inbox and backend-owned storage. JVM temporary files stay in backend-owned storage. The backend may read the vault for note identifiers but cannot directly write elsewhere in it. These flags must be tested on the real mount topology: the original strict-only unit left home and runtime mounts writable. Read-only mounts do not block same-user Unix-socket IPC, and kernel API filesystems are outside this direct-write restriction. Mount propagation and changes in the host topology require another effective probe; this is not a complete hostile-code sandbox. See [systemd execution sandboxing](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html).

Run the opt-in probe as the backend's actual host user after installation. It enters that process's existing user/mount namespace with preserved credentials, reads one exact synthetic vault sentinel and creates/removes only UUID-named synthetic fixtures. It verifies allowed Inbox/backend-state writes and EROFS denial for vault sibling/root, home, runtime, ordinary temporary storage and an Inbox symlink escape. It never reads or edits an existing owner note:

```sh
python scripts/check-deployed-confinement.py --confirm-synthetic-writes
```

The installed-executable recovery campaign uses disposable stores, a synthetic CA and a trusted-chain wrong-host certificate, a real read-only Inbox mount, a separate transient user backend and a separate headless client. It does not stop production services or open UI. It verifies retained queue/status with useful errors, no premature note/delivery success, then exact once-only note publication and silent cleanup after repair:

```sh
JAVA_HOME=/path/to/build-jdk python scripts/check-deployed-recovery.py /path/to/installed/app/bin/IdeaCapture
```

## Recovery

The client remains the owner of accepted captures until the permanent backend receipt confirms the resulting note exists. A backend that is stopped, asleep, unreachable or unable to validate TLS leaves captures queued with a reason. Restore the same service/endpoint and use Retry if an immediate check is needed; do not switch the workstation client to an HTTP shortcut. Sleep/wake and a new login require separate actual observation; restarting a stopped backend is only service-stop recovery evidence.

A backend accepted capture whose Inbox write fails remains accepted and reports an actionable write failure. Repair mount/path/space/access problems and restart the backend if service settings changed, then Retry checks the existing identity. Do not delete queues, database sidecars or permanent receipts. Uncertain publication requires the explicit uncertainty decision flow, not a new capture or blind republication. Preserve complete external configuration/state and the previous immutable release before repair; [installed lifecycle](installed-linux.md) describes reinstall and restore without a source checkout. Only the exact synthetic notes generated by a verification campaign may be cleaned up deliberately; ordinary notes and synchronization remain owned by the existing vault workflow.
