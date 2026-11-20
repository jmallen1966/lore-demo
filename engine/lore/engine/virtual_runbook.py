"""The virtual runbook (DESIGN.md, "The virtual runbook"): one saved group's procedure as practised, built from one
of its briefs in three parts — the gates, the procedure, the audit — each written by its own model pass, in that
order, each reading the parts before it.

Every build is a folder of its own, named by when it was built, and never changed afterwards:

    groups/<group>/virtual-runbooks/virtual-runbook-<time>/
        brief.json  gates.json  procedure.json  audit.json  virtual-runbook.md

A part can be written new or taken from an earlier build, as long as it was built from the same inputs: the gates
from the same brief, the procedure from the same gates, the audit from the same procedure. A part taken over keeps
its own id and time, so it says which build made it. Code does plumbing only: it copies the brief in, runs or copies
each part, checks the parts fit together (refused, never fixed), and joins the parts unchanged into
virtual-runbook.md: a header naming the brief, then three labelled sections, Procedure, Gates and Audit.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from ..observability import telemetry
from . import audit, framework, gates, incident_types, procedure, source_extract, summarize
from ..storage import lake

BUILDS = "virtual-runbooks/"
PARTS = ("gates", "procedure", "audit")


def _folder(gid: str, name: str = "") -> str:
    return incident_types.key(gid, f"{BUILDS}{name}/" if name else BUILDS)


def names(gid: str) -> list[str]:
    """The group's builds by folder name, newest first."""
    try:
        pfx = _folder(gid)
    except ValueError:   # no such saved group
        return []
    return sorted({k[len(pfx):].split("/", 1)[0] for k in lake.keys(pfx) if "/" in k[len(pfx):]}, reverse=True)


def _get(gid: str, name: str, part: str) -> dict | None:
    body = lake.get(_folder(gid, name) + f"{part}.json")
    return json.loads(body) if body else None


def made_in(part_id: str) -> str:
    """The build that wrote a part, from its id (gates-<time> was written by virtual-runbook-<time>)."""
    return "virtual-runbook-" + part_id.split("-", 1)[1]


def summary(gid: str, name: str) -> dict:
    """One build without its texts: which brief, and each part's id, what it was built from and its model."""
    out = {"name": name, "brief": (_get(gid, name, "brief") or {}).get("id")}
    for part in PARTS:
        p = _get(gid, name, part) or {}
        out[part] = {k: p.get(k) for k in ("id", "brief", "gates", "procedure", "model", "made_at", "check", "error")
                     if k in p}
    return out


def load(gid: str, name: str | None = None) -> dict | None:
    """One build in full (the newest if none is named): the consolidated runbook and every part."""
    have = names(gid)
    name = name or (have[0] if have else None)
    if name is None or name not in have:
        return None
    out = {"name": name, "brief": _get(gid, name, "brief")}
    for part in PARTS:
        out[part] = _get(gid, name, part)
    out["virtual_runbook"] = lake.get(_folder(gid, name) + "virtual-runbook.md") or ""
    return out


LABELS = (("procedure", "Procedure"), ("gates", "Gates"), ("audit", "Audit"))   # the sections, in this order


def _label(part: str, p: dict, name: str) -> str:
    """The line under a section's heading: the part's id, its model, and the build it was taken from."""
    took = "" if made_in(p["id"]) == name else f", taken from `{made_in(p['id'])}`"
    return f"`{p['id']}` · {p['model']}{took}"


def assemble(group: dict, brief: dict, parts: dict, name: str) -> str:
    """The consolidated runbook: a header naming the brief, then one labelled section per part, each part's text
    unchanged (the gates' YAML in a code block). The header is plain lines, so the sections are the only level-1
    headings and each part's own headings sit inside its section."""
    texts = {"procedure": parts["procedure"]["procedure"].strip(),
             "gates": "```yaml\n" + parts["gates"]["gates"].strip() + "\n```",
             "audit": parts["audit"]["audit"].strip()}
    n = len(brief["incidents"])
    out = [f"**Virtual runbook: {group.get('label')}**", "",
           f"Built `{name}` from `{brief['id']}`, {n} incident{'' if n == 1 else 's'} ({', '.join(brief['incidents'])})."]
    for part, label in LABELS:
        out += ["", f"# {label}", "", _label(part, parts[part], name), "", texts[part]]
    return "\n".join(out) + "\n"


