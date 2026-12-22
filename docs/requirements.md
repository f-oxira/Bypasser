# Requirements and supported test configurations

Bypasser 0.2.1 is experimental. **Physical minimum and recommended
requirements are not established.** No physical boot has been verified; these
are VM test configurations, not a hardware compatibility promise. Use only
isolated, disposable virtual disks as described in the
[installation guide](installation.md).

| Component | Minimum supported VM test configuration | Recommended VM test configuration |
| --- | --- | --- |
| Architecture | x86-64 QEMU guest; software emulation is supported | x86-64 QEMU guest on a host with adequate spare capacity |
| Memory | 4096 MiB guest RAM | 4096 MiB guest RAM, plus enough host memory for QEMU and the host OS |
| Display and input | Standard VGA 32-bit framebuffer at least 480 × 400, virtual keyboard and PS/2 mouse | Standard VGA and virtual keyboard/mouse |
| Live-session storage | No writable disk needed | No writable disk; keep the verified ISO in a separate directory |
| Installation storage | One new, empty virtio disk; automated installation uses approximately 11 GiB including EFI | A new disposable 12 GiB virtio disk, as in the guide |
| Firmware | BIOS for live ISO; x64 UEFI/OVMF for installed boot, Secure Boot off on the ordinary GRUB path | Same; private OVMF variables for each virtual machine |
| Network | None for offline desktop and installation | None unless testing a feature that requires it |

The minimum above is a **supported test baseline**, not a measured lower bound:
less memory, other virtual hardware, other disk layouts and physical machines
have not been established by these instructions. Disk usage grows with
personal files and software. The automated install uses a different disk size
from the manual example; see [VM test details](../bypasser/README.md#disposable-installation-test).
Secure Boot with disposable owner keys is a separate experimental path; it is
not evidence of production-key or physical firmware support. The
[hardware verification record](../HARDWARE-VERIFICATION.md) shows remaining
physical checks.

## Emulated USB audio evidence

A networkless QEMU guest using the development ISO from Actions run
50860803112
and the current guest probe successfully sent half a second of silent PCM through
FFmpeg and ALSA to an emulated USB audio output with QEMU's null audio backend
in run 50865082643.
The isolated probe reproduced the desktop's audio-device group permissions; it
did not test audible output, microphones, headsets, simultaneous streams or
physical hardware. USB interface authorization was tested separately in the
same guest. This evidence is not a physical compatibility requirement.

A separate networkless probe (Actions run 51056667909, using the development
ISO from run 50877225361 and current test code) captured audio and played a
silent stream concurrently through an emulated QEMU HDA duplex codec. The
probe waited for capture data and checked that capture remained active during
playback; QEMU used a null audio backend. QEMU's USB audio device in this test
is output-only, so this was **not** a USB microphone or headset capture test.
It does not establish audible playback, recording quality, Bluetooth support,
physical device compatibility or the Mixer's stream-selection behaviour.

An additional networkless probe (Actions run 51060364274, using the same ISO
and current group, permissions and probe code) exercised the shipped ALSA
per-app gain effect on the emulated HDA device. It observed the advisory stream
lock, changed its gain byte, and observed the lock release; it also ran two
effect streams in one IPC namespace and a separate single sandboxed stream.
The older ISO was supplied with this checkout's group mapping and reproduced
startup audio-device permissions. This does not establish audible gain, actual
graphical app behaviour, concurrent streams across isolated sandboxes, or
physical and Bluetooth hardware support.
