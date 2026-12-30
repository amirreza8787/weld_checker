# Project state (updated 2026-12-30)

## Architecture
core/ = inspection engine (no GUI imports) · gui/ = PySide6 · utils/ = config, logging, reports
config.json defaults and validation: utils/config_manager.py

## Completed
- Stage 1: structure, config, logger, entry point, config tests

## Remaining
2 input/preprocessing · 3 registration · 4 points/ROI · 5 detector · 6 result engine
7 reports · 8 GUI · 9 integration/tests · 10 docs

## Decisions
- Two thresholds (present/missing) replace the spec's single min_confidence, so a middle REVIEW band exists.
- Unknown config keys are errors (catches typos).
- points.json schema is NOT assumed; point_manager waits for the real file.

## Blocked on user files (never received)
Stencil.jpg, WeldSample.jpg, Input.jpg, points.json, old main.py
Keep the old main.py and points.json: do not overwrite them.

## Known issues
- Tested on Python 3.13 only, not 3.14.
- No detection accuracy has been validated. Positive and negative production images are needed.

## Next step
Stage 2: core/image_loader.py + core/preprocessing.py (does not need the user files).