def build(gid: str, brief_name: str | None = None, take: dict | None = None, progress=None) -> dict:
    """Build a virtual runbook into a new folder from one of the group's briefs (the newest if none is named).
    `take` names, per part, an earlier build to copy that part from; every other part is written new."""
    take = {k: v for k, v in (take or {}).items() if v}
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    brief = summarize.brief(gid, brief_name)
    if brief is None:
        raise ValueError("no such brief for this group; summarize it first" if brief_name is None and not
                         summarize.brief_names(gid) else f"no brief {brief_name} for this group")
    stamp, name = _new_name(gid)
    framework.run("build-runbook", _steps(gid, group, take, progress, stamp, name), {"brief": brief},
                  **{"lore.group": gid, "lore.brief": brief["id"]})
    return summary(gid, name)


def _new_name(gid: str) -> tuple[str, str]:
    """A new build's time stamp and folder name, unique in the group."""
    have = set(names(gid))
    stamp = summarize.stamp_now()
    stamp = next(s for s in [stamp] + [f"{stamp}-{i}" for i in range(2, 100)] if f"virtual-runbook-{s}" not in have)
    return stamp, f"virtual-runbook-{stamp}"


def _steps(gid: str, group: dict, take: dict, progress, stamp: str, name: str) -> list:
    """The steps that write a build into folder `name`, each reading the run's state: the brief it is built from
    (`brief`), then the gates, the procedure and the audit, each written new or taken from the build `take` names
    for it, then joining and storing them."""
    taken_names = set(names(gid))

    def taken(part: str) -> dict | None:
        src = take.get(part)
        if not src:
            return None
        p = _get(gid, src, part) if src in taken_names else None
        if p is None:
            raise ValueError(f"no {part} in {src}")
        return p

    def write_gates(state: dict) -> dict:
        g = taken("gates")
        if g is not None and g["brief"] != state["brief"]["id"]:
            raise ValueError(f"the gates in {take['gates']} were built from {g['brief']}, not {state['brief']['id']}")
        if g is None:
            if progress:
                progress("extracting the gates")
            g = gates.write(group, state["brief"], f"gates-{stamp}")
        return {"gates": g}

    def write_procedure(state: dict) -> dict:
        g = state["gates"]
        p = taken("procedure")
        if p is not None and (p["brief"] != state["brief"]["id"] or p["gates"] != g["id"]):
            raise ValueError(f"the procedure in {take['procedure']} was built from {p['gates']}, not {g['id']}")
        if p is None:
            if progress:
                progress("writing the procedure")
            p = procedure.write(group, state["brief"], g, f"procedure-{stamp}", name)
        return {"procedure": p}

    def write_audit(state: dict) -> dict:
        g, p = state["gates"], state["procedure"]
        a = taken("audit")
        if a is not None and (a["gates"] != g["id"] or a["procedure"] != p["id"]):
            raise ValueError(f"the audit in {take['audit']} was built from {a['procedure']}, not {p['id']}")
        if a is None:
            if progress:
                progress("auditing the procedure")
            a = audit.write(state["brief"], g, p, f"audit-{stamp}")
        return {"audit": a}

    def join(state: dict) -> dict:
        parts = {part: state[part] for part in PARTS}
        folder = _folder(gid, name)
        lake.put(folder + "brief.json", json.dumps(state["brief"], indent=1) + "\n")
        for part in PARTS:
            lake.put(folder + f"{part}.json", json.dumps(parts[part], indent=1) + "\n")
        lake.put(folder + "virtual-runbook.md", assemble(group, state["brief"], parts, name))
        return {}

    return [("gates", write_gates), ("procedure", write_procedure), ("audit", write_audit), ("join", join)]



