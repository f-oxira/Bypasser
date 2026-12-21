# Version and channel status

Bypasser 0.2.1 is an experimental **development** build. There is no
production-ready stable channel, production signing service or published
channel-switching policy. Do not use a development ISO for a physical
installation or treat its checksum as a publisher signature.

## What the current software does

- `bypasser/root/etc/os-release` supplies the image version. The development
  ISO packager writes that version and `channel: development` to `release.json`.
  It writes an unsigned checksum manifest; neither the channel label nor a
  checksum establishes release authenticity.
- The optional GitHub OS update checker queries the latest published,
  non-prerelease GitHub release. It expects a `vMAJOR.MINOR.PATCH` tag with
  three numeric components; the updater rejects leading zeros and excessively
  long components. It only offers numerically newer versions and requires a
  configured trusted public key before verifying or staging assets. It does
  not install downloaded content automatically.
- **GitHub's non-prerelease flag and the metadata channel are different things.**
  After signature verification, the current updater accepts *either*
  `development` or `stable` as a metadata channel. It does not provide separate
  channel feeds, opt-in channel selection or isolation between channels. Do not
  publish a development image as a normal GitHub release expecting the updater
  to reject it solely because its metadata says development.
- Updates and experimental dual-root recovery have further requirements and
  limitations in the [release guide](../RELEASE.md#maintainer-release-gates)
  and [OS update reference](../bypasser/README.md#optional-github-updates). Fixture signing
  keys and owner-signed VM boot tests are not production trust infrastructure.

## Before a stable channel is claimed

Agree and implement release/channel selection, promotion and downgrade rules;
review the behaviour of existing installations and signed metadata; test version
boundaries, channel transitions, failed or interrupted updates and rollback;
and establish an authorized production signing and distribution process. This
work remains open. Document any compatibility or migration decision before
changing update behaviour, and do not promote an image merely because CI passes.
