# Changelog

One section per version, newest first. Each version has a matching `vX.Y.Z` tag.

## 1.1.0 - 2027-01-01
### Added
- `start.sh` installs the bot, asks for the Discord token and starts it (#25).
- Tags belong to one server and are stored in SQLite. An old `tags.json` is imported on first start (#20).
- Only the author of a tag or a moderator can edit, rename or delete it (#20).
### Fixed
- A tag can no longer ping `@everyone`, a role or a member (#20).
### Changed
- The bot and its documentation are in English (#24).

## 1.0.1 - 2026-10-28
- Maintenance release.

## 1.0.0 - 2026-10-28
- First release.
