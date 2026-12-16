"""The lake file the tests run on: the demo's example, which the tests mirror, plus one flat inventory dataset of their
own. Built from text, never from the box's lake.toml."""
from pathlib import Path

from app.shared.lake import parse_lake

FLAT = '\n[hrsystem.people]\nkind = "inventory"\npath = "hrsystem/people"\npulls = false\n'
TEXT = (Path(__file__).resolve().parent.parent / "lake.toml.example").read_text() + FLAT
LAKE = parse_lake(TEXT, "tests")
