# Third-party redistribution review preparation

This is a work-in-progress inventory aid for checklist item 57, **not legal
advice, a complete software bill of materials, proof of licence compliance, or
permission to distribute**. Independent legal approval is a separate gate.
Development artifacts remain experimental and are not stable releases.

## Evidence from a build

The GitHub image job writes `redistribution-inventory.json` to a separate
`redistribution-preparation` Actions artifact. It records the source revision,
SHA-256 of the generated ISO (null for userspace-only staging), SHA-256 of each
downloaded input archive, optional Discord inclusion, the copied radio firmware
hash list when present, and installed build-host package names, versions,
architectures and source-package names where available. A full build also
records and hashes the generated kernel configuration. The host list is
**over-inclusive**: build tools and unrelated installed packages are listed, and
presence in this list does not establish inclusion in the image. Conversely,
this list does not identify every embedded or statically linked component,
transitive bundled dependency, font, artwork, runtime download or its licence.
The report is not included in `SHA512SUMS` and is not a signature. Its ISO
hash provides a comparison only; preserve and independently authenticate the
report and image as part of the eventual release process.

The report's firmware list comes from the staging manifest, not a finding that
every listed blob may be redistributed. A missing manifest is not proof that
no firmware is present. Do not infer package licences from package names or
assume the licence metadata or notice set in the build is complete. Actions
artifacts expire: before release, archive the report, exact source revision,
build logs, build inputs and review records in the approved release storage.
Never archive private signing keys or user data with these materials.

## Components to investigate

This table is a starting point, not an exhaustive enumeration or licence finding.
Versions and hashes for downloaded archives must be taken from the **specific**
build report, not presumed from this document.

| Origin | Examples and review boundaries |
| --- | --- |
| Built from downloaded source | Linux, BusyBox, 7-Zip and BlueALSA; identify exact source, configuration, modifications, corresponding source and installation information where required. The kernel configuration is generated during the build. |
| Downloaded binary payloads | Brave and Prism Launcher, including their own bundled dependencies, notices, codecs, branding and terms. An optional pinned Discord payload is included only when explicitly configured; the default is a web launcher. |
| Python and compiled host packages | The dbus-next wheel and build-host executables, libraries, dynamically loaded plugins, Python and Java runtime trees, VLC/FFmpeg codecs, browser dependencies and static libraries. Host package candidates must be mapped to files actually shipped. |
| Data and firmware | Selected Linux firmware and wireless regulatory database, fonts (including DejaVu), timezone and X11 data, certificate stores, icons and other artwork. Per-file firmware permissions and notice requirements may differ. |
| Repository-vendored code and assets | `bypasser/stb_image.h` contains its own licence notice. Inspect all other vendored sources, generated binary assets, fonts, artwork and their provenance rather than assuming a project-wide licence applies. |
| Boot and installation | GRUB, EFI boot components, initramfs, recovery files, and tools or libraries used to create or install the image; identify both redistributed outputs and build-only tools. |

## Per-release review procedure

1. Build from the intended clean revision and retain the report and build logs.
   Verify the report revision and ISO hash against the actual artifact. Record
   build options, firmware source, optional payloads and any deviations.
2. Map every shipped file, embedded dependency and static link to its exact
   source, version, copyright holders and applicable licence or terms. Reconcile
   the host package candidates and downloaded payload contents with the actual
   filesystem, early initramfs, boot files and installed output; investigate
   unmatched files and generated assets. Separately identify build-only tools.
3. Preserve applicable licence texts, copyright notices, modifications, source
   archives and build/configuration materials. Determine any source offer,
   installation-information, attribution, patent, trademark or redistribution
   requirements with qualified reviewers. A URL or checksum alone is not a
   substitute for fulfilling an obligation.
4. Review firmware per file, codec and media distribution, browser and client
   terms and trademarks, and third-party artwork. Remove or replace anything
   whose provenance or permission cannot be established.
5. Record evidence, reviewer, date, unresolved questions and decision for each
   component, and repeat after any dependency or build-option change. Obtain
   independent legal approval before distribution; a green CI check is not it.

See [release gates](../RELEASE.md#maintainer-release-gates) and the
[experimental installation guide](installation.md).
