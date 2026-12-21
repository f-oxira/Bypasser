# Troubleshooting and recovery — experimental VM

Stop before making changes to an unfamiliar disk. These instructions cover
VM testing only; they do not establish physical compatibility or recover
unbacked-up data. See the [release troubleshooting table](../RELEASE.md#troubleshooting)
and [security guidance](../SECURITY.md) for additional details.

| Symptom | Safe first step |
| --- | --- |
| Image verification fails | Stop. Obtain a clean image and its metadata; do not regenerate checksums to make it pass. Verify the expected revision independently. |
| Installer finds no disk | Confirm that the VM has a new supported disk attached and review the [VM-only installation guide](installation.md). Do not select a different or real disk to bypass a refusal. |
| Installed VM returns to firmware | Detach the live ISO and check the VM's OVMF code, writable variables file and virtual disk. The ordinary GRUB path needs Secure Boot off. |
| Account password forgotten | Use an already-created one-use recovery code at sign-in. It is not a LUKS passphrase. Without the code, this is not a password-bypass procedure. |
| Disk passphrase lost | An account password or recovery code cannot unlock LUKS. Restore from an independent backup; there is no promised bypass. |
| Desktop preferences broken | Boot the ordinary GRUB **Recovery console**, unlock if required, and sign in normally. Run `recover-desktop list` or `recover-desktop reset`; then exit, power off and reboot. This is not root access and does not repair files or accounts. |
| Network or hardware unavailable | Check connections and configuration, refresh Device Manager and review Driver Manager. Detection and driver binding are not functional tests. Physical compatibility is unverified. |

## Desktop preferences from the recovery console

This applies to the ordinary GRUB-installed VM, not the owner-signed UKI path.
Select **Bypasser | Recovery console**, unlock the disk if it is encrypted,
and sign in with the account's normal password. `recover-desktop list` lists
existing preference backups. `recover-desktop backup` saves preferences,
wallpaper and avatar; `recover-desktop reset` first attempts a backup and then
removes those settings. To restore a listed backup use `recover-desktop restore
saved-XXXXXXXX`, replacing the example with the exact listed name. Exit the
console, shut down and start a fresh session. These snapshots are not backups
of documents or installed applications. A networkless QEMU test (Actions run
50845135819, using the development ISO from run 50816079608) selected the
ordinary GRUB recovery entry, signed in as the installed account, reset and
restored a test preference file, checked a Notes document was still present,
and powered off. The test used a disposable unencrypted virtio disk; it did
not verify LUKS recovery, the owner-signed UKI path or physical hardware.
This guide has not been independently walked through on real hardware.

## Know the difference before resetting

A desktop preferences reset affects preferences, wallpaper and avatar, not your
personal documents or the OS. Profile switching and factory reset have different
scope. Factory reset can make accounts and home contents absent from the new
session, and is **not** secure erasure. Back up independently before attempting
any reset. Review the [full recovery instructions](../bypasser/README.md#account-and-desktop-recovery),
[profile reset](../bypasser/README.md#reversible-profile-reset), and
[factory reset limitations](../bypasser/README.md#factory-reset-on-new-installations).
The owner-signed UKI path does not use the GRUB recovery menu.
