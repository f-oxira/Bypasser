# Bypasser 0.2.1 — experimental x86-64 live system

This directory can be copied out and built independently. No Portage, Gentoo
profile, base image or parent distribution is used. The host supplies the
compiler, static libc, GRUB, Links and VLC with their runtime libraries. Linux and BusyBox are built from pinned
upstream archives. This is a VM prototype, not a hardened OS.

The application staging script targets an x86-64 Ubuntu 24.04 build host
(see the workflow for packages). Install `clamav clamav-freshclam gdisk dosfstools e2fsprogs squashfs-tools nftables wireguard-tools tigervnc-viewer iproute2 cryptsetup-bin bubblewrap python3-cryptography alsa-utils python3.12 openjdk-21-jre ca-certificates-java poppler-utils links vlc-bin vlc-plugin-base
vlc-plugin-video-output alsa-ucm-conf ca-certificates g++` and GCC with static libc and libcrypt (libcrypt-dev), make, binutils,
flex, bison, bc, ELF and OpenSSL development headers, perl, Python 3, curl,
coreutils, tar, xz, bzip2, gzip, GRUB BIOS and x86-64 EFI tools, mtools, xorriso and QEMU.
Run from this directory as a normal user:

```sh
JOBS=4 ./build.sh
qemu-system-x86_64 -m 4096 -vga std -nic none -cdrom out/bypasser.iso
```

For offline builds place the archives named in SHA512SUMS in out/ first.
Remove out/ for a clean rebuild. The build needs several GB of free space.

Test both GRUB entries. The desktop requires a Linux virtual console and
a 32-bit framebuffer at least 480x400. Click a tile or press its key:

- 1: windowed terminal (`exit` ends the shell); 2: windowed Notes; 3: system status (I for details).
- 4: power confirmation (Y shuts down); 5: wired connections (X disconnects).
- 6: Files. N creates a folder. Select A–D to browse or open text in vi, U to go up, < and > to page.
- 7: Settings. P cycles accents, A cycles portraits, B toggles pure black. Live preferences last until reboot.
- H: home. Esc returns home or, from home, switches to console only.

[Desktop preview](previews/desktop/home-screen.png) is an in-memory render, not a VM capture.
Run `./tests/desktop.sh` for renderer checks with sanitizers. After building,
`timeout 480 python3 tests/boot.py` boots the ISO in QEMU and checks the
welcome palette, a settings colour change and shutdown. The manual live ISO
workflow runs both checks and collects QEMU screen dumps.

On live media unsupported displays fall back to a root shell. In console mode check
`cat /etc/os-release`, `mount`, `free`, and `poweroff`. Only loopback is
configured at startup. No syslog daemon starts; kernel messages remain in memory.
In live mode notes disappear on reboot. No live password prompt:
use an isolated VM without host drives or sensitive data. Do not deploy
without security updates, authentication and further testing.

## Optional wired IPv4

Attach a virtual Ethernet adapter (`-nic user,model=e1000` instead of
`-nic none` in the example above). Press **5** in the launcher or run
`wired status` in the live shell. Choose an unconfigured interface, e.g.
`wired up eth0`. The BusyBox DHCP client requests an address, default route
and DNS servers and stays running for lease renewal. Use `wired down` to
release it and restore the previous resolver. Only one managed interface is
supported. Network state lives in `/run` and is not saved across live boots.
Ethernet DHCP is manual. Saved Wi-Fi profiles can request DHCP at boot.

From this directory on a Linux development host with BusyBox (including
udhcpc, udhcpd and ip), iproute2, util-linux and veth support, run:

```sh
sudo unshare -mnfp --mount-proc ./tests/wired.sh
```

The integration test uses a private network and temporary resolver file,
not an external network or the host's DNS settings.

## Desktop windows

[Window preview](previews/desktop/open-windows.png) shows the built-in System and Settings
panels open together. Files, System, Network, Terminal and Settings each have one window.
Drag the title bar to move it. Click an exposed window to focus it, or use
its button on the taskbar. Clicking the active task button minimizes it.
Click the desktop clock (or press T) for the current month. Click anywhere to
close it. The connection status next to the task buttons opens Network.

| Keyboard | Action |
| --- | --- |
| Tab | Cycle open windows, including minimized ones |
| M | Minimize the active window |
| Z | Maximize or restore the active window |
| Q | Close the active window |
| H | Show Home and minimize all windows |
| R | Refresh Files or Network |

File and network listings retain separate page positions while switching.
These windows share one framebuffer event loop, not an X11 or Wayland server.
The editor, installer and network commands temporarily use the full console.
The desktop keeps its windows and shell alive and drains terminal output
until those tools return.

## Terminal

[Terminal preview](previews/apps/terminal/preview.png) shows a real shell running in the foreground. Press 1 or click Terminal. Each desktop has one interactive `/bin/sh`
connected to a private pseudo-terminal. Minimize it to leave jobs running;
closing the window ends the shell. `exit` leaves the last screen visible;
press Enter to start another shell. Output stays in a 512-line RAM buffer,
not a log. The terminal supports printable ASCII and basic cursor movement
and erasing, not full VT emulation, Unicode or colour escape sequences.
Use the console boot option for full-screen terminal programs.

While Terminal has focus, normal shortcuts go to the shell. Use the mouse
for window controls or Ctrl+] to minimize, Ctrl+Y / Ctrl+V to page back and
forward, and Ctrl+G to lock an installed graphical session. Background shell
output does not reset the idle lock. `tests/desktop.sh` runs a real PTY test
with the host shell, including background output, resize and state retention.

## Installation prototype — disposable virtual machines only

**Do not attach real disks.** Plain and LUKS2 installed boot have passed in QEMU only.
Use a disposable UEFI VM (Secure Boot disabled) with one GPT disk, an empty
FAT32 EFI System Partition (1 GiB free minimum) and an empty ext4 partition
(space for the unpacked system, the compressed factory copy and a 256 MiB reserve). Prepare these in advance for manual installation; that path does not format,
resize, verify GPT type GUIDs, create encryption or support dual boot. Existing LUKS2 containers with empty ext4 are experimental; see [security guidance](../SECURITY.md). An interruption
can leave a partial install. Disk writes are not reversible by the wizard.

Use the top-left **J Install** button in the live desktop, or run
`install-bypasser` from the live console. Select system first, then EFI on
the same disk. The graphical picker shows partition capacity, not available space. It skips read-only and mounted partitions and devices with active holders. The EFI list excludes the system partition and other disks. Create one personal account with a 12–64 character password.
Review the targets and type the exact confirmation shown. Esc cancels a
graphical prompt before copying. [Setup preview](previews/system/installation-wizard.png) is a
render with simulated devices, not a screenshot of a completed installation.

After success, power off, detach the ISO and boot via the internal disk's
`EFI/BOOT/BOOTX64.EFI` fallback path. The installed initramfs finds the
ext4 filesystem by UUID. Installed graphical mode uses the [sign-in screen](previews/security/sign-in.png).
Root login is locked. Option 4 signs out. Use Power off at the greeter to
shut down. Unsupported displays fall back to password-protected text login. Notes and preferences live
in the account's home.

`./tests/install.sh` needs static BusyBox and noninteractive sudo. It uses
a temporary chroot and stand-ins for disk and firmware operations. It tests
refusal of hidden files and wrong confirmations, extraction, password hash,
user ownership and EFI config generation, **not** mounting or booting a disk.


## Installed accounts

The first account is the owner, not a root shell. Open **Settings → Account →
Local users** or press **7**, **N** to list accounts. Choose **Add standard
user** and enter your owner password and the new user's separate password twice.
One owner and up to 15 standard accounts share the computer. Sign out before
switching. At sign-in use **Next user** or **Tab** to cycle; locking the current
session does not allow a switch. Each user has a separate home, password and
recovery code. Shared device access is not a guarantee of hardware isolation.
Owner-only actions include adding users, renaming the device, setting network
connections, enabling automatic time, changing Shield execution protection and
scheduling system recovery. Never share an owner password with a standard user.

## Installed screen lock

