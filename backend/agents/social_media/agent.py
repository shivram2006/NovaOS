"""Social Media Content Factory agent plug-in (Part F4 & H2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.social_media.engine import (
    build_7day_calendar,
    get_brand_profile,
    render_posts,
)


class SocialMediaAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        brand_name = str(ctx.inputs.get("brand") or "CodeSarthi")
        brand = get_brand_profile(brand_name)
        topics = list(ctx.inputs.get("topics") or [])
        post_count = int(ctx.inputs.get("post_count", 2))
        out_dir_raw = ctx.inputs.get("output_dir")
        out_dir = Path(str(out_dir_raw)) if out_dir_raw else None
        return {
            "brand": brand,
            "topics": topics,
            "post_count": post_count,
            "output_dir": out_dir,
        }

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        calendar = build_7day_calendar(prepared["brand"], topics=prepared["topics"])
        rendered = render_posts(
            calendar,
            prepared["brand"],
            count=prepared["post_count"],
            output_dir=prepared["output_dir"],
        )
        return {
            "calendar": [c.model_dump() for c in calendar],
            "rendered_posts": [r.model_dump() for r in rendered],
        }

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errors: list[str] = []
        for post in output.get("rendered_posts") or []:
            if not post.get("qa_passed", False):
                errors.append(f"QA failed for '{post.get('title')}': {post.get('qa_errors')}")
        return (len(errors) == 0, errors)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        return (
            f"Built {len(output.get('calendar', []))}-day calendar and rendered "
            f"{len(output.get('rendered_posts', []))} HTML post/carousel template(s)."
        )


def build_agent(manifest: AgentManifest) -> SocialMediaAgent:
    return SocialMediaAgent(manifest)
