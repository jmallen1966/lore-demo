"""Source templates: starter mappings for common source systems, researched at build time and shipped with the
code under app/source_templates/<source>/<dataset>.yaml (architecture.md, "Mapping operations"). An instance's
mapping starts from its template and adds what the instance has of its own."""
from __future__ import annotations

from pathlib import Path

from . import Mapping, parse

ROOT = Path(__file__).resolve().parents[2] / "source_templates"


def available() -> list[tuple[str, str]]:
    """(source, dataset) of every template shipped."""
    return sorted((p.parent.name, p.stem) for p in ROOT.glob("*/*.yaml"))


def load_template(source: str, dataset: str) -> Mapping | None:
    path = ROOT / source / f"{dataset}.yaml"
    if not path.is_file() or (source, dataset) not in available():      # the listing bounds what a name can reach
        return None
    return parse(path.read_text())


def describe(source: str, dataset: str) -> str:
    """The template's own words: the first paragraph of the comment at the top of the file."""
    path = ROOT / source / f"{dataset}.yaml"
    if (source, dataset) not in available():
        return ""
    lines = []
    for line in path.read_text().splitlines():
        if not line.startswith("#"):
            break
        text = line.lstrip("#").strip()
        if not text:
            break
        lines.append(text)
    return " ".join(lines)
