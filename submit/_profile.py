"""Loads submit/applicant.yaml -- your personal info used to fill application forms."""
from __future__ import annotations

from pathlib import Path

import yaml

APPLICANT_PATH = Path(__file__).parent / "applicant.yaml"
PROJECT_ROOT = Path(__file__).parent.parent


def load_applicant() -> dict:
    with open(APPLICANT_PATH, encoding="utf-8") as f:
        profile = yaml.safe_load(f)
    profile["resume_abs_path"] = str(PROJECT_ROOT / profile["resume_path"])
    return profile
