# Installing Bypasser in a disposable VM

**Experimental, VM-only instructions.** No physical installation has been
verified. Do not attach a physical disk, host directory, or existing VM disk.
Installation writes are irreversible; use a new disposable disk and back up any
files elsewhere. The development ISO is unsigned and is not a stable release.

1. Obtain the ISO and verify the ISO, metadata, and expected revision using
   [the download and verification guide](../RELEASE.md#get-and-check-a-test-image).
   A matching checksum is not a signature.
2. Use the isolated QEMU setup and new virtual disk in the [VM guide](../RELEASE.md#start-a-disposable-vm).
   Boot live without networking first. The VM examples are tested configurations,
   not minimum requirements for physical machines.
3. Select **J Install**. The wizard can prepare a completely blank eligible
   virtual disk, or install to existing empty partitions. The latter requires a
   FAT32 EFI partition and an empty ext4 system partition on the same virtual
   disk; it does not resize or format existing partitions. See
   [installation prototype](../bypasser/README.md#installation-prototype--disposable-virtual-machines-only)
   and [blank virtual disks](../bypasser/README.md#blank-virtual-disks) for
   preparation and LUKS2 limitations. If a disk is missing, stop and investigate;
   do not work around a refusal by selecting another disk. Disk Management's
   mount, holder and swap observations are snapshots, not authorization to
   resize or format a device; layered swap or other uses can be missed.
4. Review the selected virtual disk and partitions, set the account password,
   and enter the exact confirmation shown. An optional disk encryption passphrase
   is separate from the account password. Keep both securely; an account
   recovery code does not unlock LUKS. An interruption can leave a partial install.
5. After success, power off, detach the ISO, and boot the same virtual disk with
   UEFI as described in the VM guide. Sign in, open Notes, enter a test line
   and press Ctrl+S. Check the save status. Sign out, select Power off at the
   sign-in screen, then boot again and open Notes to check the line persisted.
   A networkless QEMU test performed this round-trip on a disposable virtio
   disk using the development ISO from Actions run 50662459078; the test run
   was 50813935872. It checked the displayed note before and after powering
   off and booting without the ISO. This is VM evidence for that ISO and
   configuration, not verification of another build or physical storage.
   Repeat the check for your own test install and keep independent backups.

The default GRUB path needs Secure Boot off. The experimental owner-signed UKI
path is separate and uses disposable VM keys; neither that test nor these
instructions establish production Secure Boot trust. For problems, see
[troubleshooting and recovery](recovery.md).
