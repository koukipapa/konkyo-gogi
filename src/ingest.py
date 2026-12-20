from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

from schemas.state import Theme


def parse_theme_md(path: Path) -> Theme:
    raw = path.read_text(encoding="utf-8")
    question = ""
    constraints: list[str] = []
    deadline = ""
    outline_lines: list[str] = []
    section = None
    for line in raw.splitlines():
        if line.startswith("## 問い"):
            section = "q"
            continue
        if line.startswith("## 制約"):
            section = "c"
            continue
        if line.startswith("## 期限"):
            section = "d"
            continue
        if line.startswith("## 骨子"):
            section = "o"
            continue
        if section == "q" and line.strip():
            question = line.strip()
        elif section == "c" and line.strip().startswith("-"):
            constraints.append(line.strip().lstrip("- ").strip())
        elif section == "d" and line.strip():
            deadline = line.strip()
        elif section == "o" and line.strip():
            outline_lines.append(line.strip())
    if not question:
        question = raw.strip().split("\n")[0][:200]
    return Theme(
        question=question,
        constraints=constraints,
        decision_deadline=deadline,
        outline="\n".join(outline_lines),
    )


def read_sources(sources_dir: Path) -> str:
    if not sources_dir.exists():
        return ""
    chunks: list[str] = []
    for path in sorted(sources_dir.iterdir()):
        if path.is_dir():
            continue
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            reader = PdfReader(str(path))
            for i, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                chunks.append(f"--- {path.name} p.{i} ---\n{text}")
        elif suffix in {".md", ".txt", ".csv"}:
            chunks.append(f"--- {path.name} ---\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(chunks)


def theme_to_md(theme: Theme) -> str:
    lines = [
        "## 問い",
        theme.question,
        "",
        "## 制約",
    ]
    for c in theme.constraints:
        lines.append(f"- {c}")
    lines.extend(["", "## 期限", theme.decision_deadline or "", "", "## 骨子"])
    if theme.outline:
        for line in theme.outline.splitlines():
            lines.append(line if line.strip().startswith("-") else f"- {line.strip()}")
    return "\n".join(lines).strip() + "\n"


def split_theme_inline(text: str) -> Theme:
    """Fallback when only outline text is provided."""
    return Theme(question=text[:120], constraints=[], decision_deadline="", outline=text)