Press **L** or click Lock to protect the current desktop view. The desktop
locks after five minutes without input, including while browsing Files or
Settings and the windowed terminal. The timer pauses while external tools
such as vi own the full console. Live mode has no password or locking. These controls are
for one active session at a time, not isolation from hostile processes or disk access.

On the [lock screen](previews/security/lock-screen.png), type the selected account’s password and press
Enter or click Unlock. Escape leaves the password unchanged. Use Backspace to correct it.
Failed attempts trigger a two-second pause, increasing to 30 seconds every
third failure. The supervisor reads the local account hash and checks attempts
outside the user desktop. Do not install `gate` setuid. The desktop's private
socket uses fd 3 and is closed before starting an editor or terminal.

`tests/install.sh` also runs sign-in, credential throttling, privilege drop,
lock rejection and resume tests in the mock installed filesystem. The test
uses a pseudo-terminal and scripted desktop input, not a real GPU or boot.

## Red and black visual assets

Crimson on black is the default. The cached wave wallpaper is generated by
the renderer. The optional solid black background skips the wallpaper draw.
`ui.bin` contains the antialiased DejaVu Sans glyphs, the Bypasser mark and
app icons. The build embeds it directly from this directory. No graphics or
font libraries are needed on the live system. To regenerate it from the
repository logo, run `python3 assets.py` with Pillow and DejaVu Sans installed.
`tests/render.sh` regenerates the six previews using GCC and ImageMagick.

## Start and preferences

Click [Start](previews/desktop/start-menu.png), press Windows or Chromebook Search (Linux Meta/Search events), or use Ctrl+Space. Type an app or setting such as `taskbar` and press Enter. Pin or unpin in Start or right-click a task button. Open windows remain listed even when unpinned.

[Settings](previews/settings/settings-overview.png) includes Personalise, Taskbar, Time, Input, Power, Account and System. To recover a hidden bar, open Start by keyboard and search `taskbar`, then enable Show taskbar. Installed preferences persist in ~/.bypasser-desktop. Lid close and power button events do nothing by default; authenticated desktop users can opt into locking. Firmware may still force shutdown on a long hold.

The network tray opens Quick Settings with access to wired DHCP controls in live and authenticated installed desktops. Installed requests go through the login supervisor. The indicator reflects a non-loopback IPv4 address, not internet reachability.

## Pictures and device name

The taskbar uses icons for Start, applications and wired status. The clock is optional.
In [Personalise](previews/settings/personalisation.png), click a preview row to cycle built-in
choices. Click **+ Import** beside Wallpaper or Avatar, then **Browse** (Tab)
to pick a file. Alternatively type an absolute path or a path relative to Home.
Press Enter to import or Esc to cancel. Use PNG or JPEG, up to 24 MiB,
16 million pixels and 8192 pixels on either axis. Final-component symlinks
are not accepted. The decoder is vendored stb_image v2.34 (licence in stb_image.h).

Images are centre-cropped for display. Bypasser saves independent RGB copies
in `~/.bypasser-wallpaper` and `~/.bypasser-avatar` (longest side up to 2560
and 256 pixels respectively). Switching back to a built-in image or resetting
preferences does not delete these files. The avatar appears inside your session
and on lock, not on the privileged pre-login screen.

Under System, select Device name and enter 1–63 ASCII letters, numbers or
hyphens, with no initial or final hyphen. In an authenticated installation the
supervisor updates the running hostname and `/etc/hostname` for future boots.
Live changes last only for that boot. This does not rename the user account.


## Bundled apps

Open Start, search by name, or use these shortcuts outside the terminal:

- **8 Brave** — graphical web browser. Notion opens the official website in
  a dedicated Brave app window and separate profile. Both are default pins
  for new profiles and after preference reset. Ctrl+] exits. Links remains
  available as a text fallback for local HTML. For offline builds cache
  `brave-browser_1.101.63_amd64.deb` under `out/`. Refresh the release and
  SHA-256 together for security updates. No automatic updates are provided.
- **9 7-Zip** — create, inspect, test or extract archives. Extraction uses a
  sibling `.extracted` folder and skips existing files. `7zz` and `7z` are
  also available from a shell. Built from ip7z/7zip tag 25.01.
- **0 VLC** — enter a local media path. Uses VLC's framebuffer output and
  ALSA, not Qt. Ctrl+C stops playback. Device and codec support varies.

These are foreground console tools, not desktop windows. They run under UID
1000 with paths relative to the account home (`/home/live` on live media).
On live media the desktop and terminal still use `/root`; use absolute paths
for shared files. Only open trusted files in this prototype.

`bundle.py` stages selected host binaries, plugins and shared libraries before
both images are packed. It requires a trusted build host; versions follow the
host and the resulting image is not reproducible. No host package manager or
base filesystem is installed. Before redistribution review all bundled library
licences, notices, corresponding source and codec distribution requirements.

### Start-menu system tools

Press **Ctrl+Space**, type the full name, then Enter. Escape closes a tool.
In session tools, **Prev / Next** (`<` / `>`) change the selected item or page,
**Refresh** (`R`) resamples and `S` activates the labelled action. Foreground
utilities suspend the main desktop event loop; close them before walking away.