def update(gid: str, rebuild: bool = False, progress=None) -> dict:
    """Bring a saved group's virtual runbook up to date, as one run of the AI framework: replay its incidents
    (each redone only if its records changed), its brief (written again only if the replays behind it changed),
    then the gates, the procedure and the audit into a new build, joined. When the newest build is already from
    that brief, nothing more is written, unless `rebuild` asks for a new build anyway."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    numbers = group["selected"]
    stamp, name = _new_name(gid)
    done = {"n": 0}

    def one(n: str) -> dict:
        r = summarize.replay(n)
        done["n"] += 1
        if progress:
            progress(f"replaying incidents: {done['n']} of {len(numbers)}")
        return r

    def summaries(state: dict) -> dict:
        with ThreadPoolExecutor(max_workers=4) as pool:
            return {"sums": list(pool.map(telemetry.carry(one), numbers))}

    def brief_step(state: dict) -> dict:
        reading = set(_reading(gid, numbers))
        sums = [s for s in state["sums"] if s["incident"] in reading]
        b = summarize.current_brief(group, {s["incident"]: s["stamp"] for s in sums})
        new = b is None
        if new:
            if progress:
                progress("writing the brief")
            note = None if len(sums) == len(numbers) else (
                f"this type holds {len(numbers)} incidents; these {len(sums)} are the ones read: the most typical, "
                "the most unusual and the most recent.")
            text, batches = summarize.write_brief(sums, progress, note)
            b = summarize.store_brief(group, sums, text, batches, of=numbers)
        have = names(gid)
        latest = _get(gid, have[0], "brief") if have else None
        up = bool(not rebuild and latest and latest.get("id") == b["id"])
        return {"brief": b, "brief_new": new, "up_to_date": up, "current": have[0] if up else None}

    def unless_up_to_date(fn):
        return lambda state: None if state["up_to_date"] else fn(state)

    parts = [(n, unless_up_to_date(fn)) for n, fn in _steps(gid, group, {}, progress, stamp, name)]
    out = framework.run("build-virtual-runbook", [("summaries", summaries), ("brief", brief_step)] + parts, {},
                        **{"lore.group": gid, "lore.incidents": len(numbers), "lore.rebuild": rebuild})
    return {"group": gid, "brief": out["brief"]["id"], "brief_new": out["brief_new"], "up_to_date": out["up_to_date"],
            "build": out["current"] if out["up_to_date"] else name,
            "summarized": [s["incident"] for s in out["sums"] if not s.get("reused")]}


def _reading(gid: str, numbers: list[str]) -> list[str]:
    """The incidents a brief of the type reads: all of them, or a representative set of a large type."""
    from ..collection import ingest
    from . import catalogue   # catalogue reads builds through this module, so it is imported here
    if len(numbers) <= catalogue.sample_size():
        return list(numbers)
    opened = {r["number"]: r.get("opened_at") or "" for r in ingest.ingested()}
    return catalogue.representative(gid, numbers, opened)


def freshness(gid: str) -> dict:
    """Whether the group's newest build is up to date with its incidents, and if not, why. No model is called."""
    group = incident_types.saved(gid)
    if group is None:
        raise ValueError(f"no saved group {gid}")
    stamps, stale = {}, []
    for n in _reading(gid, group["selected"]):
        stamps[n] = source_extract.stamp_of(n)
        if (source_extract.load(n, source_extract.REPLAY) or {}).get("stamp") != stamps[n]:
            stale.append(n)
    have = names(gid)
    if not have:
        return {"up_to_date": False, "why": "no virtual runbook yet"}
    if stale:
        return {"up_to_date": False, "why": f"{len(stale)} incident{'' if len(stale) == 1 else 's'} new or changed"}
    b = summarize.current_brief(group, stamps)
    if b is None:
        return {"up_to_date": False, "why": "the incidents have changed since the last brief"}
    if (_get(gid, have[0], "brief") or {}).get("id") != b["id"]:
        return {"up_to_date": False, "why": "the newest build is older than the brief"}
    return {"up_to_date": True, "why": f"built {have[0][len('virtual-runbook-'):]} from {b['id']}"}


def groups() -> list[dict]:
    """The saved groups, newest first, with their briefs and their builds."""
    return [{"id": g["id"], "name": g.get("name"), "label": g.get("label"), "count": g.get("count"),
             "briefs": summarize.brief_names(g["id"]), "builds": names(g["id"])}
            for g in incident_types.saved_groups() if not g.get("merged_into") and not g.get("retired")]
