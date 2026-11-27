"""Versioned system prompts.

Prompts are files under this package (``<family>/<version>.md``). A session records the
prompt version it started with and keeps using it, so changing a prompt never changes
the behaviour of an existing session retroactively.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent

CURRENT_DIAGNOSTIC_PROMPT = "diagnostic-v1"


@lru_cache
def load_prompt(version: str) -> str:
    family, _, number = version.rpartition("-")
    path = _DIR / family / f"{number}.md"
    if not family or not path.is_file():
        raise KeyError(f"Unknown prompt version {version!r}")
    return path.read_text(encoding="utf-8")


def available_prompt_versions() -> list[str]:
    return sorted(
        f"{p.parent.name}-{p.stem}" for p in _DIR.glob("*/*.md")
    )
