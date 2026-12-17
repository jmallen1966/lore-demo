"""The trigram embedder, and the text the core embeds for an entity."""
import math

from app.adapters.embed.trigram import TrigramEmbedder
from app.adapters.fakes.vector import dot


def test_the_trigram_embedder_gives_unit_vectors_that_rank_near_spellings_above_other_names():
    e = TrigramEmbedder(dimension=512)
    assert e.describe().tag == "trigram/512"
    api, svc, caps, db, far = e.embed(["payments-api", "payments api svc", "PAYMENTS_API", "payments-db", "kestrel ledger"])
    assert len(api) == 512 and math.isclose(math.sqrt(dot(api, api)), 1.0, abs_tol=1e-9)
    assert math.isclose(dot(api, caps), 1.0, abs_tol=1e-9)         # case and punctuation fold away
    assert dot(api, svc) > 0.8 > dot(api, db) > 0.4 > dot(api, far)
    assert e.embed(["payments-api"]) == e.embed(["payments-api"])  # the same on every run
    assert len(e.embed([""])[0]) == 512                            # an empty text is not an error
