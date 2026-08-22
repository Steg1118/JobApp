"""Phase 4: have Claude edit the resume's LaTeX source per job posting, then
compile a real tailored PDF via pdflatex.

Works from resumes/base_resume.tex (not the PDF) so Claude edits actual source
text instead of re-deriving structure from a rendered document. The compiled
PDF is what actually gets attached to an application.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import anthropic

BASE_RESUME_TEX_PATH = Path(__file__).parent.parent / "resumes" / "base_resume.tex"
ENV_PATH = Path(__file__).parent.parent / ".env"
MODEL = "claude-opus-5"

# Fallback if pdflatex isn't on this process's PATH -- Windows doesn't propagate
# PATH changes to already-running processes (only new ones started after the
# change), which bites long-lived processes like a Streamlit server started
# before a PATH update.
_MIKTEX_FALLBACK = Path.home() / "AppData/Local/Programs/MiKTeX/miktex/bin/x64/pdflatex.exe"


def _pdflatex_path() -> str:
    found = shutil.which("pdflatex")
    if found:
        return found
    if _MIKTEX_FALLBACK.exists():
        return str(_MIKTEX_FALLBACK)
    raise RuntimeError(
        "pdflatex not found on PATH or at the expected MiKTeX install location. "
        "Install a LaTeX distribution (e.g. MiKTeX) or add it to PATH."
    )

SYSTEM_PROMPT = """You tailor a candidate's LaTeX resume to a specific job posting.

You will receive the candidate's full resume as LaTeX source, plus a job title, company, and job description.

Rules:
- Do NOT fabricate accomplishments, metrics, technologies, or experience not already present in the source.
- You may reorder, reword, or lightly compress existing bullets to surface JD-relevant keywords and phrasing already true of the candidate's real experience.
- You may reorder which PROJECTS entry appears first if another is more relevant to this JD, but do not delete any section or entry.
- Preserve all LaTeX syntax, commands, and structure exactly -- only change the text content inside bullets/entries you're editing. The output must compile with pdflatex without modification.
- Do not add, remove, or change any \\usepackage line, \\newcommand, or other preamble content.

Output in exactly this format, nothing else -- no markdown fences, no extra commentary:

-----TEX-----
<the complete, edited .tex file content, ready to compile as-is, starting from \\documentclass and ending at \\end{document}>
-----NOTES-----
<2-5 bullet points: what you changed and why, plus any JD requirements the resume doesn't cover at all>
-----END-----"""


def _load_env() -> None:
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def _parse_response(text: str) -> tuple[str, str]:
    tex_match = re.search(r"-----TEX-----\s*(.*?)\s*-----NOTES-----", text, re.DOTALL)
    notes_match = re.search(r"-----NOTES-----\s*(.*?)\s*-----END-----", text, re.DOTALL)
    if not tex_match or not notes_match:
        raise ValueError(f"Could not parse tailored response -- unexpected format:\n{text[:500]}")
    return tex_match.group(1).strip(), notes_match.group(1).strip()


def tailor_resume(job_title: str, company: str, job_description: str) -> tuple[str, str]:
    """Returns (tailored_tex_source, change_notes) for one posting."""
    _load_env()
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise RuntimeError(
            "No Claude API credentials found. Set ANTHROPIC_API_KEY in .env "
            "(copy .env.example) -- get a key at https://console.anthropic.com/settings/keys"
        )

    base_tex = BASE_RESUME_TEX_PATH.read_text(encoding="utf-8")
    client = anthropic.Anthropic()

    response = client.messages.create(
        model=MODEL,
        max_tokens=8000,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Job title: {job_title}\nCompany: {company}\n\n"
                    f"Job description:\n{job_description}\n\n"
                    f"Resume LaTeX source:\n{base_tex}"
                ),
            }
        ],
    )

    text = "".join(block.text for block in response.content if block.type == "text")
    return _parse_response(text)


def compile_tex(tex_source: str, output_dir: Path, basename: str) -> Path:
    """Compiles tex_source to a PDF via pdflatex. Returns the PDF path.

    Raises RuntimeError with the compile log tail if it fails -- the .tex file
    is still written to disk either way, so a failed compile is still
    inspectable/fixable by hand.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    tex_path = output_dir / f"{basename}.tex"
    tex_path.write_text(tex_source, encoding="utf-8")

    result = subprocess.run(
        [
            _pdflatex_path(),
            "-interaction=nonstopmode",
            "-halt-on-error",
            f"-output-directory={output_dir}",
            str(tex_path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )

    pdf_path = output_dir / f"{basename}.pdf"
    if result.returncode != 0 or not pdf_path.exists():
        log_tail = "\n".join(result.stdout.splitlines()[-30:])
        raise RuntimeError(f"pdflatex failed for {tex_path}:\n{log_tail}")

    return pdf_path
