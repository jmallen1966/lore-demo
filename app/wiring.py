"""The composition root: the one place adapters are chosen and the core is assembled. Entry points import this;
nothing else imports adapters. Configuration picks the adapters per deployment."""
from __future__ import annotations

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.files.audit import FileAuditSink
from app.core.ports.audit import AuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.adapters.identity.entra import EntraIdentity
from app.adapters.identity.stub import DevIdentity
from app.core.ports.identity import IdentityProvider
from app.core.dispatcher import Dispatcher
from app.core.ports.objectstore import ObjectStore
from app.core.registry import Registry
from app.core.dispatcher.pending import PendingActions
from app.core.services import admin, findings, incidents, load_kinds, loads, maintain, onboarding, quality, replays, review, trust, work
from app.core.services.explore import explore_get_entity, explore_search_entities
from app.core.services.schema import explore_get_schema
from app.adapters.fakes.graph import InMemoryGraphStore
from app.core.ports.graph import GraphStore
from app.adapters.embed.trigram import TrigramEmbedder
from app.adapters.fakes.vector import InMemoryVectorStore
from app.core.ports.vector import Embedder, VectorStore
from app.core.schema import load as load_schema
from app.core.services.status import explore_get_status
from app.core.services.summary import explore_count_entities
from app.core.services.graphview import explore_get_graph
from app.core.services.guides import explore_get_guide
from app.core.services.about import explore_get_about
from app.core.services import runbooks
from app.shared import config
from app.shared.lake import Lake, load_lake
from app.shared.settings import Settings, load_settings


def build_settings() -> Settings:
    """The settings file LORE_SETTINGS names, read once; empty means the defaults."""
    path = config.settings_file()
    return load_settings(path) if path else Settings()


def build_object_stores(settings: Settings | None = None) -> tuple[ObjectStore, ObjectStore]:
    """The lake's source area (read-only) and the app's workspace (read-write), the two areas the settings file names."""
    settings = settings or build_settings()
    if config.object_store() == "s3":
        from app.adapters.s3.objectstore import S3ObjectStore
        c = config.s3()
        return (S3ObjectStore(**c, prefix=settings.sources, read_only=True), S3ObjectStore(**c, prefix=settings.workspace))
    return InMemoryObjectStore(read_only=True), InMemoryObjectStore()


def build_lake() -> Lake:
    """The lake file LORE_LAKE_CONFIG names, read once; a live object store without one is a refused start, since
    nothing would be read. Empty, on the fakes, means no datasets: the tests and the eval build theirs."""
    path = config.lake_config()
    if not path:
        if config.object_store() != "fake":
            raise RuntimeError("LORE_LAKE_CONFIG names the lake file, every dataset Lore reads; copy lake.toml.example.")
        return Lake()
    return load_lake(path)


def build_graph_store() -> GraphStore:
    if config.graph_store() == "falkordb":
        from app.adapters.falkordb.graph import FalkorGraphStore
        return FalkorGraphStore(**config.falkordb(), schema=load_schema())
    return InMemoryGraphStore(load_schema())


def build_embedder() -> Embedder:
    """The embedder, by LORE_EMBEDDER: minilm, the model in process, or trigram, lexical and in code."""
    if config.embedder() == "minilm":
        from app.adapters.embed.minilm import MiniLMEmbedder
        return MiniLMEmbedder(config.embed_cache())
    return TrigramEmbedder()


def build_vector_store(embedder: Embedder | None = None) -> VectorStore:
    """The vector index, by LORE_VECTOR_STORE: a graph of its own on FalkorDB, or in memory."""
    if config.vector_store() == "falkordb":
        from app.adapters.falkordb.vector import FalkorVectorStore
        return FalkorVectorStore(**config.falkordb(), dimension=(embedder or build_embedder()).describe().dimension)
    return InMemoryVectorStore()


def build_registry(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore | None = None,
                   lake: Lake | None = None, settings: Settings | None = None,
                   vectors: VectorStore | None = None, embedder: Embedder | None = None) -> Registry:
    """Every operation of the services. The three that decide a pending action are the dispatcher's own: it registers
    them when it is given the actions. `lake` is the lake file's datasets; none means an empty lake. `settings` is the
    settings file's; none means the defaults. `vectors` and `embedder` are the index and what fills it; none means
    an index in memory under the trigram embedder."""
    graph = graph if graph is not None else InMemoryGraphStore(load_schema())
    lake = lake if lake is not None else Lake()
    settings = settings or Settings()
    embedder = embedder or TrigramEmbedder()
    vectors = vectors if vectors is not None else InMemoryVectorStore()
    r = Registry()
    r.register(explore_get_status(graph, r))
    r.register(explore_get_schema(workspace))
    r.register(explore_search_entities(graph, load_schema(), workspace))
    r.register(explore_get_entity(graph, load_schema(), workspace, vectors))
    r.register(explore_count_entities(graph, workspace, load_schema()))
    r.register(explore_get_graph(graph, workspace))
    r.register(explore_get_guide())
    r.register(explore_get_about())
    for op in runbooks.operations(graph):
        r.register(op)
    for op in maintain.operations(graph, workspace, load_schema()):
        r.register(op)
    for op in onboarding.operations(sources, workspace, graph, lake, settings, vectors, embedder):
        r.register(op)
    for op in review.operations(graph, workspace, load_schema(), vectors, embedder):
        r.register(op)
    for op in work.operations(graph, workspace, load_schema(), vectors):
        r.register(op)
    for op in admin.operations(workspace, graph, vectors):
        r.register(op)
    for op in trust.operations(workspace, load_schema()):
        r.register(op)
    for op in quality.operations(graph, workspace, load_schema()):
        r.register(op)
    for op in findings.operations(graph, workspace, load_schema(), vectors, embedder):
        r.register(op)
    for op in incidents.operations(sources, lake, workspace):
        r.register(op)
    for op in replays.operations(sources, workspace, lake):
        r.register(op)
    for op in loads.operations(workspace, graph, load_schema(), vectors, embedder):
        r.register(op)
    for op in load_kinds.operations(workspace, graph, load_schema()):
        r.register(op)
    return r


settings = build_settings()
sources, workspace = build_object_stores(settings)
lake = build_lake()
graph = build_graph_store()
embedder = build_embedder()
vectors = build_vector_store(embedder)
actions = PendingActions(workspace, graph)
registry = build_registry(sources, workspace, graph, lake, settings, vectors, embedder)
registry.check_links()


def build_audit(settings: Settings | None = None) -> AuditSink:
    """The audit log: a hash-chained file where the settings file says, so records survive a restart; in memory only
    where a setting says so."""
    if config.audit_sink() == "file":
        return FileAuditSink((settings or build_settings()).audit_path)
    return InMemoryAuditSink()


audit = build_audit(settings)


def build_identity() -> IdentityProvider:
    name = config.identity()
    if name == "stub":
        return DevIdentity()
    if name == "entra":
        return EntraIdentity(**config.entra())
    raise RuntimeError(f"LORE_IDENTITY={name}: no such adapter")


identity = build_identity()
dispatcher = Dispatcher(registry, audit, actions)


def context_for(token: str, *, channel: str, calling_agent: str = ""):
    """The request context for a bearer token, built from nothing else (section 5.2). An unknown or missing token
    gives a context with no user, which the dispatcher refuses and audits."""
    import uuid

    from app.shared.context import RequestContext

    who = identity.verify(token) if token else None
    return RequestContext(user_id=who.user_id if who else "", roles=who.roles if who else (),
                          client_id=config.client_id(), scope="all", channel=channel, calling_agent=calling_agent,
                          trace_id=uuid.uuid4().hex)
