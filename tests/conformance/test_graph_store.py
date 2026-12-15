"""One suite for every GraphStore adapter. The fake always runs; FalkorDB runs with LORE_LIVE_TESTS=1 against a
throwaway graph on the configured server, deleted afterwards, never the app's own graph."""
import os
import uuid

import pytest

from app.adapters.fakes.graph import InMemoryGraphStore
from app.core.ports.graph import Scope

A = Scope("client-a", "all")
B = Scope("client-b", "all")


@pytest.fixture(params=["fake", "falkordb"])
def store(request):
    if request.param == "fake":
        from app.core.schema import load
        yield InMemoryGraphStore(load())
        return
    from app.shared import config
    if os.environ.get("LORE_LIVE_TESTS") != "1":
        pytest.skip("live FalkorDB test: set LORE_LIVE_TESTS=1")
    from app.adapters.falkordb.graph import FalkorGraphStore
    from app.core.schema import load
    s = FalkorGraphStore(**{**config.falkordb(), "graph": f"lore-test-{uuid.uuid4().hex[:8]}"}, schema=load())
    yield s
    s.delete_graph()


def test_upsert_find_and_get_within_a_scope(store):
    assert store.find_by_source_key(A, "sn", "ci1") is None and store.count(A) == {}
    assert store.upsert_entity(A, "id1", "Service", {"kind": "technical", "name": "orders"}, "sn", "ci1", "r1") == "created"
    assert store.upsert_entity(A, "id1", "Service", {"kind": "technical", "name": "orders-api"}, "sn", "ci1", "r2") == "updated"
    assert store.find_by_source_key(A, "sn", "ci1") == "id1"
    e = store.get_entity(A, "id1")
    assert e.id == "id1" and e.type == "Service"
    assert e.fields == {"kind": "technical", "name": "orders-api", "status": "active", "last_seen_run": "r2",
                        "source_keys": ["sn:ci1"], "source_names": ["orders-api"],      # the source's current name
                        "field_sources": ["kind:sn", "name:sn"], "name_key": "ordersapi", "not_this": []}
    store.upsert_entity(A, "id1", "Service", {"kind": "technical", "name": "Orders API"}, "jira", "ORD", "r3")
    e = store.get_entity(A, "id1")
    assert e.fields["source_keys"] == ["sn:ci1", "jira:ORD"]        # a second source adds its key and its name
    assert e.fields["source_names"] == ["orders-api", "Orders API"]
    store.upsert_entity(A, "id1", "Service", {"kind": "technical", "name": "orders"}, "sn", "ci1", "r4")
    e = store.get_entity(A, "id1")
    assert e.fields["source_names"] == ["orders", "Orders API"]       # a rename in one source moves only its pair
    assert store.find_by_source_key(A, "jira", "ORD") == "id1"
    assert store.count(A) == {"Service": 1}


def test_a_scope_never_sees_another_scopes_entities(store):
    store.upsert_entity(A, "id1", "Service", {"kind": "technical", "name": "a"}, "sn", "ci1", "r1")
    assert store.find_by_source_key(B, "sn", "ci1") is None and store.get_entity(B, "id1") is None
    assert store.count(B) == {}
    store.upsert_entity(B, "id1", "Contact", {"kind": "team", "name": "b"}, "sn", "g1", "r1")
    assert store.get_entity(A, "id1").type == "Service" and store.get_entity(B, "id1").type == "Contact"
    assert store.count(A) == {"Service": 1} and store.count(B) == {"Contact": 1}


def test_link_needs_both_ends_and_updates_in_place(store):
    store.upsert_entity(A, "s1", "Service", {"kind": "technical", "name": "a"}, "sn", "ci1", "r1")
    store.upsert_entity(A, "t1", "Contact", {"kind": "team", "name": "t"}, "sn", "g1", "r1")
    store.link(A, "OWNED_BY", "s1", "t1", {"role": "support"}, "r1")
    store.link(A, "OWNED_BY", "s1", "t1", {"role": "accountable"}, "r2")    # the same link, not a second one
    with pytest.raises(KeyError):
        store.link(A, "OWNED_BY", "s1", "missing", {}, "r2")
    with pytest.raises(ValueError):
        store.link(A, "BLAMES", "s1", "t1", {}, "r2")
    with pytest.raises(ValueError):
        store.upsert_entity(A, "x", "Gadget", {"name": "g"}, "sn", "g", "r1")