| Search | What it does |
|---|---|
| Task Manager | Shows this user's visible processes by resident memory (MiB), PID and state. Click a row or press 1–6 to select. Sort by Name, PID, CPU or Memory. Refresh resamples and reorders the process list; while the window is open, CPU, memory and state update about once per second for the same visible PID and start-time identities. Rows remain in place so selections stay stable; vanished or replaced processes show unknown until Refresh. System CPU and memory update at the same interval, with short history graphs on Performance; the history resets when the view is reopened. Performance shows system totals; Startup apps opens login preferences. End task requires confirmation and sends SIGTERM, not a force kill. Save work first. |
| Resource Monitor | Snapshot of system memory, CPU load, device counts and cumulative network traffic. |
| Event Viewer | Search bounded readable tails of current and rotated session events and messages/syslog when present. Results are labelled and grouped by source, newest first within each source, not globally sorted. A partial first line is omitted, long lines and large result sets are truncated, and unreadable or symlinked logs are skipped; no matches do not prove that no event occurred. No privileged log access. |
| Task Scheduler | Enable hardware or storage reports or Shield Downloads scans at sign-in and every 1, 6 or 24 hours or a custom interval of 5 to 10080 minutes during the session. Off by default. Update Shield definitions before scanning. |
| Services Manager | Run once or pause/resume the three scheduled services. Changes apply on the next worker check (normally within 30 seconds). Details shows the selected session job’s schedule, mode (automatic, automatic paused or manual only) and prerequisites, plus a momentary observation of the cooperating job lock. Held means a lock was visible, not that the job is healthy; Not observed is not proof the job is stopped (the kernel may filter its lock table), and Unknown means the observation failed. Details also shows a best-effort timestamp of the last job return or exception, not a guarantee that the task succeeded; an interrupted job may leave an older record. Refresh for another snapshot; this is not general service status. Use Task Scheduler to set an interval or turn automatic scheduling off. Run now remains a manual one-shot even when automatic scheduling is paused. Cooperating session workers and manual runs use per-job advisory locks: an overlapping run reports Already running instead of starting a duplicate. The worker checks that job again at its next interval, rather than queueing a duplicate. Does not stop a job already running, provide a security boundary against the same user, or expose root daemons. |
| Startup Apps Manager | Choose Atlas, Notes, Settings, System, Network or Terminal at login, pause scheduled hardware and scan services or suppress previously configured BPM sync, OS checks and package notices at next login. Allow does not opt into updates. |
| Control Panel, Device Manager, Disk Management, Firewall Manager | Control Panel opens a directory of tools. Device Manager, Driver Manager, Disk Management and Event Viewer export text reports to Documents. Disk Management reports whole-disk and per-partition mount, direct swap, read-only and holder observations when available; mount visibility is limited to this mount namespace, swap on mapped or layered devices may not be attributed to the underlying disk, and these snapshots are not permission or proof that formatting or resizing is safe. Mount paths and source names are omitted. New image creates a fresh 32–2048 MiB ext4 file in Documents without touching partitions. App access opens device permissions. Device Manager’s Devices button browses read-only PCI and USB interface properties and general troubleshooting guidance; driver binding is not a functional test, inaccessible or broken driver links are shown as unknown, and USB parents are excluded. Installed owners can toggle individual Wi-Fi and Bluetooth radios and manage clock sync under Services Manager. Radio changes check the selected sysfs entry, type, prior state and hardware block, then read the result back; unplugging or replacing a device can still make the outcome uncertain. In Device properties, an installed owner can allow or block an individual USB audio or video interface when the kernel exposes its authorization attribute. This changes interface authorization, not physical power; blocking can interrupt audio or camera use, and allowing may need a driver rescan or reconnect. A device can have multiple interfaces, so this does not necessarily control the whole device. Interface type, inode and previous state are checked and the result is read back, but hotplug races remain. Other non-radio classes cannot be enabled or disabled here. Refresh and check connections after any failure. Live Disk Management also offers the guarded blank-drive setup used by the installer. Drivers are compiled into the kernel; Updates opens the signed system updater, not a module installer. Firewall Manager lets the installed owner review and reapply the shipped ruleset after confirmation, replacing temporary rules. Rules opens app permissions or temporary outbound IPv4 or IPv6 destination blocks (system-wide, until reboot or reapply). |
| Calendar | Click a date in the month view on larger displays, or use Prev/Next. Set one private text entry per day or save an empty entry to clear it. Prefix an entry with `HH:MM ` for a notification during that minute on the unlocked desktop. |
| Disk Cleanup | Review thumbnails, hardware reports and the rotated events log older than 30 days. Confirm permanent removal. Downloads, private documents and Trash are not scanned. |
| Disk Optimisation | Installed owner only. Requests filesystem TRIM on `/` after confirmation. Weekly opts into a TRIM attempt every seven days while the owner desktop is active. Only supported filesystems and storage stacks can discard free blocks. Does not defragment hard disks or enable encrypted discard. |
| Clock | Browse world time and set or cancel one local alarm. A due alarm appears when the desktop is next unlocked and active. These notifications are visual, not a wake-up service. |
| Calculator | Use the keypad or type an expression with `+`, `-`, `*`, `/` and Enter. Operations run in entry order. Seeded once from the local BPM catalogue on installed account login. Can be removed in Software. |
| Screenshot Tool | Captures the built-in desktop after closing Start. Saves a private BMP in Pictures, viewable in Gallery. |
| Camera, Sound Recorder | Prev/Next selects one photo or a silent 10/30/60-second MKV from `/dev/video0` in Pictures, or 15/30/60/300 seconds of WAV from the default ALSA input in Music. Live studio opens the device immediately. Preview remains live while paused; only recorded frames are saved. Record, pause/resume, discard or stop and play. Limit: ten minutes or 256 MiB. Manual video is silent 640x360 at 10 fps in Videos; audio is mono WAV in Music. Requires compatible devices. |
| Clipboard Manager | Opt in to four recent text copies. Search again and click an entry to restore it. Disable or lock to clear. No disk history. Avoid copying secrets while enabled. |
| Font Manager | Import trusted TTF/OTF files from Downloads or remove personal fonts. System fonts are read-only. Fontconfig clients must have access to the user's fonts; the framebuffer UI and isolated browser profiles do not inherit them. |
| Volume Mixer | Sound → App volume: adjust individual playback in 5% steps. Green marks open ALSA streams; grey levels are presets. Alt+- and Alt+= change the foreground graphical app. VLC uses its preset; terminal jobs share one level. Alt+T switches between Brave, Discord, Gmail, Notion, Prism and Remote Desktop on separate displays. Ctrl+] closes one session. Only the initial app receives the desktop clipboard channel. Alt+M opens the mixer in foreground graphical apps. Password Manager shares Brave. Direct hardware and Bluetooth playback bypass this effect. |
| Printer Manager | Browse local IPPS advertisements (IPv4 UDP 55353) or enter a trusted hostname. Requires trusted TLS on port 631, `/ipp/print` and PDF support. Save trusted printers and browse up to 100 visible jobs using Queue. Choose a PDF from Documents (up to 32 MiB) and confirm. Refresh for status and request cancellation if the printer reports a job ID and active state. Acceptance does not prove printing completed. |
| Help and Support | Local keyboard shortcuts, backup and session-tool tips. |

The scheduler runs only in installed desktop sessions. Its data is under
`~/.local/share/system-tools`, including the latest 24 scheduled reports in
`reports/`. It never runs custom commands. Reports, calendar and events are
local files, not synced or covered by a desktop preferences backup.

**Gmail** (also search `email`) is a bundled Brave web launcher with its own
profile and permission tab. It needs internet and Google sign-in; it is not
an offline mail client. **Remote Desktop** offers a native outgoing TigerVNC client (X509Vnc or X509Plain) plus Google’s access and support web pages in Brave. Access requires an
already configured remote host. It does not enable incoming sessions.
**Password Manager** opens Brave's built-in password page; this is not a
separate encrypted OS vault. Password Manager uses the regular Brave profile. Remote Desktop uses a separate profile with its own permissions and volume. Do not rely on secure credential storage in this prototype.

**VPN Manager** is installed-owner only. Use Prev/Next while disconnected to select one of three administrator profiles. It toggles one
WireGuard interface (`bpwg0`). The system requires `/etc/bypasser-vpn` owned
(or `/etc/bypasser-vpn2` and `/etc/bypasser-vpn3` for the other slots) by root, mode 0700, with root-only 0600 files `wg.conf` (native `wg setconf`
format, not wg-quick scripts) and `address` (an IPv4 address with a private
subnet prefix). By default only the directly attached subnet is routed. Pick a subnet
that does not conflict with the LAN and configure the peer appropriately.
Tunnel mode instead requires a private IPv6 `address6` and both `0.0.0.0/0` and `::/0` in AllowedIPs. It uses routing table and mark 51821 with rule priority 12000. It does not configure DNS or provide a kill switch. The interface is
system-wide and may remain up after logout. Disconnect before signing out.
Interface status does not verify a handshake. No keys or profiles are shipped.

## Notes and desktop replay

[Notes](previews/apps/notes/preview.png) is a single ASCII scratchpad in `~/Documents/Notes.txt`.
Ctrl+B/F moves the caret one character, Ctrl+S saves, and Esc minimises.
Closing the window attempts to save changes. Use Files and vi for other
text files. The scratchpad cannot edit notes larger than 32,767 bytes.

[Clips](previews/apps/dragon/clips.png) opens from Start, Settings → Taskbar or Ctrl+K.
The [studio](previews/apps/dragon/) opens on **My clips**. Browse GIFs and MP4s
in `~/Videos`, page with the arrows and click Refresh after importing files.
Click a Dragon GIF to play, Space to pause, F for full screen and Escape to
return. MP4 and other GIF files use VLC. Stop recording before playback.

Choose **Source → Full screen** or **Application** and a visible built-in
window, then review **Capture**. This does not capture external games or browser
sessions. **Recording** adjusts length and format. **Hotkeys** changes shortcuts.
**Overlays** enables mouse button and movement-key lights in the recorded image,
with full or half letter layouts (QWERTY / AZERTY). Choose **Overlays → Move overlay**,
drag the group, or switch **Grouped** to **Separate** and drag each device independently. Select **Done**. The position is saved relative to the capture
area; Reset returns it to the bottom left. Overlay visibility is session-only.
Dragon checks Linux mouse names and button capabilities every two seconds while
viewing overlays or capturing mouse input. With multiple mice, the model with the
most buttons supplies the diagram; input is combined. The middle button and M4–M8
appear when advertised. Vendor macros mapped to keys are not extra mouse buttons.
Without device information Dragon shows two buttons. This is not keyboard remapping. Only WASD or ZQSD
movement presses light up, not arbitrary text or terminal and Quill typing.
Window capture occurs before overlapping windows are painted. Closing
or minimising the target, locking, or switching to a console tool stops capture.

- Select **Replay** to buffer recent frames. Ctrl+K saves the buffer to Videos.
  Click Replay length to choose 10 or 30 seconds or 1, 2, 5, 10, 15, 30 or
  60 minutes. The default is 30 seconds. Stopping discards unsaved replay.
