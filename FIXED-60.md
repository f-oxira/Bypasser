# Bypasser fixed 60-item checklist

This is the fixed list from the shared `Fixed-60.txt`. It contains project
requirements and verification tasks, **not 60 separate applications**. No
items have been added or removed.

Status snapshot from the previous handoff: **2/60 complete** (#11 and #52).
Unchecked items include both partially implemented and outstanding work. The
physical verification record is **0/10** for #40–49; #60 is the separate final
physical acceptance. See [CLAUDE-TASKS.md](CLAUDE-TASKS.md) and
[HARDWARE-VERIFICATION.md](HARDWARE-VERIFICATION.md) for context and evidence.

## Applications

1. [ ] Device Manager: individual device enable/disable, troubleshooting, properties
2. [ ] Disk Management: partition resize, existing partitions, advanced formatting safeguards
3. [ ] Services: broader control, dependencies, restart, startup types
4. [ ] Drivers: signed standalone install, update, rollback
5. [ ] Mixer: stream detection, Bluetooth, simultaneous playback
6. [ ] Firewall: persistent custom rules, ports, protocols, app policy
7. [ ] VPN: import, DNS, monitoring, kill switch
8. [ ] Remote Desktop: authenticated incoming sessions, additional protocols
9. [ ] Printers: compatibility, configuration, discovery

## Desktop

10. [ ] Movable resizable external graphical windows and multitasking
11. [x] Task Manager continuous live metrics and graphs
12. [ ] Graphical switching previews
13. [ ] Multiple monitors
14. [ ] Resolution, refresh rate, scaling
15. [ ] Inter-app drag and drop
16. [ ] System clipboard integration
17. [ ] Accessibility and international keyboards
18. [ ] Crash handling and recovery
19. [ ] Per-app notifications

## System and security

20. [ ] Encrypted kernel/initramfs updates and rollback
21. [ ] Secure Boot with dual-root updates and rollback
22. [ ] Safe automatic snapshot cleanup
23. [ ] Combined reset and dual-root support
24. [ ] Recovery environment improvements
25. [ ] Production ISO signing infrastructure
26. [ ] Actual production key generation and custody
27. [ ] System event logging and diagnostics
28. [ ] Automated security and regression testing
29. [ ] Production update server and distribution configuration
30. [ ] Independent security audit

## Hardware compatibility software

31. [ ] Wi-Fi adapters
32. [ ] Bluetooth adapters
33. [ ] Intel and AMD graphics
34. [ ] NVIDIA compatibility preparation
35. [ ] Suspend, resume, lid controls
36. [ ] Battery management and power profiles
37. [ ] Touchpad gestures and input settings
38. [ ] USB storage and removable devices
39. [ ] Webcam, microphone and headset support

## Physical checks — deferred

40. [ ] Installation and persistence
41. [ ] Encrypted installation
42. [ ] Secure Boot on real firmware
43. [ ] Ethernet and Wi-Fi
44. [ ] Bluetooth pairing and reconnection
45. [ ] Graphics and displays
46. [ ] Speakers, headphones and microphone
47. [ ] USB devices and external storage
48. [ ] Laptop battery, suspend and resume
49. [ ] Physical updates, rollback and recovery

## Stable release preparation

50. [ ] Versioning and release channels
51. [ ] Automated GitHub releases
52. [x] ISO checksums and verification instructions
53. [ ] Minimum and recommended requirements
54. [ ] Installation guide
55. [ ] User manual
56. [ ] Troubleshooting and recovery docs
57. [ ] Third-party licence inventory and redistribution review preparation
58. [ ] Independent legal approval
59. [ ] Automated clean install and upgrade regression suite expansion
60. [ ] Final physical acceptance
