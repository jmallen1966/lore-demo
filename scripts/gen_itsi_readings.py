"""Extract each demo incident's KPI readings from its telemetry, once, for the faux ITSI (DESIGN.md, "How the
demo's faux sources are made").

The demo's telemetry is free text in many formats, so a model reads it into readings: time, entity, KPI (from
the faux ITSI's KPI list) and value. Code checks every reading against the telemetry entry it came from. The
episode, its notable events and their severities are then built by code (engine/lore/collection/itsi.py).

    .venv/bin/python scripts/gen_itsi_readings.py INC-004     # these incidents (overwrites)
    .venv/bin/python scripts/gen_itsi_readings.py             # every incident without readings
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
from lore import llm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RECORDS = ROOT / "data" / "records" / "incidents"
OUT = ROOT / "data" / "faux"
KPIS = yaml.safe_load((OUT / "itsi_kpis.yaml").read_text())["kpis"]
MODEL = "claude-sonnet-5-5"

SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": {"readings": {"type": "array", "items": {
              "type": "object", "additionalProperties": False,
              "properties": {"entry": {"type": "integer"}, "kpi": {"type": "string", "enum": list(KPIS)},
                             "value": {"type": "number"}, "target": {"type": "string"}},
              "required": ["entry", "kpi", "value", "target"]}}},
          "required": ["readings"]}

TASK = """Below are numbered telemetry entries from monitoring. For each entry, list every reading it states
for one of these KPIs, as a number in the KPI's unit:
{kpis}
Rules: one reading per KPI per entry; only values the entry states (a range "2-3 ms" is its upper value; "flat"
or "normal" with no number is no reading); a percentage of max connections on a database is
db_connections_pct; a count of connections a service holds to a database is client_db_connections, with
target the database it names ("" if none). target is "" for every other KPI. Skip entries with no such reading.

THE ENTRIES:
{entries}"""


def readings(incident_id: str) -> dict:
    tel = json.loads((RECORDS / incident_id / "telemetry.json").read_text())
    entries = [(entity, e) for entity, es in tel.items() for e in es if e.get("kind") == "metric"]
    listing = "\n".join(f"{n}. [{entity}] {e['text']}" for n, (entity, e) in enumerate(entries, start=1))
    kpis = "\n".join(f"- {k}: {v['title']} ({v['unit'] or 'count'})" for k, v in KPIS.items())
    out = llm.json_call("You read monitoring telemetry into structured readings. Never invent a value.",
                        TASK.format(kpis=kpis, entries=listing), SCHEMA, max_tokens=32000, effort="medium",
                        model=MODEL, stream=True)
    kept, problems = [], []
    for r in out["readings"]:
        if not 1 <= r["entry"] <= len(entries):
            problems.append(f"no entry {r['entry']}")
            continue
        entity, e = entries[r["entry"] - 1]
        nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", e["text"])]
        # A value the entry states, a percentage of two numbers it states ("920 of 1000"), or a per-minute
        # rate it states, per second.
        allowed = nums + [100 * a / b for a in nums for b in nums if b and a < b] + [n / 60 for n in nums]
        if not any(abs(n - r["value"]) <= 0.051 * max(1.0, abs(n) / 100) for n in allowed):
            problems.append(f"entry {r['entry']}: {r['value']} is not in \"{e['text']}\"")
            continue
        kept.append({"at": e["at"], "entity": entity, "kpi": r["kpi"], "value": r["value"],
                     "target": r["target"], "text": e["text"]})
    return {"incident": incident_id, "model": MODEL, "readings": sorted(kept, key=lambda r: r["at"]),
            "problems": problems}


def main(ids: list[str]) -> None:
    todo = ids or sorted(p.name for p in RECORDS.iterdir() if p.is_dir() and not (OUT / f"{p.name}.itsi.json").exists())
    for inc in todo:
        r = readings(inc)
        (OUT / f"{inc}.itsi.json").write_text(json.dumps(r, indent=1) + "\n")
        print(f"{inc}: {len(r['readings'])} readings, problems {r['problems']}")


if __name__ == "__main__":
    main(sys.argv[1:])
