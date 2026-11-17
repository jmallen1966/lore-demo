"""Ingest (DESIGN.md, "Ingest: replaying flows into the lake").

Records move through zones in the lake, one stage at a time, from the ingest panel:
  1. Pull: compare the source's tickets opened in a date range with landing, and bring across the new ones and
     those updated in the source since (later sys_updated_on), copied as they are, keyed by ticket number.
  2. Vectorize: each landing ticket gets a trigger statement (a model, from the opening fields only) and
     its vector (all-MiniLM-L6-v2), and moves to the vector zone.
  3. Incident types (not built yet).
"""
from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import config, embed, llm
from .sources import lake, servicenow

LANDING = "servicenow/landing/"
VECTOR = "servicenow/vector/"
SOURCES = {"servicenow": {"label": "ServiceNow", "list": servicenow.list_incidents}}


def source_range(source: str = "servicenow") -> dict:
    """The earliest and latest opened dates the source holds, to start the date pickers."""
    recs = SOURCES[source]["list"]("0000-01-01", "9999-12-31")
    dates = [r["opened_at"][:10] for r in recs]
    return {"from": min(dates) if dates else "", "to": max(dates) if dates else "", "tickets": len(recs)}


def _compare(source: str, opened_from: str) -> list[tuple[dict, str]]:
    """The source's tickets opened since the date, each with its status against landing: new, updated (later
    sys_updated_on in the source than the landed copy) or unchanged."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source}")
    if not opened_from:
        raise ValueError("choose a from date")
    out = []
    for rec in SOURCES[source]["list"](opened_from, "9999-12-31"):
        have = lake.get(f"{LANDING}{rec['number']}.json")
        if have is None:
            status = "new"
        elif (rec.get("sys_updated_on") or "") > (json.loads(have).get("sys_updated_on") or ""):
            status = "updated"
        else:
            status = "unchanged"
        out.append((rec, status))
    return out


def find(source: str, opened_from: str) -> list[dict]:
    """What a pull from that date would bring: each ticket with its status. Nothing is copied."""
    return [{"number": r["number"], "opened_at": r["opened_at"], "short_description": r.get("short_description"),
             "cmdb_ci": r.get("cmdb_ci"), "priority": r.get("priority"), "status": st}
            for r, st in _compare(source, opened_from)]


def pull(source: str, opened_from: str, numbers: list[str] | None = None) -> dict:
    """Copy, as they are, the selected new or updated tickets opened since the date (all of them if no selection
    is given). Unchanged tickets are never copied."""
    chosen = set(numbers) if numbers is not None else None
    new, updated, unchanged, skipped = [], [], [], []
    for rec, status in _compare(source, opened_from):
        if status == "unchanged":
            unchanged.append(rec["number"])
            continue
        if chosen is not None and rec["number"] not in chosen:
            skipped.append(rec["number"])
            continue
        lake.put(f"{LANDING}{rec['number']}.json", json.dumps(rec, indent=1) + "\n")
        (new if status == "new" else updated).append(rec["number"])
    return {"source": source, "from": opened_from, "new": new, "updated": updated, "unchanged": unchanged,
            "not_selected": skipped, "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def tickets() -> list[dict]:
    """Every ticket ingest holds, with the zones it is in (landing, vector)."""
    zones = {"landing": LANDING, "vector": VECTOR}
    found: dict[str, dict] = {}
    for zone, prefix in zones.items():
        for key in lake.keys(prefix):
            if not key.endswith(".json"):
                continue
            number = key[len(prefix):-5]
            row = found.setdefault(number, {"number": number, "zones": []})
            row["zones"].append(zone)
            if zone == "vector":
                row["statement"] = json.loads(lake.get(key) or "{}").get("trigger", {}).get("statement")
            if zone == "landing" or "short_description" not in row:
                rec = json.loads(lake.get(key) or "{}")
                row.update({k: rec.get(k) for k in ("opened_at", "short_description", "cmdb_ci", "priority", "state")})
                row["landing_key"] = f"{LANDING}{number}.json"
    return sorted(found.values(), key=lambda r: r.get("opened_at") or "")


# ------------------------------------------------------------------ 2. vectorize

OPENING_FIELDS = ("short_description", "description", "cmdb_ci", "category", "priority")
PROMPT = Path(__file__).resolve().parent / "prompts" / "ingest" / "trigger.md"
SIGNALS = yaml.safe_load((config.SEED_DIR / "team.yaml").read_text())["signals"]
TRIGGER_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"fired": {"type": "string"}, "observed": {"type": "string"}, "asset_kind": {"type": "string"},
                   "signals": {"type": "array", "items": {"type": "string", "enum": SIGNALS}},
                   "early_symptoms": {"type": "string"}},
    "required": ["fired", "observed", "asset_kind", "signals", "early_symptoms"],
}


def trigger_model() -> str:
    return config.env("LORE_TRIGGER_MODEL", "claude-haiku-5-5")


def prompt() -> str:
    return PROMPT.read_text().replace("{signals}", ", ".join(SIGNALS))


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


def statement(t: dict) -> str:
    """The trigger statement, assembled by code from the model's fields, always in the same order and form."""
    parts = [f"Fired: {t['fired'].rstrip('.')}.", f"Asset: {t['asset_kind'].rstrip('.')}."]
    if t["signals"]:
        parts.append(f"Signals: {', '.join(t['signals'])}.")
    if t["observed"]:
        parts.append(f"Observed: {t['observed'].rstrip('.')}.")
    if t["early_symptoms"]:
        parts.append(f"Early symptoms: {t['early_symptoms'].rstrip('.')}.")
    return " ".join(parts)