def test_retire_touches_only_the_sources_entities_the_run_did_not_see(store):
    store.upsert_entity(A, "s1", "Service", {"kind": "technical", "name": "a"}, "sn", "ci1", "r1")
    store.upsert_entity(A, "s2", "Service", {"kind": "technical", "name": "b"}, "sn", "ci2", "r1")
    store.upsert_entity(A, "j1", "Service", {"kind": "technical", "name": "c"}, "jira", "J1", "r1")
    store.upsert_entity(B, "s1", "Service", {"kind": "technical", "name": "d"}, "sn", "ci1", "r1")
    store.upsert_entity(A, "s1", "Service", {"kind": "technical", "name": "a"}, "sn", "ci1", "r2")
    assert store.retire(A, "sn", "r2") == 1
    assert store.get_entity(A, "s2").fields["status"] == "retired"
    assert store.get_entity(A, "s1").fields["status"] == "active" and store.get_entity(A, "j1").fields["status"] == "active"
    assert store.get_entity(B, "s1").fields["status"] == "active"
    assert store.count(A) == {"Service": 2} and store.retire(A, "sn", "r2") == 0


def test_a_persons_retirement_stands_through_loads_and_takes_the_entity_out_of_every_picture(store):
    store.upsert_entity(A, "api", "Service", {"kind": "technical", "name": "payments-api"}, "sn", "1", "r1")
    store.upsert_entity(A, "db", "Service", {"kind": "technical", "name": "payments-db"}, "sn", "2", "r1")
    store.upsert_entity(A, "web", "Service", {"kind": "technical", "name": "checkout-web"}, "sn", "3", "r1")
    store.link(A, "DEPENDS_ON", "api", "db", {}, "r1")
    store.link(A, "DEPENDS_ON", "web", "api", {}, "r1")
    store.set_status(A, "db", "retired")
    db = store.get_entity(A, "db")
    assert db.fields["status"] == "retired" and db.fields["status_by"] == "human"
    assert store.count(A) == {"Service": 2} and store.search(A, "payments")[0] == 1
    assert [l.other.id for l in store.neighbours(A, "api")] == ["web"]           # the retired end is absent, link too
    assert [l.other.id for l in store.links(A, ["api"])["api"]] == ["web"]
    assert store.link_counts(A, ["api", "web", "db"]) == {"api": 1, "web": 1, "db": 1}   # its own card still counts active ends
    store.upsert_entity(A, "db", "Service", {"kind": "technical", "name": "payments-db"}, "sn", "2", "r2")   # a load still sees it
    assert store.get_entity(A, "db").fields["status"] == "retired"                 # the person's word stands
    store.upsert_entity(A, "api", "Service", {"kind": "technical", "name": "payments-api"}, "sn", "1", "r3")
    store.upsert_entity(A, "web", "Service", {"kind": "technical", "name": "checkout-web"}, "sn", "3", "r3")
    assert store.retire(A, "sn", "r3") == 0                                       # and the run's retire step leaves it alone
    store.set_status(A, "db", "active")
    assert store.get_entity(A, "db").fields["status"] == "active" and "status_by" not in store.get_entity(A, "db").fields
    assert store.link_counts(A, ["api"]) == {"api": 2}
    assert store.retire(A, "sn", "r3") == 1                                       # the sources decide again
    with pytest.raises(KeyError):
        store.set_status(A, "nope", "retired")
    with pytest.raises(KeyError):
        store.set_status(B, "db", "retired")


def test_a_persons_removal_of_a_relationship_stands_through_loads_and_leaves_it_out_of_every_read(store):
    store.upsert_entity(A, "api", "Service", {"kind": "technical", "name": "payments-api"}, "sn", "1", "r1")
    store.upsert_entity(A, "db", "Service", {"kind": "technical", "name": "payments-db"}, "sn", "2", "r1")
    store.upsert_entity(A, "web", "Service", {"kind": "technical", "name": "checkout-web"}, "sn", "3", "r1")
    store.link(A, "DEPENDS_ON", "api", "db", {}, "r1", "sn")
    store.link(A, "DEPENDS_ON", "web", "api", {}, "r1", "sn")
    store.remove_link(A, "DEPENDS_ON", "api", "db")
    assert [l.other.id for l in store.neighbours(A, "api")] == ["web"]
    assert [l.other.id for l in store.neighbours(A, "db")] == []
    assert [l.other.id for l in store.links(A, ["api", "db"])["api"]] == ["web"] and store.links(A, ["api", "db"])["db"] == []
    assert store.link_counts(A, ["api", "db", "web"]) == {"api": 1, "db": 0, "web": 1}
    store.link(A, "DEPENDS_ON", "api", "db", {"strength": "hard"}, "r2", "sn")       # a load still reports it
    assert [l.other.id for l in store.neighbours(A, "api")] == ["web"]               # the person's word stands
    assert store.link_counts(A, ["db"]) == {"db": 0}
    with pytest.raises(KeyError):
        store.remove_link(A, "DEPENDS_ON", "db", "api")                              # no such direction
    with pytest.raises(KeyError):
        store.remove_link(B, "DEPENDS_ON", "api", "db")


