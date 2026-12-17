# Physical hardware verification — Bypasser

**Status: 0/10 verified.** Copy this record per physical PC. VM results do not count. Record failures and unsupported configurations separately from passes.

PC model / firmware version: ___  CPU / GPU: ___  Network and audio adapters: ___

Build commit / ISO SHA-256: ___  Date / tester: ___  Storage interface: ___

Use a dedicated test PC with a spare empty drive, disconnect data drives, and keep recovery media available. Use disposable accounts and non-sensitive test files. Never record passwords, keys or device serial numbers. Review [installation guidance](bypasser/README.md) and [boot trust limits](SECURITY.md) first. Do not change production firmware keys.

| Check | Acceptance criteria | Result / evidence |
|---|---|---|
| 1. Plain installation | Install on the spare drive, remove media, cold boot via UEFI, sign in, save a file and confirm it persists after reboot. | Not run |
| 2. Encrypted installation | On a separate clean test installation, confirm wrong passphrase rejection, correct unlock, login and persistent files after power cycling. | Not run |
| 3. Secure Boot | Use a supported signed installed configuration on a dedicated test platform. Confirm enforcement is active and the signed installation boots. Record trust chain and firmware status. Unsigned live media does not qualify. | Not run |
| 4. Networking | Test wired and wireless separately: acquire address, resolve DNS, load HTTPS, disconnect and reconnect. | Not run |
| 5. Bluetooth | Pair a test input device, verify input and reconnect after reboot. | Not run |
| 6. Display | Record resolution, check text, pointer, window redraw and external display where present. | Not run |
| 7. Audio | Play a test sound, adjust volume, record a short microphone sample and verify playback. | Not run |
| 8. USB | Verify keyboard, mouse and spare removable storage; copy a test file and compare hashes after safe removal and reconnection. | Not run |
| 9. Laptop power | On a laptop, verify battery reporting, AC transitions, charging, brightness and clean shutdown. A desktop cannot close this check. | Not run |
| 10. Updates and recovery | On a disposable dual-root build, verify a signed upgrade, trial login, restore and second-user login with intact files. Repeat on LUKS2 with unchanged boot pair. Test factory reset separately on a single-root installation. | Not run |

For each result attach a redacted observation, build identity and evidence reference. Mark missing hardware or unavailable signed builds **blocked**, not passed. Record defects and rerun failed checks before sign-off. Scope any compatibility claim to the tested models and builds.

## Capture evidence on Bypasser

Open **System Manager → Drivers → Hardware**. Use Next for inventory, Refresh to rescan and Save to create a new private JSON report in your home directory. Reports are local; copy them off a temporary live session before rebooting.

- `system-manager --diagnose` prints a JSON snapshot.
- `system-manager --save` writes a new `~/hardware-*.json` as a regular user.
- `system-manager --compare` takes two snapshots around an interactive prompt. Connect a peripheral or plug in Ethernet, wait for detection and press Enter. Compare the checks and inventory counts. Redirect stdout to a private file if needed.

Detected means the kernel exposed a matching node; not seen means none matched; unknown means evidence is unavailable. Unbound PCI or USB endpoint classes are possible driver gaps, not proof of missing drivers. Only selected common classes are scanned. No change does not rule out a working device. Confirm functionality manually using the table above. Reports omit usernames, serials, MAC addresses and network names. Review before sharing.
