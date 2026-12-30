"""Code-rendered scene PNG frames for Media Studio reels (Part H2 & Phase 14).

Uses Pillow + system fonts so text is ALWAYS rendered by code (never image models),
respecting safe margins for 9:16, 1:1, and 16:9 exports.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from backend.media.types import FORMAT_DIMENSIONS, ReelFormat, ReelRequest, SceneSpec


def _load_font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf"]
        if bold
        else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _hex_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        return (15, 23, 42)
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def render_scene_frame(
    req: ReelRequest,
    scene: SceneSpec,
    *,
    total_scenes: int,
    output_png: Path,
) -> Path:
    """Render one crisp branded scene PNG at the exact target resolution."""
    width, height = FORMAT_DIMENSIONS[req.format]
    bg = _hex_rgb(req.primary_color)
    accent = _hex_rgb(req.accent_color)
    fg = _hex_rgb(req.text_color)
    subtle = (148, 163, 184)

    img = Image.new("RGB", (width, height), color=bg)
    draw = ImageDraw.Draw(img)

    # Safe margins (larger vertical inset for 9:16 Reels UI overlays)
    pad_x = int(width * 0.08)
    pad_top = int(height * (0.12 if req.format == "9:16" else 0.09))
    pad_bottom = int(height * (0.16 if req.format == "9:16" else 0.10))

    # Accent vertical rail & subtle header card band
    draw.rectangle([0, 0, width, int(height * 0.012)], fill=accent)
    draw.rectangle([pad_x, pad_top, width - pad_x, pad_top + 6], fill=accent)

    # Progress bar near bottom safe margin
    bar_y = height - pad_bottom
    bar_w = width - 2 * pad_x
    draw.rectangle([pad_x, bar_y, pad_x + bar_w, bar_y + 10], fill=(30, 41, 59))
    fill_w = int(bar_w * (scene.index / max(1, total_scenes)))
    draw.rectangle([pad_x, bar_y, pad_x + fill_w, bar_y + 10], fill=accent)

    scale = min(width, height) / 1080.0
    font_brand = _load_font(int(34 * scale), bold=True)
    font_badge = _load_font(int(28 * scale), bold=True)
    font_title = _load_font(int((64 if req.format != "16:9" else 56) * scale), bold=True)
    font_body = _load_font(int(38 * scale), bold=False)
    font_footer = _load_font(int(26 * scale), bold=False)

    # Brand + scene pill
    y = pad_top + 36
    draw.text((pad_x, y), req.brand.upper(), font=font_brand, fill=accent)
    badge = f"{scene.label}  •  {scene.index}/{total_scenes}"
    draw.text((pad_x, y + int(48 * scale)), badge, font=font_badge, fill=subtle)
    y += int(130 * scale)

    # Headline
    wrap_chars = 18 if req.format == "9:16" else (24 if req.format == "1:1" else 34)
    for line in textwrap.wrap(scene.headline, width=wrap_chars):
        draw.text((pad_x, y), line, font=font_title, fill=fg)
        y += int(78 * scale)

    y += int(42 * scale)

    # Bullets or CTA highlight card
    if scene.is_cta:
        card_h = int(260 * scale)
        draw.rounded_rectangle(
            [pad_x, y, width - pad_x, y + card_h],
            radius=24,
            fill=(30, 41, 59),
            outline=accent,
            width=4,
        )
        cy = y + int(42 * scale)
        cta_wrap = 26 if req.format != "16:9" else 42
        for line in textwrap.wrap(req.cta, width=cta_wrap):
            draw.text((pad_x + 36, cy), line, font=font_body, fill=fg)
            cy += int(52 * scale)
    else:
        body_wrap = 28 if req.format == "9:16" else (34 if req.format == "1:1" else 50)
        for bullet in scene.bullets:
            draw.ellipse(
                [pad_x, y + int(14 * scale), pad_x + int(16 * scale), y + int(30 * scale)],
                fill=accent,
            )
            for line in textwrap.wrap(bullet, width=body_wrap):
                draw.text((pad_x + int(34 * scale), y), line, font=font_body, fill=fg)
                y += int(50 * scale)
            y += int(24 * scale)

    # Footer watermark inside safe zone
    draw.text(
        (pad_x, bar_y - int(48 * scale)),
        f"{req.brand}  |  {req.format}",
        font=font_footer,
        fill=subtle,
    )

    output_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_png, format="PNG")
    return output_png


def build_default_scenes(req: ReelRequest) -> list[SceneSpec]:
    """Create 5 balanced scenes summing to exact `req.target_duration_sec`."""
    total = req.target_duration_sec
    durations = [
        round(total * 0.16, 2),
        round(total * 0.22, 2),
        round(total * 0.22, 2),
        round(total * 0.22, 2),
    ]
    durations.append(round(total - sum(durations), 2))
    topic = req.topic.strip()
    return [
        SceneSpec(
            index=1,
            label="HOOK",
            headline=topic,
            narration=f"Here is a practical breakdown of {topic} in 45 seconds.",
            bullets=["No paid fluff", "Free local-first workflow", "Ready to apply today"],
            duration_sec=durations[0],
        ),
        SceneSpec(
            index=2,
            label="STEP 1",
            headline="Start With Clear Inputs",
            narration=(
                "Step one: define your goal, target audience, and constraints before writing code."
            ),
            bullets=[
                "Pick one concrete goal",
                "Filter noise with plain code",
                "Keep reusable templates",
            ],
            duration_sec=durations[1],
        ),
        SceneSpec(
            index=3,
            label="STEP 2",
            headline="Checkpoint Every Stage",
            narration=(
                "Step two: save checkpoints at every stage so failures never redo finished work."
            ),
            bullets=["Script and scenes saved", "Voiceover cached on disk", "Fast safe recovery"],
            duration_sec=durations[2],
        ),
        SceneSpec(
            index=4,
            label="STEP 3",
            headline="Verify Before Publishing",
            narration=(
                "Step three: inspect duration, resolution, loudness, silence, "
                "and subtitles automatically."
            ),
            bullets=["Exact aspect ratio check", "Loudness and sync QA", "Subtitle match verified"],
            duration_sec=durations[3],
        ),
        SceneSpec(
            index=5,
            label="CTA",
            headline="Ready To Build?",
            narration=req.cta,
            bullets=[],
            duration_sec=durations[4],
            is_cta=True,
        ),
    ]


def ensure_format_dimensions(fmt: ReelFormat) -> tuple[int, int]:
    return FORMAT_DIMENSIONS[fmt]