def test_what_people_decided_is_listed_retired_entities_corrected_fields_and_removed_links(store):
    store.upsert_entity(A, "api", "Service", {"kind": "technical", "name": "payments-api"}, "sn", "1", "r1")
    store.upsert_entity(A, "db", "Service", {"kind": "technical", "name": "payments-db"}, "sn", "2", "r1")
    store.upsert_entity(A, "web", "Service", {"kind": "technical", "name": "checkout-web"}, "sn", "3", "r1")
    store.upsert_entity(A, "old", "Service", {"kind": "technical", "name": "old-thing"}, "sn", "4", "r1")
    store.upsert_entity(B, "api", "Service", {"kind": "technical", "name": "other"}, "sn", "1", "r1")
    store.link(A, "DEPENDS_ON", "api", "db", {}, "r1", "sn")
    store.link(A, "DEPENDS_ON", "web", "api", {}, "r1", "sn")
    store.link(A, "DEPENDS_ON", "web", "db", {}, "r1", "sn")
    assert store.decided_entities(A) == [] and store.removed_links(A) == []
    store.set_status(A, "old", "retired")
    store.upsert_entity(A, "web", "Service", {"kind": "technical", "tier": "1"}, "human", "web", "r-h", ("human", "sn"))
    store.retire(A, "sn", "r9")                                                     # a source-retired entity is not a decision
    assert [e.id for e in store.decided_entities(A)] == ["web", "old"]
    assert store.decided_entities(A)[1].fields["status_by"] == "human" and store.decided_entities(A)[0].fields["tier"] == "1"
    store.remove_link(A, "DEPENDS_ON", "api", "db")
    store.remove_link(A, "DEPENDS_ON", "web", "db")
    got = store.removed_links(A)
    assert [(l.type, l.a.id, l.b.id) for l in got] == [("DEPENDS_ON", "web", "db"), ("DEPENDS_ON", "api", "db")]
    assert got[0].properties["status"] == "removed" and got[0].properties["sources"] == ["sn"] and got[1].b.fields["name"] == "payments-db"
    assert [(l.a.id, l.b.id) for l in store.removed_links(A, ["api"])] == [("api", "db")]
    assert store.removed_links(A, ["nope"]) == [] and store.removed_links(B) == [] and store.decided_entities(B) == []


def test_clear_empties_one_scope_and_leaves_the_other(store):
    store.upsert_entity(A, "a1", "Service", {"kind": "technical", "name": "a"}, "sn", "1", "r1")
    store.upsert_entity(A, "a2", "Service", {"kind": "technical", "name": "b"}, "sn", "2", "r1")
    store.link(A, "DEPENDS_ON", "a1", "a2", {}, "r1")
    store.retire(A, "sn", "r2")
    store.upsert_entity(B, "b1", "Service", {"kind": "technical", "name": "c"}, "sn", "1", "r1")
    assert store.clear(A) == 2
    assert store.get_entity(A, "a1") is None and store.count(A) == {}
    assert store.find_by_source_key(A, "sn", "1") is None
    assert store.count(B) == {"Service": 1}
    assert store.clear(A) == 0