- **Ctrl+R** starts or finishes a continuous recording. It writes directly to
  Videos until stopped. Choose one mode at a time. Clicking either shortcut
  row cycles through Ctrl+K/R/O/T/P/U, skipping the other assigned shortcut.
  Assigned keys take precedence over shell shortcuts in the windowed terminal.
- Replay uses silent GIF (320 pixels wide, targeting 5 fps). Continuous Dragon recording also offers MP4 (H.264) with optional ALSA microphone audio (AAC).
  A 16:9 GIF hour takes about 1 GiB; replay export
  needs space for both the circular file and the saved copy and can briefly
  block the UI. Live storage is RAM-backed; use installed storage for long
  captures. Timings depend on system load. Capture is never enabled on boot.

## Search and file types

Press Windows, Chromebook Search or Ctrl+Space, then type part of a filename,
app name or setting. [Search preview](previews/desktop/app-and-file-search.png) uses sample files.
Results are filename matches, not document content. To keep the UI lightweight,
the search scans up to 4,096 entries and six subdirectory levels under Home,
skips hidden paths and symlinks, and shows up to three files. Narrow the query
or use Files to browse more. Enter chooses the first result.

Files and search share handlers: text opens in vi, HTML in Links, common
media and images in VLC, archive listings in 7-Zip, PDF pages via Poppler (up to 64 MiB; Prev/Next, zoom, rotate, WASD to pan),
and basic XML text extraction for DOCX, XLSX, PPTX, ODT, ODS and ODP. These
are not full Office editors or layout previews. Encrypted files,
complex formatting and unsupported codecs may not display. Unknown binaries
are not automatically opened in the editor. External handlers require the
corresponding tools in the built image.

Personalise → Icon size and Taskbar → Icon size independently cycle small,
normal and large. The dock caps large icons when space is limited.

## Discord (experimental image integration)

With `DISCORD_SHA256` set, the build stages the official proprietary Linux x86-64 Discord client into
`/opt/Discord` before packing live and installed roots. This increases image
size and memory requirements. Use the dependencies in the GitHub workflow,
including Xvfb, X11/XTest headers, GTK, fonts, NSS and X authentication tools.
For an offline build supply the official archive as `out/Discord.tar.gz`.
With a digest and no cached archive, the build fetches the current version over HTTPS and rejects mismatches. Without a digest, Discord opens as a Brave web app. Review Discord's terms before
redistributing any images containing it; no Discord binary is committed here.

Choose Discord in Start or search for it. It runs as the desktop user on a
private Xvfb server, with a framebuffer bridge for basic mouse and US ASCII
keyboard input. Press Ctrl+] to return. Discord is a foreground application:
desktop hotkeys, automatic desktop locking and Clips are unavailable while it
runs. Connect Ethernet first. Client launch, sign-in, updates, audio and
hardware behaviour are not verified. No sandbox-disabling flag is used.

## Prism Launcher (experimental image integration)

New profiles and Reset preferences pin Discord and Prism alongside Files,
Settings and Terminal. Existing custom pin lists are preserved. Search for
`Minecraft` or `Prism` to launch it. Ctrl+] exits the foreground X session.
As with Discord, desktop capture, hotkeys and automatic desktop locking are
not available during that session.

The build verifies the upstream Prism Launcher 12.0.0 x86-64 AppImage against
its SHA-256 digest and extracts it into `/opt/PrismLauncher` before packing
both live and installed systems. For offline staging put
`PrismLauncher-Linux-x86_64.AppImage` in `out/`. The game and account
are not bundled. A licensed account, network access, appropriate Java
and graphics support are required. Client startup, authentication and gameplay
have not been tested. Xvfb is not a hardware-accelerated gaming environment.

[Lock screen](previews/security/lock-screen.png) · [Sign-in](previews/security/sign-in.png) · [UEFI installer](previews/system/installation-wizard.png)

## App names and compatibility

Search matches titles and descriptions: **Atlas** (files, file explorer),
**Quill** (notes) and **Dragon** (clips and screen recording). The same
`brands.bin` artwork is displayed on the desktop and in the preview renderer.
The six 32×32 RGBA images in order are 7-Zip's 25.01 `7zipLogo.ico`,
VideoLAN's VLC 3.0.21 `vlc.png`, the Discord mark from Simple Icons 13.0.0
Prism Launcher's 12.0.0 `org.prismlauncher.PrismLauncher_256.png`, and Notion and Brave from Simple Icons 13.0.0.
Names and marks belong to their respective owners.

Search also recognises simple graphical `.desktop` launchers under
`/usr/share/applications`, `/usr/local/share/applications` and, on installed
sessions, `~/.local/share/applications`. Use `Type=Application`, `Name`,
`Comment`, `Icon` (absolute PNG path or an installed hicolor/pixmaps icon
name) and `Exec` (one executable path without spaces or a program under
`/usr/bin`, optionally followed by `%f`, `%F`, `%u` or `%U`). Launches
run as the desktop user with no file arguments or shell evaluation. Complex
commands, terminal entries and hidden entries are skipped. Missing artwork
uses a fallback. This is discovery, not a package installer.

The image build stages Python 3.12 with its standard library and OpenJDK 21
JRE, alongside the existing X11/GTK and app-specific dependencies. Additional
packages, GPU drivers, Java versions and other runtimes may still be needed.
Desktop discovery does not imply that a binary is compatible with this OS.

## Bypass Package Manager (BPM)

On an installed account search **Package Manager** for the graphical Software app, or
use `bpm list`, `bpm plan demo index.json`, `bpm install demo index.json`,
`bpm run demo` and `bpm remove demo`. Apps appear in search after installation.
The index is a trusted local JSON file, with `<name>.zip` alongside it for
each package. Example schema (replace hashes with real SHA-256 values):

```json
{
  "common": {"version":"1", "sha256":"..."},
  "demo": {"version":"1", "sha256":"...", "requires":["common"],
           "app":"demo", "title":"Demo", "description":"Example app"}
}
```

Package ZIPs contain `bin/`, `lib/` and/or `share/` (optional `share/icon.png`).
`app` names an executable in `bin/`. The manager stages dependencies first,
checks hashes, and sets executable and library search paths on launch. It
refuses incompatible installed manifests and removal of required libraries.
Only use trusted packages and catalogues: hashes detect changes, not malicious
publishers. External catalogues require a pinned Ed25519 signature. BPM launches use an offline Bubblewrap sandbox; see [security guidance](../SECURITY.md). There is no default online registry, general version solver, or support
for arbitrary Debian, RPM or Windows installers. No system package is modified.

### Software catalogue

[Software preview](previews/apps/software/preview.png) shows the installed-session frontend.
Search for `software` or run `bpm gui`. **Available** lists packages not yet
installed from the selected catalogue. **Installed** shows BPM-managed packages
only, not system components. **Catalogues** lists the bundled catalogue plus
`~/Downloads/*/index.json`. Select a trusted catalogue with its package ZIPs
alongside the index. Review the package and dependency names before confirming.
Closing a confirmation cancels the operation. Keyboard controls: A/I/C switch
tabs, 1–3 select a row, < and > page, Y confirms and Esc cancels.

The image build generates a local catalogue containing Calculator, Contrast, Converter, Date distance, Split bill, Stopwatch, Timer
and Word count. Calculator is seeded at installed sign-in; the others are optional. These are offline HTML utilities using the bundled Brave
runtime, not downloaded services. Install them and search by name. Use Ctrl+]
to leave their foreground graphical session. The catalogue is not a network
store or an automatic update service. Run `python3 -B tests/packages.py` to
exercise package checks and the graphical controller with simulated input.

## Quick Settings

Click the network icon beside the clock. Choose Wi-Fi or Bluetooth directly, or Network for wired connections.
Volume uses the default ALSA Master control; brightness uses the first writable
Linux backlight device. Buttons adjust in roughly 5% steps. Unsupported devices
show as unavailable. The [preview](previews/desktop/quick-settings.png) uses simulated readings.
The panel shows the newest four messages. **Inbox** holds up to 32 in memory with relative times and individual dismiss buttons until cleared or sign-out. Do not disturb suppresses banners, not history, and persists in the
account preferences. This is not a notification service for third-party apps.
`tests/quick.sh` checks the helpers against mock devices only.

