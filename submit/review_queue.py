"""Phase 5 (not yet built): default-safe submission mode.

Playwright fills out each application form but stops short of clicking submit,
leaving a visible browser window open for manual review. Only after several
runs are manually verified should `application_behavior.mode` in settings.yaml
be flipped to "auto" (Phase 6), which submits directly via the platform-specific
form-fill scripts (greenhouse_form.py / lever_form.py / ashby_form.py, also TBD).
"""
from __future__ import annotations


def review_and_fill(posting: dict, tailored_resume_path: str) -> None:
    raise NotImplementedError("Phase 5 — form-fill/review queue not yet implemented")
