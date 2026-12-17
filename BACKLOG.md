# Bypasser follow-up checklist

The requested System Management tests passed on plain ext4 and LUKS2 VMs. [Verification details](RELEASE.md#fresh-install-dual-root-verification).

## Integration

- [x] Review and merge [PR #13](https://github.com/f-oxira/Bypasser/pull/13).

## Deferred — not scheduled

- [ ] Support encrypted updates that change the kernel or installed initramfs, including rollback.
- [ ] Integrate Secure Boot with dual-root trials and restore.
- [ ] Reclaim obsolete system snapshots automatically without losing active, pending or rollback images.
- [ ] Validate installation, updates and recovery on physical hardware.

## Before a stable release — proposed checks

- [ ] Resolve live ISO signing and validate production trust keys independently of disposable VM fixtures.
- [ ] Verify the real release download, signature, upgrade and restore path.
- [ ] Decide which installation modes to support and document recovery requirements. Factory reset and dual-root updates are currently separate modes.

Physical hardware: [per-machine verification record](HARDWARE-VERIFICATION.md) (pending physical tests).
