# qsr_ics — operator runbook

**Runbook version:** 0.1.0

This document is for people installing and running qsr_ics from source or a wheel. It avoids repository-internal paths: treat this file as a standalone handout you can copy next to a release zip.

## Install

- Use **Python 3.13+** and a virtual environment (for example: `python -m venv .venv`, then activate it).
- Install the package: `pip install .` (or `pip install qsr_ics` if you are using a published wheel).
- Copy `.env.example` to `.env` and set at least `TIMEZONE` (IANA name, e.g. `America/Los_Angeles`).

`DATABASE_PATH` and `LOG_DIR` are **optional**. If you omit them, the first run will place data under a **QSR Schedules** folder in your user **Documents** directory (and offer to change that path). If you set `DATABASE_PATH` or `LOG_DIR` in `.env`, those values are used and first-run is skipped (useful for development or fixed automation).

## First run

The first time you start without a configured database path, the program asks to use the default data folder or a custom one, then creates the usual subfolders: **data** (SQLite database), **export** (default ICS output root), **logs**, and **Inbox** (drop **`.eml`** files for passive scanning from the main menu). Preferences (including the chosen app root) are stored in a small JSON file under your home directory (`.qsr_ics` on Unix-like systems, or the equivalent on Windows), not in the project repository.

## Where data lives

- **Database:** by default, `<app_root>/data/qsr_ics.db` unless `DATABASE_PATH` in `.env` points elsewhere.
- **Logs:** by default, `<app_root>/logs` unless `LOG_DIR` is set in `.env`.
- **Export directory:** the first successful export may prompt for a folder; a confirmed path is remembered in a state file next to the database. Default first export folder is under `<app_root>/export` when you have not set a saved path.
- **Inbox:** default relative path is `Inbox` under the app root; the flagless menu can run **Scan Inbox** to ingest direct-child **`.eml`** files. Files whose raw contents were already ingested (SHA-256 of file bytes) are skipped. After a successful import, you may be asked whether to delete the file from disk; the safe default is to keep the file.

## Day-to-day use

- **Flagless** (`python -m qsr_ics`): management menu (locations, employees, view schedule, export), plus **Settings** and **Scan Inbox** when not in developer mode (`DATABASE_PATH` unset in `.env` for default layout).
- **Direct ingest** (`python -m qsr_ics --eml path …`): same pipeline as the Inbox scan, without using the Inbox.

## Uninstall and removal

- Uninstalling the Python package or deleting a clone of the source tree does **not** automatically remove the app root under Documents or the `.qsr_ics` config file. Remove those directories manually if you no longer need your schedules or exports.
- If you pointed the app root at a folder inside a repository or venv, uninstall or `git clean` may leave user data behind; use **Settings** relocation options or move/delete folders by hand as needed.

## Security notes

- Only load **`.eml`** from sources you trust. The tool reads files from disk; use normal caution with attachments from unknown senders.
- Avoid committing `.env` or your database to source control; keep backups in a private location if you need them.
