"""The people who can sit an expert interview, each with their title: a list in the lake, `experts.json`, kept by hand
for now. A context engine, to be built later, will supply it instead; nothing that reads the list changes then.
The first time it is read and missing, it is written with made-up people for the demo."""
from __future__ import annotations

import json

from ..storage import lake

KEY = "experts.json"
DEMO = [
    {"name": "Priya Raman", "title": "Database on-call engineer"},
    {"name": "Marcus Lee", "title": "Payments support lead"},
    {"name": "Elena Ortiz", "title": "Payments platform owner"},
    {"name": "Sam Okafor", "title": "Payments business owner"},
]


def people() -> list[dict]:
    """Everyone on the list, as {name, title}."""
    body = lake.get(KEY)
    if body is None:
        lake.put(KEY, json.dumps({"experts": DEMO}, indent=1) + "\n")
        return list(DEMO)
    return json.loads(body).get("experts", [])
