"""Turn point results into PASS / FAIL / REVIEW."""
from __future__ import annotations


def summarize(points: list) -> dict:
    def count(items):
        return {"total": len(items),
                **{s.lower(): sum(p.status == s for p in items)
                   for s in ("PRESENT", "MISSING", "REVIEW")}}

    return {"all": count(points),
            **{k: count([p for p in points if p.type == k]) for k in ("RCS", "WELD")}}


def decide(registration_ok: bool, points: list) -> str:
    """PASS only when alignment is valid and every inspected point is PRESENT."""
    if not registration_ok or not points:
        return "REVIEW"
    statuses = {p.status for p in points}
    if "MISSING" in statuses:
        return "FAIL"
    return "PASS" if statuses == {"PRESENT"} else "REVIEW"
