"""Keyword extraction, honest skill-gap analysis, tailoring, fact validator & ATS exports (H4)."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from backend.agents.resume.types import MasterResume, TailoredResume
from backend.tools.files import SafeFileTool

KNOWN_TECH_KEYWORDS: tuple[str, ...] = (
    "python",
    "django",
    "fastapi",
    "flask",
    "react",
    "typescript",
    "javascript",
    "html",
    "css",
    "tailwind",
    "postgresql",
    "sqlite",
    "mysql",
    "redis",
    "docker",
    "kubernetes",
    "aws",
    "gcp",
    "azure",
    "git",
    "rest",
    "graphql",
    "sqlalchemy",
    "alembic",
    "pytest",
    "playwright",
    "langchain",
    "langgraph",
    "openai",
    "pytorch",
    "tensorflow",
    "nlp",
    "rust",
    "golang",
    "java",
    "seo",
    "ci/cd",
)

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")


def extract_jd_keywords(job_description: str) -> list[str]:
    """Extract normalized technical keywords from a job description."""
    lower = job_description.lower()
    found: list[str] = []
    for kw in KNOWN_TECH_KEYWORDS:
        if "/" in kw:
            if kw in lower:
                found.append(kw)
        elif re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lower):
            found.append(kw)
    return found


def _canonical_master_numbers(master: MasterResume) -> set[str]:
    chunks = [master.headline]
    for exp in master.experience:
        chunks.extend([exp.start_date, exp.end_date, *exp.bullets])
    for edu in master.education:
        chunks.append(edu.year)
    for proj in master.projects:
        chunks.append(proj.summary)
    return set(_NUMBER_RE.findall("\n".join(chunks)))


def validate_tailored_resume(
    tailored: TailoredResume,
    master: MasterResume,
) -> list[str]:
    """Strictly verify EVERY employer, title, date, skill, and number exists in `master`."""
    errors: list[str] = []

    master_skills = {s.strip().lower() for s in master.verified_skills}
    for exp in master.experience:
        master_skills.update(s.strip().lower() for s in exp.skills)
    for proj in master.projects:
        master_skills.update(s.strip().lower() for s in proj.tech)

    for skill in tailored.selected_skills:
        if skill.strip().lower() not in master_skills:
            errors.append(f"Unsupported skill not in master resume: '{skill}'.")

    master_exp_keys = {
        (
            e.employer.strip().lower(),
            e.title.strip().lower(),
            e.start_date.strip(),
            e.end_date.strip(),
        )
        for e in master.experience
    }
    master_bullets = {b.strip() for e in master.experience for b in e.bullets}
    for exp in tailored.experience:
        key = (
            exp.employer.strip().lower(),
            exp.title.strip().lower(),
            exp.start_date.strip(),
            exp.end_date.strip(),
        )
        if key not in master_exp_keys:
            errors.append(
                f"Unsupported experience entry not in master resume: "
                f"{exp.employer} | {exp.title} ({exp.start_date}-{exp.end_date})."
            )
        for bullet in exp.bullets:
            if bullet.strip() not in master_bullets:
                errors.append(f"Unsupported experience bullet not in master resume: '{bullet}'.")

    master_projects = {p.name.strip().lower() for p in master.projects}
    for proj in tailored.projects:
        if proj.name.strip().lower() not in master_projects:
            errors.append(f"Unsupported project not in master resume: '{proj.name}'.")

    master_edu = {
        (ed.institution.strip().lower(), ed.degree.strip().lower(), ed.year.strip())
        for ed in master.education
    }
    for ed in tailored.education:
        ed_key = (ed.institution.strip().lower(), ed.degree.strip().lower(), ed.year.strip())
        if ed_key not in master_edu:
            errors.append(
                f"Unsupported education entry not in master resume: "
                f"{ed.institution} | {ed.degree} ({ed.year})."
            )

    allowed_numbers = _canonical_master_numbers(master)
    tailored_text_parts = [
        *[b for e in tailored.experience for b in e.bullets],
        *[p.summary for p in tailored.projects],
    ]
    for num in _NUMBER_RE.findall("\n".join(tailored_text_parts)):
        if num not in allowed_numbers:
            errors.append(f"Unsupported numeric claim not found in master resume: '{num}'.")

    return errors


def tailor_resume(
    master: MasterResume,
    *,
    job_description: str,
    target_title: str,
    target_company: str,
) -> TailoredResume:
    """Tailor resume & cover letter strictly from verified master-profile items."""
    jd_keywords = extract_jd_keywords(job_description)
    master_skill_map = {s.lower(): s for s in master.verified_skills}
    for exp in master.experience:
        for s in exp.skills:
            master_skill_map.setdefault(s.lower(), s)
    for proj in master.projects:
        for s in proj.tech:
            master_skill_map.setdefault(s.lower(), s)

    matched = [master_skill_map[k] for k in jd_keywords if k in master_skill_map]
    missing = [k for k in jd_keywords if k not in master_skill_map]

    # Put matched skills first, then remaining verified skills (never invent missing ones!)
    selected_skills = list(dict.fromkeys([*matched, *master.verified_skills]))

    def _exp_score(text: str) -> int:
        lower = text.lower()
        return sum(1 for k in jd_keywords if k in lower)

    ranked_exp = sorted(
        master.experience,
        key=lambda e: _exp_score(" ".join([e.title, *e.skills, *e.bullets])),
        reverse=True,
    )
    ranked_proj = sorted(
        master.projects,
        key=lambda p: _exp_score(" ".join([p.name, p.summary, *p.tech])),
        reverse=True,
    )

    skills_str = ", ".join(matched[:6]) if matched else ", ".join(master.verified_skills[:5])
    gap_note = (
        f" I am transparent that I do not currently claim production experience in "
        f"{', '.join(missing[:3])}, and would ramp up directly from official docs."
        if missing
        else ""
    )
    cover_letter = (
        f"Dear {target_company} Hiring Team,\n\n"
        f"I am applying for the {target_title} role. My verified background aligns directly with "
        f"{skills_str} across the experience and projects listed in my attached resume."
        f"{gap_note}\n\n"
        f"Thank you for your consideration.\n{master.full_name}"
    )

    tailored = TailoredResume(
        target_title=target_title,
        target_company=target_company,
        full_name=master.full_name,
        email=master.email,
        phone=master.phone,
        location=master.location,
        headline=master.headline,
        matched_skills=matched,
        missing_skills=missing,
        selected_skills=selected_skills,
        experience=ranked_exp,
        education=list(master.education),
        projects=ranked_proj,
        cover_letter=cover_letter,
    )
    errors = validate_tailored_resume(tailored, master)
    tailored.validation_errors = errors
    tailored.valid = len(errors) == 0
    return tailored


def export_resume_documents(
    tailored: TailoredResume,
    *,
    output_dir: Path | None = None,
) -> dict[str, str]:
    """Export ATS-readable DOCX and PDF resume + cover letter inside safe storage root."""
    if not tailored.valid:
        raise ValueError(f"Refusing to export invalid resume: {tailored.validation_errors}")

    safe_files = SafeFileTool(allowed_roots=[output_dir] if output_dir is not None else None)
    root = (
        output_dir.resolve()
        if output_dir is not None
        else (safe_files.allowed_roots[0] / "artifacts" / "resumes")
    )
    root.mkdir(parents=True, exist_ok=True)
    raw_stem = f"{tailored.target_company}_{tailored.target_title}".lower()
    stem = re.sub(r"[^a-z0-9]+", "_", raw_stem).strip("_")

    docx_path = safe_files.resolve_safe(root / f"{stem}_resume.docx")
    doc = Document()
    doc.add_heading(tailored.full_name, level=1)
    doc.add_paragraph(f"{tailored.email} | {tailored.phone} | {tailored.location}")
    doc.add_paragraph(tailored.headline)
    doc.add_heading("Skills", level=2)
    doc.add_paragraph(", ".join(tailored.selected_skills))
    doc.add_heading("Experience", level=2)
    for exp in tailored.experience:
        doc.add_paragraph(f"{exp.title} — {exp.employer} ({exp.start_date} to {exp.end_date})")
        for bullet in exp.bullets:
            doc.add_paragraph(f"- {bullet}")
    doc.add_heading("Projects", level=2)
    for proj in tailored.projects:
        doc.add_paragraph(f"{proj.name}: {proj.summary}")
    doc.add_heading("Education", level=2)
    for edu in tailored.education:
        doc.add_paragraph(f"{edu.degree}, {edu.institution} ({edu.year})")
    doc.save(str(docx_path))

    pdf_path = safe_files.resolve_safe(root / f"{stem}_resume.pdf")
    pdf = canvas.Canvas(str(pdf_path), pagesize=A4)
    _, h = A4
    y = h - 48
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(40, y, tailored.full_name)
    y -= 18
    pdf.setFont("Helvetica", 9)
    pdf.drawString(40, y, f"{tailored.email} | {tailored.phone} | {tailored.location}")
    y -= 20
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(40, y, "Skills")
    y -= 14
    pdf.setFont("Helvetica", 9)
    pdf.drawString(40, y, ", ".join(tailored.selected_skills)[:105])
    y -= 20
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(40, y, "Experience")
    y -= 14
    pdf.setFont("Helvetica", 9)
    for exp in tailored.experience:
        if y < 60:
            pdf.showPage()
            y = h - 48
            pdf.setFont("Helvetica", 9)
        pdf.drawString(40, y, f"{exp.title} - {exp.employer} ({exp.start_date} to {exp.end_date})")
        y -= 13
        for b in exp.bullets:
            pdf.drawString(50, y, f"- {b[:95]}")
            y -= 12
    pdf.save()

    cover_path = safe_files.resolve_safe(root / f"{stem}_cover_letter.txt")
    cover_path.write_text(tailored.cover_letter, encoding="utf-8")

    return {"docx": str(docx_path), "pdf": str(pdf_path), "cover_letter": str(cover_path)}
