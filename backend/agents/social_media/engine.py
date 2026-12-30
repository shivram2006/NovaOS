"""Deterministic 7-day content calendar, HTML template renderer, and QA checks (Part H2)."""

from __future__ import annotations

import html
import re
from pathlib import Path

from backend.agents.social_media.types import (
    DEFAULT_BRANDS,
    BrandProfile,
    CalendarDayItem,
    RenderedPost,
)
from backend.tools.files import SafeFileTool

_DEFAULT_TOPICS = [
    "Python debugging tips that save hours",
    "FastAPI project structure for clean APIs",
    "Git workflow mistakes beginners make",
    "SQL indexing basics explained simply",
    "How to write better technical proposals",
    "React state bugs and how to fix them",
    "Deploying a side project safely with backups",
]


def get_brand_profile(brand_name: str) -> BrandProfile:
    for key, prof in DEFAULT_BRANDS.items():
        if key.lower() == brand_name.strip().lower():
            return prof
    return BrandProfile(
        name=brand_name.strip() or "CodeSarthi",
        audience="Developers and builders",
        tone="Clear and practical",
        cta=f"Follow {brand_name.strip() or 'us'} for more.",
    )


def build_7day_calendar(
    brand: BrandProfile,
    *,
    topics: list[str] | None = None,
    preferred_hook_style: str = "question",
) -> list[CalendarDayItem]:
    """Generate a 7-day calendar mixing static posts and carousels."""
    topic_list = list(topics or [])
    for fallback in _DEFAULT_TOPICS:
        if len(topic_list) >= 7:
            break
        if fallback not in topic_list:
            topic_list.append(fallback)
    topic_list = topic_list[:7]

    tag_brand = re.sub(r"[^a-z0-9]", "", brand.name.lower())
    items: list[CalendarDayItem] = []
    for i, topic in enumerate(topic_list, start=1):
        fmt: str = "carousel" if i % 2 == 0 else "post"
        hook = (
            f"Still struggling with {topic.lower()}?"
            if preferred_hook_style == "question"
            else f"3 quick wins for {topic.lower()}"
        )
        slides = (
            [
                hook,
                f"Why it matters: {topic}",
                "Step 1: Keep it small, testable, and measurable.",
                f"Step 2: Apply this today. {brand.cta}",
            ]
            if fmt == "carousel"
            else [hook, topic, brand.cta]
        )
        caption = (
            f"{hook}\n\n"
            f"Today's focus for {brand.audience}: {topic}.\n"
            "Start with one practical change and verify it on your real project.\n\n"
            f"{brand.cta}"
        )
        hashtags = [f"#{tag_brand}", "#coding", "#developers", "#python", "#buildinpublic"]
        items.append(
            CalendarDayItem(
                day_index=i,
                brand=brand.name,
                format="carousel" if fmt == "carousel" else "post",
                topic=topic,
                hook=hook,
                caption=caption,
                cta=brand.cta,
                hashtags=hashtags,
                slides=slides,
                media_rights="original_code_template",
                script_note=f"Visual slide sequence ({len(slides)} frame(s)) using HTML template.",
            )
        )
    return items


def render_slide_html(
    *,
    brand: BrandProfile,
    slide_text: str,
    slide_num: int,
    total_slides: int,
    fmt: str,
) -> str:
    """Render post/carousel text strictly by HTML/CSS code (not image models)."""
    width = 1080
    height = 1350 if fmt == "carousel" else 1080
    pad = max(72, brand.safe_margin_px)
    escaped_text = html.escape(slide_text)
    escaped_brand = html.escape(brand.name)
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8" />'
        f"<title>{escaped_brand} Slide {slide_num}</title>"
        "<style>"
        f"body{{margin:0;width:{width}px;height:{height}px;background:{brand.background_color};"
        f"color:#f8fafc;font-family:Inter,system-ui,sans-serif;box-sizing:border-box;"
        f"padding:{pad}px;display:flex;flex-direction:column;justify-content:space-between;}}"
        f".brand{{color:{brand.accent_color};font-size:28px;font-weight:700;letter-spacing:0.02em;}}"
        ".main{font-size:58px;line-height:1.2;font-weight:700;}"
        f".footer{{display:flex;justify-content:space-between;font-size:24px;"
        f"color:#94a3b8;border-top:3px solid {brand.primary_color};padding-top:24px;}}"
        "</style></head><body>"
        f'<div class="brand">{escaped_brand}</div>'
        f'<div class="main">{escaped_text}</div>'
        f'<div class="footer"><span>{html.escape(brand.cta)}</span>'
        f"<span>{slide_num}/{total_slides}</span></div>"
        "</body></html>\n"
    )


def check_post_qa(
    item: CalendarDayItem,
    brand: BrandProfile,
    html_contents: list[str],
    seen_captions: set[str],
) -> list[str]:
    """Validate brand rules, safe margins, duplicates, CTA presence, and media rights."""
    errors: list[str] = []
    if brand.cta.lower() not in item.caption.lower():
        errors.append("Caption is missing brand CTA.")
    norm_cap = re.sub(r"\s+", " ", item.caption.strip().lower())
    if norm_cap in seen_captions:
        errors.append("Duplicate caption detected in content calendar.")
    if item.media_rights == "unknown":
        errors.append("Media rights are unknown; only original/licensed media allowed.")
    if not html_contents:
        errors.append("No rendered template content produced.")
    for idx, doc in enumerate(html_contents, start=1):
        match = re.search(r"padding:(\d+)px", doc)
        if not match or int(match.group(1)) < 36:
            errors.append(f"Slide {idx} fails safe-margin check (>=36px padding required).")
        if brand.name not in doc:
            errors.append(f"Slide {idx} is missing brand name '{brand.name}'.")
    return errors


def render_posts(
    calendar: list[CalendarDayItem],
    brand: BrandProfile,
    *,
    count: int = 2,
    output_dir: Path | None = None,
) -> list[RenderedPost]:
    """Render first `count` calendar items into safe HTML templates inside `storage/`."""
    safe_files = SafeFileTool(
        allowed_roots=[output_dir] if output_dir is not None else None
    )
    target_root = (
        output_dir.resolve()
        if output_dir is not None
        else (safe_files.allowed_roots[0] / "artifacts" / "social")
    )
    seen_captions: set[str] = set()
    rendered: list[RenderedPost] = []
    slug_brand = re.sub(r"[^a-z0-9]+", "_", brand.name.lower()).strip("_")

    for item in calendar[:count]:
        slides = item.slides or [item.hook, item.topic, item.cta]
        html_docs: list[str] = []
        paths: list[str] = []
        for s_idx, slide_text in enumerate(slides, start=1):
            doc = render_slide_html(
                brand=brand,
                slide_text=slide_text,
                slide_num=s_idx,
                total_slides=len(slides),
                fmt=item.format,
            )
            html_docs.append(doc)
            rel_or_abs = target_root / f"{slug_brand}_d{item.day_index}_s{s_idx}.html"
            saved = safe_files.write_text(rel_or_abs, doc)
            paths.append(str(saved))

        qa_errors = check_post_qa(item, brand, html_docs, seen_captions)
        seen_captions.add(re.sub(r"\s+", " ", item.caption.strip().lower()))
        rendered.append(
            RenderedPost(
                day_index=item.day_index,
                brand=brand.name,
                format=item.format,
                title=item.topic,
                caption=item.caption,
                hashtags=item.hashtags,
                html_paths=paths,
                render_mode="html_template",
                qa_passed=(len(qa_errors) == 0),
                qa_errors=qa_errors,
                media_rights=item.media_rights,
            )
        )
    return rendered