## Atlas file actions and Gallery

In [Atlas](previews/apps/atlas/preview.png), click **...** or right-click an item for Copy,
Cut, Rename and Trash. Copy supports regular files, not directory trees. Cut
and rename support files and directories on the same filesystem. Navigate to
the destination and click Paste or press Ctrl+V. Copies use private permissions
and do not preserve executable bits or extended metadata. Operations never
replace an existing destination. File copies run synchronously.

Trash moves an item into a private `.atlas-trash` in its original folder. To
restore, open that folder's Trash and select the item. If its name is already
in use, rename the newer item before restoring. Trashed items still take space.

Open a JPG or PNG from Atlas or Start search to use [Gallery](previews/apps/gallery/preview.png).
Use +/− for centred zoom, 0 to fit, R for clockwise rotation and Esc to close.
Rotation and zoom do not modify the original. Limits: 24 MiB, 16 million
pixels and 8192 pixels per side. Other media still uses the foreground tools.

### Sound

Search `sound` or `microphone`, open Settings → Input → Sound, or click Sound
in Quick Settings. Cycle the card button to change the ALSA card used by the
mixer and newly launched programs that respect `ALSA_CARD`. This is not
per-app routing. A missing card falls back to the default at sign-in.

The desktop account has access to ALSA playback and capture devices present
at startup. The `audio` group name aliases the desktop group for ALSA's shared
PCM defaults; the audio timer is exposed to app sandboxes only when playback or
microphone permission is granted. The panel reads Master playback and Capture gain/switches when
available. Muting changes the selected mixer switch, not a system-wide
microphone permission. Adjusting gain does not explicitly unmute capture.
In Atlas, open the file actions for a local music file and choose **Play in background**. Stop VLC from App volume on the desktop. Concurrent sound depends on ALSA and the hardware; separate app sandboxes use separate IPC namespaces, so simultaneous playback across them is not established.

Use **Alt+M** in the X11 display helper to open the mixer without closing the running application. Esc or Back returns to it.
The [Sound preview](previews/settings/audio-controls.png) uses simulated readings.
[App volume](previews/apps/volume-mixer/preview.png) controls playback gain, not device routing. External graphical apps occupy the foreground; use Alt+- or Alt+= there, or set a level before launching. The mixer does not enable simultaneous graphical sessions.

### Battery

Open Settings → Power → Battery, or click the charge indicator on displays
at least 760 pixels wide. The desktop checks Linux power-supply attributes
roughly every 30 seconds while active. The panel shows the selected battery,
not a combined estimate. Click its name to cycle system batteries. Time and
full-versus-design capacity depend on firmware reporting. Click the alert
row to cycle 10%, 15% (default), 20%, 25% or off. A discharging battery below
or at the threshold posts a notification, not a power action. This does not
prevent hardware shutdown on battery exhaustion. The [battery preview](previews/settings/battery-status.png)
uses simulated values.

### Display

Search for `display` or use Settings → System → Display. The [panel](previews/settings/display-settings.png)
shows the native framebuffer and logical workspace. Scale from 100% to 200%
in 25-point increments with +/−. The workspace must stay at least 480×400.
Press N to cycle night light and 0 to restore defaults. Changes apply immediately
and are saved per user. The default mode draws directly into the framebuffer;
scaling or tint uses an extra software surface. This does not change monitor
resolution, refresh rate, external X sessions or the pre-login console.

### Wi-Fi prototype

In the live or signed-in Network window select Wi-Fi (F), or run `wifi` from the live
administrator console. The [graphical picker](previews/network/wi-fi-networks.png) and console list visible WPA2 and WPA3 Personal
networks by signal on the selected adapter. Click Select or press a number and enter
the passphrase without echo. Optional remembered keys are password-equivalent,
kept under `/run` on live media or in root-only `/etc/bypasser-wifi` on installed systems. Startup selects the most recently used eligible profile visible on the first matching adapter. Run again to disconnect;
select a saved network again to connect or forget it. Disconnect Ethernet before joining.
WPA3 and mixed WPA2/WPA3 advertisements select SAE with required protected
management frames. There is no automatic WPA2 fallback. If a saved profile's
security changes, verify the router before forgetting and rejoining. WPA3
requires the original passphrase. [Saving a profile](previews/network/saved-networks.png)
offers three options: use once, encrypt, or explicitly store a root-only
**unencrypted** credential for startup. WPA2 derived keys are also sensitive.
Encrypted profiles use AES-256-GCM with a separate password and random salt
(scrypt N=65536, r=8, p=1). They require manual unlock and never auto-connect.
Existing automatic profiles can be encrypted from their saved network panel.
Network names remain readable to the administrator. This is not full-disk
encryption; converting an old profile does not erase prior disk blocks.
The build includes ath9k PCI support. No enterprise or universal firmware bundle yet. ASCII network names
without backslashes only. Hardware association has not been verified.

Saved Wi-Fi networks appear below scan results even when out of range.
Select one to forget it or, on installed systems, toggle startup connection
without deleting the key. The startup attempt skips manual-only profiles.
With Ethernet active or no adapter, the picker shows saved profiles only.

From the Wi-Fi picker, **+ Hidden** sends a directed probe for an exact SSID
and requires explicit WPA2 or WPA3 selection. This reveals the network name
nearby. Installed hidden credentials can be encrypted for manual reuse; use
+ Hidden again to join. Open and Enhanced Open (OWE) networks require
confirmation each time. Neither authenticates the operator; ordinary Open
also lacks link encryption. Public networks are not saved, and a public
network cannot reuse a stored protected profile. **Repair** asks the running
supplicant to reassociate and obtains a new DHCP lease on its own adapter.
It doesn't require writing a password to a saved profile.

### Bluetooth prototype

Open Network → Bluetooth (Y) on the live or signed-in desktop. BlueZ starts
on demand on a private system bus. The [picker](previews/network/bluetooth-devices.png) lists
nearby and cached devices after a six-second scan. Refresh to scan again.
Select a device to pair, connect, disconnect, trust, untrust or remove it.
The Turn off button asks before disconnecting devices.
[Device controls](previews/network/bluetooth-device-controls.png) show trust, connection and battery
percentage if the device supplies it. Connected devices appear first.
The pairing agent supports six-digit numeric
comparison, keyboard passkey display, six-digit passkey input and legacy
alphanumeric PINs. Compare both screens
before accepting. Devices without verification may still use Just Works;
only approve known devices in a trusted setting.
The build targets generic USB Bluetooth and HID. Hardware is unverified.
Both radio managers take foreground control; the desktop idle lock is paused
until they exit. Tests use simulated data (`python3 tests/radios.py`).

Bluetooth device rows distinguish paired and connected devices from other
scan results; nearby entries can include devices cached by BlueZ.

### Bluetooth playback

The build adds BlueALSA 4.3.1 with SBC playback, its ALSA plug-in and CLI.
The Bluetooth manager starts it on demand. Connect an A2DP speaker or headset,
then cycle the card in Quick Settings → Sound to `BT:<address>` before starting
an ALSA application. Volume and mute apply to the selected playback endpoint.
Choose the default card to switch back. This is not Bluetooth microphone or
call support; programs that bypass the ALSA default may ignore the selection.
Playback is not hardware-verified. The desktop group has audio service access
on the private bus; BlueZ management still goes through the privileged manager.

### Radio firmware and live image storage

`firmware.py` stages selected Intel, Realtek, MediaTek and Atheros families
from the build host's `linux-firmware` package, with SHA-256 inventory and
available licence notices. Set `FIRMWARE_DIR` to an absolute source directory
or `none` for a firmware-free build. Review redistribution terms before
sharing an image. Built-in drivers need the files both in early boot and
when adapters are attached later. Target driver families are not a list of
tested hardware. The graphical picker can choose among multiple adapters;
[connection details](previews/network/connection-details.png) show security, IPv4, signal and
frequency when reported by the driver. Startup scans up to three times across each available
adapter. Manual-only profiles are excluded.

