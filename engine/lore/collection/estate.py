"""The estate feeds: what ServiceNow's CMDB (with the CSDM tables), Splunk ITSI, Workday, PagerDuty, Backstage and
Terraform return from their APIs for one company. The company is an archetype file in data/records/estate/ (the truth, plus what each feed
gets wrong on purpose, written next to the thing it gets wrong under the feed's name). This module renders each feed in
its API's own shape and writes it to the lake, one folder per pull, one file per API call:

  sources/servicenow/cmdb/cmdb-<UTC>/<table>.json          GET /api/now/table/<table>              {"result": [...]}
  sources/itsi/services/services-<UTC>/service.json         GET .../SA-ITOA/itoa_interface/service  [...]
  sources/workday/workers/workers-<UTC>/<resource>.json    GET /ccx/api/staffing/v6/<tenant>/...   {"total", "data"}
  sources/pagerduty/oncall/oncall-<UTC>/<resource>.json    GET https://api.pagerduty.com/...       {"<resource>": [...], ...}
  sources/backstage/catalog/catalog-<UTC>/<kind>s.json     GET /api/catalog/entities?filter=kind=<kind>  [...]
  sources/terraform/state/state-<UTC>/state.json           terraform show -json                    {"format_version", "values"}

The shapes follow the vendors' own references (ServiceNow Table API docs and examples; the ITSI 5.0 REST API reference
and schema; Workday's staffing v6 OpenAPI file; PagerDuty's OpenAPI spec; Backstage's descriptor format, well-known
relations and catalog API pages; Terraform's JSON output format page and state encoder, and the AWS provider's resource
docs). ServiceNow publishes few per-table field
lists, so the CMDB rows use the fields its official examples show, with every field present and "" when empty, as the
Table API returns them (sysparm_display_value=false). Ids are made from names, so an archetype renders the same feeds
every time."""
from __future__ import annotations

import hashlib
import json
import copy
import functools
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .. import config
from ..storage import lake

ARCHETYPES = config.RECORDS_DIR / "estate"
FOLDERS = {"cmdb": "sources/servicenow/cmdb/cmdb", "itsi": "sources/itsi/services/services",
           "workday": "sources/workday/workers/workers", "pagerduty": "sources/pagerduty/oncall/oncall",
           "backstage": "sources/backstage/catalog/catalog", "terraform": "sources/terraform/state/state"}


@functools.lru_cache(maxsize=8)
def _load(name: str, mtime: float) -> dict:
    return yaml.safe_load((ARCHETYPES / f"{name}.yaml").read_text())


def load(name: str = "payments") -> dict:
    return copy.deepcopy(_load(name, (ARCHETYPES / f"{name}.yaml").stat().st_mtime))


# --- small helpers -------------------------------------------------------------------------------------------------

def _hex(*parts: str, n: int = 32) -> str:
    return hashlib.md5(":".join(parts).encode()).hexdigest()[:n]


