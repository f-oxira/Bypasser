# Bypasser: challenging work handoff

This is a handoff for Claude. The owner wants help with the **most time-consuming and technically challenging software work** in the existing fixed 60-item checklist. Do not add checklist items or mark work complete merely because code exists. Work in small, reviewable increments and preserve existing changes. Before editing, inspect the current branch, working tree, recent commits and applicable instructions; this handoff is a snapshot, not a substitute for checking current state.

## Current state

- Snapshot: branch `arena/74284df5-bypasser`, commit `f1218b4`. The fixed checklist is in [FIXED-60.md](FIXED-60.md) and the shared Drive as `Fixed-60.txt`; repository backlog is [BACKLOG.md](BACKLOG.md).
- Only **#11 Task Manager metrics/graphs** and **#52 development ISO checksums/instructions** have been counted complete: **2/60**. Physical verification is **0/10**. Several other items have partial implementations and VM coverage; don't reset or double-count that progress.
- Bypasser 0.2.1 is experimental. An unsigned development image, checksum, fixture signature or passing VM test is not a production release, hardware qualification, independent audit or legal approval.
- Recent evidence: [full ISO and graphical install on fab1b00](https://github.com/f-oxira/Bypasser/actions/runs/52790635040) and [checks on f1218b4](https://github.com/f-oxira/Bypasser/actions/runs/52798974155) passed. The install run exercises Services Manager's Run once and last-return display. Event Viewer improvements in `f1218b4` are partial #27, not a comprehensive logging solution.
- Experimental development-draft release automation exists, but no actual GitHub draft creation has been exercised; production signing and release policy remain unresolved. See [channel status](docs/release-channels.md).

## Priority 1 — installed updates, boot and recovery (#20–24, #59)

This is the highest-risk, most interconnected work. Start with an architecture and test matrix based on the current code and document supported versus refused combinations. Then select one bounded gap at a time:

1. **Encrypted kernel/initramfs changes and rollback (#20):** design and implement a recoverable staged update for supported LUKS configurations. Test old and new boot artifacts, unlock, interruption/failure at each persistent-state transition, fallback and rollback on *disposable virtual disks*. Never weaken signature verification or assume the account password unlocks LUKS.
2. **Secure Boot plus dual-root trial/restore (#21):** define and exercise the owner-signed UKI, root identity, firmware trust and trial confirmation/rollback lifecycle. Use temporary test certificates only. Do not confuse an owner-signed VM fixture with a production-trusted boot chain; a signed UKI does not by itself authenticate a mutable root filesystem.
3. **Safe snapshot reclamation (#22):** define reachability and locking for active, pending, rollback and recovery references. Implement fail-closed cleanup with dry-run or equivalent inspection; test stale/incomplete state, concurrent staging, interruption, missing references and space pressure. Never delete an image merely because its name looks old.
4. **Factory reset with dual-root (#23):** specify which data, credentials, boot state and snapshots survive; retain the current refusal for unsupported combinations until the full transition and interrupted-reboot recovery are proven in disposable VMs.
5. **Recovery (#24):** extend the existing ordinary GRUB recovery coverage to appropriate encrypted and owner-UKI paths, preserving authentication and user data. Document what is and isn't recoverable. Exercise the documented UI/boot path rather than only calling helpers.

Key starting points: `bypasser/root/usr/lib/bypasser/{boot_slots,installed_slots,slot_store,prepare,factory,recovery,updater}.py`, `bypasser/root/init`, `bypasser/tests/{slot_vm.py,installed.py,installed_upgrade.py,installed_slots.py,boot_slots.py}`, [recovery guide](docs/recovery.md), [RELEASE.md](RELEASE.md), and `.github/workflows/live.yml`. Check actual dependencies and supported paths before changing any of them.

**Acceptance per increment:** negative and interruption tests, unchanged trust boundaries, a disposable QEMU end-to-end boot/install/rollback scenario when relevant, documentation of residual risks and exact CI evidence. A helper/unit test alone does not finish these checklist items.

## Priority 2 — external graphical windows and displays (#10, #13–15)

Investigate the current desktop, native application hosting and X11 integration before choosing a design. Develop a staged architecture for movable/resizable external windows, focus/input, stacking, close and crash handling, then multiple monitors, per-output resolution/refresh/scaling and cross-application drag-and-drop. These are large features: implement and verify one vertical slice at a time; don't present existing internal desktop panels as proof that external applications work.

Starting points: `bypasser/desk.c`, `windows.h`, `display.h`, `device.h`, `xclipboard.h`, `text-transfer.h`, and `bypasser/tests/{desktop.sh,desktop.c,clipboard.c}`. Add deterministic rendering/input tests and at least one real external GUI application in an emulated display/VM; include hotplug, focus, resize and failure cases as applicable. Separate emulated displays from actual monitor/hardware testing. Avoid silently weakening sandbox or session boundaries for integration.

## Priority 3 — network policy and VPN (#6–8)

- **Firewall (#6):** specify persistence, IPv4/IPv6, ports/protocols, app identity limitations, validation and atomic application/rollback. Existing temporary system-wide destination blocks and per-app permissions are not a persistent application firewall. Test namespace-isolated traffic in both families, reboot/reapply, bad rules and privilege failures; don't lock out remote users or modify host firewall rules.
- **VPN (#7):** extend existing WireGuard import/provisioning toward explicit DNS behavior, connection monitoring and a fail-closed kill switch only after defining boot, reconnect, interface loss and IPv6 semantics. Test with isolated namespaces and mock endpoints; avoid real credentials and don't claim leak prevention without measured negative traffic tests.
- **Remote Desktop (#8):** authenticated incoming sessions and additional protocols require a design and threat model, explicit owner consent, authentication, isolation, lifecycle and negative tests. Existing browser-based outgoing access is not incoming remote desktop. Do not expose a listening service by default.

Start with `bypasser/root/usr/lib/bypasser/{vpn,tools,permissions}.py`, firewall configuration, `bypasser/gate.c`, and existing firewall/VPN tests. Coordinate policy decisions with the owner before making externally reachable services or production defaults.

## Priority 4 — mixer and real-device readiness (#5, #28, #31–39)

Build on the existing ALSA stream/gain work rather than equating detection with function. Emulated HDA playback/capture and per-app gain, including a sandboxed stream, have been exercised; audible behavior, independent sandboxed concurrent streams, Bluetooth and real devices remain unproven. Add automated concurrent-isolation, device-change and recovery tests wherever possible, but keep physical checks explicitly pending. See `bypasser/{volume.c,app-volume.h}`, `bypasser/root/usr/share/bypasser/volume.conf`, `bypasser/tests/{session-lock-vm.sh,session-lock-guest.py,audio-interface-guest.c}` and [requirements](docs/requirements.md).

## Non-negotiable boundaries

- Physical acceptance (#40–49, #60), actual production key generation/custody (#26), independent security audit (#30) and legal approval (#58) require the owner or qualified independent parties. Prepare test plans/evidence, but never claim they are done.
- Use disposable VM files, private temporary fixtures and test keys. Never target, mount, format or resize a real host disk. Do not use real credentials, generate production keys, publish a release, modify production infrastructure, or make irreversible external changes without explicit owner authorization.
- Preserve existing verification and fail-closed behavior; don't bypass checks to make tests pass. Keep secrets and generated ISO/disk artifacts out of Git. Document physical, VM, mock and untested evidence separately.
- A passing CI build is not an independent audit, production signing, legal approval, secure physical boot or complete recovery. Document known limitations and avoid marking a fixed-60 item complete until its full acceptance criteria are met.

## Working and reporting

1. Check `git status`, read the relevant code and docs, and verify the current checklist before choosing a task. Coordinate with other agents working on the same files; do not overwrite their changes.
2. Propose a small implementation plan for the chosen high-priority slice, including invariants, refusal behavior and tests. Implement incrementally.
3. Run the targeted local tests, `git diff --check`, and relevant GitHub Actions workflows when available. `.github/workflows/live.yml` documents checks-only and disposable VM inputs; a reused ISO may not contain current source, so specify exactly which version was tested.
4. Report files changed, commit/revision, commands and run links, observed results, remaining risks and whether each checklist item is **partial or complete**. Keep the shared handover current when access is available.