def test_search_matches_name_source_name_or_source_id_and_narrows_by_type_source_and_status(store):
    store.upsert_entity(A, "p1", "Service", {"kind": "business", "name": "Payments"}, "sn", "1234567", "r1")
    store.upsert_entity(A, "p1", "Service", {"kind": "business", "name": "Payments"}, "itsi", "tfgrg", "r2")
    store.upsert_entity(A, "p2", "Service", {"kind": "technical", "name": "Payments API"}, "sn", "2345678", "r2")
    store.upsert_entity(A, "t1", "Contact", {"kind": "team", "name": "Pay Mints"}, "wd", "w-77", "r1")
    store.upsert_entity(A, "o1", "Service", {"kind": "technical", "name": "Orders"}, "sn", "3", "r2")
    store.upsert_entity(B, "x1", "Service", {"kind": "technical", "name": "Payments"}, "sn", "9", "r1")
    store.retire(A, "wd", "r2")                                                  # Pay Mints retired
    total, hits = store.search(A, "payments")
    assert total == 2 and [e.id for e in hits] == ["p1", "p2"]                   # both seen in r2, then by name
    assert hits[0].fields["source_keys"] == ["sn:1234567", "itsi:tfgrg"]
    assert store.search(A, "PAY", include_retired=True)[0] == 3
    assert [e.id for e in store.search(A, "pay", include_retired=True, limit=1)[1]] == ["p1"]
    assert [e.id for e in store.search(A, "pay", include_retired=True, limit=1, offset=1)[1]] == ["p2"]   # the next page
    assert [e.id for e in store.search(A, "payments-api")[1]] == ["p2"]         # folded: "paymentsapi"
    assert [e.id for e in store.search(A, "PAYMENTS API")[1]] == ["p2"]
    assert [e.id for e in store.search(A, "1234567")[1]] == ["p1"]              # the id part of a source key
    assert store.search(A, "234567")[0] == 0                                     # not a partial id
    assert [e.id for e in store.search(A, "pay", type="Service", source="itsi")[1]] == ["p1"]
    assert store.search(A, "pay", source="wd")[0] == 0 and store.search(A, "pay", source="wd", include_retired=True)[0] == 1
    assert store.search(B, "pay") == (1, store.search(B, "pay")[1]) and store.search(B, "pay")[1][0].id == "x1"


def test_neighbours_lists_both_directions_with_the_far_end(store):
    store.upsert_entity(A, "api", "Service", {"kind": "technical", "name": "payments-api"}, "sn", "1", "r1")
    store.upsert_entity(A, "db", "Service", {"kind": "technical", "name": "payments-db"}, "sn", "2", "r1")
    store.upsert_entity(A, "web", "Service", {"kind": "technical", "name": "checkout-web"}, "sn", "3", "r1")
    store.upsert_entity(A, "team", "Contact", {"kind": "team", "name": "Payments Team"}, "wd", "t1", "r1")
    store.upsert_entity(B, "api", "Service", {"kind": "technical", "name": "other"}, "sn", "1", "r1")
    store.link(A, "DEPENDS_ON", "api", "db", {}, "r1")
    store.link(A, "DEPENDS_ON", "web", "api", {}, "r1")
    store.link(A, "OWNED_BY", "api", "team", {"role": "accountable"}, "r1")
    links = store.neighbours(A, "api")
    assert [(l.type, l.direction, l.other.id, l.other.type) for l in links] == [
        ("DEPENDS_ON", "out", "db", "Service"), ("DEPENDS_ON", "in", "web", "Service"),
        ("OWNED_BY", "out", "team", "Contact")]
    assert links[2].properties == {"role": "accountable", "last_seen_run": "r1", "sources": []}
    assert links[0].other.fields["name"] == "payments-db" and links[0].other.fields["source_keys"] == ["sn:2"]
    assert store.neighbours(A, "team")[0].direction == "in"
    assert store.neighbours(B, "api") == [] and store.neighbours(A, "nope") == []


def test_fields_merge_by_who_gave_them(store):
    store.upsert_entity(A, "p", "Service", {"kind": "technical", "name": "payments-api", "tier": "2", "lifecycle_state": "live"},
                        "sn", "1", "r1")
    store.upsert_entity(A, "p", "Service", {"kind": "technical", "name": "Payments API", "description": "Authorizes card payments",
                                            "tier": "9"}, "itsi", "x", "r2")
    e = store.get_entity(A, "p")
    assert e.fields["name"] == "payments-api" and e.fields["tier"] == "2"          # the first giver's values stand
    assert e.fields["description"] == "Authorizes card payments"                   # a gap is filled
    assert e.fields["source_names"] == ["payments-api", "Payments API"] and e.fields["name_key"] == "paymentsapi"
    assert sorted(e.fields["field_sources"]) == ["description:itsi", "kind:sn", "lifecycle_state:sn", "name:sn", "tier:sn"]
    store.upsert_entity(A, "p", "Service", {"kind": "technical", "name": "payments-api", "tier": "1"}, "sn", "1", "r3")
    e = store.get_entity(A, "p")
    assert e.fields["tier"] == "1" and "lifecycle_state" not in e.fields           # updated, and withdrawn
    assert e.fields["description"] == "Authorizes card payments"                   # another source's field stays
    assert sorted(e.fields["field_sources"]) == ["description:itsi", "kind:sn", "name:sn", "tier:sn"]