def _pd_id(*parts: str) -> str:
    """A PagerDuty id: P and six upper-case letters and digits."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    n = int(_hex("pd", *parts), 16)
    return "P" + "".join(alphabet[(n >> (6 * i)) % 36] for i in range(6))


def _ago(c: dict, days: int) -> datetime:
    as_of = datetime.fromisoformat(c["company"]["as_of"].replace("Z", "+00:00"))
    return as_of - timedelta(days=days, hours=days % 7, minutes=days * 7 % 60, seconds=days * 13 % 60)


def _sn_time(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _feed(item: dict, feed: str) -> dict:
    """What this feed says differently about the item (other names, gaps), if anything."""
    return item.get(feed) or {}


def _display(p: dict) -> str:
    return f"{p.get('preferred') or p['first']} {p['last']}"


def _email(c: dict, p: dict) -> str:
    return f"{(p.get('preferred') or p['first']).lower()}.{p['last'].lower()}@{c['company']['domain']}"


# --- ServiceNow CMDB with the CSDM tables -------------------------------------------------------------------------

REL_TYPES = {   # cmdb_rel_type; the first is confirmed in ServiceNow's own example, the others are the usual base ids
    "Depends on::Used by": "1a9cb166f1571100a92eb60da2bce5c5",
    "Runs on::Runs": "60bc4e22c0a8010e01f074cbe6bd73c3",
    "Contains::Contained by": "55c95bf6c0a8010e0118ec7056ebc54d",
    "Consumes::Consumed by": "41008aa6ef32010098d5925495c0fb94",
}

CI_FIELDS = (   # cmdb_ci, from ServiceNow's cmdb_ci_linux_server and service examples
    "asset", "asset_tag", "assigned", "assigned_to", "assignment_group", "attestation_score", "attested", "attested_by",
    "attested_date", "attributes", "can_print", "category", "change_control", "checked_in", "checked_out", "comments",
    "company", "correlation_id", "cost", "cost_cc", "cost_center", "delivery_date", "department", "discovery_source",
    "dns_domain", "due", "due_in", "duplicate_of", "environment", "fault_count", "first_discovered", "fqdn",
    "gl_account", "install_date", "install_status", "invoice_number", "ip_address", "justification", "last_discovered",
    "lease_id", "life_cycle_stage", "life_cycle_stage_status", "location", "mac_address", "maintenance_schedule",
    "managed_by", "managed_by_group", "manufacturer", "model_id", "model_number", "monitor", "name",
    "operational_status", "order_date", "owned_by", "po_number", "purchase_date", "schedule", "serial_number",
    "short_description", "skip_sync", "start_date", "subcategory", "support_group", "supported_by", "sys_class_name",
    "sys_class_path", "sys_created_by", "sys_created_on", "sys_domain", "sys_domain_path", "sys_id", "sys_mod_count",
    "sys_tags", "sys_updated_by", "sys_updated_on", "unverified", "used_for", "vendor", "warranty_expiration")
SERVICE_FIELDS = (   # the service family: cmdb_ci_service_business, _technical, _auto and service_offering
    "aliases", "bucket", "business_contact", "business_need", "business_relation_manager", "business_unit",
    "busines_criticality", "checkout", "compatibility_dependencies", "consumer_type", "delivery_manager", "end_date",
    "hide_from_dashboard", "last_review_date", "layer", "number", "parent", "portfolio_status", "prerequisites",
    "price_model", "price_unit", "published_ref", "service_classification", "service_level_requirement",
    "service_owner_delegate", "service_status", "severity", "sla", "spm_service_portfolio", "spm_taxonomy_node",
    "stakeholders", "state", "unit_description", "user_group", "version")
SERVER_FIELDS = (
    "firewall_status", "os_address_width", "os_service_pack", "cpu_core_thread", "cpu_manufacturer", "cpu_name",
    "cpu_speed", "ram", "kernel_release", "classification", "disk_space", "object_id", "os_domain", "cd_speed",
    "floppy", "cpu_count", "os_version", "cd_rom", "form_factor", "cpu_core_count", "cpu_type", "dr_backup",
    "hardware_substatus", "internet_facing", "hardware_status", "host_name", "default_gateway", "chassis_type",
    "virtual", "os")
DB_FIELDS = ("instance_name", "tcp_port", "version", "install_directory", "data_directory", "edition")
APPL_FIELDS = ("version", "running_process", "running_process_command", "tcp_port", "install_directory",
               "config_file", "config_directory", "edition")
APP_FIELDS = ("number", "business_criticality", "application_type", "architecture_type", "install_type", "platform",
              "it_application_owner", "user_base", "data_classification", "emergency_tier")
NOT_EMPTY = {"attested": "false", "can_print": "false", "monitor": "false", "skip_sync": "false", "unverified": "false",
             "fault_count": "0", "cost_cc": "USD", "sys_domain_path": "/", "cd_rom": "false", "floppy": "",
             "hide_from_dashboard": "false", "consumer_type": "internal", "price_model": "per_unit",
             "internet_facing": "false"}
CLASS_PATH = {"cmdb_ci_service_business": "/!!/!7/!$", "cmdb_ci_service_technical": "/!!/!7/!#",
              "service_offering": "/!!/!7/!%", "cmdb_ci_service_discovered": "/!!/!7/!(/!!",
              "cmdb_ci_service_by_tags": "/!!/!7/!(/!#", "cmdb_ci_business_app": "/!!/!)",
              "cmdb_ci_linux_server": "/!!/!2/!(/!!/!0", "cmdb_ci_db_postgresql_instance": "/!!/!$/!!/!0",
              "cmdb_ci_appl": "/!!/!$", "cmdb_ci_kubernetes_cluster": "/!!/!$/!7"}


class _SN:
    def __init__(self, c: dict):
        self.c = c
        self.base = f"https://{c['company']['servicenow_instance']}.service-now.com/api/now/table/"
        self.tables: dict[str, list] = {}
        self.numbers: dict[str, int] = {}

    def sid(self, kind: str, name: str) -> str:
        return _hex("sn", kind, name)

    def ref(self, table: str, kind: str, name: str | None) -> dict | str:
        """A reference as the Table API returns it without display values: link and sys_id; "" when empty."""
        if not name:
            return ""
        s = self.sid(kind, name)
        return {"link": f"{self.base}{table}/{s}", "value": s}

    def number(self, prefix: str) -> str:
        self.numbers[prefix] = self.numbers.get(prefix, 1000) + 1 + len(self.numbers) % 3
        return f"{prefix}{self.numbers[prefix]:07d}"

    def stamps(self, days: int, by: str = "admin") -> dict:
        return {"sys_created_on": _sn_time(_ago(self.c, days)), "sys_created_by": by,
                "sys_updated_on": _sn_time(_ago(self.c, max(1, days // 9))),
                "sys_updated_by": "discovery.svc" if by == "discovery.svc" else "admin",
                "sys_mod_count": str(2 + days % 23), "sys_tags": ""}

    def add(self, table: str, row: dict) -> dict:
        self.tables.setdefault(table, []).append(row)
        return row

    def ci(self, table: str, cls: str, kind: str, name: str, days: int, fields: tuple, **values) -> dict:
        """A CI as the Table API returns it: every field present, "" when empty."""
        discovered = values.get("discovery_source") == "ServiceNow"
        row = {f: NOT_EMPTY.get(f, "") for f in CI_FIELDS + fields}
        row.update(self.stamps(days, "discovery.svc" if discovered else "admin"))
        row.update(sys_id=self.sid(kind, name), name=name, sys_class_name=cls, sys_class_path=CLASS_PATH.get(cls, "/!!"),
                   sys_domain={"link": f"{self.base}sys_user_group/global", "value": "global"},
                   operational_status="1", install_status="1", used_for="Production",
                   company=self.ref("core_company", "company", self.c["company"]["name"]))
        if discovered:
            row.update(first_discovered=_sn_time(_ago(self.c, days)), last_discovered=_sn_time(_ago(self.c, 1)))
        row.update(values)
        return self.add(table, row)


def cmdb(c: dict) -> dict[str, dict]:
    sn = _SN(c)
    teams = {t["key"]: t for t in c["teams"]}
    group = lambda key: teams[key]["cmdb"] if key and teams.get(key, {}).get("cmdb") else None   # noqa: E731
    user = lambda key: sn.ref("sys_user", "user", key)                                         # noqa: E731
    grp = lambda name: sn.ref("sys_user_group", "group", name)                                  # noqa: E731

    def owners(team: str | None, owner: str | None, f: dict | None = None) -> dict:
        f = f or {}
        g = group(team)
        return {"owned_by": "" if "owned_by" in f else user(owner), "managed_by": user(owner) if owner else "",
                "managed_by_group": grp(g), "assignment_group": grp(g),
                "support_group": "" if "support_group" in f else grp(g)}

    # people and groups
    for i, p in enumerate(c["people"]):
        mgr = teams[p["team"]].get("manager")
        sn.add("sys_user", {
            "sys_id": sn.sid("user", p["key"]), "user_name": _email(c, p).split("@")[0],
            "first_name": p["first"], "last_name": p["last"], "name": f"{p['first']} {p['last']}",   # legal name, from HR
            "email": _email(c, p), "title": p["title"],
            "department": sn.ref("cmn_department", "department", teams[p["team"]].get("workday")),
            "manager": user(mgr) if mgr and mgr != p["key"] else "",
            "location": sn.ref("cmn_location", "location", p["location"]),
            "company": sn.ref("core_company", "company", c["company"]["name"]), "phone": "",
            "mobile_phone": f"+1 212 555 {1000 + i * 37:04d}", "employee_number": str(100200 + i * 7),
            "active": "false" if p.get("left") else "true", "locked_out": "false",
            "time_zone": p.get("time_zone", c["company"]["time_zone"]), "vip": "false", "source": "",
            "last_login_time": _sn_time(_ago(c, 80 if p.get("left") else 1 + i % 5)), **sn.stamps(400 + i * 23)})
    for i, t in enumerate(c["teams"]):
        if not t.get("cmdb"):
            continue
        sn.add("sys_user_group", {
            "sys_id": sn.sid("group", t["cmdb"]), "name": t["cmdb"], "description": "",
            "manager": user(t.get("manager")), "email": f"{t['key']}@{c['company']['domain']}", "parent": "",
            "type": "", "active": "true", "cost_center": "", "default_assignee": "", "exclude_manager": "false",
            "include_members": "false", "roles": "", "source": "", **sn.stamps(900 + i * 31)})
        for p in c["people"]:
            if p["team"] == t["key"] and not p.get("left"):
                sn.add("sys_user_grmember", {"sys_id": sn.sid("grmember", f"{p['key']}@{t['key']}"),
                                             "user": user(p["key"]), "group": grp(t["cmdb"]), **sn.stamps(300)})

    # CSDM: business units, business services, offerings and their commitments
    for i, lob in enumerate(c["lines_of_business"]):
        sn.add("business_unit", {"sys_id": sn.sid("business_unit", lob["name"]), "name": lob["name"], "description": "",
                                 "company": sn.ref("core_company", "company", c["company"]["name"]), "parent": "",
                                 "bu_head": user(lob["head"]), **sn.stamps(1500 + i * 40)})
    for i, b in enumerate(c["business_services"]):
        sn.ci("cmdb_ci_service_business", "cmdb_ci_service_business", "business_service", b["name"], 1200 + i * 30,
              SERVICE_FIELDS, number=sn.number("SNSVC"), busines_criticality=b["criticality"],
              service_classification="Business Service", portfolio_status="live", service_status="operational",
              business_unit=sn.ref("business_unit", "business_unit", b["line_of_business"]),
              discovery_source="Manual Entry", **owners(b["team"], b["owner"]))
        for j, o in enumerate(b["offerings"]):
            sn.ci("service_offering", "service_offering", "offering", o["name"], 1100 + j * 12, SERVICE_FIELDS,
                  number=sn.number("BSN"), parent=sn.ref("cmdb_ci_service_business", "business_service", b["name"]),
                  busines_criticality=b["criticality"], service_classification="Business Service",
                  portfolio_status="live", service_status="operational", discovery_source="Manual Entry",
                  **owners(b["team"], b["owner"]))
            for cm in o.get("commitments", []):
                sn.add("service_commitment", {"sys_id": sn.sid("commitment", cm["name"]), "name": cm["name"],
                                              "type": cm["type"].title(), "sla_percent": str(cm["target"]),
                                              "description": "", "active": "true", **sn.stamps(1000)})
                sn.add("service_offering_commitment", {
                    "sys_id": sn.sid("offering_commitment", f"{o['name']}/{cm['name']}"),
                    "service_offering": sn.ref("service_offering", "offering", o["name"]),
                    "service_commitment": sn.ref("service_commitment", "commitment", cm["name"]),
                    "cmdb_ci": "", **sn.stamps(1000)})

    # application services (service instances), business applications, technical services
    where: dict[str, tuple] = {}
    for i, s in enumerate(c["services"]):
        f = _feed(s, "cmdb")
        name = f.get("name", s["name"])
        cls = "cmdb_ci_service_by_tags" if s.get("kind") == "job" else "cmdb_ci_service_discovered"
        where[s["name"]] = ("cmdb_ci_service_auto", "app_service", name)
        crit = f["criticality"] if f.get("criticality") else ("" if "criticality" in f else "2 - somewhat critical")
        row = sn.ci("cmdb_ci_service_auto", cls, "app_service", name, 700 + i * 19, SERVICE_FIELDS + ("view_service",),
                    number=sn.number("SNSVC"), busines_criticality=crit, service_classification="Application Service",
                    short_description=s["description"], portfolio_status="live", service_status="operational",
                    discovery_source="ServiceNow" if s.get("kind") != "job" else "Manual Entry",
                    **owners(s["team"], s.get("owner"), f))
        if cls == "cmdb_ci_service_discovered":
            row["view_service"] = _hex("view", name)
    for i, a in enumerate(c["business_applications"]):
        sn.ci("cmdb_ci_business_app", "cmdb_ci_business_app", "business_app", a["name"], 1300 + i * 25, APP_FIELDS,
              number=sn.number("APM"), business_criticality="1 - most critical", application_type="Custom",
              architecture_type="Web based", install_type="Cloud", platform="Kubernetes", user_base="External",
              data_classification="Confidential", it_application_owner=user(a["owner"]), owned_by=user(a["owner"]),
              discovery_source="Manual Entry")
    for i, t in enumerate(c["technical_services"]):
        sn.ci("cmdb_ci_service_technical", "cmdb_ci_service_technical", "tech_service", t["name"], 1100 + i * 15,
              SERVICE_FIELDS, number=sn.number("SNSVC"), service_classification="Technical Service",
              busines_criticality="2 - somewhat critical", portfolio_status="live", service_status="operational",
              discovery_source="Manual Entry", **owners(t["team"], t["owner"]))

    # platforms and hosts
    hosts = {h["name"]: h for h in c["hosts"]}
    for i, p in enumerate(c["platforms"]):
        f = _feed(p, "cmdb")
        common = dict(short_description=p["description"], discovery_source=f.get("discovery_source", "ServiceNow"),
                      **owners(p["team"], p["owner"]))
        if p["product"] == "postgresql":
            table, fields = "cmdb_ci_db_postgresql_instance", DB_FIELDS
            spec = dict(instance_name=p["name"].replace("-", "_"), tcp_port=str(p["port"]), version=p["version"],
                        install_directory="/usr/pgsql-" + p["version"].split(".")[0],
                        data_directory=f"/var/lib/pgsql/{p['version'].split('.')[0]}/data", edition="Community")
        elif p["product"] == "kubernetes":
            table, fields = "cmdb_ci_kubernetes_cluster", ("version",)
            spec = dict(version=p["version"])
        else:
            table, fields = "cmdb_ci_appl", APPL_FIELDS
            spec = dict(version=p["version"], running_process_command=p["product"]
                        + ("-server" if p["product"] == "redis" else ".Kafka"), tcp_port="6379" if p["product"] == "redis"
                        else "9092", install_directory=f"/opt/{p['product']}", category="Middleware")
        where[p["name"]] = (table, "platform", p["name"])
        sn.ci(table, table, "platform", p["name"], 800 + i * 21, fields, **spec, **common)
        dup = f.get("duplicate")
        if dup:   # Discovery found it again and made its own, half-filled record
            h = hosts[p["runs_on"][0]]
            sn.ci(table, table, "platform", dup["name"], 45, fields, discovery_source=dup["discovery_source"],
                  instance_name=p["name"].split("-")[0], tcp_port=str(p["port"]), version=p["version"],
                  ip_address=h["ip"], install_directory="/usr/pgsql-" + p["version"].split(".")[0])
            where[dup["name"]] = (table, "platform", dup["name"])
    for i, h in enumerate(c["hosts"]):
        retired = h.get("retired")
        os_name, os_ver = h["os"].rsplit(" ", 1)
        sn.ci("cmdb_ci_linux_server", "cmdb_ci_linux_server", "host", h["name"], 900 + i * 13, SERVER_FIELDS,
              os=os_name, os_version=os_ver, ip_address=h["ip"], host_name=h["name"],
              fqdn=h.get("fqdn", f"{h['name']}.prod.{c['company']['domain']}"), dns_domain=f"prod.{c['company']['domain']}",
              cpu_count=str(h["cpus"]), cpu_core_count=str(h["cpus"]), ram=str(h["ram_mb"]), cpu_type="Intel",
              cpu_manufacturer="GenuineIntel", virtual="true", classification="Production", firewall_status="Intranet",
              hardware_status="retired" if retired else "installed", subcategory="Computer",
              location=sn.ref("cmn_location", "location", h["location"]), discovery_source="ServiceNow",
              install_status="7" if retired else "1", operational_status="6" if retired else "1",
              serial_number=f"ec2{_hex('serial', h['name'], n=17)}",
              object_id=f"i-0{_hex('instance', h['name'], n=16)}", category="Hardware")
        where[h["name"]] = ("cmdb_ci_linux_server", "host", h["name"])

    # relationships
    def rel(parent: tuple, child: tuple, kind: str) -> None:
        pt, pk, pn = parent
        ct, ck, cn = child
        sn.add("cmdb_rel_ci", {"sys_id": sn.sid("rel", f"{pk}:{pn}>{ck}:{cn}:{kind}"),
                               "parent": sn.ref(pt, pk, pn), "child": sn.ref(ct, ck, cn),
                               "type": {"link": f"{sn.base}cmdb_rel_type/{REL_TYPES[kind]}", "value": REL_TYPES[kind]},
                               "connection_strength": "always", "percent_outage": "", "port": "",
                               **sn.stamps(500 - len(sn.tables.get("cmdb_rel_ci", [])) % 300)})
    for b in c["business_services"]:
        for o in b["offerings"]:
            rel(("cmdb_ci_service_business", "business_service", b["name"]), ("service_offering", "offering", o["name"]),
                "Contains::Contained by")
            for d in o["depends_on"]:
                rel(("service_offering", "offering", o["name"]), where[d], "Depends on::Used by")
    for s in c["services"]:
        for d in s["depends_on"]:
            rel(where[s["name"]], where[d], "Depends on::Used by")
        for h in s["runs_on"]:
            rel(where[s["name"]], where[h], "Runs on::Runs")
    for p in c["platforms"]:
        f = _feed(p, "cmdb")
        for h in f.get("runs_on", p["runs_on"]):
            rel(where[p["name"]], where[h], "Runs on::Runs")
        if f.get("duplicate"):
            rel(where[f["duplicate"]["name"]], where[p["runs_on"][0]], "Runs on::Runs")
    for t in c["technical_services"]:
        for d in t["serves"]:
            rel(("cmdb_ci_service_technical", "tech_service", t["name"]), where[d], "Contains::Contained by")
    for a in c["business_applications"]:
        for d in a["serves"]:
            rel(where[d], ("cmdb_ci_business_app", "business_app", a["name"]), "Consumes::Consumed by")
    sn.tables["cmdb_rel_type"] = [{"sys_id": v, "name": k, "parent_descriptor": k.split("::")[0],
                                   "child_descriptor": k.split("::")[1], **sn.stamps(3000, "glide.maint")}
                                  for k, v in REL_TYPES.items()]
    return {t: {"result": rows} for t, rows in sn.tables.items()}


# --- Splunk ITSI ---------------------------------------------------------------------------------------------------

SEVERITY = {"info": (1, "#AED3E5", "#E3F0F6"), "normal": (2, "#99D18B", "#DCEFD7"), "low": (3, "#FFE98C", "#FFF4C5"),
            "medium": (4, "#FCB64E", "#FEE6C1"), "high": (5, "#F26A35", "#FBCBB9"), "critical": (6, "#B50101", "#E5A6A6")}


def _level(label: str, value: float) -> dict:
    v, colour, light = SEVERITY[label]
    return {"severityLabel": label, "severityValue": v, "thresholdValue": value, "severityColor": colour,
            "severityColorLight": light, "dynamicParam": 0}


def _thresholds(k: dict) -> dict:
    """ITSI threshold levels climb from the base severity; each applies from its value upwards. Higher is worse ("up"):
    base normal, then medium, high and critical as set. Lower is worse ("down"): base critical, then high, then normal. A KPI with
    no levels set keeps the base and no levels."""
    if k.get("direction") == "down":
        levels = ([_level("high", k["critical"])] if "high" in k else []) + [_level("normal", k.get("high", k["critical"]))]
        base = "critical"
    else:
        levels = [_level(x, k[x]) for x in ("medium", "high", "critical") if x in k]
        base = "normal"
    top = max([x["thresholdValue"] for x in levels] or [100])
    top = 100 if k.get("unit") == "%" else (1 if top < 1 else top * 1.5)
    v, colour, light = SEVERITY[base]
    return {"baseSeverityLabel": base, "baseSeverityValue": v, "baseSeverityColor": colour,
            "baseSeverityColorLight": light, "metricField": k["field"], "gaugeMin": 0, "gaugeMax": top,
            "renderBoundaryMin": 0, "renderBoundaryMax": top, "isMinStatic": True, "isMaxStatic": False, "search": "",
            "thresholdLevels": levels}


def itsi_service_id(name: str) -> str:
    """ITSI's id for the service it monitors `name` as; the incidents' alerts carry the same."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "itsi:service:" + name))


