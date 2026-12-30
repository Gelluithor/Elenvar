# Changelog

All notable changes to Elenvar are documented here. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Security
- The web interface uses React Router 7, which fixes CVE-2026-53666, CVE-2026-53669, CVE-2026-139997 and
  CVE-2026-139998 of version 6.

## [1.4.0] – 2026-12-22

### Added
- **Displays**: the live picture of chosen cameras on TVs with [CARACAL](https://gelluithor.dev/caracal/) 5.1 or CARACAL
  Fleet. Choose the cameras, copy one code and paste it there. The TV never gets the password of the NVR and does not
  have to reach it over the network; the access can be changed, turned off or deleted at any time, also in the middle of
  playing. Other players work too: the address of a camera with the token as the password (see the README).
- The webhook of alerts carries the severity (`level`), so [CARACAL](https://gelluithor.dev/caracal/) shows an outage on
  the screen in the right colour.

## [1.3.1] – 2026-12-21

### Changed
- English is the default language of the web interface, the API and notifications, also in a Czech browser. A language
  chosen before stays; Czech is one click away in the sidebar and on the sign-in screen, the language of e-mails and
  webhooks is under *Settings*.

## [1.3.0] – 2026-12-21

### Added
- *Separate sign-in for video* on a device: live view and recordings (RTSP) can use a different user name or password
  than the administration of the NVR (ISAPI). It is off by default, the password is stored encrypted like the main one
  and is never sent back to the browser.
- *Test video* says whether to check the separate video sign-in, or that one can be set.

### Security
- Updated dependencies with known vulnerabilities: Starlette 0.41 → 1.11 (several published advisories) with
  FastAPI 0.161, cryptography 50, React Router 6.30 and Vite 6.

## [1.2.0] – 2026-11-02

### Added
- Support for older NVR firmware whose RTSP sign-in go2rtc cannot complete (previews and downloads worked, but live
  view and playback reported a wrong user name or password). A new *Video connection* setting per device –
  *Automatic*, *Direct* or *Compatible* – reads such video through FFmpeg; *Automatic* detects it by itself.
- *Test video* in the device detail: checks the RTSP sign-in both ways, shows the sign-in methods the device offers
  and the video codec, and says what to change if video can't play.
- Rotating the camera picture by 90, 180 or 270 degrees for live view, recordings and previews. Operators can rotate
  a camera straight from its live tile.
- Renaming cameras in Elenvar; the name on the NVR stays unchanged and can be restored with one click.
- The demo includes a third NVR that simulates older firmware.

### Changed
- A rejected video sign-in now explains how to fix it for older NVRs.

### Fixed
- In the English interface, video errors that retrying cannot fix (unsupported codec, rejected sign-in) are no
  longer retried over and over.
- The sign-in logo blinks without its eye jumping in browsers that handle SVG transforms differently.

## [1.1.1] – 2026-10-23

### Added
- Running behind an existing Traefik: `docker-compose.traefik.yml` and a step-by-step guide in the README.
- `ELENVAR_TRUSTED_PROXIES` setting that limits which reverse proxies are trusted to report the client IP address (used for sign-in rate limiting and the audit log).

### Changed
- Comments in `.env.example`, compose files and the Caddyfile, and the demo script output, are in English.

## [1.1.0] – 2026-10-23

### Added
- English language support across the whole interface, server error messages, monitoring events, device states and the audit log.
- Language switch in the sidebar and on the sign-in screen; the default language follows the browser.
- Notification language setting for e-mails and webhooks.
- Translation completeness checks for the frontend and backend (`tools/`).

### Changed
- The README is now entirely in English.
- Server logs are in English.
- Dates and times are formatted according to the selected language.

## [1.0.0] – 2026-10-22

Initial release.

### Live view
- Watch cameras from multiple NVRs at once in a 1, 4, 9 or 16 tile grid.
- Drag cameras into tiles, enlarge a tile, full-screen mode.
- Automatic quality selection: substream in the grid, main stream when enlarged.
- Optional H.265 to H.264 conversion for browsers without H.265 support.
- Automatic reconnection after an outage.

### Recordings
- Search recordings on the NVR and browse a day timeline that distinguishes continuous recording from events.
- Play from any point in time, skip ±30 s, pause.
- Download recording segments.

### Monitoring
- Periodic checks of NVR availability, camera status, disks (HDD/NAS) and clock drift.
- Mark which cameras are monitored; events and notifications on outages and recoveries.
- False-alarm protection (number of failures before notifying).
- Notifications by e-mail (SMTP) and webhook.
- Polling pauses when the NVR password is wrong, so the NVR account does not get locked.

### Device management
- Add Hikvision NVRs, DVRs and standalone IP cameras over ISAPI, with a connection test.
- Change camera stream parameters (codec, resolution, frame rate, bitrate, GOP) within the camera's capabilities.
- Restart devices remotely; overview of disks, firmware and device time.

### Security
- Mandatory two-factor authentication (TOTP) with 10 one-time recovery codes.
- Argon2id password hashing, server-side sessions, CSRF protection and origin checks.
- Sign-in rate limiting and temporary account lockout.
- Viewer, operator and administrator roles.
- Encrypted NVR and SMTP passwords that are never sent to the browser.
- Audit log of sign-ins, settings changes, playback and downloads.
- HTTPS via Caddy, strict security headers, containers with restricted privileges.

### Updates
- Watches GitHub for new releases and announces new versions.
- Installs updates directly from the web interface (updater service, confirmed with a password).

### Interface
- Light and dark theme; the "Watchful eye" logo in Night (dark theme) and Graphite (light theme) variants.
- Responsive layout for phones and tablets.

### Development
- Hikvision NVR simulator (ISAPI with digest authentication, RTSP with a camera-like picture and on-screen display).
- Demo with two NVRs and sample data (`dev/demo.sh`).

[1.2.0]: https://github.com/Gelluithor/Elenvar/releases/tag/v1.2.0
[1.1.1]: https://github.com/Gelluithor/Elenvar/releases/tag/v1.1.1
[1.1.0]: https://github.com/Gelluithor/Elenvar/releases/tag/v1.1.0
[1.0.0]: https://github.com/Gelluithor/Elenvar/releases/tag/v1.0.0
