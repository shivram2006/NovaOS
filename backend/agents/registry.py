"""Auto-discovery registry for plug-in agents (Parts B2 & F4).

Adding a new agent folder with `manifest.yaml` under `backend/agents/` registers it
automatically without changing core engine code.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import yaml

from backend.agents.base import AgentManifest, AgentPlugin

AGENTS_ROOT = Path(__file__).resolve().parent


def discover_manifests(root: Path | None = None) -> dict[str, AgentManifest]:
    """Scan `backend/agents/*/manifest.yaml` and validate each manifest."""
    base = root or AGENTS_ROOT
    manifests: dict[str, AgentManifest] = {}
    for manifest_path in sorted(base.glob("*/manifest.yaml")):
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            continue
        manifest = AgentManifest.model_validate(raw)
        manifests[manifest.name] = manifest
    return manifests


def load_agent(name: str, root: Path | None = None) -> AgentPlugin:
    """Dynamically load `backend.agents.<folder>.agent:build_agent()` for a discovered agent."""
    base = root or AGENTS_ROOT
    for manifest_path in sorted(base.glob("*/manifest.yaml")):
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and raw.get("name") == name:
            folder = manifest_path.parent.name
            manifest = AgentManifest.model_validate(raw)
            module = importlib.import_module(f"backend.agents.{folder}.agent")
            plugin: AgentPlugin = module.build_agent(manifest)
            return plugin
    raise KeyError(f"Agent '{name}' not found in {base}")