def itsi_kpi_id(name: str, title: str) -> str:
    """ITSI's id for a KPI on that service; the incidents' alerts carry the same."""
    return _hex("itsi", "kpi", name, title, n=24)


def itsi_kpis(name: str = "payments") -> dict[tuple[str, str], dict]:
    """The archetype's ITSI KPIs by (what it monitors, field), each with its ids: what the incidents' alerts fire on."""
    out = {}
    for s in load(name)["itsi"]["services"]:
        for k in s["kpis"]:
            out[(s["for"], k["field"])] = {**k, "service_id": itsi_service_id(s["for"]),
                                           "kpi_id": itsi_kpi_id(s["for"], k["title"])}
    return out


# --- the same people and paging ids, for the incidents' own records (Slack, PagerDuty) -------------------------------

def person(first: str, name: str = "payments") -> dict | None:
    """The archetype's person by the first or preferred name the incidents use, with the enterprise email single
    sign-on gives every tool, their title and team, and their PagerDuty user."""
    c = load(name)
    for p in c["people"]:
        if first.strip().lower() in {p["first"].lower(), (p.get("preferred") or "").lower()}:
            return {"key": p["key"], "name": _display(p), "email": _email(c, p), "title": p["title"], "team": p["team"],
                    "pagerduty": pagerduty_ref("user", p["key"], _display(p))}
    return None


