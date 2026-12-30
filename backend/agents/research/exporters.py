"""Multi-format exporter for Deep Research reports: PDF, DOCX, XLSX, CSV (Part H3)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

from docx import Document
from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from backend.agents.research.types import ResearchReport
from backend.tools.files import SafeFileTool


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "research"


def export_report(
    report: ResearchReport,
    *,
    output_dir: Path | None = None,
    formats: tuple[str, ...] = ("pdf", "docx", "xlsx", "csv"),
) -> dict[str, str]:
    """Export report into requested formats strictly inside allowed storage root."""
    safe_files = SafeFileTool(allowed_roots=[output_dir] if output_dir is not None else None)
    root = (
        output_dir.resolve()
        if output_dir is not None
        else (safe_files.allowed_roots[0] / "artifacts" / "research")
    )
    root.mkdir(parents=True, exist_ok=True)
    stem = _slug(report.topic)
    out: dict[str, str] = {}

    if "csv" in formats:
        p = safe_files.resolve_safe(root / f"{stem}.csv")
        with p.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["claim_id", "question", "statement", "confidence", "source_ids"])
            for c in report.claims:
                writer.writerow(
                    [c.claim_id, c.question, c.statement, c.confidence, ",".join(c.source_ids)]
                )
        out["csv"] = str(p)

    if "xlsx" in formats:
        p = safe_files.resolve_safe(root / f"{stem}.xlsx")
        wb = Workbook()
        ws_claims = wb.active
        assert ws_claims is not None
        ws_claims.title = "Claims"
        ws_claims.append(["claim_id", "question", "statement", "confidence", "source_ids"])
        for c in report.claims:
            ws_claims.append(
                [c.claim_id, c.question, c.statement, c.confidence, ",".join(c.source_ids)]
            )
        ws_src = wb.create_sheet("Sources")
        ws_src.append(["id", "title", "url", "source_type", "accessed_date"])
        for s in report.sources:
            ws_src.append([s.id, s.title, s.url, s.source_type, s.accessed_date])
        wb.save(str(p))
        out["xlsx"] = str(p)

    if "docx" in formats:
        p = safe_files.resolve_safe(root / f"{stem}.docx")
        doc = Document()
        doc.add_heading(f"Research Report: {report.topic}", level=1)
        doc.add_paragraph(report.summary)
        doc.add_paragraph(f"Overall confidence: {report.overall_confidence}")
        doc.add_heading("Claims", level=2)
        for c in report.claims:
            doc.add_paragraph(
                f"[{c.confidence}] {c.statement} (Sources: {', '.join(c.source_ids)})"
            )
        doc.add_heading("Sources", level=2)
        for s in report.sources:
            doc.add_paragraph(f"{s.id}: {s.title} [{s.source_type}] — {s.url} ({s.accessed_date})")
        if report.gaps:
            doc.add_heading("Gaps", level=2)
            for g in report.gaps:
                doc.add_paragraph(f"- {g}")
        doc.save(str(p))
        out["docx"] = str(p)

    if "pdf" in formats:
        p = safe_files.resolve_safe(root / f"{stem}.pdf")
        pdf = canvas.Canvas(str(p), pagesize=A4)
        _, height = A4
        y = height - 50
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(40, y, f"Research Report: {report.topic[:70]}")
        y -= 24
        pdf.setFont("Helvetica", 10)
        pdf.drawString(40, y, report.summary[:100])
        y -= 20
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(40, y, "Key Claims & Citations:")
        y -= 16
        pdf.setFont("Helvetica", 9)
        for c in report.claims:
            if y < 60:
                pdf.showPage()
                y = height - 50
                pdf.setFont("Helvetica", 9)
            line = f"- [{c.confidence}] {c.statement[:90]} ({','.join(c.source_ids)})"
            pdf.drawString(40, y, line)
            y -= 14
        pdf.save()
        out["pdf"] = str(p)

    return out
