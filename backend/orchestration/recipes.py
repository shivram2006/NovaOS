"""YAML recipe loader and deterministic matcher (Part F1.2)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from backend.core.config import PROJECT_ROOT
from backend.orchestration.plan_validator import PlanTask

DEFAULT_RECIPES_DIR = PROJECT_ROOT / "recipes"


class RecipeSpec(BaseModel):
    id: str
    version: str = "1.0"
    description: str
    keywords_any: list[str] = Field(default_factory=list)
    match_all_groups: list[list[str]] = Field(default_factory=list)
    tasks: list[PlanTask] = Field(default_factory=list)


def load_recipes(recipes_dir: Path | None = None) -> list[RecipeSpec]:
    base = recipes_dir or DEFAULT_RECIPES_DIR
    recipes: list[RecipeSpec] = []
    if not base.is_dir():
        return recipes
    for path in sorted(base.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            recipes.append(RecipeSpec.model_validate(raw))
    return recipes


def _contains_term(text_lower: str, term: str) -> bool:
    t = term.lower().strip()
    if not t:
        return False
    # Use whitespace/punctuation boundaries for both ASCII and Devanagari so e.g.
    # "रील" does not falsely match inside "फ्रीलांस".
    if all(ord(ch) < 128 for ch in t):
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text_lower))
    return bool(re.search(rf"(?<!\S){re.escape(t)}(?!\S|[ा-्])", text_lower))


def match_recipe(
    instruction: str,
    recipes: list[RecipeSpec],
) -> tuple[RecipeSpec | None, float]:
    """Return `(recipe, confidence)` without invoking any model.

    Prefers multi-group (`match_all_groups`) combo recipes first, then a single
    uniquely matching keyword recipe.
    """
    text_lower = instruction.lower()

    # 1. Exact combo recipes (`match_all_groups`)
    for recipe in recipes:
        if recipe.match_all_groups and all(
            any(_contains_term(text_lower, kw) for kw in group)
            for group in recipe.match_all_groups
        ):
            return recipe, 0.95

    # 2. Single-recipe keyword match (only high confidence when unique)
    hits: list[tuple[RecipeSpec, int]] = []
    for recipe in recipes:
        if not recipe.keywords_any:
            continue
        score = sum(1 for kw in recipe.keywords_any if _contains_term(text_lower, kw))
        if score > 0:
            hits.append((recipe, score))

    if len(hits) == 1:
        return hits[0][0], min(0.92, 0.78 + 0.05 * hits[0][1])

    # Ambiguous / multi-domain -> let Chief of Staff compose or call planner
    return None, 0.0


def match_all_keyword_recipes(
    instruction: str,
    recipes: list[RecipeSpec],
) -> list[RecipeSpec]:
    """Return every single-domain recipe whose keywords appear in the instruction."""
    text_lower = instruction.lower()
    matched: list[RecipeSpec] = []
    for recipe in recipes:
        if recipe.match_all_groups or not recipe.keywords_any:
            continue
        if any(_contains_term(text_lower, kw) for kw in recipe.keywords_any):
            matched.append(recipe)
    return matched


def serialize_recipes_summary(recipes: list[RecipeSpec]) -> list[dict[str, Any]]:
    return [
        {
            "id": r.id,
            "version": r.version,
            "description": r.description,
            "task_count": len(r.tasks),
            "agents": sorted({t.agent for t in r.tasks}),
        }
        for r in recipes
    ]