def pagerduty_ref(kind: str, key: str, summary: str) -> dict:
    """A PagerDuty reference with the id the estate's PagerDuty feed gives the same thing."""
    return {"id": _pd_id(kind, key), "type": f"{kind}_reference", "summary": summary}


def paging_for(team: str, name: str = "payments") -> dict:
    """A team's escalation policy and the schedule its first rule pages, as references; {} when it has none."""
    pd = load(name)["pagerduty"]
    ep = next((e for e in pd["escalation_policies"] if e.get("team") == team), None)
    if not ep:
        return {}
    first = next((t["schedule"] for t in ep["rules"][0]["targets"] if "schedule" in t), None)
    return {"escalation_policy": pagerduty_ref("escalation_policy", ep["name"], ep["name"]),
            **({"schedule": pagerduty_ref("schedule", first, first)} if first else {})}


@functools.lru_cache(maxsize=4)
def _feeds_of(name: str, mtime: float) -> dict:
    return feeds(name)


def _built(feed: str, name: str = "payments") -> dict:
    return _feeds_of(name, (ARCHETYPES / f"{name}.yaml").stat().st_mtime)[feed]


def cmdb_ci(ci: str, name: str = "payments") -> dict | None:
    """A CI by name as a reference with display values (sys_id and name): the same sys_id as the estate's CMDB feed."""
    for table, body in _built("cmdb", name).items():
        if table.startswith("cmdb_ci_") and table not in ("cmdb_ci_service_business",):
            for r in body["result"]:
                if r.get("name") == ci:
                    return {"display_value": ci, "value": r["sys_id"],
                            "link": f"https://{load(name)['company']['servicenow_instance']}.service-now.com/api/now/table/{table}/{r['sys_id']}"}
    return None


def pagerduty_user(user_id: str, name: str = "payments") -> dict | None:
    """A PagerDuty user as GET /users/{id} returns it (its contact methods and notification rules left out): the
    estate's PagerDuty feed's own record, with the enterprise email single sign-on gave it."""
    u = next((u for u in _built("pagerduty", name)["users"]["users"] if u["id"] == user_id), None)
    return {k: v for k, v in u.items() if k not in ("contact_methods", "notification_rules")} if u else None


def pagerduty_service(for_: str, name: str = "payments") -> dict | None:
    s = next((s for s in load(name)["pagerduty"]["services"] if s.get("for") == for_), None)
    return pagerduty_ref("service", s["name"], s["name"]) if s else None


def itsi(c: dict) -> list[dict]:
    teams = {t["key"]: t for t in c["teams"]}
    by_name = {x["name"]: x for x in c["services"] + c["platforms"]}
    t = lambda d: _ago(c, d).strftime("%Y-%m-%d %H:%M:%S.%f")   # noqa: E731
    out = []
    for i, s in enumerate(c["itsi"]["services"]):
        thing = by_name.get(s["for"], {})
        if _feed(thing, "itsi").get("skip"):
            continue
        title = s.get("title") or _feed(thing, "itsi").get("title") or s["for"]
        key = itsi_service_id(s["for"])
        kpis = [{"_key": f"SHKPI-{key}", "title": "ServiceHealthScore", "type": "service_health", "service_id": key,
                 "unit": "", "urgency": "11", "search_type": "service_health", "threshold_field": "aggregate",
                 "aggregate_statop": "avg", "entity_statop": "avg", "alert_on": "aggregate", "alert_period": "1",
                 "search_alert_earliest": "15", "alert_lag": "30", "enabled": 1,
                 "aggregate_thresholds": _thresholds({"field": "aggregate", "direction": "down", "high": 60, "critical": 40}),
                 "entity_thresholds": {**_thresholds({"field": "aggregate"}), "thresholdLevels": []},
                 "time_variate_thresholds": False}]
        for k in s["kpis"]:
            th = _thresholds(k)
            kpis.append({
                "_key": itsi_kpi_id(s["for"], k["title"]), "title": k["title"], "description": "",
                "type": "kpi_primary", "service_id": key, "search_type": "adhoc",
                "base_search": f"| mstats avg({k['field']}) AS {k['field']} WHERE index=kestrel_metrics "
                               f"AND service=\"{s['for']}\" BY host span=1m",
                "kpi_base_search": "", "threshold_field": k["field"], "entity_statop": "avg", "aggregate_statop": "avg",
                "unit": k.get("unit", ""), "urgency": "8", "alert_on": "aggregate", "alert_period": "1",
                "search_alert_earliest": "5", "alert_lag": "30", "cron_schedule": "* * * * *",
                "is_entity_breakdown": False, "is_service_entity_filter": True, "entity_id_fields": "host",
                "entity_breakdown_id_field": "host", "entity_alias_filtering_fields": None,
                "datamodel": {"object": "", "datamodel": "", "field": "", "owner_field": ""}, "datamodel_filter": [],
                "tz_offset": None, "enabled": 1, "target": "", "gap_severity": "unknown", "gap_severity_value": "-1",
                "gap_severity_color": "#CCCCCC", "gap_severity_color_light": "#EEEEEE",
                "backfill_enabled": False, "backfill_earliest_time": "-7d",
                "adaptive_thresholds_is_enabled": False, "adaptive_thresholding_training_window": "-7d",
                "anomaly_detection_is_enabled": False, "cohesive_anomaly_detection_is_enabled": False,
                "anomaly_detection_alerting_enabled": False, "anomaly_detection_training_window": "-7d",
                "aggregate_outlier_detection_enabled": False,
                "aggregate_thresholds": th, "entity_thresholds": {**th, "thresholdLevels": []},
                "time_variate_thresholds": False,
                "time_variate_thresholds_specification": {"policies": {"default_policy": {
                    "title": "Default", "policy_type": "static", "aggregate_thresholds": th,
                    "entity_thresholds": {**th, "thresholdLevels": []}, "time_blocks": []}}},
            })
        out.append({
            "_key": key, "object_type": "service", "title": title, "description": thing.get("description", ""),
            "enabled": 1, "sec_grp": "default_itsi_security_group", "base_service_template_id": "",
            "service_tags": {"tags": [teams[thing["team"]]["cmdb"]] if thing.get("team") else [], "template_tags": []},
            "entity_rules": [{"rule_condition": "AND", "rule_items": [
                {"field": "service", "rule_type": "matches", "value": s["for"], "field_type": "info"}]}],
            "services_depends_on": [], "services_depending_on_me": [], "kpis": kpis,
            "create_by": "admin", "create_source": "manual", "create_time": t(400 + i * 30),
            "mod_source": "manual", "mod_time": t(3 + i * 5), "_owner": "nobody", "_user": "nobody", "_version": "5.0.0",
        })
    return out


# --- Workday (staffing v6) -----------------------------------------------------------------------------------------

