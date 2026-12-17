# Bypasser security review and operator guide

**Experimental, not independently audited.** Use disposable virtual machines without real credentials, shared folders or host disks. Report suspected security issues privately to the maintainer rather than publishing credentials, disk images or private keys.

## Protection boundaries

| Area | Enforced behaviour | Residual risk |
| --- | --- | --- |
| Network | `nftables` drops unsolicited IPv4/IPv6 input and forwarding. Loopback, established/related traffic, DHCP and essential ICMP/IPv6 control traffic are allowed. No packet logging. | Outgoing connections are allowed. Not an application firewall. A privileged user can replace the policy. |
| Storage | Installer recognises an **existing** LUKS2 partition holding empty ext4. Disk passphrase goes over a pipe; boot prompts again. | Plain ext4 is still supported. Experimental guided formatting only for zero-filled disks (virtio by default; AHCI and PCIe NVMe require explicit boot opt-in). No in-place encryption, recovery, integrity tree or protection after unlock. EFI remains public. |
| Boot | Optional offline signed unified kernel image (UKI) binds kernel, initramfs and root identifiers together. | Default live ISO and installed GRUB path are **not** Secure Boot chains. A firmware-trusted certificate is required. Signing a UKI does not verify a mutable root filesystem. |
| Applications | BPM launches use Bubblewrap with a private home, network and process view, read-only runtime and declared package tree. GUI apps receive access to their foreground X server. No unsandboxed retry. | Bundled Brave, Discord, Notion and Prism launchers have separate persistent homes with configurable network, playback, download, microphone and camera access. Microphone and camera are off by default. Other native tools, arbitrary executables, shell commands and the desktop are not covered. The user can run files directly. X11 clients can control their own X session. No file picker portal. BPM sandbox homes are temporary. |
| Distribution | External BPM metadata requires a pinned Ed25519 signature, and ZIP hashes are checked on the private extraction snapshot. Offline release signatures use a separate context. | System catalogue is trusted as part of the image. There is no automated OS update installer, key rotation, expiration, tamper-resistant rollback protection or online revocation. BPM upgrades reject same or lower numeric versions while installed. Deleting local state removes that protection. Old valid signatures remain valid. |

### Findings from the source review

- **High: live media grants root.** A live desktop, console and editable bootloader must not be treated as an authentication boundary. Physically secure installed machines. Login throttling and the screen lock do not defend against malicious same-user software or offline disk access.
- **High: build inputs.** Do not sign an image from an untrusted host. The build depends on host packages and firmware; it is not reproducible. Native Discord now requires an independently checked `DISCORD_SHA256`; without one, the pinned launcher opens Discord in Brave. The build strips privileged file modes and checks shadow permissions, locked root and required security binaries before packing.
- **High: package trust.** External unsigned catalogues are rejected. Signatures authenticate the publisher, not the safety of their code. Do not import keys from Downloads. Installed per-user files remain modifiable by that account.
- **Medium: device access.** The desktop group can access display, mouse, microphone and sound devices. Foreground applications pause desktop idle locking. The installed graphical workspace and desktop app handoffs set `no_new_privs`; arbitrary native programs still have account-level access.
- **Medium: secrets.** Prefer encrypted manual Wi-Fi profiles. Automatic reconnection stores a usable secret on disk. Kernel diagnostics remain in memory; no persistent firewall logs are added.

This is a targeted review of configuration, boot, package trust and privilege boundaries, **not** a review of every dependency, firmware binary or parser. No penetration test or external certification has been performed.

## Operator steps

Paths below are relative to `bypasser/`. Use a trusted offline workstation for signing. Never put private keys in this repository, an image, an Actions artifact or a support report.

### Credentials and update policy

The gate verifies the old password before changes or recovery enrolment. Only
a salted hash of the one-use recovery code is retained in a root-only file.
Recovery and password attempts share the supervisor cooldown. This is not a
hardware-backed secret or protection against a compromised running session.
Keep codes offline. Account recovery cannot bypass disk encryption.

