# Bypasser · development build guide

**Not a stable release.** The version identifies a development series. Use the
full Git revision in `release.json` to distinguish builds. The current version
is defined in `bypasser/root/etc/os-release`. No production key is
in this repository. GitHub Actions artifacts are temporary, not signed releases.

## Get and check a test image

1. In **Actions → Bypasser live ISO**, choose a trusted completed build for the
   revision you want. Check the build, security jobs and actual installation
   steps, not just the overall green badge. Checks-only runs do not produce ISOs.
2. Download `bypasser-live` into a new folder. Extract the ZIP. Keep
   `bypasser.iso`, `release.json` and `SHA512SUMS` together. These filenames
   deliberately differ from the input archives in the source checkout.
3. Obtain the intended full 40-character lowercase Git commit independently.
   From a trusted checkout run `python3 bypasser/release.py verify /path/to/folder
   --revision FULL_COMMIT` (Python 3.11+). This checks both files and compares
   the metadata revision. Alternatively, in the extracted directory run
   `sha512sum -c SHA512SUMS` and compare `release.json`'s revision with the
   intended commit yourself. Stop if a check fails or a file is missing.
4. A checksum detects damage, not a malicious replacement of both image and
   checksum. For a signed image, use the separately authenticated release key
   and [signature instructions](SECURITY.md#signed-catalogues-and-release-images).
   Do not trust a key merely because it arrived with the download.

## Virtual machine requirements

These are test settings, not measured minimum requirements for physical PCs.

| Component | Test configuration |
| --- | --- |
| Processor | x86-64, QEMU software emulation supported |
| Memory | 4096 MiB guest RAM; allow additional memory for the host |
| Display | Standard VGA, Linux 32-bit framebuffer, at least 480 × 400 |
| Input | Virtual keyboard and PS/2 mouse |
| Storage | None for live testing; new, empty 7–128 GiB virtio-blk image for setup |
| Firmware | Boot live ISO with BIOS; boot the installed disk with x64 UEFI/OVMF |
| Network | None required for the offline desktop and installation |

### Start a disposable VM

On Linux with QEMU and OVMF installed, enter a **new** directory containing
only the verified image and metadata. These examples keep networking disabled.
Do not substitute physical device paths, mapped partitions or shared host folders.

```sh
# Live session only; no hard disk is attached.
qemu-system-x86_64 -m 4096 -vga std -nic none -boot d -cdrom bypasser.iso
```

For installation, first shut down the live VM. Use a fresh working directory
for every attempt. The following block refuses to replace an existing file.

```sh
(
  set -euC
  mkdir vm
  cp /usr/share/OVMF/OVMF_VARS_4M.fd vm/vars.fd
  truncate -s 12G vm/system.raw
  qemu-system-x86_64 -m 4096 -vga std -nic none -boot d -cdrom bypasser.iso \
    -drive file=vm/system.raw,format=raw,if=virtio
)
```

Choose **J Install**. Follow [blank disk setup](bypasser/README.md#blank-virtual-disks).
The system password and optional disk passphrase are separate. Retain both
away from the VM. Power off when prompted. Boot the disk **without the ISO**:

```sh
qemu-system-x86_64 -m 4096 -vga std -nic none \
  -drive file=vm/system.raw,format=raw,if=virtio \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file=vm/vars.fd
```

The default GRUB path requires Secure Boot off. The [owner UKI path](SECURITY.md)
is separate. Never copy test keys or test firmware variable files to real hardware.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Release checksum mismatch` | Stop. Check for mixed build files, then obtain a clean copy. Never regenerate checksums to make a download pass. |
| No blank disk choice | Use one new virtio disk with 512-byte logical sectors and no existing partitions. A disk with any nonzero bytes is refused. |
| Setup stopped after formatting | The operation is not reversible. Start over with a new disposable file. Do not attach a real disk. |
| UEFI shell or GRUB prompt | Remove the ISO, attach only the installed disk, use matching OVMF code and variables, and check that Secure Boot matches the chosen path. |
| `Secure Boot unavailable` | The owner UKI expects SecureBoot=1 and SetupMode=0. Check the private VM trust database and signed image. Do not clear a physical firmware trust store. |
| Encrypted volume cannot unlock | Check the original boot keyboard layout. Login and recovery codes cannot replace a lost LUKS passphrase. |
| Desktop preference problem | In the ordinary GRUB path select Recovery console, authenticate, run `recover-desktop backup` then `recover-desktop reset`, and sign in again. |
| No internet or clock sync | These VM commands intentionally use `-nic none`. The clock also needs explicit opt-in, DNS, valid TLS dates and two agreeing sources. |
| Device not shown or not working | Device Manager → Devices refreshes the PCI and USB interface list. A bound driver is not proof of operation; an unbound interface is not necessarily an error. An installed owner can allow or block supported USB audio or video interfaces; this can interrupt audio or camera use, is not a physical power switch, and allowing may require a driver rescan or reconnect. A device may expose multiple interfaces. This view does not list every device class or control other non-radio classes. Check Driver Manager and the application’s permissions. |
| Radio change not verified | Refresh the radio list and check for a hardware block. A removed or replaced adapter, state change during confirmation, or unavailable privileged channel cancels or makes the result uncertain; check the displayed state and reconnect safely. Per-radio controls require an installed owner session. |
| Application stuck in foreground | Press Ctrl+] to leave a graphical session. A headless catalogue check does not prove hardware acceleration or native client support. |

## Maintainer release gates

See [version and channel status](docs/release-channels.md): stable-channel
isolation and production distribution are not yet established. The optional
manual development-draft workflow described there does not publish or sign a
release and is not a substitute for these gates.

- Build from a clean revision. Update `bypasser/root/etc/os-release` for a new
  series; `release.py` reads it rather than maintaining a second build constant.
- Run **Bypasser live ISO** with `verify_install`. Repeat the install-only job
  with the same `install_run` ID and `encrypted_install`. Repeat with both
  `encrypted_install` and `secure_install` for the disposable owner UKI path.
  Reuse requires a manifest-format artifact (0.2.0 or newer).
- Review all failed/skipped steps. The EFI probe requires firmware to accept a
  signed child and reject unsigned and byte-altered children explicitly. The
  installed test is a separate check of the actual boot path.
- Use the [redistribution review preparation](docs/redistribution-review.md)
  and retain each build’s evidence; it is not legal approval or a complete SBOM.
- Before wider distribution, audit licences and corresponding sources for all
  bundled components, review native clients and firmware on target hardware,
  test recovery and upgrades, and arrange an independent security review.
- Production signing must happen offline with separately managed keys. Publish
  the ISO, revision, checksums, detached signature, changelog and known issues
  together only after these checks. Never upload the private key or VM disks.

### Offline candidate signing

For a **reviewed build only**, put exactly `bypasser.iso`, `release.json` and
`SHA512SUMS` in a fresh private directory on the signing machine. Use the
matching audited tool revision, Python 3.11+ and `cryptography`. Use an absolute
path for an offline Ed25519 release key created as described in SECURITY.md.
Use an independently confirmed 40-character Git commit, not a value taken from
an untrusted download. Do not sign files in a shared or writable staging area.

```sh
cd bypasser
python3 -I security/candidate.py sign "$RELEASE_KEY" "$CANDIDATE_DIR" "$REVISION"
python3 -I security/candidate.py verify "$RELEASE_PUBLIC" "$CANDIDATE_DIR" "$REVISION"
```

This creates two detached signatures: `bypasser.iso.sig` for the existing
`verify-release` utility and `SHA512SUMS.sig` for the entire file set including
version metadata. Publish all five files together, never the private key.
Recipients should use the second command with a trusted, separately obtained
public key and expected revision. It rejects unexpected files, mismatched
revisions and a substituted checksum manifest even when the replacement
checksums are internally consistent. Signatures authenticate bytes and the
signer's declaration, not the build environment or safety of the software.

## Development validation record

The checks below cover different revisions and fixtures. They are **not** a
single signed release qualification. Follow the run links to see exact commits.

| Evidence | What it covered |
| --- | --- |
| [Task Manager live metrics and graphs](https://github.com/f-oxira/Bypasser/actions/runs/50662459078) | Build `132c2dc`: fresh disposable UEFI installation and graphical Task Manager CPU/memory graphs accumulate samples without Refresh. Process metrics additionally exercised in a [networkless guest](https://github.com/f-oxira/Bypasser/actions/runs/50661801564), not physical hardware. |
| [Independent repository, fresh VM](https://github.com/f-oxira/Bypasser/actions/runs/50521732659) | Build `b6bef7a`: live desktop boot, fresh virtio installation and UEFI login, Device Manager properties navigation and simulated checks. No physical hardware or production keys. |
| [Session tool navigation](https://github.com/f-oxira/Bypasser/actions/runs/50522734664) | Build `1f042d9`: fresh installation and UEFI login with Device Manager properties and Services Manager details navigation. Later service-mode labelling is not covered by this run. |
| [Current disk preparation probe](https://github.com/f-oxira/Bypasser/actions/runs/50521735517) | Disposable SATA and NVMe guest disks, `b6bef7a` preparation script over earlier `cb23746` ISO. GPT, FAT32 and ext4 creation, not a full installation or physical hardware. |
| [Encrypted owner-signed installed VM](https://github.com/f-oxira/Bypasser/actions/runs/50523747685) | `b6bef7a` ISO reused with disposable owner signing keys and OVMF variables for an encrypted installation. Does not sign the live ISO or establish production trust. |
| [NVMe and SATA installation VMs](https://github.com/f-oxira/Bypasser/actions/runs/50522982886) | Encrypted NVMe on the `cb23746` ISO; separate [plain SATA install](https://github.com/f-oxira/Bypasser/actions/runs/50522985355) reused the same ISO. Neither is physical hardware testing. |
| [Update Manager userspace](https://github.com/f-oxira/Bypasser/actions/runs/49875750748) | Rebuilt userspace at `6149058bb`. Signed ISO staging with a tiny test image, cache tampering, app update UI, offline release set and sandbox checks passed. No ISO produced in this run. |
| [Combined live and installed boot](https://github.com/f-oxira/Bypasser/actions/runs/49867664711) | Fresh build `ac6c447dc`: offline Brave round trip, encrypted virtio setup, test-signed installed UKI and OVMF login on the same build. |
| [Encrypted SATA and signed staging](https://github.com/f-oxira/Bypasser/actions/runs/49873735917) | Fresh build `c775b6eb3`: isolated release staging fixture, live Brave, AHCI SATA preparation, encrypted setup, owner-signed installed boot and Update Manager navigation. Predates the notification cache shortcut. |
| [Encrypted NVMe and Update Manager](https://github.com/f-oxira/Bypasser/actions/runs/49868924858) | Fresh `a3fa124e5` kernel and userspace, emulated NVMe, signed installed boot and login. Opened Update Manager from Start, visited App restore and GitHub updates, returned and signed out. |
| [Signed app upgrade in a guest](https://github.com/f-oxira/Bypasser/actions/runs/49872769708) | Earlier ISO plus an isolated test overlay: upgraded Calculator via a temporary signed catalogue and rendered it under Bubblewrap. Release responses were local fixtures, not GitHub publication. |
| [Disposable app VM](https://github.com/f-oxira/Bypasser/actions/runs/49866724483) | Brave rendered the test page and downloaded a loopback fixture. Other app profiles did not see that file. Java and Prism version commands passed, not a Minecraft login. |
| [NVMe and SATA preparation](https://github.com/f-oxira/Bypasser/actions/runs/49868077438) | Two disposable 7 GiB QEMU files, current preparation script over an earlier ISO. Both GPTs and FAT32/ext4 creation checked. This probe does not test physical drives or UEFI login. |
| [Fresh owner-signed encrypted installation](https://github.com/f-oxira/Bypasser/actions/runs/49854644618) | Built `f18a91f97` from source. The disposable installation used its original initramfs, a test-signed UKI and private OVMF keys. Wrong key, successful unlock, login and sign-out passed. The downloadable live ISO is not itself signed and predates the live browser fix. |
| [Live Brave round trip](https://github.com/f-oxira/Bypasser/actions/runs/49856808775) | Remastered VM test media: live desktop, settings, System Manager, terminal, Brave offline welcome page, return to desktop and shutdown. This validates the live root switch separately. |
| [Standard installation](https://github.com/f-oxira/Bypasser/actions/runs/49846281417) | New ISO, graphical setup, installed UEFI login and sign-out |
| [Guided encrypted setup](https://github.com/f-oxira/Bypasser/actions/runs/49845154825) | Blank virtual disk, LUKS2 and independent reboot |
| [Wrong key and retry](https://github.com/f-oxira/Bypasser/actions/runs/49850186645) | Reused development ISO; verified manifest and explicit LUKS passphrase rejection before successful login |
| [Secure firmware policy](https://github.com/f-oxira/Bypasser/actions/runs/49846483634) | OVMF signalled active enforcement, accepted an enrolled image and rejected unsigned and modified children |
| [Owner-signed UKI diagnostic](https://github.com/f-oxira/Bypasser/actions/runs/49851929251) | Reused ISO with rebuilt early boot code, encrypted disk, firmware state check, unlock and login |
| [Desktop and security checks](https://github.com/f-oxira/Bypasser/actions/runs/49850072213) | Simulated desktop stress, X11 selections, storage, signing, sandbox profiles and catalogue interactions |
| [Brave guest probe](https://github.com/f-oxira/Bypasser/actions/runs/49855135542) | A disposable Linux guest loaded the staged browser under the current Bubblewrap policy and detected the offline page on its private X server |

### Repeating diagnostics

- `checks_only` runs fast suites without publishing an ISO. For extra local
  framebuffer sequences use `STABILITY_SEED=42 ./tests/stability.sh` in `bypasser/`.
  `STABILITY_SEED=101 STABILITY_RUNS=50 ./tests/stability.sh` repeats the
  extended local exercise (1,050,000 transitions, seven display modes, separate
  temporary homes, ASan and UBSan). It does not measure hardware frame rates.
- `check_browser` on a full build adds a first-run desktop → Brave → desktop
  interaction. It checks an offline page, not streaming, sign-in or downloads.
- `install_run` plus `disk_probe` uses disposable NVMe and AHCI files in place
  of the graphical install. `install_bus` chooses a disk for the full installer
  test. Native buses load the ISO's kernel and initramfs with native preparation
  enabled; the installed disk still boots independently with UEFI.
- `install_run` plus `browser_probe` **replaces** installation testing with an
  isolated networkless browser probe. Also select `check_browser` to remake
  test media and exercise the graphical handoff rather than inspecting X pixels
  directly. These diagnostics use the earlier kernel and payload, with the
  checked-out live init and browser policy. Do not redistribute the test VM.
- `test_current_init` with `secure_install` is a diagnostic only. It appends the
  checked-out init and firmware reader before signing the disposable UKI, useful
  for testing fixes without kernel recompilation. Leave it **off** to validate
  the original build's installed initramfs. Firmware checks are never skipped.

### Publishing app updates

Use a reviewed checkout and a separate **offline** BPM signing key. Never
commit the private key or upload it to Actions. Provision its 32-byte raw public
key via `BPM_PUBLIC_KEY=/absolute/path/to/catalogue.pub` when building the image.
This is separate from `RELEASE_PUBLIC_KEY` and firmware keys. Without that trust
anchor the client refuses remote packages. Increase the numeric version in
`bypasser/software/build.py` for every changed package, including wrappers.

From the repository root on the offline signer, using Python with `cryptography`:

```sh
# Generate only once, outside the checkout, on protected offline storage.
python3 bypasser/security/sign.py generate /offline/catalogue
# Use a fresh output directory per release.
python3 bypasser/software/release.py sign /transfer/app-assets /offline/catalogue
python3 bypasser/software/release.py verify /transfer/app-assets /offline/catalogue.pub
```

Verification rebuilds the ZIPs and index from the checkout and rejects mismatches
or extra files. Transfer only the verified assets. Attach `index.json`,
`index.json.sig` and every `<package>.zip` individually, not an enclosing ZIP,
to the same draft `vMAJOR.MINOR.PATCH` GitHub Release as the OS assets. Verify
all assets before publishing as latest stable. The manager does not consume
branch snapshots, workflow artifacts or prereleases. Avoid publishing an
app-only release as latest: the OS checker also reads that release.

`python3 -B bypasser/tests/update_manager.py` uses disposable keys and a mock
transport. It tests actual package installation, not production publication.

### Combined GitHub release preflight

After signing the OS and apps separately, return to the reviewed source
revision. Keep the two input directories separate. Using **only public keys**
and a fresh destination, run from the repository root:

```sh
python3 -I bypasser/security/release_set.py \
  "$CANDIDATE_DIR" /transfer/app-assets /transfer/github-assets \
  "$RELEASE_PUBLIC" "$CATALOGUE_PUBLIC" "$REVISION" "$TAG"
```

`REVISION` must be the audited full commit ID and `TAG` must match the image
version, e.g. `v0.2.0`. The preflight requires two distinct public keys, checks
both sets of signatures, compares the package archives with a local rebuild,
checks the tag against both the source and signed OS metadata, and enforces the
per-file ISO size limit. Allow space for another copy of the ISO. The result is
one flat directory for review, not a publication command. It does not inspect
the running OS trust store, verify a clean checkout, or prove build provenance.
Never publish an unreviewed development build as a stable release.

### System rollback development status

`python3 -B bypasser/tests/boot_slots.py` exercises the two-slot transaction
policy with temporary files. It records one trial before selecting the new
revision. Without confirmation the next selection falls back to the known-good
revision. A successful confirmation retains the former system as a restore
point. Cancelling a rollback preserves the restore point.

This is **not enabled on installed systems**. The current installer creates one
system filesystem. Still required: verified inactive image placement, protected
state accessible before root selection, bootloader integration with independent
kernel and initramfs fallback, and authenticated boot health confirmation.
Never use a per-user download directory as trusted boot state.

`slot_store.stage` is the experimental handoff from a download to a private
revision-named snapshot. It takes a directory descriptor, not a user-provided
boot path. It checks the signed metadata before copying the ISO, authenticates
the private copy, syncs it and only then commits the trial record. A failed
commit can leave an unreferenced snapshot; retry verifies it before reuse.
`tests/updater.py` exercises this using disposable keys and regular files.
This is not a privileged service. The private snapshot is not an installed
root. Boot-time image validation, snapshot cleanup and the integration work
above remain prerequisites for enabling this on a real installation.

The handoff now also extracts `/live/system.sfs`, `/live/linux` and the
installed `/live/root.gz` (not `/boot/root.gz`) into the private snapshot.
It checks the compressed root's OS identity and version before arming a trial.
`tests/slot_payload.py` uses a generated ISO with a real SquashFS filesystem
and synthetic kernel and initramfs fixtures. This is not a boot test.

### Two-build boot and rollback diagnostic

[Run 49884824801](https://github.com/f-oxira/Bypasser/actions/runs/49884824801)
booted four disposable QEMU desktops. Set `install_run` to the trial build
(`49873735917`) and `slot_baseline` to a different build (`49868924858`),
leaving the other probes off. Both artifacts are development versions 0.2.0;
the test selects distinct revisions explicitly, not via the newer-version feed.
It signs temporary copies with a disposable key. Before each boot the host
selector consumes the trial, verifies the ISO and compares its freshly extracted
kernel, initramfs and SquashFS against the selected payload. This costs extra
storage and is not intended as a fast production boot path.

The harness stopped B after desktop rendering but before confirmation, booted A,
retried and confirmed B, then requested rollback and confirmed A. QEMU directly
loads the selected kernel with a test-only initramfs extension and read-only
SquashFS drive. The host owns the state and observes desktop pixels. This does
not exercise firmware selection, a production signing key, installed accounts,
persistent user data or a guest health service. Never distribute these test keys
or test initramfs files.

### Shared account and home diagnostic

[Run 49886650239](https://github.com/f-oxira/Bypasser/actions/runs/49886650239)
extended the preceding test to five graphical sign-ins: baseline A, interrupted
B, fallback A, confirmed B and manual rollback A. The two read-only system
images shared one disposable ext4 file. Only the first boot received the test
account hash. Subsequent boots loaded it from that volume. Before each login,
a guest process running as UID 1000 checked the full prior document sequence,
Calculator's HTML digest, executable access and desktop entry. It then appended
the next marker and synced the writes. The interrupted trial therefore tests
survival of committed data, not unsaved edits. Rolling the system back did not
rewind the document.

This is a test overlay, not a change to the production installer. The fixture
uses an unencrypted temporary disk, reconstructs the account from its original
hash, and does not test password changes, application data format migrations or
bootloader-driven confirmation. The test checks the app files, not a relaunch.

### Encrypted profile and password change diagnostic

[Run 49890570255](https://github.com/f-oxira/Bypasser/actions/runs/49890570255)
repeated the five-boot test with an encrypted, shared LUKS2/ext4 profile.
The guest identifies both disposable virtual disks by serial and read-only
status, and checks the entire new profile image is zero-filled before formatting.
During the first B session the test workspace requested a password change
through the authenticated gate socket. Fallback A, retried B and rolled-back A
then used the replacement password. The document sequence and Calculator
checks ran on each boot. This exercises the password protocol, not its GUI.

The test-only gate is compiled with `ACCOUNT_DIR=/accounts`. The normal build
still uses `/etc`. The VM injects an ephemeral disk key into a temporary
initramfs extension; this verifies encrypted storage persistence, **not** secure
production key provisioning. No host disks, production secrets or firmware
variables are used. Slot selection and confirmation still run on the host.

The external selector now retries the verified active image immediately if a
trial fails authentication or payload checks. Failure of both images stops
selection. The two-build diagnostic corrupts only a temporary trial kernel
copy before the first boot, then restores the fixture for the interrupted
trial and confirmation tests. This does not change the installed bootloader.

### Guest readiness and trial confirmation

[Run 49913268673](https://github.com/f-oxira/Bypasser/actions/runs/49913268673)
used `install_run=49900002527` and `slot_baseline=49873735917` with a test
initramfs overlay containing the checkout's desktop, gate and startup script.
The signed-in desktop reports after presenting its first frame. The supervisor
checks normal startup, the firewall-ready marker and a successful lookup of
`table inet bypasser` with nft before creating `/run/desktop-ready`. The table
lookup is a liveness check, not validation of individual rules. Recovery and
pre-login sessions cannot confirm a trial. The final startup path also withholds
readiness if the runtime mount or a pending profile exchange fails.

The VM harness additionally requires the expected desktop pixels and a guest
serial receipt specific to this boot and revision. In the interrupted B trial
it removes only the readiness flag, leaving the firewall installed. A visible
desktop without a receipt must remain unconfirmed. The following boot selects
A, then the test retries B and restores A, retaining the encrypted profile.
The serial transport and nonce are diagnostic only, not remote attestation.
The host still owns slot selection and confirmation. No installed bootloader,
production update service or automatic reboot is enabled by this check.

### Guest-written trial confirmation

[Run 49925296770](https://github.com/f-oxira/Bypasser/actions/runs/49925296770)
repeated the encrypted five-boot diagnostic with a third, disposable 32 MiB
ext4 disk. The controller seeds it with the selected transaction before each
boot. The test initramfs identifies the disk by serial, mounts it at
`/boot-state` and supplies the selected identity in `/etc/bypasser-running-slot`.
After the authenticated first frame and firewall check, gate invokes the
fixed `boot_slots.py` helper. It checks the root-owned readiness files and
commits only the matching started trial, preserving the previous system.
Recovery cannot confirm. Ordinary single-root installs lack the identity and
skip this helper.

After stopping QEMU the test replays only the journal of the temporary state
image and reads the guest's actual slot record. The unhealthy trial must leave
it unchanged; successful trials must have swapped the active and previous
identities. The controller validates and carries that record to the next boot.
This tests guest-side persistence, not firmware selection: the host still
selects the boot payload and provides the verified identity. Do not provision
these files manually on a single-root installation.

### Persistent UEFI trial and graphical rollback

[Run 49949315801](https://github.com/f-oxira/Bypasser/actions/runs/49949315801)
uses `install_run=49900002527`, `slot_baseline=49873735917`. Unlike the
previous direct-kernel test, OVMF boots the generated GRUB EFI entry from a
disposable GPT image. The two signed development snapshots are verified and
extracted before provisioning. The EFI partition contains both kernels and
installed initramfs files plus one fixed diagnostic overlay. A separate ext4
partition carries the private transaction and GRUB environment. Both read-only
system disks and the encrypted test profile remain attached. No per-boot
host rewrite, `-kernel` argument or host selection of an active root is used.

GRUB consumes the trial before starting its kernel. The guest checks the
kernel label against the pinned root identities. A consumed but unstarted
trial falls back; a started but unconfirmed trial also falls back. The test
interrupts B before root selection, signs into A, schedules and cancels a
trial, then uses **Install and restart**. B changes the password and fails
health confirmation. After power loss A accepts the new password, retries
B, then B confirms and uses **Restore and restart** to return to A. The test
checks real QMP guest-reset events, desktop prompts, files and a journal-replayed
**copy** of the guest ledger. The source disk isn't repaired by the harness.

This is not production provisioning. Both roots are prepared by CI and share a
version number. Test credentials and injected tools are confined to disposable
media. GRUB and the writable ledger are not an authenticated boot chain; host
verification assumes the read-only disks remain attached as provisioned. The
standard installer still creates one root. Do not install the fixture boot
configuration, keys or initramfs on real devices.

### Factory reset verification

The [plain ext4](https://github.com/f-oxira/Bypasser/actions/runs/50033135459)
and [LUKS2](https://github.com/f-oxira/Bypasser/actions/runs/50034032751)
full builds ran the graphical installation test with Update Manager, a second
account, the owner reset confirmations and a second UEFI boot. Pressing Tab
before using the owner password checks that the previous secondary login is
no longer selectable. `tests/factory.py` separately checks interruption,
cancellation, invalid hashes and generation contents. This is an offline
OS reset for reuse, not data destruction. The encrypted test uses disposable
credentials; it does not test production firmware or physical drives.

### Experimental installed image slots

This mode is for disposable development VMs, **not** for sensitive data or
production use. It requires an ext4 root (plain or LUKS2), an EFI system partition,
GRUB and a release public key pinned independently at build time. The manual
workflow's `dual_root_test` requires `verify_install` and a virtio disk;
enable `encrypted_install` for LUKS2. Keep `secure_install` off. Its ephemeral publisher is
not a release authority. Do not distribute the resulting test ISO as a release.
Normal builds leave `BYPASSER_DUAL_ROOT` off. The two modes currently provide
either a factory reset or dual-root updates, not both on the same installation.

In the experimental mode the installer provisions slot A from the live base.
The boot ledger, inactive image store and per-image writable layers live under
`/boot-state/private`. Accounts and home folders are shared; restoring a system
is not a rollback of account passwords or documents. Each saved installation
requires the original ISO plus space for extracted components and an independent
verification pass. Old snapshots are retained; monitor free space. A matching
signed manifest, strictly newer version, architecture, OS identity, kernel
header, installed initramfs and compatible slot ABI are required.

On plain ext4 the firmware-facing record is separate from the private
transaction. GRUB clears a trial before starting it. On LUKS2 the firmware
loads the original kernel and installed initramfs without reading the ledger.
The initramfs prompts for the existing disk passphrase and then selects and
consumes the trial inside the unlocked filesystem. To avoid booting a new
root with incompatible boot files, the encrypted path requires byte-identical
`linux` and `root.gz` in the signed update. Both SHA-256 hashes are checked
before scheduling and again before mounting a downloaded root. No passphrase
or unlock key is stored in the EFI system partition. Releases changing these
files need a separate boot upgrade; this path only updates userspace.

In both cases only the owner desktop health check can
promote it. A failed trial requires another boot to fall back. Firmware still
trusts the writable local boot files. User-space verification does not authenticate
code that ran before it, and a damaged disk can require trusted external media.

### Fresh-install dual-root verification

At `b49c28eaf`, both [plain ext4](https://github.com/f-oxira/Bypasser/actions/runs/50061940019)
and [LUKS2](https://github.com/f-oxira/Bypasser/actions/runs/50061944681) passed
on disposable UEFI VMs. The harness seeded the owner cache with a locally
signed synthetic next version. Inside the installed guest, the owner reviewed
and installed it through Update Manager, restarted, signed in to confirm the
trial, and restored the previous system. A second user signed in after the
restore. This tests offline staging, not a production download or hardware.

### Signed cross-version UEFI test

[Run 50039844228](https://github.com/f-oxira/Bypasser/actions/runs/50039844228)
used `install_run=50034032751` (0.2.1) and `slot_baseline=50033135459`
(0.2.0). On the runner, a disposable key signed the development fixture. The
release checker consumed local streams instead of GitHub HTTP responses, and
`stage_saved` authenticated private copies and extracted the installed payload.
The VM had read-only system disks, a separate read-only copy of the saved
release and a disposable encrypted profile. After the two simulated failures,
the upgrade retry went through **Update Manager → OS image → Review saved
system for installation**, verified the saved ISO in the guest and requested
**Install and restart**. The VM confirmed the trial, restored the previous
system and rechecked account data. This is not an Internet download, a
production signature, or proof of provisioning by the normal installer.