def workday(c: dict) -> dict[str, dict]:
    tenant = c["company"]["workday_tenant"]
    base = f"https://wd5-services1.myworkday.com/ccx/api/staffing/v6/{tenant}"
    people = {p["key"]: p for p in c["people"]}
    teams = {t["key"]: t for t in c["teams"]}
    wid = lambda *parts: _hex("wd", *parts)   # noqa: E731

    def org(key: str) -> dict:
        t = teams[key]
        m = people.get(t.get("manager"))
        return {"id": wid("org", key), "descriptor": f"{t['workday']} ({_display(m)})" if m else t["workday"],
                "Organization_Reference_ID": "SUP-" + "-".join(w[:4].upper() for w in t["workday"].split()[:3])}

    def worker(p: dict, n: int, dup: dict | None = None) -> dict:
        d = dup or {}
        title = d.get("title", p["title"])
        loc = p["location"]
        country = {"New York": ("United States of America", "USA"), "Austin": ("United States of America", "USA"),
                   "Toronto": ("Canada", "CAN"), "Berlin": ("Germany", "DEU"), "Lisbon": ("Portugal", "PRT"),
                   "London": ("United Kingdom", "GBR"), "Bengaluru": ("India", "IND")}[loc]
        tag = "dup" if dup else ""
        return {
            "id": wid("worker", p["key"], tag), "descriptor": _display(p),
            "workerId": (f"C{30100 + n * 3}" if dup else str(21000 + n * 13)), "prehireId": "",
            "workerType": {"id": wid("type", d.get("worker_type", "Employee")),
                           "descriptor": d.get("worker_type", "Employee"),
                           "href": f"{base}/values/workerType/{wid('type', d.get('worker_type', 'Employee'))}"},
            "person": {"id": wid("person", p["key"], tag),
                       "email": _email(c, p) if not dup else f"{p['first'].lower()}.{p['last'].lower()}.ext@{c['company']['domain']}",
                       "phone": f"+1 (212) 555-{1000 + n * 37:04d}"},
            "primaryJob": {
                "id": wid("job", p["key"], tag), "descriptor": f"{title} - {_display(p)}",
                "Position_ID": f"P-{4000 + n * 11:06d}", "businessTitle": title,
                "jobProfile": {"id": wid("profile", title), "descriptor": title,
                               "Job_Profile_ID": "JP-" + "".join(w[0] for w in title.replace(",", "").split()).upper()},
                "jobType": {"descriptor": "Contractor" if dup else "Professional",
                            "Job_Type_Name_ID": "Contractor" if dup else "Professional"},
                "supervisoryOrganization": org(d.get("team", p["team"])),
                "location": {"id": wid("loc", loc), "descriptor": loc, "Location_ID": "LOC-" + loc[:3].upper(),
                             "country": {"descriptor": country[0], "ISO_3166-1_Alpha-3_Code": country[1]}},
                "workSpace": {"id": wid("space", p["key"]), "descriptor": f"{loc[:3].upper()}-{3 + n % 4}-{100 + n * 7}",
                              "Location_ID": f"WS-{loc[:3].upper()}-{3 + n % 4}-{100 + n * 7}",
                              "locationChain": f"{loc} > Floor {3 + n % 4}"}},
            "additionalJobs": [],
        }

    workers = []
    for n, p in enumerate(c["people"]):
        if p.get("left"):
            continue   # terminated workers are not returned without includeTerminatedWorkers
        workers.append(worker(p, n))
        dup = _feed(p, "workday").get("duplicate")
        if dup:
            workers.append(worker(p, n, dup))
    orgs = []
    for t in c["teams"]:
        if not t.get("workday"):
            continue
        o = org(t["key"])
        m = people.get(t.get("manager"))
        orgs.append({**o, "name": t["workday"], "code": o["Organization_Reference_ID"], "inactive": False,
                     "managers": [{"id": wid("worker", m["key"], ""), "descriptor": _display(m)}] if m else []})
    return {"workers": {"total": len(workers), "data": workers},
            "supervisoryOrganizations": {"total": len(orgs), "data": orgs}}


# --- PagerDuty -----------------------------------------------------------------------------------------------------

def pagerduty(c: dict) -> dict[str, dict]:
    api, web = "https://api.pagerduty.com", f"https://{c['company']['pagerduty_subdomain']}.pagerduty.com"
    people = {p["key"]: p for p in c["people"]}
    teams = {t["key"]: t for t in c["teams"]}
    pd = c["pagerduty"]
    iso = lambda d: _ago(c, d).astimezone(timezone(timedelta(hours=-5))).isoformat(timespec="seconds")   # noqa: E731

    def ref(kind: str, key: str, summary: str, path: str, webpath: str | None) -> dict:
        i = _pd_id(kind, key)
        r = {"id": i, "type": f"{kind}_reference", "summary": summary, "self": f"{api}/{path}/{i}"}
        if webpath:
            r["html_url"] = f"{web}/{webpath}/{i}"
        return r

    user_ref = lambda k: ref("user", k, _display(people[k]), "users", "users")                          # noqa: E731
    team_ref = lambda k: ref("team", k, teams[k]["pagerduty"], "teams", "teams")                       # noqa: E731
    sched_ref = lambda n: ref("schedule", n, n, "schedules", "schedules")                              # noqa: E731
    ep_ref = lambda n: ref("escalation_policy", n, n, "escalation_policies", "escalation_policies")    # noqa: E731
    svc_ref = lambda n: ref("service", n, n, "services", "service-directory")                         # noqa: E731

    def obj(r: dict, kind: str) -> dict:
        return {"id": r["id"], "type": kind, "summary": r["summary"], "self": r["self"], "html_url": r["html_url"]}

    def page(kind: str, rows: list) -> dict:
        return {kind: rows, "limit": 100, "offset": 0, "more": False, "total": None}

    pd_teams = [t for t in c["teams"] if t.get("pagerduty")]
    on_pd = {u for s in pd["schedules"] for layer in s["layers"] for u in layer["users"]}
    on_pd |= {r["targets"][0]["user"] for e in pd["escalation_policies"] for r in e["rules"] if "user" in r["targets"][0]}
    on_pd |= {p["key"] for p in c["people"] if teams[p["team"]].get("pagerduty") and not p.get("left")}

    users = []
    for n, k in enumerate(sorted(on_pd, key=list(people).index)):
        p = people[k]
        r = user_ref(k)
        cm = lambda kind, label: {"id": _pd_id(kind, k), "type": f"{kind}_reference", "summary": label,   # noqa: E731
                                  "self": f"{api}/users/{r['id']}/contact_methods/{_pd_id(kind, k)}"}
        users.append({**obj(r, "user"), "name": r["summary"], "email": _email(c, p),
                      "time_zone": p.get("time_zone", c["company"]["time_zone"]),
                      "color": ["green", "purple", "teal", "orange", "red", "blue", "brown"][n % 7],
                      "role": "admin" if any(t.get("manager") == k for t in pd_teams) else "user",
                      "avatar_url": "https://pd-static-assets.pagerduty.com/users/blank-avatar.png",
                      "description": None, "invitation_sent": False, "created_via_sso": True, "job_title": p["title"],
                      "contact_methods": [cm("email_contact_method", "Default"), cm("phone_contact_method", "Mobile"),
                                          cm("push_notification_contact_method", "iPhone")],
                      "notification_rules": [{"id": _pd_id("rule", k), "type": "assignment_notification_rule_reference",
                                              "summary": "Default", "self": f"{api}/users/{r['id']}/notification_rules/{_pd_id('rule', k)}",
                                              "html_url": None}],
                      "teams": [team_ref(p["team"])] if teams[p["team"]].get("pagerduty") else []})

    out: dict[str, dict] = {}
    schedules = []
    for s in pd["schedules"]:
        r = sched_ref(s["name"])
        eps = [ep_ref(e["name"]) for e in pd["escalation_policies"]
               if any(x["targets"][0].get("schedule") == s["name"] for x in e["rules"])]
        listed = {**obj(r, "schedule"), "name": s["name"], "time_zone": s["time_zone"], "description": None,
                  "escalation_policies": eps,
                  "users": [user_ref(u) for u in dict.fromkeys(u for layer in s["layers"] for u in layer["users"])],
                  "teams": [team_ref(s["team"])] if s.get("team") else []}
        schedules.append(listed)
        layers = []
        for layer in s["layers"]:
            restrictions = [{"type": "weekly_restriction", "start_time_of_day": w["from"], "start_day_of_week": w["day"],
                             "duration_seconds": int(w["hours"] * 3600)} for w in layer.get("weekly", [])]
            if "daily" in layer:
                restrictions.append({"type": "daily_restriction", "start_time_of_day": layer["daily"]["from"],
                                     "duration_seconds": int(layer["daily"]["hours"] * 3600)})
            layers.append({"id": _pd_id("layer", s["name"], layer["name"]), "name": layer["name"],
                           "start": layer["start"], "end": None, "rotation_virtual_start": layer["start"],
                           "rotation_turn_length_seconds": layer["turn_hours"] * 3600,
                           "users": [{"user": user_ref(u)} for u in layer["users"]], "restrictions": restrictions,
                           "rendered_schedule_entries": [], "rendered_coverage_percentage": None})
        out[f"schedules-{r['id']}"] = {"schedule": {
            **listed, "schedule_layers": layers,
            "overrides_subschedule": {"name": "Overrides", "rendered_schedule_entries": [], "rendered_coverage_percentage": None},
            "final_schedule": {"name": "Final Schedule", "rendered_schedule_entries": [], "rendered_coverage_percentage": None}}}
        out[f"schedules-{r['id']}-overrides"] = {"overrides": [
            {"id": _pd_id("override", s["name"], o["start"]), "start": o["start"], "end": o["end"], "user": user_ref(o["user"])}
            for o in s.get("overrides", [])]}

    eps = []
    for e in pd["escalation_policies"]:
        r = ep_ref(e["name"])
        rules = []
        for n, rule in enumerate(e["rules"]):
            t = rule["targets"][0]
            rules.append({"id": _pd_id("escalation_rule", e["name"], str(n)), "escalation_delay_in_minutes": rule["delay"],
                          "targets": [sched_ref(t["schedule"]) if "schedule" in t else user_ref(t["user"])]})
        eps.append({**obj(r, "escalation_policy"), "name": e["name"], "description": "",
                    "on_call_handoff_notifications": "if_has_services", "num_loops": e["loops"],
                    "escalation_rules": rules,
                    "services": [svc_ref(sv["name"]) for sv in pd["services"] if sv["escalation_policy"] == e["name"]],
                    "teams": [team_ref(e["team"])] if e.get("team") else []})

    services = []
    by_name = {x["name"]: x for x in c["services"] + c["platforms"]}
    for n, s in enumerate(pd["services"]):
        thing = by_name.get(s.get("for", ""), {})
        if _feed(thing, "pagerduty").get("skip"):
            continue
        r = svc_ref(s["name"])
        ep = next(e for e in pd["escalation_policies"] if e["name"] == s["escalation_policy"])
        services.append({**obj(r, "service"), "name": s["name"], "description": thing.get("description"),
                         "auto_resolve_timeout": 14400, "acknowledgement_timeout": 1800,
                         "created_at": iso(700 - n * 37), "status": "active",
                         "last_incident_timestamp": iso(3 + n * 11) if s.get("for") else None,
                         "alert_creation": "create_alerts_and_incidents", "alert_grouping_parameters": {"type": "intelligent"},
                         "integrations": [ref("generic_events_api_inbound_integration", s["name"], "Splunk ITSI",
                                              f"services/{r['id']}/integrations", f"services/{r['id']}/integrations")],
                         "escalation_policy": ep_ref(ep["name"]),
                         "teams": [team_ref(ep["team"])] if ep.get("team") else [],
                         "incident_urgency_rule": {"type": "constant", "urgency": "high"},
                         "support_hours": None, "scheduled_actions": [],
                         "auto_pause_notifications_parameters": {"enabled": False, "timeout": None},
                         "addons": [], "response_play": None})

    out["services"] = page("services", services)
    out["escalation_policies"] = page("escalation_policies", eps)
    out["schedules"] = page("schedules", schedules)
    out["users"] = page("users", users)
    out["teams"] = page("teams", [{**obj(team_ref(t["key"]), "team"), "name": t["pagerduty"], "description": None}
                                  for t in pd_teams])
    for t in pd_teams:
        out[f"teams-{team_ref(t['key'])['id']}-members"] = page("members", [
            {"user": user_ref(p["key"]), "role": "manager" if t.get("manager") == p["key"] else "responder"}
            for p in c["people"] if p["team"] == t["key"] and p["key"] in on_pd])
    return out