def test_find_by_fields_matches_exact_values_within_a_type_leaving_out_a_source(store):
    store.upsert_entity(A, "p1", "Service", {"kind": "technical", "name": "Payments API", "repo": "git://pay"}, "sn", "1", "r1")
    store.upsert_entity(A, "p2", "Service", {"kind": "business", "name": "payments-api"}, "sn", "2", "r1")
    store.upsert_entity(A, "t1", "Contact", {"kind": "team", "name": "Payments API"}, "wd", "3", "r1")
    store.upsert_entity(A, "p3", "Service", {"kind": "technical", "name": "payments api"}, "itsi", "4", "r1")
    store.upsert_entity(B, "p1", "Service", {"kind": "technical", "name": "Payments API"}, "sn", "1", "r1")
    assert store.find_by_fields(A, "Service", {"kind": "technical", "name_key": "paymentsapi"}) == ["p1", "p3"]
    assert store.find_by_fields(A, "Service", {"kind": "technical", "name_key": "paymentsapi"}, without_source="itsi") == ["p1"]
    assert store.find_by_fields(A, "Service", {"repo": "git://pay"}) == ["p1"]
    assert store.find_by_fields(A, "Service", {"name_key": "paymentsapi"}) == ["p1", "p2", "p3"]
    assert store.find_by_fields(A, "Contact", {"name_key": "paymentsapi"}) == ["t1"]
    assert store.find_by_fields(A, "Service", {"repo": "git://other"}) == []
    store.retire(A, "itsi", "r9")
    assert store.find_by_fields(A, "Service", {"kind": "technical", "name_key": "paymentsapi"}) == ["p1"]   # active only
    with pytest.raises(ValueError):
        store.find_by_fields(A, "Service", {"sys_id": "1"})


def _services(store, scope=A):
    store.upsert_entity(scope, "p1", "Service", {"kind": "technical", "name": "payments-api", "tier": "2"}, "sn", "1", "r1")
    store.upsert_entity(scope, "p2", "Service", {"kind": "technical", "name": "Payments API", "description": "Authorizes"}, "itsi", "9", "r2")
    store.upsert_entity(scope, "db", "Service", {"kind": "technical", "name": "payments-db"}, "sn", "2", "r1")
    store.upsert_entity(scope, "sig", "Signal", {"kind": "kpi", "name": "Error rate"}, "itsi", "s1", "r2")
    store.upsert_entity(scope, "team", "Contact", {"kind": "team", "name": "Payments"}, "wd", "t", "r1")
    store.link(scope, "DEPENDS_ON", "p1", "db", {}, "r1", source="sn")
    store.link(scope, "HAS", "p2", "sig", {}, "r2", source="itsi")
    store.link(scope, "OWNED_BY", "p1", "team", {"role": "manager"}, "r1", source="sn")
    store.link(scope, "OWNED_BY", "p2", "team", {"role": "support"}, "r2", source="itsi")


def test_links_remember_their_sources(store):
    _services(store)
    store.link(A, "DEPENDS_ON", "p1", "db", {}, "r2", source="itsi")
    link = next(l for l in store.neighbours(A, "p1") if l.type == "DEPENDS_ON")
    assert link.properties["sources"] == ["sn", "itsi"] and link.properties["last_seen_run"] == "r2"


def test_duplicates_groups_equal_non_empty_values_within_a_type(store):
    _services(store)
    store.upsert_entity(A, "p3", "Service", {"kind": "business", "name": "Payments API"}, "sn", "3", "r1")
    store.upsert_entity(A, "n1", "Service", {"kind": "technical", "name": ""}, "sn", "4", "r1")
    store.upsert_entity(A, "n2", "Service", {"kind": "technical", "name": ""}, "itsi", "5", "r1")
    store.upsert_entity(B, "p1", "Service", {"kind": "technical", "name": "payments-api"}, "sn", "1", "r1")
    assert store.duplicates(A, "Service", ["kind", "name"]) == [["p1", "p2"]]
    assert store.duplicates(A, "Service", ["name"]) == [["p1", "p2", "p3"]]
    assert store.duplicates(A, "Service", ["repo"]) == [] and store.duplicates(A, "Contact", ["name"]) == []
    store.retire(A, "itsi", "r9")
    assert store.duplicates(A, "Service", ["kind", "name"]) == []
    with pytest.raises(ValueError):
        store.duplicates(A, "Service", ["sys_id"])