The build uses `squashfs-tools` for a read-only system tree with a temporary
RAM overlay. Keep the ISO or USB medium attached while running live: the desktop
is mounted from ISO9660 rather than loaded into the early RAM disk. The early
loader checks SHA-256 for the system image and installation payload before
mounting it. This detects corruption, not replacement of the whole ISO; verify
the external release signature first. Installation copies only the clean base, not live user files or
credentials. Free space is checked against both copies plus 256 MiB,
with a minimum of 2 GiB. The installed EFI boot archive omits desktop apps.
For the complete Ubuntu 24.04 dependency list, see the live ISO workflow.

The manual workflow offers `checks_only` for isolated tests and
`userspace_only` for staging and checking the actual bundled programs in a
network-isolated chroot. Neither produces a bootable image. Leave both off
for the full kernel, live ISO and QEMU checks.

### Checking a physical adapter

On the live desktop, open **Network → Check** or run `radio-status` in a
terminal. It reads the kernel's Wi-Fi and Bluetooth inventory, active driver
names, radio blocks, firmware inventory size and presence of BlueALSA. It
never joins a network, initiates pairing, shows addresses or reads profiles.
The firmware count describes installed files, not successful device loading.

For a hardware smoke test, leave internal disks disconnected. Confirm the
adapter appears, join a known network, check the negotiated mode and DHCP
address, then try Repair and Disconnect. Confirm DNS from an ordinary app.
For audio, pair a known speaker, compare codes if offered, select the BT card
in Sound, then launch a fresh player at low volume. Check mute, disconnect and
switch back to the default output. These hardware steps are not automated.

## System management

Open **System → System Manager** (3, then V), **Settings → System → Manager**
or `system-manager --gui`. `system-manager` alone prints a read-only inventory.
The [manager preview](previews/security/security-overview.png) is a simulated screen, not a report
on your machine.

- **Storage** shows filesystem capacity and block-device sizes. System and Home
  can refer to the same filesystem. It never repartitions or formats a disk.
- **Drivers** lists active PCI and USB drivers. Use Network → Check for wireless
  firmware. **Hardware** shows [a read-only inventory](previews/settings/hardware-inventory.png)
  of CPU threads, RAM, load, graphics outputs, media devices, wireless adapters
  [hardware diagnostics](../HARDWARE-VERIFICATION.md#capture-evidence-on-bypasser),
  and battery readings. Refresh takes a new snapshot. Counts are kernel nodes,
  not proof that an application can use the device. Drivers are compiled into this kernel, not downloaded at runtime.
- **Security** distinguishes firewall startup from continuous monitoring, checks
  EFI variables when available and reports the root mapping. Unknown is not proof
  of either protection or failure. Installed users can choose **App rules**.
- **Updates** lists configured verification keys and automatic app subscriptions.
  **Sync** runs the same operation as `bpm sync` for the signed-in user.

### App rules

[Permission controls](previews/security/app-permissions.png) apply on the next launch. Select
Brave, Notion, Discord, Prism, Gmail or Remote, then toggle network, playback, microphone, camera and the app's
own `~/Downloads/<app>` folder. `app-permissions brave` lists settings;
`app-permissions brave network off` changes one. Network and ALSA playback are
on by default. Only Brave shares its app downloads folder by default. Disabling
sharing does not erase downloaded files. The other clients do not see that folder.
The launchers use separate persistent homes in `~/.local/share/bypasser-clients/`.
**Existing unsandboxed profiles are not automatically imported.** Camera and microphone grants start off. Arbitrary personal documents and the Bluetooth audio control bus are
not passed through. Media support and external account sign-in still need
end-to-end testing. The rules do not confine arbitrary programs run in Terminal.

### Account and desktop recovery

In the installed graphical session, **Settings → Account → Password** asks for
the current password and two matching copies of a new 12–64 character printable
ASCII password (no colon). **Recovery code → Create** requires the current
password. Record the 32 lowercase hexadecimal characters offline; the code is
shown once. Selecting Create again replaces the previous code. The sign-in
screen's **Recover account** requires that code and a new password twice, then
requires a fresh sign-in. A code is consumed before writing the replacement hash;
a disk error can therefore invalidate it without changing the password. Normal
password changes also invalidate the code. This is not LUKS key recovery.

Installed users can choose **Settings → System → Preferences → Backups**
for the [desktop recovery panel](previews/security/desktop-backups.png). Create a backup,
select an existing one and type `RESTORE`, or choose Reset and type `RESET`.
The active session reloads preferences after a successful graphical change.
New snapshots have SHA-256 integrity records to catch missing or changed
files; legacy snapshots are labelled. The checksums are not signatures.
An ordinary file replacement error triggers an attempt to undo earlier
changes; a power failure can still require manual recovery. The desktop
retains snapshots until you remove them. Keep independent backups.

Run `recover-desktop backup` to snapshot your preferences, wallpaper and avatar.
`recover-desktop list` lists snapshots. `recover-desktop reset` saves a backup
then removes these three settings files. `recover-desktop restore saved-XXXXXXXX`
restores a listed snapshot and snapshots the previous state. Run reset/restore
from the console after leaving the desktop, then start a fresh session. This
is not a factory wipe or a backup of documents, accounts or installed apps.

**Settings → Time** cycles through 21 zones, using the staged time-zone database
for daylight saving, and supports day/month or month/day order. Sign-in starts
in UTC. **Input → Typing** offers US, a UK @/double-quote swap and a Y/Z swap
for built-in text input. These are ASCII conveniences, not complete language
packs. Login, password and disk-unlock prompts retain the boot layout.

### Signed app downloads and updates

Configure the publisher public key at build time as described in
[SECURITY.md](../SECURITY.md). No public repository or key is implied. The
publisher provides an HTTPS directory containing a signed index and ZIPs.
From an installed account, with `URL` set to the publisher's HTTPS `index.json`:

```sh
index=$(bpm fetch demo "$URL")
bpm plan demo "$index"
bpm install demo "$index"
# Later, after a new release:
index=$(bpm fetch demo "$URL")
bpm update demo "$index"
```

Fetch verifies the signature before downloading the requested dependency tree,
checks ZIP digests and publishes the resulting directory in Downloads. Only
that dependency tree is cached, not unrelated apps in the publisher's index.
HTTP, redirects and unsigned catalogues are rejected. Total download limit:
1 GiB, up to 128 packages. `bpm update` requires a strictly newer numeric version
(up to four components), unchanged launcher metadata and dependency contract.
The verified directory is exchanged atomically. Changed dependencies need review.
BPM retains one previous version after a compatible update. Use **Software →
Installed → Manage → Restore** or `bpm rollback demo` to swap versions. A second
swap returns to the newer version. Rollback cancels the app subscription and may
reintroduce security bugs. Removing the app deletes its restore point. This is
not a system snapshot, and saved user files are not authenticated on restore.

`bpm auto-on demo "$URL"` opts a single installed app into checks when the
workspace starts. `bpm auto-off demo` unsubscribes it. `bpm sync` retries all
subscriptions; an offline sign-in may require this later. Nothing subscribes by
default. This updates BPM packages only, **not the kernel or OS image**.

### Installed recovery console

The EFI loader searches for a build-specific configuration filename on the EFI partition. This works even if firmware leaves the boot path empty. The name is not an authentication check. Keep only one installation from a given image attached while testing to avoid ambiguous matches. `tests/efi.sh` exercises this lookup in OVMF, not the installed OS.

New GRUB installations default to **Bypasser | Desktop** after four seconds.
Choose **Bypasser | Recovery console** to start without automatic Wi-Fi,
subscribed app updates or the graphical desktop. Unlock an encrypted disk as
usual, press Enter at the sign-in prompt, then sign in with the local account.
Run `system-manager`, `recover-desktop list` or `recover-desktop reset` to
diagnose startup problems. Use `exit`, then `poweroff` and reboot normally.
This is a user session, not a root shell or a way around a forgotten password.
The separate owner-signed UKI path does not use the GRUB menu.

### Disposable installation test

Select `verify_install` on a full **Bypasser live ISO** build to test the new image immediately after upload. Alternatively, the manual workflow accepts `install_run`, the numeric
ID of a trusted prior run with a `bypasser-live` artifact. This job reuses
that ISO rather than building the current source. It creates a sparse 11 GiB
file with a GPT, a 1.5 GiB FAT32 EFI partition and 9 GiB ext4 system partition.
It drives the graphical wizard in networkless QEMU, powers off, then starts a
new VM using OVMF and just the installed disk. It checks the sign-in screen,
account login and return to the greeter after sign-out. The disk and random
fixture password are discarded. Only screen captures are uploaded.

For local use, place the ISO at `out/bypasser.iso` and run
`python3 tests/installed.py` from this directory as an ordinary user on Ubuntu
24.04 with `qemu-system-x86`, `ovmf`, `gdisk`, `dosfstools`, `e2fsprogs` and
`tesseract-ocr`. The test does not use host block devices or privileged mounts.
The default is plain ext4. Set `ENCRYPTED_INSTALL=true` for blank disk setup and
`SECURE_INSTALL=true` for a disposable owner-signed UKI. The latter also needs
mtools, virt-firmware, systemd-ukify, systemd-boot-efi and sbsigntool. See the
[VM guide](../RELEASE.md). These tests do not touch physical firmware.


### Blank virtual disks

On live media, when there are no eligible system partitions, **J Install**
can prepare a new 7–128 GiB virtio-blk disk with 512-byte logical sectors.
The test kernel option `bypasser.native-disks=1` also allows PCIe NVMe and
AHCI SATA test disks. This does not enable USB, removable, network-backed NVMe
or 4K logical disks. NVMe partition names use `p1` and `p2`. Normal live
startup does not opt into native disk preparation.
Use one disposable, zero-filled virtual disk only. Never hot-swap devices or
share the image with another writer: identity checks are not an atomic lock.

1. Select the virtual disk. Choose **E** for LUKS2 or **P** for plain ext4.
   For encryption, save the separate 16–64 character ASCII passphrase offline.
   Account recovery cannot unlock the disk.
2. Type the exact `PREPARE` confirmation shown and continue. The full scan may
   take several minutes. Any nonzero byte stops preparation before formatting.
3. Preparation writes GPT, a 1536 MiB FAT32 ESP and a system partition using
   the rest of the disk. Only the system filesystem can be encrypted. Failure
   after writes start may leave an incomplete layout; recreate the test disk.
4. Select partition 2 for System and 1 for EFI. Unlock if prompted and continue
   to the separate `INSTALL` confirmation. Cancelling here does not undo GPT.

For CI, enable both `verify_install` and `encrypted_install` on a fresh build.
`python3 -B tests/prepare.py` tests refusal cases without accessing block devices.

![Disk protection choices](previews/security/disk-encryption.png)

### Arranging built-in windows

Drag the dotted lower-right grip to resize. Drag the title bar to the top
edge to maximise, or either side to tile when the workspace is wide enough.
Release on the outline to apply. Drag away to restore the floating size.
In non-text windows, `[` and `]` toggle left and right placement. Quill and
Terminal keep these keys for typing.

![Tiled desktop simulation](previews/desktop/window-snapping.png)

### Desktop editing and accessibility

- Right-click empty wallpaper for [desktop actions](previews/desktop/right-click-menu.png).
  In Atlas drag a file or directory onto a visible folder or **Up**. Review
  the move before confirming. Existing names, destination symlinks and
  cross-filesystem moves are not accepted. A click still opens the item.
- **Settings → System → Default apps** switches JPEG/PNG between Gallery and
  VLC, HTML between Links and a source viewer, and text between Vi and a
  read-only viewer. Only fixed built-in actions are selectable.
- **Settings → System → Display → Accessibility** offers high contrast,
  pointer colour, large pointer and 3/7/15-second banner durations. These
  affect the built-in desktop, not native X clients. The contrast setting
  hides the wallpaper without deleting its saved selection.
- Quill: Ctrl+A selects all, Ctrl+D starts/ends a selection, Ctrl+B/F moves
  the caret, Ctrl+C/X/V copies/cuts/pastes, Ctrl+Z/Y swaps the latest edit,
  Ctrl+S saves. Start search copies its query with Ctrl+C and accepts a
  single line that fits with Ctrl+V. The clipboard is cleared on lock.
- In a foreground X session, Ctrl+backslash explicitly offers the desktop
  text to that application, then Ctrl+V pastes. To bring text back, copy it
  in the app, press Ctrl+caret (control byte 30), allow the selection request
  to complete, then Ctrl+] exits. Only printable ASCII plus LF, up to 32,767
  bytes, is supported. No clipboard file or background sync is used.

