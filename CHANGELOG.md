# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Licensing:** This project is distributed under the **GNU General Public License v3.0 or later**; see the `LICENSE` file in the repository root.
- **Documentation:** Refined how installation and iOS import guidance are described in the README.
- **Data layout:** Default user data is under a `QSR Schedules` folder in your user Documents (with an Inbox for `.eml` files) when not using a custom `DATABASE_PATH` in `.env`. A short operator `runbook` is in `docs/public/runbook.md` after you publish the docs tree.

### Changed

- **Default paths:** `DATABASE_PATH` and `LOG_DIR` in `.env` are optional; when omitted, the app uses the default app-root layout.

