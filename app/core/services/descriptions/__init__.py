"""The words a model reads about a tool: one file per model-facing tool, named by the tool, holding the owner's
agreed text as it is (docs/prompt-checklist.md), read into the operation's description at import. A panel-only
tool has no file here: no model reads its description, so it carries one line of contract in code."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent


def available() -> list[str]:
    """The tools with a description file, by name."""
    return sorted(p.stem for p in ROOT.glob("*.md"))


def description(tool: str) -> str:
    """The tool's description, the file's text without its final newline."""
    return (ROOT / f"{tool}.md").read_text().rstrip("\n")