### Automatic time

In the installed desktop, **Settings → Time → Auto time** is off by default.
Turning it on authorises network requests to `www.google.com` and
`www.cloudflare.com` for TLS-verified HTTP Date headers. System Manager →
Updates reports the last check. The first attempt starts within 30 seconds,
failed checks retry after five minutes, and successful checks repeat every
six hours. No service runs on live media or in recovery. This coarse wall
clock correction is not NTP: sources must agree within three seconds, and a
clock wrong by more than five minutes or outside certificate validity needs
manual correction. It never changes the hardware clock or time zone.

### Recycle Bin

Installed accounts can open **System Manager → Storage → Recycle** for a
[combined view](previews/apps/recycle-bin/preview.png) of private Atlas trash directories in
Home. Open a row to review its original location. Restore never overwrites
an existing name. Permanent deletion is limited to regular files and empty
directories; it requires typing `DELETE`. There is no recursive empty-all.

The scan is bounded (12 levels, 20,000 entries, 2,048 items). It skips hidden
parent directories, symbolic links and other filesystems. For a long path,
non-ASCII name or a missed item, use Atlas → Trash in its original folder.

### Desktop stability checks

`./tests/stability.sh` runs a repeatable 21,000-transition workload on guarded
simulated framebuffers ranging from 480 × 400 to 1920 × 1080. It checks
window bounds, duplicate stack entries, selection ranges, notification counts
and row padding with AddressSanitizer and UndefinedBehaviorSanitizer. It tests
correctness, not frame rate, GPU behaviour or long-term hardware reliability.

### Update Manager

On an installed account, search for **Update Manager**, run `update-manager`, or
open System Manager → Updates → Update Manager. [Sample screen](previews/system/app-updates.png).

1. **Check now** (R) queries `f-oxira/Bypasser` on GitHub. It reads the latest
   stable release, verifies the catalogue, then compares numeric versions with
   installed BPM packages. It does not install unrequested new apps. Packages
   with changed dependencies or app contracts need separate review in Software.
2. Choose **Install** (1–4) or **Install all** (A, all pages). Use `<` and `>`
   to page. [Review the signed change notes and archive size](previews/system/review-update.png)
   when available, then confirm with Install (S) or cancel. Close affected apps first.
   Each ZIP is checked against the signed SHA-256 digest before installation.
   Each package is replaced atomically, not the whole batch. Failed items remain
   on their previous version and can be retried without repeating successes.
3. **Restore** (P) works offline. Select a package and confirm to exchange it
   with the saved version. Restoring cancels that package's BPM subscription.
   There is one saved version per updated package, not an OS snapshot.
4. **App alerts** (N) enables notification-only checks on installed sign-in,
   at most once per day after success. Off by default. Recovery skips them.
   Select **View** in the notification inbox to review the list. With alerts on,
   the signed index is saved for up to 24 hours of offline review. It is verified
   again before display. Installing still requires a network connection. Turning
   alerts off removes the cached index without removing restore points.
   Existing `bpm auto-on` subscriptions remain independent.

