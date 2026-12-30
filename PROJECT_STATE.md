# Project state (updated 2026-12-30)

## Architecture
core/ = inspection engine (no GUI imports) · gui/ = PySide6 · utils/ = config, logging, reports
config.json defaults and validation: utils/config_manager.py

## Completed
- Stage 1: structure, config, logger, entry point, config tests

- Point editor with auto and manual modes (branch feature/point-editor); parts of stages 2, 4, 8
- Image choice happens in the app; profiles/<name>/ holds reference image + profile.json

- Profile manager panel, points table, drag/undo/shortcuts, auto-open last profile
- User ran the editor and created the first profile (2026-12-31). Expected use: one profile ~100 times a day,
  so the inspection screen must be: last profile open, pick photo, result.

## Remaining
preprocessing · inspection registration · ROI · detector · result engine · reports · rest of GUI · docs

## Known issues
- Auto mode is tested on synthetic images only; needs the real marked + clean photos.
- No detection accuracy has been validated.

## Next step
Registration of an inspected image against a profile reference (core/registration.py).