Signed BPM downloads and per-app subscriptions are opt-in. A configured
publisher can deliver new executable code, so verify its key separately.
See [System management](bypasser/README.md#system-management) for configuration,
profile migration limits and recovery steps.

### Update trust boundaries

Update Manager queries the latest stable GitHub release only on request or when
the installed user enables sign-in alerts. It uses the publisher key already
on the image. A GitHub account, release name, checksum or TLS response alone
is never package authorisation. The catalogue signature covers package hashes,
versions and change notes, not the GitHub tag. A stale signed catalogue can
withhold newer packages. A user who already controls the account can modify
its apps and restore points. **Install all** is not a system transaction; each
BPM exchange is independent. Review failed items and restart open clients.

The OS checker separately verifies signed checksums, version metadata and ISO
bytes. Cached images are rechecked on staging, not on every notification.
Downloads and version high-water marks live in user-writable storage. Verify
again from a trusted environment before booting or copying to installation media.
Disabling automatic checks does not revoke keys or delete verified downloads.

### Firewall

The startup script loads `root/etc/firewall.nft` before managed networking. Failure prevents wired and Wi-Fi helpers from starting. `firewall status` and `firewall reload` require administrative privileges. Reload replaces the entire OS ruleset. Do not run it on the build host. The readiness marker records startup success, not continuous monitoring.

### LUKS2 and Secure Boot

Use a disposable VM with backups. Prepare an existing LUKS2 container (AES-XTS, standard passphrase slot, no detached header) around empty ext4 and a separate empty FAT EFI partition on the same internal disk. The installer asks for the **existing disk passphrase** separately from the new account password. Use a passphrase compatible with the early console keyboard layout. No backup key is created. Do not use an actual personal disk for testing.

For an owner-managed installed system, use `systemd-ukify`, `systemd-boot-efi`, `sbsigntool` and a separate EFI signing certificate already trusted by the VM. On the trusted build host with the exact matching kernel and installed initramfs:

```sh
./security/secure-boot.sh "$EFI_KEY" "$EFI_CERT" system.efi "$EXT4_UUID" "$LUKS_UUID"
```

Omit the last argument for plain ext4. The script checks UUID syntax, builds the UKI and runs `sbverify`. Deploy the verified EFI file as the VM's direct firmware boot target instead of loading external GRUB configuration. Keep recovery copies first. Do not disable firmware validation, clear existing trust databases or enrol test keys on a real device. Rebuild and sign again after any kernel, initramfs or UUID change. Signature verification alone is not a firmware boot test.

### Signed catalogues and release images

Use Python 3.11+ and `cryptography`. Example variables point to **new paths outside the source tree** on protected storage. Generate each key only once:

```sh
python3 security/sign.py generate "$CATALOGUE_KEY"
python3 security/sign.py generate "$RELEASE_KEY"
```

Transfer only the `.pub` files to the builder through an authenticated channel. `BPM_PUBLIC_KEY` and `RELEASE_PUBLIC_KEY` must be absolute paths to raw 32-byte **public** keys. Never substitute a private key. Generated private keys have a distinct header and the image audit rejects their length.

```sh
BPM_PUBLIC_KEY="$CATALOGUE_PUBLIC" RELEASE_PUBLIC_KEY="$RELEASE_PUBLIC" ./build.sh
```

On the signing workstation after reviewing the exact files:

```sh
python3 security/sign.py sign "$CATALOGUE_KEY" catalogue index.json
python3 security/sign.py sign "$RELEASE_KEY" release bypasser.iso
python3 security/sign.py verify "$RELEASE_KEY.pub" release bypasser.iso
```

Distribute `index.json.sig` next to `index.json` and its ZIPs. Distribute `bypasser.iso.sig` beside the ISO. Run `verify-release bypasser.iso` on an already trusted system provisioned with the public key, **before** writing media. Verification does not install anything. Unprovisioned builds refuse external catalogues and release verification. No production signing key is supplied.

### Tests and release blockers

`tests/firewall.py` exercises unsolicited traffic and outbound replies in disposable namespaces. `tests/luks.sh` tests an ephemeral LUKS2 file with the staged early userspace, without attaching disks. `tests/security.sh` checks signature tampering, context separation and image audit failures. `tests/packages.py` covers catalogue trust and archive integrity. `tests/sandbox.py` exercises Bubblewrap as a normal user. `tests/install.sh` uses mock disks, including LUKS unlock and cleanup. `tests/uki.sh` requires build outputs and signs with a disposable test certificate. Before release, test real encrypted reboots and wrong passphrases, verify firmware rejects modified UKIs, check networking on the built kernel, launch graphical sandbox apps, audit native application permissions and arrange an independent review.

### Development series 0.2.0

- `tests/firmware-boot.sh` uses a disposable OVMF variable store, checks both
  firmware flags and requires explicit rejection of unsigned and altered EFI
  children. This [firmware check](https://github.com/f-oxira/Bypasser/actions/runs/49846483634)
  is separate from the installed UKI test. New owner UKIs request an early
  firmware-state check before unlock. An unsigned loader can omit that request;
  only firmware enforcement establishes boot trust. GRUB remains unsigned.
- Clock correction uses two unprivileged HTTPS probes and a fixed gate toggle.
  It is opt-in, bounded to five minutes and independent of monotonic login
  throttling. It exposes the client's IP to both services and cannot bootstrap
  a badly incorrect clock. System-wide clock changes can affect applications.
- Clipboard transfer is explicit and text-only. Treat the entire active X
  display as one trust domain. Do not share secrets with untrusted clients.
- Package restore points are ordinary per-user data, not immutable or a
  replacement for a fresh signature check. Restoring switches off the package
  subscription; re-enable it explicitly after reviewing security fixes.

## Shield review handoff

**Internal verification only. No independent assessment or certification.**
Review the exact deployed revision, not just the test ISO. Guard installation
and startup are in `bypasser/build.sh`, `root/etc/start`, `gate.c` and `desk.c`
(paths below are relative to `bypasser/`). The feature is optional and skipped
in recovery. It does not make the live ISO a secure workstation.

| Review area | Evidence and residual scope |
| --- | --- |
| Launch decisions | `root/usr/lib/bypasser/exec_guard.py` holds fanotify permission events and passes the event file descriptor to a ClamAV subprocess as UID/GID 1000 with no supplementary groups. Scanner failures, timeout and busy state deny selected opens. The service needs root for fanotify. A stopped monitor cannot enforce policy. |
| Removable media | System-visible `/dev/` mounts are registered at startup and on mount notifications, with periodic retries. Other namespaces, unsupported filesystems, non-device sources and opens before registration are not guaranteed. A mark failure is surfaced in Shield. |
| Interpreters | Process and file names are heuristics, not a trust boundary. Tests exercise direct execution, BusyBox shell, sourced scripts and Python module reads. Other language suffixes have unit coverage only. There is no claim of universal interpreter, memory or nested sandbox coverage. |
| Verdicts | Clean content hashes expire after 30 seconds; changing definitions need not invalidate a previously cached verdict immediately. File metadata is rechecked before accepting a scan. This is not an immutable snapshot or a guarantee against concurrent writes after the decision. |
| Storage and privacy | `shield.py` stores results, local definitions and the vault under the user account. Same-account software can change them. Isolation is reversible and is not a sandbox. Review file ownership, race handling and restore behaviour independently. |

Reproduce local checks from `bypasser/` with `python3 -B tests/exec_guard.py`,
`python3 -B tests/shield.py`, `./tests/desktop.sh` and `./tests/security.sh`
(with the documented Python cryptography dependencies). For the disposable
Linux test, dispatch `live.yml` with `guard_probe=true` and `install_run` set
to a trusted full build containing fanotify permission support. `tests/guard-vm.sh`
uses the selected kernel and packaged scanner, overlays the checkout's guard
in a disposable guest, and allows a local harmless hash fixture **only in that
guest copy**. The guest uses no host disk or network. It does not validate the
public definition service, real USB hardware or an unmodified production boot.
An independent reviewer should record the revision, test environment, results,
remaining findings and retest decisions separately before deployment.

Recorded guest run: [49911666934](https://github.com/f-oxira/Bypasser/actions/runs/49911666934), guard revision `6a456c2ae`, base image run `49900002527`.