# --- into the lake -------------------------------------------------------------------------------------------------

# --- Backstage software catalog ----------------------------------------------------------------------------------
# GET /api/catalog/entities?filter=kind=<kind> returns a bare array of final entities (processed and stitched), one file
# per kind here. The current /entities/by-query wraps the same items in {"items", "totalItems", "pageInfo"}; pageInfo
# is an object, which Lore's reader does not unwrap, so the collector pulls the array form.

BS_API = "backstage.io/v1alpha1"
BS_UID = uuid.UUID("6f1b2a3c-4d5e-4f60-8a71-92b3c4d5e6f7")      # one namespace, so a ref renders the same uid each time
BS_RESOURCE_TYPE = {"postgresql": "database", "redis": "cache", "kafka": "message-queue", "kubernetes": "kubernetes-cluster"}


def _bs_ref(kind: str, name: str) -> str:
    return f"{kind}:default/{name}"


def _bs_definition(api: dict) -> str:
    """The API's definition text in the format its type names, with the base URL where the format puts it."""
    name, desc, ep = api["name"], api.get("description", ""), api["endpoint"]
    if api["type"] == "openapi":
        return (f"openapi: 3.0.3\ninfo:\n  title: {name}\n  description: {desc}\n  version: 1.0.0\nservers:\n"
                f"  - url: {ep}\npaths: {{}}\n")
    if api["type"] == "asyncapi":
        host, _, channel = ep.partition("/")
        return (f"asyncapi: 2.6.0\ninfo:\n  title: {name}\n  description: {desc}\n  version: 1.0.0\nservers:\n"
                f"  production:\n    url: {host}\n    protocol: kafka\nchannels:\n  {channel}:\n    description: {desc}\n")
    pkg = name.replace("-", ".")
    return f'syntax = "proto3";\n\n// {desc}\n// Served at {ep}\npackage kestrel.{pkg};\n'


def backstage(c: dict) -> dict[str, list]:
    org, web = c["company"]["github_org"], c["company"]["backstage_url"]
    bs = c.get("backstage") or {}
    teams = {t["key"]: t for t in c["teams"]}
    group_of = lambda key: teams[key].get("backstage") if key in teams else key   # noqa: E731  a team key, or a group's own name
    bs_name = lambda s: _feed(s, "backstage").get("name", s["name"])   # noqa: E731

    entities: dict[str, dict] = {}        # ref -> entity
    edges: list[tuple[str, str, str]] = []  # (source ref, relation type, target ref)
    REVERSE = {"ownedBy": "ownerOf", "partOf": "hasPart", "providesApi": "apiProvidedBy", "consumesApi": "apiConsumedBy",
               "dependsOn": "dependencyOf", "memberOf": "hasMember", "childOf": "parentOf"}

    def add(kind: str, name: str, spec: dict, description: str | None = None, repo: str | None = None,
            title: str | None = None, links: list | None = None, tags: list | None = None) -> str:
        ref = _bs_ref(kind.lower(), name)
        location = f"url:https://github.com/{repo}/blob/main/catalog-info.yaml" if repo else f"url:{web}/catalog/org.yaml"
        annotations = {"backstage.io/managed-by-location": location, "backstage.io/managed-by-origin-location": location}
        if repo:
            annotations["backstage.io/source-location"] = f"url:https://github.com/{repo}/"
            annotations["github.com/project-slug"] = repo
        meta: dict = {"namespace": "default", "annotations": annotations, "name": name,
                      "uid": str(uuid.uuid5(BS_UID, ref)), "etag": _hex("etag", ref, n=32)}
        if title:
            meta["title"] = title
        if description:
            meta["description"] = description
        if tags:
            meta["tags"] = tags
        if links:
            meta["links"] = links
        entities[ref] = {"apiVersion": BS_API, "kind": kind, "metadata": meta, "spec": spec}
        return ref

    def link(src: str, rel: str, dst: str) -> None:
        edges.append((src, rel, dst))

    # domains from the lines of business, systems from the business applications
    lob_owner = {}
    for lob in c["lines_of_business"]:
        if not lob.get("backstage"):
            continue
        head = next(p for p in c["people"] if p["key"] == lob["head"])
        lob_owner[lob["backstage"]] = group_of(head["team"])
        ref = add("Domain", lob["backstage"], {"owner": _bs_ref("group", lob_owner[lob["backstage"]]), "type": "product-area"},
                  title=lob["name"])
        link(ref, "ownedBy", _bs_ref("group", lob_owner[lob["backstage"]]))
    system_of: dict[str, str] = {}
    for a in c["business_applications"]:
        f = _feed(a, "backstage")
        if not f.get("name"):
            continue
        owner = next(p for p in c["people"] if p["key"] == a["owner"])
        spec = {"owner": _bs_ref("group", group_of(owner["team"])), "domain": _bs_ref("domain", f["domain"]), "type": "product"}
        ref = add("System", f["name"], spec, title=a["name"])
        link(ref, "ownedBy", spec["owner"])
        link(ref, "partOf", spec["domain"])
        for s in a["serves"]:
            system_of[s] = f["name"]

    # the APIs, owned by the component that provides them
    apis = {a["name"]: a for a in c.get("apis", [])}
    provider = {api: s for s in c["services"] for api in s.get("provides_apis", [])}
    for api in apis.values():
        s = provider[api["name"]]
        owner = _feed(s, "backstage").get("owner", s["team"])
        spec = {"type": api["type"], "lifecycle": "production", "owner": _bs_ref("group", group_of(owner)),
                "definition": _bs_definition(api)}
        system = _feed(s, "backstage").get("system", system_of.get(s["name"]))
        if system:
            spec["system"] = _bs_ref("system", system)
        ref = add("API", api["name"], spec, description=api.get("description"),
                  links=[{"url": api["endpoint"] if "://" in api["endpoint"] else f"https://{api['endpoint']}",
                          "title": "Endpoint", "type": "endpoint"}])
        link(ref, "ownedBy", spec["owner"])
        if system:
            link(ref, "partOf", spec["system"])

    # resources from the platforms, and the catalog's own
    platform_names = {p["name"] for p in c["platforms"] if not _feed(p, "backstage").get("skip")}
    for p in c["platforms"]:
        f = _feed(p, "backstage")
        if f.get("skip"):
            continue
        spec = {"type": f.get("type", BS_RESOURCE_TYPE[p["product"]]), "owner": _bs_ref("group", group_of(p["team"]))}
        ref = add("Resource", p["name"], spec, description=p["description"])
        link(ref, "ownedBy", spec["owner"])
    for r in bs.get("resources", []):
        spec = {"type": r["type"], "owner": _bs_ref("group", r["owner"])}
        if r.get("system"):
            spec["system"] = _bs_ref("system", r["system"])
        ref = add("Resource", r["name"], spec, description=r.get("description"))
        link(ref, "ownedBy", spec["owner"])
        if r.get("system"):
            link(ref, "partOf", spec["system"])
        platform_names.add(r["name"])

    # components from the services, and the catalog's own
    def component(name: str, spec: dict, description: str, repo: str) -> None:
        ref = add("Component", name, spec, description=description, repo=repo)
        link(ref, "ownedBy", spec["owner"])
        if "system" in spec:
            link(ref, "partOf", spec["system"])
        for d in spec.get("dependsOn", []):
            link(ref, "dependsOn", d)
        for a in spec.get("providesApis", []):
            link(ref, "providesApi", a)
        for a in spec.get("consumesApis", []):
            link(ref, "consumesApi", a)

    service_name = {s["name"]: bs_name(s) for s in c["services"] if not _feed(s, "backstage").get("skip")}
    for s in c["services"]:
        f = _feed(s, "backstage")
        if f.get("skip"):
            continue
        depends = [_bs_ref("resource", d) for d in s["depends_on"] if d in platform_names]
        depends += [_bs_ref("component", service_name[d]) for d in s["depends_on"] if d in service_name]
        spec = {"type": "cronjob" if s.get("kind") == "job" else "service", "lifecycle": f.get("lifecycle", "production"),
                "owner": _bs_ref("group", group_of(f.get("owner", s["team"])))}
        system = f.get("system", system_of.get(s["name"]))
        if system:
            spec["system"] = _bs_ref("system", system)
        if depends:
            spec["dependsOn"] = depends
        if s.get("provides_apis"):
            spec["providesApis"] = [_bs_ref("api", a) for a in s["provides_apis"]]
        consumes = f.get("consumes_apis", s.get("consumes_apis"))
        if consumes:
            spec["consumesApis"] = [_bs_ref("api", a) for a in consumes]
        component(bs_name(s), spec, s["description"], s.get("repo", f"{org}/{s['name']}"))
    for x in bs.get("components", []):
        spec = {"type": x["type"], "lifecycle": x.get("lifecycle", "production"), "owner": _bs_ref("group", x["owner"])}
        if x.get("system"):
            spec["system"] = _bs_ref("system", x["system"])
        if x.get("depends_on"):
            spec["dependsOn"] = [_bs_ref("resource" if d in platform_names else "component", d) for d in x["depends_on"]]
        if x.get("consumes_apis"):
            spec["consumesApis"] = [_bs_ref("api", a) for a in x["consumes_apis"]]
        component(x["name"], spec, x["description"], x.get("repo", f"{org}/{x['name']}"))

    # groups from the teams and the catalog's own parents, users from the people
    children: dict[str, list[str]] = {}
    parents = {g["name"]: g for g in bs.get("groups", [])}
    for t in c["teams"]:
        if t.get("backstage") and t.get("parent"):
            children.setdefault(t["parent"], []).append(t["backstage"])
    for g in parents.values():
        if g.get("parent"):
            children.setdefault(g["parent"], []).append(g["name"])
    members: dict[str, list[str]] = {}
    for p in c["people"]:   # synced from single sign-on and never pruned: people who have left are still here
        grp = teams[p["team"]].get("backstage")
        uname = _email(c, p).split("@")[0]
        spec = {"profile": {"displayName": _display(p), "email": _email(c, p)},
                "memberOf": [_bs_ref("group", grp)] if grp else []}
        ref = add("User", uname, spec)
        if grp:
            link(ref, "memberOf", _bs_ref("group", grp))
            members.setdefault(grp, []).append(_bs_ref("user", uname))
    for t in c["teams"]:
        g = t.get("backstage")
        if not g:
            continue
        spec = {"type": "team", "profile": {"displayName": t["cmdb"], "email": f"{t['key']}@{c['company']['domain']}"},
                "children": [_bs_ref("group", x) for x in children.get(g, [])], "members": members.get(g, [])}
        if t.get("parent"):
            spec["parent"] = _bs_ref("group", t["parent"])
        ref = add("Group", g, spec)
        if t.get("parent"):
            link(ref, "childOf", spec["parent"])
    for g in parents.values():
        spec = {"type": "business-unit" if g.get("parent") else "root", "profile": {"displayName": g["display"]},
                "children": [_bs_ref("group", x) for x in children.get(g["name"], [])]}
        if g.get("parent"):
            spec["parent"] = _bs_ref("group", g["parent"])
        ref = add("Group", g["name"], spec)
        if g.get("parent"):
            link(ref, "childOf", spec["parent"])

    # relations, both ways, sorted as the catalog sorts them
    rels: dict[str, list[dict]] = {ref: [] for ref in entities}
    for src, rel, dst in edges:
        rels[src].append({"type": rel, "targetRef": dst})
        if dst in rels:
            rels[dst].append({"type": REVERSE[rel], "targetRef": src})
    for ref, e in entities.items():
        e["relations"] = sorted(rels[ref], key=lambda r: (r["type"], r["targetRef"]))
    out: dict[str, list] = {}
    for kind in ("Component", "API", "System", "Domain", "Resource", "Group", "User"):
        out[f"{kind.lower()}s"] = [e for e in entities.values() if e["kind"] == kind]
    return out


