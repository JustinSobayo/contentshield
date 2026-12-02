from __future__ import annotations

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=4)
def load_compliance_system_template() -> str:
    path = Path(__file__).resolve().parent.parent / "prompts" / "compliance_system.txt"
    return path.read_text(encoding="utf-8")


def build_compliance_system_prompt(platform: str, policy_context: str) -> str:
    """Stable task prompt text (file-backed). Runtime KV reuse is a separate concern."""
    template = load_compliance_system_template()
    return template.format(platform=platform, policy_context=policy_context or "(none)")