def masked(opening: dict) -> dict:
    """The opening fields with the names the ticket itself gives (its CI, and the service and monitor the episode
    names) replaced by placeholders, so the statement describes kinds, never names."""
    names = {}
    if opening.get("cmdb_ci"):
        names[opening["cmdb_ci"]] = "[the CI]"
    for line in (opening.get("description") or "").splitlines():
        for label, ph in (("Service:", "[the service]"), ("Source:", "[the monitor]")):
            if line.startswith(label) and line[len(label):].strip():
                names.setdefault(line[len(label):].strip(), ph)
    out = {}
    for k, v in opening.items():
        if isinstance(v, str):
            for name in sorted(names, key=len, reverse=True):
                v = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", names[name], v)
        out[k] = v
    return out


def _trigger(opening: dict) -> dict:
    """The model's fields for one ticket; replies are cached on their input, so re-running costs nothing."""
    task = prompt() + "\n\nTHE TICKET'S OPENING FIELDS:\n" + json.dumps(masked(opening), indent=1)
    key = llm.stable_hash({"v": 1, "model": trigger_model(), "task": task})
    hit = llm.cache_get("ingest", key)
    if hit:
        return hit
    out = llm.json_call("You describe how incidents started, for similarity search.", task, TRIGGER_SCHEMA,
                        max_tokens=32000, effort="medium", model=trigger_model(), stream=True)
    llm.cache_put("ingest", key, out)
    return out


def vectorize(progress=None) -> dict:
    """Every landing ticket whose opening fields (or the prompt, or the models) changed since it was vectorized
    gets a trigger statement and its vector, and is written to the vector zone."""
    keys = [k for k in lake.keys(LANDING) if k.endswith(".json")]
    todo, unchanged = [], []
    for k in keys:
        rec = json.loads(lake.get(k) or "{}")
        opening = {f: rec.get(f) for f in OPENING_FIELDS}
        stamp = _hash({"opening": opening, "prompt": prompt(), "trigger_model": trigger_model(),
                       "embed_model": embed.model_name()})
        done = lake.get(f"{VECTOR}{rec['number']}.json")
        if done and json.loads(done).get("trigger", {}).get("stamp") == stamp:
            unchanged.append(rec["number"])
        else:
            todo.append((rec, opening, stamp))
    failed: list[str] = []
    made: list[dict] = []

    def one(item):
        rec, opening, stamp = item
        try:
            return rec, opening, stamp, _trigger(opening)
        except Exception as e:  # reported, the others carry on
            failed.append(f"{rec['number']}: {type(e).__name__}: {e}")
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        for n, r in enumerate(pool.map(one, todo), start=1):
            if r:
                made.append(r)
            if progress:
                progress(n, len(todo))
    if made:
        vectors = embed.embed([statement(t) for _, _, _, t in made])
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for (rec, opening, stamp, t), v in zip(made, vectors):
            out = {**rec,
                   "trigger": {"statement": statement(t), "fields": t, "read": list(OPENING_FIELDS),
                               "model": trigger_model(), "prompt": _hash(prompt()), "stamp": stamp, "made_at": now},
                   "vector": {"model": embed.model_name(), "dimension": len(v), "values": [round(x, 6) for x in v]}}
            lake.put(f"{VECTOR}{rec['number']}.json", json.dumps(out) + "\n")
    return {"vectorized": [r[0]["number"] for r in made], "unchanged": unchanged, "failed": failed}


# ------------------------------------------------------------------ clearing a zone, to replay

ZONE_PREFIX = {"landing": LANDING, "vector": VECTOR}


def clear(zone: str) -> dict:
    """Delete everything in one ingest zone (never the source), so its stage can be replayed."""
    if zone not in ZONE_PREFIX:
        raise ValueError(f"unknown zone {zone}")
    keys = lake.keys(ZONE_PREFIX[zone])
    for k in keys:
        lake.delete(k)
    return {"zone": zone, "removed": len(keys)}
