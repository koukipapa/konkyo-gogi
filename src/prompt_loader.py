from __future__ import annotations

from pathlib import Path

from src.config import PROMPTS_DIR


def load_prompt(name: str, **replacements: str) -> str:
    path = PROMPTS_DIR / name
    if not path.exists():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8")
    for key, value in replacements.items():
        text = text.replace("{" + key + "}", value)
    return text


def list_prompts() -> list[Path]:
    return sorted(PROMPTS_DIR.glob("*.md"))