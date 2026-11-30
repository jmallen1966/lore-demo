"""The incident-type catalogue (DESIGN.md, "The catalogue"): every kind of incident in the history, found by Lore and
reviewed by a person. A type is a saved group (incident_types): its folder in the lake, its label, its centre (the
average of its members' "how it started" vectors) and its likeness, the closeness an incident needs to belong.

- Finding types is code, not AI: Lore clusters the vectors of the incidents no type holds yet, at a likeness, and
  proposes each cluster of two or more as a type. An incident close to no other is left as a possible new type. The
  model writes a type's label only when a person accepts it.
- An incident belongs to every type it is close enough to: a type's members are each incident within its likeness of
  its centre, so types can share incidents. Placing incidents adds them to every type they are close to; it never
  takes one out. New incidents are placed when they are ingested.
- A person reviews: accepts a proposed type, renames a type, merges one into another, or splits one by finding the
  types inside it at a tighter likeness. A merge or a split is recorded on both types and as a link in the graph.
- For a large type, the brief reads a representative set of its incidents (representative()): the most typical,
  the most unusual and the most recent.

The lake is the record of truth; the graph mirrors each type, its member links and its merges and splits.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np

from .. import config
from ..storage import graph, lake
from . import incident_types, virtual_runbook


def _vectors(numbers: list[str] | None = None) -> dict[str, np.ndarray]:
    """Each ingested incident's unit vector (those without one are left out)."""
    from ..collection import ingest
    out = {}
    for n in numbers if numbers is not None else [r["number"] for r in ingest.ingested()]:
        v = (ingest.fingerprint(n).get("vector") or {}).get("values")
        if v:
            a = np.asarray(v, dtype=float)
            out[n] = a / (np.linalg.norm(a) or 1.0)
    return out


def _centre(vs: list[np.ndarray]) -> np.ndarray:
    c = np.mean(vs, axis=0)
    return c / (np.linalg.norm(c) or 1.0)


def types() -> list[dict]:
    """The saved types still in use (not merged away or split up), in full, centres included."""
    full = (incident_types.saved(g["id"]) for g in incident_types.saved_groups())
    return [g for g in full if g and not g.get("merged_into") and not g.get("retired")]


def _cluster(vecs: dict[str, np.ndarray], likeness: float) -> list[dict]:
    """Proposed types among these incidents: start from the incident with the most others within the likeness, take
    those within the likeness of the group's centre (recentred a few times), set them aside, and repeat. Each
    proposal then holds every incident within the likeness of its centre, so proposals can share incidents. Groups of
    one are not proposed."""
    names = sorted(vecs)
    if not names:
        return []
    m = np.stack([vecs[n] for n in names])
    sims = m @ m.T
    left = set(range(len(names)))
    found = []
    while left:
        idx = sorted(left)
        sub = sims[np.ix_(idx, idx)]
        seed = idx[int(np.argmax((sub >= likeness).sum(axis=1)))]
        members = {i for i in idx if sims[seed, i] >= likeness} | {seed}   # the seed always: at 1.0, rounding puts
        for _ in range(3):                                                  # an incident just below itself
            c = _centre([m[i] for i in members])
            members = {i for i in idx if float(m[i] @ c) >= likeness} | {seed}
        found.append(members)
        left -= members
    out = []
    for members in found:
        if len(members) < 2:
            continue
        c = _centre([m[i] for i in members])
        score = {names[i]: round(float(m[i] @ c), 3) for i in range(len(names)) if float(m[i] @ c) >= likeness}
        ordered = sorted(score, key=lambda n: -score[n])
        out.append({"members": ordered, "count": len(ordered), "typical": ordered[0], "scores": score})
    return sorted(out, key=lambda p: -p["count"])


def unplaced() -> list[str]:
    """Ingested incidents no type holds."""
    held = {n for t in types() for n in t["members"]}
    return sorted(n for n in _vectors() if n not in held)


