"""The faux Confluence (DESIGN.md, "Ingest", "The faux sources").

For the demo, the wiki is a folder in the lake, `sources/confluence/pages/<page id>-<title>.json`, one record per
page in the shape the Confluence API answers "get content with history": the page, its space, labels, current
version and every earlier version with its body. Confluence knows a page by its number; the pull names the file by
the number and the title so a person browsing the lake can tell the pages apart. An index,
`sources/confluence/index.json`, lists the pages with their labels and file names, as a pull would leave one. Built by code from the knowledge records (data/records/knowledge/): the runbook page with
its version history, and the post-mortems the team wrote, one page each. The runbook is stale by design: every
version predates the incidents, and the chats contradict it; that gap is what the product is for.
"""
from __future__ import annotations

import hashlib
import json
import re

from .. import config
from . import estate, source

PREFIX = "sources/confluence/pages/"
INDEX = "sources/confluence/index.json"
SPACES = {"SRE": "Site Reliability"}
KNOWLEDGE = config.RECORDS_DIR / "knowledge"


def page_id(slug: str) -> str:
    """A page id as Confluence numbers them, stable for the slug."""
    return str(100_000_000 + int(hashlib.sha256(slug.encode()).hexdigest()[:8], 16) % 900_000_000)


def file_name(page: dict) -> str:
    """The page's file in the lake: its number and its title, as the pull names it."""
    slug = re.sub(r"[^a-z0-9]+", "-", page["title"].lower()).strip("-")[:60].strip("-")
    return f"{page['id']}-{slug}.json"


def _by(name: str) -> dict:
    p = estate.person(source.person(name))
    return {"displayName": p["name"], "email": p["email"]} if p else {"displayName": name}


def _page(slug: str, meta: dict, versions: list[dict]) -> dict:
    current = versions[-1]
    return {
        "id": page_id(slug),
        "type": "page",
        "status": "current",
        "title": meta["title"],
        "space": {"key": meta["space"], "name": SPACES.get(meta["space"], meta["space"])},
        "labels": list(meta["labels"]),
        "version": {"number": current["number"], "when": current["when"], "by": _by(current["by"]),
                    "message": current.get("message", "")},
        "history": {"createdDate": versions[0]["when"], "createdBy": _by(versions[0]["by"]),
                    "versions": [{"number": v["number"], "when": v["when"], "by": _by(v["by"]),
                                  "message": v.get("message", ""), "body": v["body"]} for v in versions]},
        "body": {"storage": {"value": current["body"], "representation": "markdown"}},
    }


def runbooks() -> list[dict]:
    """Each runbook page from data/records/knowledge/runbooks/<slug>/: page.json names the versions, one file each."""
    out = []
    for d in sorted((KNOWLEDGE / "runbooks").glob("*/")):
        meta = json.loads((d / "page.json").read_text())
        versions = [dict(v, body=(d / v["file"]).read_text()) for v in sorted(meta["versions"], key=lambda v: v["number"])]
        out.append(_page(meta["id"], meta, versions))
    return out


def postmortems() -> list[dict]:
    """Each post-mortem from data/records/knowledge/postmortems/<id>.json and its document; one version, labelled
    with the ticket it reviews and its status (draft or final)."""
    out = []
    for f in sorted((KNOWLEDGE / "postmortems").glob("*.json")):
        meta = json.loads(f.read_text())
        body = (f.parent / meta["file"]).read_text()
        labels = list(meta["labels"]) + [x for x in (meta.get("status"), meta.get("ticket")) if x and x not in meta["labels"]]
        versions = [{"number": 1, "when": meta["created"], "by": meta["by"], "message": "created", "body": body}]
        if meta.get("updated") and meta["updated"] != meta["created"]:
            versions.append({"number": 2, "when": meta["updated"], "by": meta["by"], "message": "edited", "body": body})
        out.append(_page(f.stem, dict(meta, labels=labels), versions))
    return out


def pages() -> list[dict]:
    return runbooks() + postmortems() if KNOWLEDGE.exists() else []


def index(pgs: list[dict]) -> list[dict]:
    return [{"id": p["id"], "title": p["title"], "file": file_name(p), "space": p["space"]["key"], "labels": p["labels"],
             "version": p["version"]["number"], "updated": p["version"]["when"]} for p in pgs]


def get_page(file: str) -> dict | None:
    """One page by the file the index names (without the .json)."""
    return source.read(PREFIX, file.removesuffix(".json"))


def seed() -> dict:
    """Write every wiki page and the index into the faux Confluence in the lake."""
    from ..storage import lake
    pgs = pages()
    for p in pgs:
        lake.put(f"{PREFIX}{file_name(p)}", json.dumps(p, indent=1) + "\n", data_date=p["version"]["when"])
    newest = max((p["version"]["when"] for p in pgs), default=None)
    lake.put(INDEX, json.dumps(index(pgs), indent=1) + "\n", data_date=newest)
    return {"pages": len(pgs), "at": lake.where() + PREFIX.rstrip("/")}
