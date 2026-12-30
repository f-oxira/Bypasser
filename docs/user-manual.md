# Bypasser user manual — experimental build

This guide describes the current prototype, not a stable or hardware-qualified
release. Live-session changes disappear on shutdown. For a disposable installed
VM, use the [installation guide](installation.md). The detailed
[feature reference](../bypasser/README.md) records limitations and controls.

## Start and navigate

Open Start with the Start button, the Windows/Search key or Ctrl+Space; type
an application name and press Enter. Click taskbar buttons to switch windows.
Built-in desktop windows can be moved; this does not imply that external apps
are all movable or resizable. Ctrl+] leaves a graphical app's foreground session.

## Files, notes and applications

Open Files/Atlas to browse documents. Notes is a single ASCII scratchpad at
`~/Documents/Notes.txt`: type text and press **Ctrl+S** to save. Its status
indicates whether saving succeeded. It cannot edit notes larger than 32,767
bytes; use Files and vi for other text files. Closing Notes attempts a save,
but check for errors before leaving. Live media is temporary; an installed
user's files are in their home folder. Desktop settings backups do **not** back
up documents; keep independent copies. Some bundled clients require network
access, accounts or working hardware and have not been physically verified.

Bundled applications include Dragon, Atlas, Notes, Gmail and VLC. Use Start to
find them. Gmail is a web wrapper rather than an offline mail client; VLC needs
usable media devices. Dragon's built-in window capture does not capture external
browser or game sessions. The [applications reference](../bypasser/README.md#bundled-apps)
explains individual features and limitations. **Software** manages BPM apps,
not arbitrary Windows, Debian or RPM installers; see the
[package manager reference](../bypasser/README.md#bypass-package-manager-bpm).

## Network and sound

Click the network icon to open Quick Settings. Select Wi-Fi or Bluetooth, or
Network for wired DHCP. The network indicator reflects an address, not proof
of internet access. Volume and brightness controls depend on available devices;
unavailable controls do not prove a device is broken. See the
[network and Quick Settings reference](../bypasser/README.md#quick-settings).

## Accounts and privacy

An installed system has an owner and optional standard accounts. Use Settings →
Account for password, recovery-code and local-user controls. The recovery code
is shown once; keep it offline. It cannot recover a lost LUKS disk passphrase. Camera
and microphone permissions for supported sandboxed apps start off; changing a
grant takes effect on the next launch. These app rules do not confine arbitrary
terminal commands. See [accounts](../bypasser/README.md#installed-accounts)
and [app rules](../bypasser/README.md#app-rules).

## System tools and shutdown

Search for Task Manager to inspect live CPU and memory metrics; process rows
remain stable until Refresh. Save work before ending a task; the confirmed
operation sends SIGTERM, not a force kill. Device Manager reports snapshots,
not proof that a device works. Choose **Devices** to view PCI devices and USB
interfaces, then **Troubleshoot** for general suggestions. On a supported USB
audio or video interface the **Access** button lets an installed owner review
and confirm an allow/block change. This is interface authorization, not power;
it can interrupt audio or camera use, and a multi-interface device may retain
other functions. If a change cannot be verified, refresh and reconnect rather
than assuming it worked. Allowing an interface may require a driver rescan.
Other device classes cannot be toggled there. Disk Management reports a
point-in-time view of disks, partitions, mounts, holders, read-only flags and
directly observed swap use. **Not observed does not mean safe to modify**:
mount namespaces, mapped/layered swap and changing devices can conceal use.
It does not resize or format existing partitions. Services Manager controls
session jobs, not every system service; its scheduling and dependencies are
described in the [tools reference](../bypasser/README.md#bundled-apps).

In a live session use Power to shut down. On an installed system the desktop
Power action signs out; choose **Power off** on the sign-in screen. Wait for
the VM to stop before detaching media. For troubleshooting, see
[recovery](recovery.md). For details and keyboard controls consult the
[feature reference](../bypasser/README.md).
