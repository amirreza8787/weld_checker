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

- Inspection: core/registration.py, weld_detector.py, result_engine.py, inspection_pipeline.py,
  utils/report_generator.py, CLI, gui/inspection_panel.py, gui/main_window.py (tabs)

## Detector
Per point: compare with the same patch of the healthy reference (0.7 similarity + 0.3 dark-area ratio).
WeldSample.jpg is not used. present >= 0.75, missing <= 0.35, else REVIEW. All thresholds are experimental.

- Detector also scores the point centre (min of full and centre similarity); blurry photos are REVIEW
- First run on the real floor-panel photo with digitally erased welds (2026-12-31): no false PASS;
  several erased welds scored 0.57-0.62 and were REVIEW, not MISSING. Real defective photos still needed.

## Remaining
Tune and validate on real photos (healthy and defective) · dashboard counts · settings screen

## Known issues
- Tested on synthetic images only. No accuracy claim can be made.
- A healthy weld that looks different from the reference weld may score low.

## Next step
User runs the real healthy and defective photos and sends the results for tuning.