def find(likeness: float | None = None, everything: bool = False) -> dict:
    """Proposed types among the incidents no type holds yet (or, with `everything`, among all of them, to see the
    whole history regroup), and those close to no other (possible new types). Each proposal names the saved types it
    matches exactly (`is`) or shares incidents with (`overlaps`). Nothing is saved."""
    t = likeness if likeness is not None else incident_types.default_threshold()
    pool = sorted(_vectors()) if everything else unplaced()
    props = _cluster(_vectors(pool), t)
    saved = types()
    for p in props:
        ms = set(p["members"])
        p["is"] = next(({"id": s["id"], "label": s["label"]} for s in saved if set(s["members"]) == ms), None)
        p["overlaps"] = [{"id": s["id"], "label": s["label"], "shared": len(ms & set(s["members"]))}
                         for s in saved if ms & set(s["members"]) and set(s["members"]) != ms]
    in_props = {n for p in props for n in p["members"]}
    return {"likeness": t, "proposals": props, "alone": [n for n in pool if n not in in_props], "everything": everything}


def split(gid: str, likeness: float) -> dict:
    """The types inside a type at a tighter likeness, proposed for a person to accept."""
    rec = incident_types.saved(gid)
    if rec is None:
        raise ValueError(f"no type {gid}")
    props = _cluster(_vectors(rec["members"]), likeness)
    return {"likeness": likeness, "proposals": props, "of": gid}


def _statements(numbers: list[str]) -> list[str]:
    from ..collection import ingest
    out = []
    for n in numbers:
        t = json.loads(lake.get(ingest.key(n)) or "{}")
        fp = ingest.fingerprint(n)
        out.append((fp.get("statement") or {}).get("text") or t.get("short_description") or n)
    return out


SHORTLIST = 3


def shortlist(members: list[str]) -> dict:
    """The base incident recommended for a group, by code: its incidents ranked complete first (how many of the four
    sources it has, whether its replay and summary are written, whether the ticket has close notes, how many
    guardrails with a stated reason it shows), then typical start (closeness to the group's centre), then most recent.
    The first few are the shortlist; the expert chooses the base, from it or from any other incident in the group.
    Every criterion is shown, so the ranking can be read."""
    from ..collection import ingest
    from . import source_extract
    near = closeness(members)
    rows = []
    for n in members:
        ticket = json.loads(lake.get(ingest.key(n)) or "{}")
        sources = sum(lake.get(ingest.key(n, f)) is not None for _, _, f in source_extract.SOURCES)
        rep = source_extract.load(n, source_extract.REPLAY) or {}
        reasons = sum(isinstance(g.get("reason"), str) and bool(g["reason"].strip()) for g in rep.get("guardrails") or [])
        narrative = ((rep.get("summary") or {}).get("narrative") or "").strip()
        rows.append({"incident": n, "opened_at": ticket.get("opened_at"), "sources": sources,
                     "replayed": bool(rep.get("timeline")) and bool(rep.get("summary")), "close_notes": bool((ticket.get("close_notes") or "").strip()),
                     "stated_reasons": reasons, "closeness": near.get(n), "acts": len(rep.get("timeline") or []),
                     "narrative": narrative or None})
    rows.sort(key=lambda r: r["opened_at"] or "", reverse=True)          # newest first, where all else is equal
    rows.sort(key=lambda r: (-r["sources"], not r["replayed"], not r["close_notes"], -r["stated_reasons"],
                             -(r["closeness"] or 0)))
    return {"ranked": rows, "shortlist": [r["incident"] for r in rows[:SHORTLIST]],
            "recommended": rows[0]["incident"] if rows else None}


