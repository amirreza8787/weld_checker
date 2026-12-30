# Weld Checker

Classical computer-vision weld inspection (PASS / FAIL / REVIEW).
Status: Stage 1 of 10. It does NOT inspect images yet.

## Install (Python 3.14)
    python -m venv .venv
    .venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
    pip install -r requirements.txt

## Run
    python main.py                # checks config and required files
    pytest                        # runs the tests

Put Stencil.jpg and WeldSample.jpg in assets/, Input.jpg in input/, points.json in the root.