def test_not_this_marks_survive_a_reload(store):
    _services(store)
    store.mark_not_this(A, "p1", "p2")
    store.upsert_entity(A, "p1", "Service", {"kind": "technical", "name": "payments-api", "tier": "1"}, "sn", "1", "r3")
    assert store.get_entity(A, "p1").fields["not_this"] == ["p2"]
    assert store.get_entity(A, "p2").fields["not_this"] == ["p1"]
    store.mark_not_this(A, "p1", "p2")
    assert store.get_entity(A, "p1").fields["not_this"] == ["p2"]


def test_merge_makes_one_entity_with_both_sources_fields_and_links(store):
    _services(store)
    store.mark_not_this(A, "p2", "db")
    store.merge(A, "p1", "p2")
    e = store.get_entity(A, "p1")
    assert e.fields["source_keys"] == ["sn:1", "itsi:9"] and e.fields["source_names"] == ["payments-api", "Payments API"]
    assert e.fields["name"] == "payments-api" and e.fields["tier"] == "2" and e.fields["description"] == "Authorizes"
    assert sorted(e.fields["field_sources"]) == ["description:itsi", "kind:sn", "name:sn", "tier:sn"]
    assert e.fields["not_this"] == ["db"] and e.fields["name_key"] == "paymentsapi"
    assert store.get_entity(A, "p2") is None and store.find_by_source_key(A, "itsi", "9") == "p1"
    links = {(l.type, l.other.id): l.properties for l in store.neighbours(A, "p1")}
    assert set(links) == {("DEPENDS_ON", "db"), ("HAS", "sig"), ("OWNED_BY", "team")}
    assert links[("OWNED_BY", "team")]["role"] == "manager"                         # into's properties stand
    assert links[("OWNED_BY", "team")]["sources"] == ["sn", "itsi"]                 # and it gains the source
    assert links[("HAS", "sig")]["sources"] == ["itsi"]
    assert store.count(A) == {"Contact": 1, "Service": 2, "Signal": 1}


def test_split_takes_one_sources_record_out_again(store):
    _services(store)
    store.merge(A, "p1", "p2")
    store.link(A, "DEPENDS_ON", "p1", "db", {}, "r3", source="itsi")              # both sources now give this link
    with pytest.raises(KeyError):
        store.split(A, "p1", "wd", "x")
    store.split(A, "p1", "itsi", "p9")
    old, new = store.get_entity(A, "p1"), store.get_entity(A, "p9")
    assert old.fields["source_keys"] == ["sn:1"] and "description" not in old.fields and old.fields["tier"] == "2"
    assert old.fields["not_this"] == ["p9"]
    assert new.type == "Service" and new.fields["name"] == "Payments API" and new.fields["kind"] == "technical"
    assert new.fields["description"] == "Authorizes" and new.fields["source_keys"] == ["itsi:9"]
    assert new.fields["not_this"] == ["p1"] and new.fields["name_key"] == "paymentsapi"
    assert store.find_by_source_key(A, "itsi", "9") == "p9"
    old_links = {(l.type, l.other.id): l.properties["sources"] for l in store.neighbours(A, "p1")}
    new_links = {(l.type, l.other.id): l.properties["sources"] for l in store.neighbours(A, "p9")}
    assert old_links == {("DEPENDS_ON", "db"): ["sn"], ("OWNED_BY", "team"): ["sn"]}
    assert new_links == {("DEPENDS_ON", "db"): ["itsi"], ("HAS", "sig"): ["itsi"], ("OWNED_BY", "team"): ["itsi"]}
    with pytest.raises(KeyError):
        store.split(A, "p9", "itsi", "x")                                            # its only source


