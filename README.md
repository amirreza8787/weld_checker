# Weld Checker

Classical computer-vision weld inspection (PASS / FAIL / REVIEW).
Status: inspection works on synthetic tests; NOT yet validated on real parts.

## Install (Python 3.14)
    python -m venv .venv
    .venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
    pip install -r requirements.txt

## Run
    python main.py          # application
    python main.py inspect "<profile>" photo.jpg
    python main.py check    # check configuration and reference files
    python -m pytest        # tests

## Point editor
1. Healthy image: choose the clean, unmarked photo.
2. Auto from marked image (optional): reads red = RCS and blue = WELD marks.
   Or click to add points by hand; right-click deletes.
3. Save profile: stored under profiles/<part name>/ (not committed to Git).

## Profiles and shortcuts
The last used profile opens automatically. The left panel searches, renames, duplicates and deletes
(deleted profiles move to profiles/_trash). Drag a point to move it. Ctrl+Z/Y undo/redo, Ctrl+S save,
Ctrl+F search, Delete removes the selected point, F fits the image, 1 = RCS, 2 = WELD.

## Inspection
Inspect tab: choose the part, then Inspect photo (Ctrl+O) or drop a photo on the window.
Results are written to output/inspections/<id>/ (images, report.json, report.csv).
Point radius should cover the whole weld plus a small margin of surrounding metal.