def accept(members: list[str], likeness: float, split_from: str | None = None, base: str | None = None,
           chosen_by: str | None = None, selected: list[str] | None = None) -> dict:
    """Save a proposed type: its label and sentence written by the model from its members' statements, its folder,
    its centre and its likeness. A type split out of another is recorded on both, and the members it takes leave
    the other (which is retired once it has none). `base`, when given, is the incident the expert chose to build the
    runbook from, recorded with who chose it (`chosen_by`); it must be one of the selected incidents."""
    if len(members) < 1:
        raise ValueError("a type needs at least one incident")
    selected = list(selected) if selected is not None else list(members)
    if not selected or any(n not in members for n in selected):
        raise ValueError("the selected incidents are the group's own")
    if base is not None:
        if base not in selected:
            raise ValueError("the base is one of the group's selected incidents")
        if not (chosen_by or "").strip():
            raise ValueError("the base names who chose it")
    label = incident_types.summarize(_statements(members)) if len(members) > 1 else \
        {"label": _statements(members)[0][:80], "sentence": _statements(members)[0]}
    gid = incident_types.group_id(members)
    if incident_types.saved(gid):   # these members were a type before (merged away or split up): a new id
        gid = incident_types.group_id(members + [datetime.now(timezone.utc).isoformat()])
    if any(sorted(t["members"]) == sorted(members) for t in types()):
        raise ValueError("that type is already in the catalogue")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    where = f"{incident_types.GROUPS}{incident_types.folder_name(gid, label['label'])}/"
    rec = {"id": gid, "name": where[len(incident_types.GROUPS):].rstrip("/"), "folder": where, "label": label["label"],
           "sentence": label["sentence"], "members": list(members), "count": len(members), "selected": selected,
           "threshold": likeness, "links": [], "model": incident_types.summary_model(), "saved_at": now,
           "chosen_at": now, "vector": incident_types.centroid(members)}
    if split_from:
        rec["split_from"] = split_from
    if base is not None:
        rec["base"] = {"incident": base, "chosen_by": chosen_by.strip(), "chosen_at": now}
    lake.put(f"{where}group.json", json.dumps(rec, indent=1) + "\n")
    incident_types._mirror(rec)
    if split_from:
        _retire_members(split_from, members, gid)
        graph.get().link_types(gid, "SPLIT_FROM", split_from)
    return rec


def _retire_members(gid: str, members: list[str], into: str) -> None:
    rec = incident_types.saved(gid)
    if rec is None:
        return
    gone = set(members)
    rec["members"] = [m for m in rec["members"] if m not in gone]
    rec["selected"] = [m for m in rec["selected"] if m not in gone]
    rec["count"] = len(rec["members"])
    rec.setdefault("split_into", []).append(into)
    if not rec["members"]:
        rec["retired"] = True
    else:
        rec["vector"] = incident_types.centroid(rec["members"])
    lake.put(f"{rec['folder']}group.json", json.dumps(rec, indent=1) + "\n")
    incident_types._mirror(rec)


def rename(gid: str, label: str) -> dict:
    rec = incident_types.saved(gid)
    if rec is None:
        raise ValueError(f"no type {gid}")
    label = " ".join(label.split())
    if not label:
        raise ValueError("a type needs a name")
    rec["label"] = label   # the folder keeps the name it was first saved under
    lake.put(f"{rec['folder']}group.json", json.dumps(rec, indent=1) + "\n")
    incident_types._mirror(rec)
    return rec


def merge(into: str, other: str) -> dict:
    """Merge one type into another: its incidents join the other, which keeps its id, label and history; the merged
    type is marked as merged and leaves the catalogue."""
    if into == other:
        raise ValueError("a type can't be merged into itself")
    b = incident_types.saved(other)
    if b is None or incident_types.saved(into) is None:
        raise ValueError("no such type")
    a = incident_types.saved(into)
    rec = incident_types.add_to(into, a["selected"] + [m for m in b["selected"] if m not in a["selected"]], also=b["members"])
    b["merged_into"] = into
    lake.put(f"{b['folder']}group.json", json.dumps(b, indent=1) + "\n")
    graph.get().link_types(other, "MERGED_INTO", into)
    return rec


