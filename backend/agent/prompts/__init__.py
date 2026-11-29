"""Versioned system prompt loader for PeerQuest Reply agent modules."""

from functools import lru_cache
from pathlib import Path
import re

PROMPTS_DIR = Path(__file__).resolve().parent
_VALID_PROMPT_RE = re.compile(r"^[a-z0-9_]+$")


@lru_cache(maxsize=16)
def load_prompt(name: str) -> str:
    """Load a versioned Markdown prompt template from backend/agent/prompts/."""
    clean = name.strip()
    if not _VALID_PROMPT_RE.fullmatch(clean):
        raise ValueError(f"Invalid prompt name '{name}'.")
    path = PROMPTS_DIR / f"{clean}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template '{clean}.md' not found.")
    return path.read_text(encoding="utf-8").strip()


def list_prompt_files() -> list[str]:
    """Return relative repository paths of versioned prompt files."""
    return [f"backend/agent/prompts/{path.name}" for path in sorted(PROMPTS_DIR.glob("*.md"))]