def test_links_give_many_entities_relationships_in_one_read_by_type_when_asked(store):
    _services(store)
    _services(store, B)
    out = store.links(A, ["p1", "p2", "team", "nope"])
    assert set(out) == {"p1", "p2", "team"}
    assert [(l.type, l.direction, l.other.id) for l in out["p1"]] == [("DEPENDS_ON", "out", "db"), ("OWNED_BY", "out", "team")]
    assert [(l.type, l.direction, l.other.id) for l in out["team"]] == [("OWNED_BY", "in", "p2"), ("OWNED_BY", "in", "p1")]   # by name
    assert out["p1"][1].properties["role"] == "manager" and out["p1"][0].other.fields["name"] == "payments-db"
    assert out["p2"] == store.neighbours(A, "p2")                                  # the same links as one at a time
    only = store.links(A, ["p1", "p2"], types=("OWNED_BY",))
    assert {id: [l.type for l in ls] for id, ls in only.items()} == {"p1": ["OWNED_BY"], "p2": ["OWNED_BY"]}
    assert store.links(A, ["db"], types=("HAS",)) == {"db": []} and store.links(A, []) == {}


def test_link_counts_count_both_directions_within_the_scope(store):
    _services(store)
    assert store.link_counts(A, ["p1", "p2", "db", "team", "nope"]) == {"p1": 2, "p2": 2, "db": 1, "team": 2}
    assert store.link_counts(B, ["p1"]) == {} and store.link_counts(A, []) == {}


def test_a_trust_order_decides_which_source_gives_a_field_at_loads_and_merges(store):
    trust = ["sn", "itsi"]
    store.upsert_entity(A, "p1", "Service", {"kind": "technical", "name": "Payments API", "tier": "3"}, "itsi", "9", "r1", trust)
    store.upsert_entity(A, "p1", "Service", {"kind": "technical", "name": "payments-api", "tier": "2"}, "sn", "1", "r2", trust)
    e = store.get_entity(A, "p1")
    assert e.fields["name"] == "payments-api" and e.fields["tier"] == "2"             # the trusted source overwrites
    assert sorted(e.fields["field_sources"]) == ["kind:sn", "name:sn", "tier:sn"]
    store.upsert_entity(A, "p1", "Service", {"kind": "technical", "name": "Payments API", "tier": "3", "repo": "git"}, "itsi", "9", "r3", trust)
    e = store.get_entity(A, "p1")
    assert e.fields["name"] == "payments-api" and e.fields["tier"] == "2" and e.fields["repo"] == "git"   # fills gaps only
    assert e.fields["source_names"] == ["Payments API", "payments-api"]                 # a load adds pairs in load order

    store.upsert_entity(A, "a", "Service", {"kind": "technical", "name": "Fraud Scoring", "description": "Scores"}, "itsi", "f", "r4", trust)
    store.upsert_entity(A, "b", "Service", {"kind": "technical", "name": "fraud-scoring", "tier": "1"}, "sn", "7", "r4", trust)
    store.merge(A, "a", "b", trust)                                                     # the less trusted survives as the node
    e = store.get_entity(A, "a")
    assert e.fields["name"] == "fraud-scoring" and e.fields["tier"] == "1" and e.fields["description"] == "Scores"
    assert e.fields["source_keys"] == ["sn:7", "itsi:f"] and e.fields["source_names"] == ["fraud-scoring", "Fraud Scoring"]
    assert sorted(e.fields["field_sources"]) == ["description:itsi", "kind:sn", "name:sn", "tier:sn"]
    assert e.fields["name_key"] == "fraudscoring"


def test_a_field_holding_a_list_of_records_comes_back_as_it_went_in(store):
    levels = [{"level": "medium", "from": 1}, {"level": "high", "from": 2.5}, {"level": "critical"}]
    store.upsert_entity(A, "s1", "Signal", {"kind": "kpi", "name": "Error rate", "thresholds": levels, "unit": "%"}, "itsi", "k1", "r1")
    e = store.get_entity(A, "s1")
    assert e.fields["thresholds"] == levels and e.fields["unit"] == "%"
    store.upsert_entity(A, "p1", "Service", {"kind": "technical", "name": "payments"}, "itsi", "9", "r1")
    store.link(A, "HAS", "p1", "s1", {}, "r1", source="itsi")
    assert store.neighbours(A, "p1")[0].other.fields["thresholds"] == levels
    assert store.search(A, "error")[1][0].fields["thresholds"] == levels
    store.upsert_entity(A, "s1", "Signal", {"kind": "kpi", "name": "Error rate", "unit": "%"}, "itsi", "k1", "r2")
    assert "thresholds" not in store.get_entity(A, "s1").fields                   # withdrawn like any field


