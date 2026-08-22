"""Phase 4 (not yet built): send a job description + base_resume to the Claude API
and get back tailored bullet/keyword suggestions.

Per the build order in job_app_automation_scope.md, this comes after sourcing,
filtering, and tracking are confirmed working end-to-end. Needs ANTHROPIC_API_KEY
set (see .env.example) once implemented.
"""
from __future__ import annotations

BASE_RESUME_PATH = "resumes/base_resume.pdf"


def tailor_resume(job_description: str, base_resume_text: str) -> str:
    raise NotImplementedError("Phase 4 — resume tailoring not yet implemented")
