"""One suite for every VectorStore adapter. The fake always runs; FalkorDB runs with LORE_LIVE_TESTS=1 against a
throwaway index on the configured server, deleted afterwards, never the app's own. The vectors are the trigram
embedder's, so a name and its near-spelling score high and an unrelated name low, in every store alike."""
import os
import uuid

import pytest

from app.adapters.embed.trigram import TrigramEmbedder
from app.adapters.fakes.vector import InMemoryVectorStore
from app.core.ports.vector import Scope, VectorEntry

A = Scope("client-a", "all")
B = Scope("client-b", "all")
EMBED = TrigramEmbedder(dimension=256)
TAG = EMBED.describe().tag


@pytest.fixture(params=["fake", "falkordb"])
def store(request):
    if request.param == "fake":
        yield InMemoryVectorStore()
        return
    from app.shared import config
    if os.environ.get("LORE_LIVE_TESTS") != "1":
        pytest.skip("live FalkorDB test: set LORE_LIVE_TESTS=1")
    from app.adapters.falkordb.vector import FalkorVectorStore
    s = FalkorVectorStore(**{**config.falkordb(), "graph": f"lore-test-{uuid.uuid4().hex[:8]}"}, dimension=256)
    yield s
    s.delete_graph()


def entry(id, text, type="Service", kind="technical", tag=TAG):
    return VectorEntry(id=id, type=type, kind=kind, text=text, vector=EMBED.embed([text])[0], embedder=tag)


def test_upsert_search_and_alike_within_a_scope(store):
    assert store.count(A) == 0
    store.upsert(A, [entry("api", "payments-api"), entry("svc", "payments api svc"), entry("db", "payments-db"),
                     entry("ldg", "kestrel ledger"), entry("team", "payments team", type="Contact", kind="team")])
    store.upsert(B, [entry("other", "payments-api")])            # another client's entry of the same name
    assert store.count(A) == 5 and store.count(B) == 1
    got = store.get(A, ["api", "nope"])
    assert list(got) == ["api"] and got["api"].text == "payments-api" and got["api"].embedder == TAG
    assert len(got["api"].vector) == 256
    # a search is within the scope and the type, highest first; the text itself scores 1
    hits = store.search(A, EMBED.embed(["payments-api"])[0], TAG, k=3, type="Service")
    assert [h.id for h in hits] == ["api", "svc", "db"] and hits[0].score == pytest.approx(1.0, abs=1e-5)
    assert hits[1].score > 0.8 > hits[2].score                     # the near spelling is near, the other service is not
    assert [h.id for h in store.search(A, EMBED.embed(["payments"])[0], TAG, k=10)][0] in ("api", "svc", "db", "team")
    # with no type, a search reaches every type: the team is a hit, which a Service search never gives
    assert [h.id for h in store.search(A, EMBED.embed(["payments team"])[0], TAG, k=1)] == ["team"]
    assert "team" not in [h.id for h in store.search(A, EMBED.embed(["payments team"])[0], TAG, k=5, type="Service")]
    assert store.search(B, EMBED.embed(["kestrel ledger"])[0], TAG, k=5) == [] or \
        [h.id for h in store.search(B, EMBED.embed(["kestrel ledger"])[0], TAG, k=5)] == ["other"]   # never A's entries
    # alike: every pair of the type at or above the threshold, once, lesser id first, highest first
    pairs = store.alike(A, "Service", threshold=0.8)
    assert [(p.a_id, p.b_id) for p in pairs] == [("api", "svc")] and pairs[0].score > 0.8
    assert [(p.a_id, p.b_id) for p in store.alike(A, "Service", threshold=0.5)] == [("api", "svc"), ("api", "db"), ("db", "svc")]
    assert store.alike(A, "Contact", threshold=0.5) == [] and store.alike(B, "Service", threshold=0.5) == []
    # an upsert replaces; a delete removes, and an id not there is not an error
    store.upsert(A, [entry("svc", "kestrel ledger svc")])
    assert [(p.a_id, p.b_id) for p in store.alike(A, "Service", threshold=0.8)] == [("ldg", "svc")]
    store.delete(A, ["svc", "nope"])
    assert store.count(A) == 4 and store.get(A, ["svc"]) == {}
    # vectors from another embedder are never compared
    store.upsert(A, [entry("old", "payments-api", tag="other/256")])
    with pytest.raises(ValueError):
        store.search(A, EMBED.embed(["payments-api"])[0], TAG, k=3, type="Service")
    assert store.clear(A) == 5 and store.count(A) == 0 and store.count(B) == 1
