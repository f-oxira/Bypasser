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

Open Files/Atlas to browse documents and Notes for text. Save work before
closing an application or shutting down. Live media is temporary; an installed
user's files are in their home folder. Desktop settings backups do **not** back
up documents; keep independent copies. Some bundled clients require network
access, accounts or working hardware and have not been physically verified.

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
remain stable until Refresh. Device Manager reports snapshots, not proof that a
device works. Save work before ending a task. Use the Power control to shut
down; in a VM wait for shutdown before detaching media. For troubleshooting,
see [recovery](recovery.md). For details and keyboard controls consult the
[feature reference](../bypasser/README.md).
