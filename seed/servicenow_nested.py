"""Turns a ServiceNow Table API pull (one JSON file per table) into the nested CMDB document a connector would
save when it lets ServiceNow do the joining, in the shape of the CMDB Instance API: one record per configuration
item with its attributes, references resolved to id and name, and its relationships inline.

    python seed/servicenow_nested.py <folder of table files> <out.json>

Faithful to the tables: every attribute is kept, empties included; a reference whose target table was not pulled
stays an id with its table name and no name.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

CI_TABLES = ("cmdb_ci_appl", "cmdb_ci_business_app", "cmdb_ci_db_postgresql_instance", "cmdb_ci_kubernetes_cluster",
             "cmdb_ci_linux_server", "cmdb_ci_service_auto", "cmdb_ci_service_business",
             "cmdb_ci_service_technical", "service_offering")


def load(folder: Path, table: str) -> list[dict]:
    f = folder / f"{table}.json"
    if not f.exists():
        return []
    data = json.loads(f.read_text())
    return data["result"] if isinstance(data, dict) else data


def main(folder: Path, out: Path) -> None:
    tables = {f.stem: load(folder, f.stem) for f in folder.glob("*.json")}
    by_id: dict[str, tuple[str, dict]] = {}          # sys_id -> (table, row)
    for name, rows in tables.items():
        for r in rows:
            if r.get("sys_id"):
                by_id[r["sys_id"]] = (name, r)
    rel_types = {r["sys_id"]: r for r in tables.get("cmdb_rel_type", [])}

    def ref(cell):
        """A reference cell as the instance API shows it: the id, the table, and the name when it was pulled."""
        if not isinstance(cell, dict) or "value" not in cell:
            return cell
        table = cell.get("link", "").rstrip("/").split("/")[-2] if "/" in cell.get("link", "") else ""
        hit = by_id.get(cell["value"])
        out = {"sys_id": cell["value"], "table": hit[0] if hit else table}
        if hit:
            out["name"] = hit[1].get("name") or hit[1].get("user_name") or ""
        return out

    def brief(sys_id):
        hit = by_id.get(sys_id)
        if not hit:
            return {"sys_id": sys_id}
        table, row = hit
        return {"sys_id": sys_id, "name": row.get("name", ""), "sys_class_name": row.get("sys_class_name") or table}

    outbound: dict[str, list] = {}
    inbound: dict[str, list] = {}
    for rel in tables.get("cmdb_rel_ci", []):
        t = rel_types.get((rel.get("type") or {}).get("value", ""), {})
        parent, child = (rel.get("parent") or {}).get("value", ""), (rel.get("child") or {}).get("value", "")
        outbound.setdefault(parent, []).append({"type": t.get("parent_descriptor", ""), "target": brief(child),
                                                "connection_strength": rel.get("connection_strength", "")})
        inbound.setdefault(child, []).append({"type": t.get("child_descriptor", ""), "source": brief(parent),
                                              "connection_strength": rel.get("connection_strength", "")})

    commitments: dict[str, list] = {}
    sc = {r["sys_id"]: r for r in tables.get("service_commitment", [])}
    for link in tables.get("service_offering_commitment", []):
        c = sc.get((link.get("service_commitment") or {}).get("value", ""))
        if c:
            commitments.setdefault((link.get("service_offering") or {}).get("value", ""), []).append(
                {"sys_id": c["sys_id"], "name": c.get("name", ""), "type": c.get("type", ""),
                 "sla_percent": c.get("sla_percent", ""), "active": c.get("active", "")})

    items = []
    for table in CI_TABLES:
        for row in tables.get(table, []):
            item = {
                "sys_id": row.get("sys_id", ""),
                "sys_class_name": row.get("sys_class_name") or table,
                "name": row.get("name", ""),
                "attributes": {k: ref(v) for k, v in row.items()},
                "outbound_relations": outbound.get(row.get("sys_id", ""), []),
                "inbound_relations": inbound.get(row.get("sys_id", ""), []),
            }
            if table == "service_offering":
                item["commitments"] = commitments.get(row.get("sys_id", ""), [])
            items.append(item)

    doc = {"instance": "kestrelpay.service-now.com", "pulled": datetime.now(timezone.utc).isoformat(),
           "result": items}
    out.write_text(json.dumps(doc, indent=1))
    print(f"{len(items)} items, {sum(len(v) for v in outbound.values())} relationships, "
          f"{out.stat().st_size // 1024} KB -> {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
