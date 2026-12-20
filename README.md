# Bypasser

Bypasser is a lightweight operating system for PCs. It gives you a familiar desktop where you can browse the web, organise files, take notes and record your screen. You can find apps and documents from the Start menu, pin your favourite apps to the taskbar and personalise the desktop with your own wallpaper and colours.

An experimental x86-64 Linux desktop built around a direct framebuffer shell, BusyBox and a custom boot process. The goal is a small, understandable system with familiar window controls, keyboard navigation and a red-and-black desktop.

**Status: 0.2.1 development prototype.** There is no stable release yet. The
[combined VM build](https://github.com/f-oxira/Bypasser/actions/runs/49867664711)
verified live Brave startup, encrypted virtio installation, UEFI login and
sign-out. A [fresh NVMe VM](https://github.com/f-oxira/Bypasser/actions/runs/49868924858)
exercised guided setup, Secure Boot on the installed OS and Update Manager
navigation. A [separate guest](https://github.com/f-oxira/Bypasser/actions/runs/49872769708)
installed and displayed a signed Calculator upgrade from a test catalogue.
These tests used disposable keys and virtual hardware. **The live ISO is unsigned.**

See the [security review and operator guide](SECURITY.md) for firewall, encrypted storage, signed boot, application isolation and signing limitations.

## Where to start

Start with the [build and usage guide](bypasser/README.md). The project builds its own Linux kernel and BusyBox, and stages selected application binaries and shared libraries from the build host.

- **Desktop:** searchable Start menu, pinned applications, [window tiling](bypasser/previews/desktop/window-snapping.png), drag-and-drop moves, a [notification inbox](bypasser/previews/desktop/notification-centre.png), a clock and calendar, and per-account preferences.
- **Everyday tools:** Atlas file manager, Quill notes, Dragon capture, Gallery, Terminal, Software, wired networking and experimental Wi-Fi and Bluetooth.
- **Applications:** the build targets [session tools](bypasser/README.md#start-menu-system-tools), Brave, Gmail and Notion (web apps), Discord, Prism Launcher, VLC and 7-Zip. Full runtime testing is pending.
- **Personalisation:** accent colours, wallpaper, profile pictures and optional desktop icons and taskbar, [accessibility](bypasser/previews/settings/accessibility.png) and [default apps](bypasser/previews/settings/default-apps.png).
- **[System Manager](bypasser/previews/security/security-overview.png):** storage, driver inventory, [app permissions](bypasser/previews/security/app-permissions.png), [hardware inventory](bypasser/previews/settings/hardware-inventory.png), signed package updates and [account recovery](bypasser/README.md#system-management).
- **Sessions:** live media, a guided UEFI installer and [local accounts](bypasser/README.md#installed-accounts), graphical sign-in and locking.

## Trying it safely

Start with the [VM test requirements](docs/requirements.md), [VM installation guide](docs/installation.md), [user manual](docs/user-manual.md), and [troubleshooting and recovery guide](docs/recovery.md). For download verification, see the [development build guide](RELEASE.md); review the [test evidence](RELEASE.md#development-validation-record).

On an x86-64 Linux build machine, follow the dependency list in `bypasser/README.md` and the manual `Bypasser live ISO` workflow. Build from the project directory:

```sh
cd bypasser
JOBS=4 ./build.sh
qemu-system-x86_64 -m 4096 -vga std -nic none -cdrom out/bypasser.iso
```

This example deliberately attaches no writable disk. Live changes are temporary. The manual path requires empty ext4 (plain or inside existing LUKS2) and a separate FAT32 EFI partition; the graphical wizard also offers experimental [blank virtual disk preparation](bypasser/README.md#blank-virtual-disks) with optional LUKS2. There is no installer rollback. **Do not attach real drives for installer testing.**

## Getting around

Press Windows, Chromebook Search or Ctrl+Space for Start. Click a running application to minimise or restore it. Right-click an app to pin it. Open Settings to personalise the desktop. Click the network icon beside the clock to open the [quick panel](bypasser/previews/desktop/quick-settings.png).

- **[Wi-Fi](bypasser/previews/network/wi-fi-networks.png):** join WPA2/WPA3 Personal networks, [encrypt a saved profile](bypasser/previews/network/saved-networks.png) or use it once. Auto-connect stores an unencrypted credential and requires explicit approval.
- **[Bluetooth](bypasser/previews/network/bluetooth-devices.png):** discover devices, verify pairing codes, manage [trusted devices](bypasser/previews/network/bluetooth-device-controls.png) and select an A2DP output in Sound.
- **[Network](bypasser/previews/network/connection-details.png):** check the current wireless link or request an Ethernet DHCP lease. The radio previews use simulated readings, not hardware captures.

## Repository map

| Location | Contents |
| --- | --- |
| [bypasser/](bypasser/) | Desktop source, boot configuration and ISO build scripts |
| [root/](bypasser/root/) | Files installed into the OS, including startup and session scripts |
| [software/](bypasser/software/) | Bundled applications and catalogue builder |
| [assets/](bypasser/assets/) · [previews/](bypasser/previews/) | Source artwork and rendered desktop screenshots |
| [tests/](bypasser/tests/) | Desktop, installer, networking and boot checks |
| [Workflows](.github/workflows/) | GitHub Actions build configuration |

## Development

Run `./tests/desktop.sh` from `bypasser/` for simulated framebuffer and real shell tests. The separate mock installer and isolated network tests require additional privileges; review their scripts before running them. Rendered previews are not evidence of a successful hardware boot.

## Security previews

[Browse all previews by category](bypasser/previews/README.md) · [Security](bypasser/previews/security) · [Desktop](bypasser/previews/desktop) · [Apps](bypasser/previews/apps) · [Networking](bypasser/previews/network) · [Settings](bypasser/previews/settings) · [System](bypasser/previews/system)

**Shield Antivirus** scans your Downloads folder or home folder using ClamAV. Search for `antivirus`, select **Update** to download virus definitions, then choose a scan. Turn on **Watch** for background download scans or **Daily** for sign-in checks. Use **Auto isolate** for confirmed Downloads detections, and restore false positives from the **Vault**. Experimental launch checks are under Settings → Account → Shield exec. [How Shield works](bypasser/README.md#shield-antivirus).

![Shield Antivirus showing a sample scan result](bypasser/previews/security/shield-antivirus.png)

Open **System Manager → Security** to see the firewall startup status, Secure Boot, disk encryption and app isolation. These previews use sample settings, not readings from your PC.

![Security overview for an example encrypted installation](bypasser/previews/security/security-overview.png)

| App permissions | Disk protection during setup |
| --- | --- |
| ![Discord with microphone and camera disabled](bypasser/previews/security/app-permissions.png) | ![Choose encrypted or plain storage](bypasser/previews/security/disk-encryption.png) |
| **Account settings** | **Account recovery** |
| ![Change your password, lock the screen or create a recovery code](bypasser/previews/security/account-settings.png) | ![Enter a recovery code at sign-in](bypasser/previews/security/account-recovery.png) |

[Sign-in](bypasser/previews/security/sign-in.png) · [Lock screen](bypasser/previews/security/lock-screen.png) · [Signed updates](bypasser/previews/system/os-updates.png) · [Security guide](SECURITY.md)

## Desktop previews

![Bypasser desktop with its searchable Start menu and floating dock](bypasser/previews/desktop/start-menu.png)

[Search](bypasser/previews/desktop/app-and-file-search.png) · [Settings](bypasser/previews/settings/settings-overview.png) · [Personalise](bypasser/previews/settings/personalisation.png) · [Notes](bypasser/previews/apps/notes/preview.png) · [Clips](bypasser/previews/apps/dragon/clips.png) · [Build and usage guide](bypasser/README.md)

Clips is opt-in. Choose a screen or built-in window, select Replay and press Ctrl+K to save recent activity (30 seconds by default, up to one hour). Ctrl+R starts or finishes continuous recording instead. Both shortcuts are configurable. Replay saves a silent GIF. Continuous recording also supports H.264 MP4 with optional microphone audio. External games are not captured.

### Update Manager

Search for **Update Manager** or open **System Manager → Updates → Update Manager**.
Check the signed GitHub catalogue, install a single BPM package or choose **Install all**
across all pages. [Review version changes](bypasser/previews/system/review-update.png) before confirming. Use **Restore** to switch a package back. Optional sign-in alerts
start off. OS image staging is separate and never triggers a reboot.

The owner can [review a saved system update](bypasser/README.md#review-a-saved-os-update)
on an experimental dual-root build. Ordinary new installations instead include
[factory reset](bypasser/README.md#factory-reset-on-new-installations). It starts a
clean desktop while keeping the owner login. **Back up first:** old files remain
on disk but are no longer in the active desktop. This is not a secure erase.

[Update Manager guide and signing requirements](bypasser/README.md#update-manager)

![Update Manager with sample package versions](bypasser/previews/system/app-updates.png)