The manager requires the publisher's `/etc/bypasser/catalogue.pub` already in
the image and release assets as described in [the release guide](../RELEASE.md#publishing-app-updates).
The screenshot uses sample versions. A missing key or missing release is not an
up-to-date result. Base-image components such as Brave and the kernel are not
BPM packages; **Install all** does not touch them.

### Optional GitHub updates

Open **System Manager → Updates → ISO** ([preview](previews/system/os-updates.png)).
Choose Off (default), Notify, or Download. Installed accounts check at sign-in,
skipping recovery and the 24 hours following a successful check. Use
`bypass-update check` for a manual check or `bypass-update stage` to download.
**Verify saved** (`bypass-update verify`) rechecks the highest known newer image offline,
including both signatures and the signed checksums. It does not reset the daily
check timer or fall back to an older image. Use
`bypass-update status` to inspect, or `bypass-update off` to stop automatic checks.
Disabling does not delete previously staged images. BPM subscriptions are separate.

The source is the latest published non-prerelease `vX.Y.Z` release of
`f-oxira/Bypasser`, not branch commits or CI artifacts. This GitHub flag is
not an enforced stable metadata channel: signed `development` and `stable`
metadata are both accepted. See [channel status](../docs/release-channels.md).
A listing alone is not verified. Staging
requires the owner's raw Ed25519 public key provisioned independently at
`/etc/bypasser/release.pub`, plus `release.json`, `SHA512SUMS`, `SHA512SUMS.sig`,
`bypasser.iso` and `bypasser.iso.sig` release assets. Never put a private key on
the image. Verified downloads go under `~/.local/share/bypasser-updates/vX.Y.Z/`.
This is user-writable storage: verify again before installation. The checker
never installs, changes boot entries or reboots.

### Shield Antivirus

On an installed account, search **Shield** or **antivirus**, or open **System
Manager → Security → Shield**. Select **Update** (3) first. The image includes
ClamAV and FreshClam, not a preloaded virus database. Fetching official
virus definitions requires internet access, disk space and a working clock.
The database indicator checks local file presence and age; it is not proof
that every file is safe. The engine checks official definitions during scans.

- **Downloads** (1) scans Downloads and its subfolders, including shared browser downloads.
- **Scan home** (2) checks your home directory. Neither scan follows symlinks or
  crosses filesystem boundaries. ClamAV resource limits apply.
- **Refresh** (R) reloads the last result. Scans continue when the panel closes.
  Use `<` and `>` to inspect alerts. The last scan stores up to 100 findings
  privately in `~/.local/share/bypasser-shield/result`. The panel abbreviates
  long paths. Do not open a flagged file. A scan limit alert is not necessarily malware.
- **Daily** (N) opts into updating definitions and scanning Downloads
  once per day at login. Off by default. Recovery skips this hook. Without a
  connection, the scanner can use previously downloaded definitions.

- **Watch** (G) checks Downloads for changes every 15 seconds while idle and
  runs a background Downloads scan when something changes. It starts again on
  sign-in until disabled. Update definitions first. This is not an execution
  blocker: a file can open before scanning finishes. Each scan replaces the
  previous report. Watch can increase CPU use on large folders.
- **Isolate** (M) twice rechecks the selected file and moves a confirmed
  detection into a private, permission-restricted vault. Linked, changed,
  ambiguous or unsupported files may require manual review. Open **Vault** (B),
  select an item, then press **Restore** twice only for a trusted false positive.
  Restore won't overwrite another file and removes execute permissions. The vault
  is not a sandbox against software already running as your account.

Terminal: `shield update`, `shield quick`, `shield home`, `shield gui`.
**Auto isolate** (4) is off by default. When enabled, Downloads scans try to
isolate saved detections after a second matching scan. Heuristic warnings and
home scans stay manual. Review the Vault before restoring anything; switch
auto isolation off first to avoid repeating the action.
Shield does not upload scanned files or automatically delete them. No scan
can rule out every threat. Check the age of definitions and any incomplete results.

#### Experimental pre-launch checks

After updating definitions, enable **Settings → Account → Shield exec** and
restart. Check for **Exec guard running** in Shield. Disable and restart to
stop. Installed systems only; recovery skips this service. It is off by default.

Linux fanotify holds direct execution requests for regular files owned by the
installed account (UID 1000) on the root filesystem. The monitor passes the
opened file to ClamAV running without root privileges. A detection, scan error,
30-second timeout or busy scanner denies that launch. A clean content digest can be reused for 30 seconds for files up to 32 MiB.
Uncached launches can be slow. A missing or stopped monitor cannot enforce decisions.
Shield watches the system mount table for `/dev/` volumes at any mount path,
with a three-second retry. **Drive checks incomplete** indicates a failed mark.
On those devices, eligible launches of private files owned by other users are
denied rather than handing the contents to the scanner. Common interpreter
operands and selected file extensions, including Python imports and sourced
`.sh` scripts, are checked. This can also affect ordinary interpreter reads.
There is no guarantee of coverage before a mount is registered, in separate
mount namespaces, for dynamically generated code or for arbitrary interpreters.
The account controls its local definitions. See [the security review](../SECURITY.md#shield-review-handoff)
for test evidence and limitations.

### Reversible profile reset

On a standard single-account installation, open **Settings → System → Preferences
→ Backups → Profiles**. **Reset** schedules a fresh home folder at the next
normal boot. **Switch** exchanges the current and saved home folders, including
documents, app data and settings. **Cancel pending** cancels a scheduled change.
Type the displayed confirmation and enter the account password. Restart manually.
Recovery mode skips pending changes. Turn off Shield exec before switching;
a fresh profile needs its own definitions before enabling it again.

Only one saved home is supported. A second reset cannot overwrite it; use
Switch instead. The previous profile remains on the same disk. This is not a
secure erase, an OS reinstall, or a backup against disk failure. System files,
network settings, password and recovery code aren't reset. Requires both home
folders on the same filesystem and support for atomic directory exchange.

### System versions (experimental dual-root VM only)

Open **Settings → System → Preferences → Backups → System** or press **7**, **U**,
**S** from the installed desktop. A single-root installation explains that no
second system is available. On a provisioned test system, **Install later**
schedules the prepared image for the next restart. **Install and restart**
asks for `INSTALL RESTART` and the current password; save your work first.
Use **Cancel change** before reboot or **Restore later** after confirmation.
The corresponding immediate restore requires `RESTORE RESTART`. These controls
select an already provisioned system, not an arbitrary downloaded ISO. They
don't erase the shared home or restore older copies of documents.

[System versions preview](previews/system/system-versions.png) · [UEFI test details](../RELEASE.md#persistent-uefi-trial-and-graphical-rollback)

### Review a saved OS update

Launch **Update Manager** directly from Search in the owner desktop. Choose
**OS image → Stage update**. After the download completes, reopen **OS image**
and select **Review saved system for installation**. Verification checks the
image and both signatures again, not just the cached message. If prompted,
review the loss of the previous restore point before typing `REPLACE`.
**Install later** asks for `INSTALL`. **Install and restart** asks for
`INSTALL RESTART`. Save your work before confirming with your password.

There are three distinct paths:

- A normal installation has one OS. It can check and download, not activate a second system.
- The older two-disk diagnostic matches the exact signed manifest to an independently prepared image.
- An opt-in [experimental ext4 installation](../RELEASE.md#experimental-installed-image-slots)
  copies the verified release into a private snapshot, extracts and checks the
  boot files, and schedules one trial. No package or boot helper runs directly
  from the download folder. A successful sign-in on the new desktop confirms
  the trial. Keep trusted recovery media and separate backups.

### Factory reset on new installations

**Back up your files to a different device first.** Open Settings → Backups
(**7**, **U**) → Profiles → Factory reset. This is different from resetting
desktop preferences or exchanging one home. Type `BACKED UP`, then
`FACTORY RESET`, and enter the owner's current password. Wait for the
scheduled message. Before restarting you can use **Cancel factory reset**
with `CANCEL FACTORY` and the same password. Account changes pause pending
activation. A pending profile exchange must be cancelled first.

The installer reserves space for a copy of the original compressed system
on the system partition. At restart the initramfs checks the image against
its build-time SHA-256, then mounts it read-only with a new persistent
writable layer. The owner login and disk encryption stay in place. Other
accounts, home contents, apps installed after setup, recovery codes and
settings are absent from the new desktop. The previous system data remains
on disk outside the active desktop and still consumes space. This does **not**
erase data securely, reclaim old storage, replace firmware or fix a damaged
bootloader. Do not use it to prepare a device for resale. A damaged factory
image blocks activation; use trusted live media for recovery. Older installs
without the image and dual-root builds are unsupported.