def test_get_entities_reads_many_by_id_within_the_scope(store):
    store.upsert_entity(A, "a1", "Service", {"kind": "technical", "name": "alpha"}, "sn", "1", "r1")
    store.upsert_entity(A, "a2", "Contact", {"kind": "team", "name": "beta"}, "sn", "2", "r1")
    store.upsert_entity(B, "b1", "Service", {"kind": "technical", "name": "gamma"}, "sn", "3", "r1")
    store.retire(A, "sn", "r2")                                                  # retired ones are still read
    found = store.get_entities(A, ["a1", "a2", "b1", "nope"])
    assert sorted(found) == ["a1", "a2"] and found["a1"].type == "Service" and found["a2"].fields["name"] == "beta"
    assert found["a1"].fields["status"] == "retired"
    assert store.get_entities(A, []) == {}


def test_list_entities_pages_by_name_and_narrows_by_type_kind_and_status(store):
    for i, (kind, name) in enumerate([("technical", "orders"), ("technical", "auth"), ("business", "Payments"),
                                      ("business", "Billing"), ("technical", "zeta")]):
        store.upsert_entity(A, f"s{i}", "Service", {"kind": kind, "name": name}, "sn", str(i), "r1")
    store.upsert_entity(A, "c1", "Contact", {"kind": "team", "name": "Pay Team"}, "wd", "w1", "r1")
    store.upsert_entity(A, "s9", "Service", {"kind": "technical", "name": "old"}, "itsi", "9", "r0")
    store.upsert_entity(B, "x1", "Service", {"kind": "technical", "name": "other"}, "sn", "1", "r1")
    store.retire(A, "itsi", "r1")                                                # "old" retired by its source
    total, page = store.list_entities(A, type="Service")
    assert total == 5 and [e.fields["name"] for e in page] == ["Billing", "Payments", "auth", "orders", "zeta"]
    assert store.list_entities(A)[0] == 6                                        # every active entity of every type
    assert [e.id for e in store.list_entities(A, type="Service", offset=1, limit=2)[1]] == ["s2", "s1"]
    assert store.list_entities(A, type="Service", offset=4, limit=2)[1][0].fields["name"] == "zeta"
    assert store.list_entities(A, type="Service", offset=5, limit=2) == (5, [])
    assert [e.id for e in store.list_entities(A, type="Service", kind="business")[1]] == ["s3", "s2"]
    assert [e.id for e in store.list_entities(A, type="Service", status="retired")[1]] == ["s9"]
    assert store.list_entities(A, type="Service", status="")[0] == 6             # any status
    assert store.list_entities(B)[0] == 1
    with pytest.raises(ValueError):
        store.list_entities(A, type="Thing")


def test_tally_counts_active_entities_by_kind_and_by_source(store):
    store.upsert_entity(A, "s1", "Service", {"kind": "technical", "name": "a"}, "sn", "1", "r1")
    store.upsert_entity(A, "s2", "Service", {"kind": "technical", "name": "b"}, "sn", "2", "r1")
    store.upsert_entity(A, "s2", "Service", {"kind": "technical", "name": "b"}, "itsi", "x2", "r1")   # two sources, one entity
    store.upsert_entity(A, "s3", "Service", {"kind": "business", "name": "c"}, "sn", "3", "r1")
    store.upsert_entity(A, "s4", "Service", {"kind": "technical", "name": "d"}, "itsi", "x4", "r0")
    store.upsert_entity(A, "c1", "Contact", {"kind": "team", "name": "t"}, "wd", "w1", "r1")
    store.upsert_entity(B, "x1", "Service", {"kind": "business", "name": "z"}, "sn", "9", "r1")
    store.retire(A, "itsi", "r1")                                                # s4 retired: not counted
    t = store.tally(A)
    assert list(t) == ["Contact", "Service"]
    assert t["Service"].kinds == {"technical": 2, "business": 1} and list(t["Service"].kinds) == ["technical", "business"]
    assert t["Service"].sources == {"sn": 3, "itsi": 1}
    assert t["Contact"].kinds == {"team": 1} and t["Contact"].sources == {"wd": 1}
    assert store.tally(B)["Service"].kinds == {"business": 1}
    assert store.tally(Scope("nobody", "all")) == {}