def place(numbers: list[str] | None = None) -> dict:
    """Add incidents (all ingested ones, unless named) to every type they are within the likeness of. Placing only
    adds: no incident is taken out of a type here. Returns, per type, the incidents added, and the incidents that
    joined none."""
    vecs = _vectors(numbers)
    added: dict[str, list[str]] = {}
    for t in types():
        centre = (t.get("vector") or {}).get("values")
        if not centre:
            continue
        c = np.asarray(centre, dtype=float)
        c = c / (np.linalg.norm(c) or 1.0)
        like = t.get("threshold", incident_types.default_threshold())
        new = [n for n, v in vecs.items() if n not in t["members"] and float(v @ c) >= like]
        if new:
            incident_types.add_to(t["id"], t["selected"] + new, also=new)
            added[t["id"]] = new
    placed = {n for ns in added.values() for n in ns}
    held = {n for t in types() for n in t["members"]}
    return {"added": added, "none": sorted(n for n in vecs if n not in placed and n not in held)}


def scores(gid: str) -> dict[str, float]:
    """Each member's closeness to its type's centre."""
    rec = incident_types.saved(gid) or {}
    centre = (rec.get("vector") or {}).get("values")
    if not centre:
        return {}
    c = np.asarray(centre, dtype=float)
    c = c / (np.linalg.norm(c) or 1.0)
    return {n: round(float(v @ c), 3) for n, v in _vectors(rec.get("members", [])).items()}


def closeness(numbers: list[str]) -> dict[str, float]:
    """Each incident's closeness to the centre of these incidents (a group not yet saved as a type)."""
    vecs = _vectors(numbers)
    if not vecs:
        return {}
    c = _centre(list(vecs.values()))
    return {n: round(float(v @ c), 3) for n, v in vecs.items()}


def sample_size() -> int:
    return int(config.env("LORE_BRIEF_SAMPLE", "20"))


def representative(gid: str, numbers: list[str], opened: dict[str, str]) -> list[str]:
    """For a type with more incidents than the brief reads (LORE_BRIEF_SAMPLE), the ones it reads: half the most
    typical (closest to the centre), a quarter the most unusual (furthest from it), and the rest the most recent,
    without repeats, in the order given. A type no larger than that is read whole."""
    k = sample_size()
    if len(numbers) <= k:
        return list(numbers)
    sc = scores(gid)
    by_fit = sorted(numbers, key=lambda n: -sc.get(n, 0.0))
    chosen: list[str] = []

    def take(seq, count):
        for n in seq:
            if count <= 0:
                break
            if n not in chosen:
                chosen.append(n)
                count -= 1
    take(by_fit, k // 2)
    take(list(reversed(by_fit)), k // 4)
    take(sorted(numbers, key=lambda n: opened.get(n) or "", reverse=True), k - len(chosen))
    return [n for n in numbers if n in set(chosen)]


def rows() -> dict:
    """The catalogue: one row per type, with its incidents, how many arrived since its newest build, its builds, and
    how many of its incidents other types share; then the incidents no type holds."""
    ts = types()
    out = []
    for t in ts:
        names = virtual_runbook.names(t["id"])
        built = set()
        if names:
            b = virtual_runbook._get(t["id"], names[0], "brief") or {}
            built = set(b.get("of") or b.get("incidents") or [])
        shared = {n for n in t["members"] for o in ts if o["id"] != t["id"] and n in o["members"]}
        out.append({"id": t["id"], "name": t["name"], "label": t["label"], "sentence": t.get("sentence"),
                    "count": len(t["members"]), "selected": len(t["selected"]),
                    "new": len([n for n in t["selected"] if n not in built]) if names else len(t["selected"]),
                    "builds": len(names), "shared": len(shared), "likeness": t.get("threshold")})
    return {"types": out, "unplaced": unplaced()}