# --- Terraform state -----------------------------------------------------------------------------------------------
# terraform show -json of the production workspace: format_version, terraform_version and values, whose root_module
# holds every resource with its address, type, name, provider, schema_version, values and depends_on (the state
# encoder writes depends_on as a list of addresses relative to the module). Every host of the archetype that is not a
# node of the cluster is an aws_instance whose id is the one the CMDB's discovery recorded as object_id.

TF_PROVIDER = "registry.terraform.io/hashicorp/aws"


def _tf_addr(rtype: str, name: str) -> str:
    return f"{rtype}.{name.replace('-', '_')}"


def terraform(c: dict) -> dict[str, dict]:
    tf = c["terraform"]
    acct, region = c["company"]["aws_account"], c["company"]["aws_region"]
    runs = {h: p for p in c["platforms"] for h in p["runs_on"]}      # host -> the platform on it
    cluster = next(p for p in c["platforms"] if p["product"] == "kubernetes")
    nodes = set(cluster["runs_on"])
    resources: list[dict] = []

    def tags(name: str, service: str | None, team: str | None, extra: dict | None = None) -> dict:
        t = {"Name": name, "environment": tf["workspace"], "managed-by": "terraform", "cost_center": tf["cost_center"]}
        if service:
            t["service"] = service
        if team:
            t["team"] = team
        for k, v in (extra or {}).items():
            if v is None:
                t.pop(k, None)
            else:
                t[k] = v
        return dict(sorted(t.items()))

    def res(rtype: str, name: str, values: dict, depends: list[str] | None = None, schema: int = 0) -> dict:
        r = {"address": _tf_addr(rtype, name), "mode": "managed", "type": rtype, "name": name.replace("-", "_"),
             "provider_name": TF_PROVIDER, "schema_version": schema, "values": values,
             "sensitive_values": {k: {} if isinstance(v, dict) else [] if isinstance(v, list) else False
                                  for k, v in values.items() if isinstance(v, (dict, list))}}
        if depends:
            r["depends_on"] = sorted(depends)
        resources.append(r)
        return r

    arn = lambda svc, rest: f"arn:aws:{svc}:{region}:{acct}:{rest}"   # noqa: E731

    # the network
    net = tf["network"]
    vpc_id = f"vpc-0{_hex('vpc', net['vpc']['name'], n=16)}"
    res("aws_vpc", net["vpc"]["name"], {"id": vpc_id, "arn": arn("ec2", f"vpc/{vpc_id}"), "cidr_block": net["vpc"]["cidr"],
                                        "enable_dns_hostnames": True, "enable_dns_support": True, "instance_tenancy": "default",
                                        "tags": tags(net["vpc"]["name"], None, "platform-infra"),
                                        "tags_all": tags(net["vpc"]["name"], None, "platform-infra")}, schema=1)
    subnet_ids, subnet_of, az_of = {}, {}, {}
    for s in net["subnets"]:
        sid = f"subnet-0{_hex('subnet', s['name'], n=16)}"
        subnet_ids[s["name"]] = sid
        prefix = ".".join(s["cidr"].split(".")[:3])
        subnet_of[prefix], az_of[s["name"]] = s["name"], s["az"]
        res("aws_subnet", s["name"], {"id": sid, "arn": arn("ec2", f"subnet/{sid}"), "vpc_id": vpc_id, "cidr_block": s["cidr"],
                                      "availability_zone": s["az"], "map_public_ip_on_launch": False,
                                      "tags": tags(s["name"], None, "platform-infra"), "tags_all": tags(s["name"], None, "platform-infra")},
            depends=[_tf_addr("aws_vpc", net["vpc"]["name"])], schema=1)
    sg_ids = {}
    for g in net["security_groups"]:
        gid = f"sg-0{_hex('sg', g, n=16)}"
        sg_ids[g] = gid
        res("aws_security_group", g, {"id": gid, "arn": arn("ec2", f"security-group/{gid}"), "name": f"pay-prod-{g}", "vpc_id": vpc_id,
                                      "description": f"{g} tier", "tags": tags(f"pay-prod-{g}", None, "platform-infra"),
                                      "tags_all": tags(f"pay-prod-{g}", None, "platform-infra")},
            depends=[_tf_addr("aws_vpc", net["vpc"]["name"])], schema=1)

    def sg_for(name: str) -> str:
        for g in net["security_groups"]:
            if name.startswith(g) or (g == "pgsql" and name.startswith("ledger-pg")):
                return g
        return "edge"

    def instance(name: str, ip: str, os_name: str, itype: str, service: str | None, team: str | None, extra: dict | None) -> None:
        subnet = subnet_of[".".join(ip.split(".")[:3])]
        iid = f"i-0{_hex('instance', name, n=16)}"                   # the id the CMDB's discovery recorded
        ami = f"ami-0{_hex('ami', os_name, n=16)}"
        values = {"id": iid, "arn": arn("ec2", f"instance/{iid}"), "ami": ami, "instance_type": itype,
                  "availability_zone": az_of[subnet], "subnet_id": subnet_ids[subnet],
                  "vpc_security_group_ids": [sg_ids[sg_for(name)]], "private_ip": ip,
                  "private_dns": f"ip-{ip.replace('.', '-')}.ec2.internal", "public_ip": "", "public_dns": "",
                  "instance_state": "running", "ebs_optimized": True, "monitoring": True,
                  "tags": tags(name, service, team, extra), "tags_all": tags(name, service, team, extra)}
        res("aws_instance", name, values, depends=[_tf_addr("aws_subnet", subnet), _tf_addr("aws_security_group", sg_for(name))], schema=1)

    for h in c["hosts"]:
        if h.get("retired") or h["name"] in nodes:
            continue          # destroyed, or a node the managed node group owns
        p = runs.get(h["name"])
        kind = "ledger" if h["name"].startswith("ledger") else h["name"].split("-")[0]
        instance(h["name"], h["ip"], h["os"], tf["instance_types"].get(kind, "m6i.xlarge"), p["name"] if p else None,
                 p["team"] if p else None, _feed(h, "terraform").get("tags"))

    # the cluster and its node group
    cl_name = cluster["name"]
    cl_subnets = [subnet_ids[s["name"]] for s in net["subnets"] if "-app-" in s["name"]]
    res("aws_eks_cluster", cl_name, {
        "id": cl_name, "arn": arn("eks", f"cluster/{cl_name}"), "name": cl_name, "version": cluster["version"],
        "platform_version": "eks.12", "status": "ACTIVE", "endpoint": f"https://{_hex('eks', cl_name, n=32).upper()}.gr7.{region}.eks.amazonaws.com",
        "created_at": _ago(c, 900).isoformat().replace("+00:00", "Z"), "role_arn": f"arn:aws:iam::{acct}:role/{cl_name}-cluster",
        "vpc_config": [{"subnet_ids": cl_subnets, "security_group_ids": [sg_ids["eks-nodes"]], "vpc_id": vpc_id,
                        "endpoint_private_access": True, "endpoint_public_access": False, "public_access_cidrs": []}],
        "tags": tags(cl_name, cl_name, cluster["team"]), "tags_all": tags(cl_name, cl_name, cluster["team"])},
        depends=[_tf_addr("aws_subnet", s["name"]) for s in net["subnets"] if "-app-" in s["name"]] + [_tf_addr("aws_security_group", "eks-nodes")])
    ng = tf["node_group"]
    res("aws_eks_node_group", ng["name"], {
        "id": f"{cl_name}:{ng['name']}", "arn": arn("eks", f"nodegroup/{cl_name}/{ng['name']}/{_hex('ng', cl_name, n=8)}-{_hex('ng2', cl_name, n=12)}"),
        "cluster_name": cl_name, "node_group_name": ng["name"], "instance_types": ng["instance_types"],
        "scaling_config": [{"desired_size": ng["desired"], "max_size": ng["max"], "min_size": ng["min"]}],
        "capacity_type": "ON_DEMAND", "ami_type": "AL2023_x86_64_STANDARD", "status": "ACTIVE", "subnet_ids": cl_subnets,
        "node_role_arn": f"arn:aws:iam::{acct}:role/{cl_name}-node", "version": cluster["version"],
        "tags": tags(f"{cl_name}-{ng['name']}", cl_name, cluster["team"]), "tags_all": tags(f"{cl_name}-{ng['name']}", cl_name, cluster["team"])},
        depends=[_tf_addr("aws_eks_cluster", cl_name)])

    # what only Terraform manages
    for r in tf["resources"]:
        name, team, service = r["name"], r.get("team"), r.get("for") or (r.get("tags") or {}).get("service")
        if r["type"] == "aws_instance":
            instance(name, r["ip"], r["os"], r["instance_type"], None, None, r.get("tags"))
        elif r["type"] == "aws_lb":
            suffix = f"app/{name}/{_hex('lb', name, n=16)}"
            edge_subnets = [subnet_ids[s["name"]] for s in net["subnets"] if "-app-" in s["name"]]
            res("aws_lb", name, {"id": arn("elasticloadbalancing", f"loadbalancer/{suffix}"), "arn": arn("elasticloadbalancing", f"loadbalancer/{suffix}"),
                                 "arn_suffix": suffix, "name": name, "load_balancer_type": r["load_balancer_type"], "internal": False,
                                 "dns_name": f"{name}-{_hex('dns', name, n=9)}.{region}.elb.amazonaws.com", "zone_id": "Z35SXDOTRQ7X7K",
                                 "vpc_id": vpc_id, "subnets": edge_subnets, "security_groups": [sg_ids["edge"]], "ip_address_type": "ipv4",
                                 "tags": tags(name, service, team), "tags_all": tags(name, service, team)},
                depends=[_tf_addr("aws_subnet", s["name"]) for s in net["subnets"] if "-app-" in s["name"]] + [_tf_addr("aws_security_group", "edge")])
        elif r["type"] == "aws_api_gateway_rest_api":
            api_id = _hex("apigw", name, n=10)
            res("aws_api_gateway_rest_api", name, {
                "id": api_id, "arn": f"arn:aws:apigateway:{region}::/restapis/{api_id}", "name": name,
                "description": f"Edge for {service}", "root_resource_id": _hex("root", name, n=10),
                "execution_arn": arn("execute-api", api_id), "created_date": _ago(c, 400).isoformat().replace("+00:00", "Z"),
                "endpoint_configuration": [{"types": ["REGIONAL"], "vpc_endpoint_ids": []}], "api_key_source": "HEADER",
                "tags": tags(name, service, team), "tags_all": tags(name, service, team)})
        elif r["type"] == "aws_sqs_queue":
            url = f"https://sqs.{region}.amazonaws.com/{acct}/{name}"
            res("aws_sqs_queue", name, {"id": url, "url": url, "arn": arn("sqs", name), "name": name, "fifo_queue": False,
                                        "visibility_timeout_seconds": 30, "message_retention_seconds": 345600,
                                        "tags": tags(name, service, team), "tags_all": tags(name, service, team)})
        else:
            raise ValueError(f"terraform resource type {r['type']} is not rendered")

    lb = next((x for x in resources if x["type"] == "aws_lb"), None)
    outputs = {"eks_cluster_name": {"value": cl_name, "type": "string", "sensitive": False}}
    if lb:
        outputs["payments_edge_dns_name"] = {"value": lb["values"]["dns_name"], "type": "string", "sensitive": False}
    state = {"format_version": "1.0", "terraform_version": tf["version"],
             "values": {"outputs": outputs, "root_module": {"resources": resources}}}
    return {"state": state}


def feeds(name: str = "payments") -> dict[str, dict[str, object]]:
    """Every feed's API responses, by feed and file name."""
    c = load(name)
    return {"cmdb": cmdb(c), "itsi": {"service": itsi(c)}, "workday": workday(c), "pagerduty": pagerduty(c),
            "backstage": backstage(c), "terraform": terraform(c)}


def seed(name: str = "payments", only: list[str] | None = None) -> dict:
    """Write one pull of every estate feed (or only those named) into the lake: a folder per feed, named by the time
    of the pull."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    written = {}
    for feed, files in feeds(name).items():
        if only and feed not in only:
            continue
        folder = f"{FOLDERS[feed]}-{stamp}/"
        for fname, body in files.items():
            lake.put(f"{folder}{fname}.json", json.dumps(body, indent=1) + "\n")
        written[feed] = {"folder": folder, "files": len(files)}
    return {"archetype": name, "pulled_at": stamp, "feeds": written}


def write_local(out: Path, name: str = "payments") -> None:
    """The same feeds as files, for a look without the lake."""
    for feed, files in feeds(name).items():
        for fname, body in files.items():
            p = out / feed / f"{fname}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(body, indent=1) + "\n")
