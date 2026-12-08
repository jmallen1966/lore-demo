"""The composition root: the one place adapters are chosen and the core is assembled. Entry points import this;
nothing else imports adapters. Configuration picks the adapters per deployment."""
from __future__ import annotations

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.adapters.identity.stub import DevIdentity
from app.core.dispatcher import Dispatcher
from app.core.ports.objectstore import ObjectStore
from app.core.registry import Registry
from app.core.services import onboarding
from app.core.services.schema import explore_get_schema
from app.core.services.status import explore_get_status
from app.shared import config


def build_object_stores() -> tuple[ObjectStore, ObjectStore]:
    """The lake's source area (read-only) and the app's workspace (read-write)."""
    if config.object_store() == "s3":
        from app.adapters.s3.objectstore import S3ObjectStore
        c = config.s3()
        return (S3ObjectStore(**c, prefix="sources", read_only=True), S3ObjectStore(**c, prefix="workspace"))
    return InMemoryObjectStore(read_only=True), InMemoryObjectStore()


def build_registry(sources: ObjectStore, workspace: ObjectStore) -> Registry:
    r = Registry()
    r.register(explore_get_status)
    r.register(explore_get_schema)
    for op in onboarding.operations(sources, workspace):
        r.register(op)
    return r


sources, workspace = build_object_stores()
registry = build_registry(sources, workspace)
audit = InMemoryAuditSink()
identity = DevIdentity()
dispatcher = Dispatcher(registry, audit)


def context_for(token: str, *, channel: str, calling_agent: str = ""):
    """The request context for a bearer token, built from nothing else (section 5.2). An unknown or missing token
    gives a context with no user, which the dispatcher refuses and audits."""
    import uuid

    from app.shared.context import RequestContext

    who = identity.verify(token) if token else None
    return RequestContext(user_id=who.user_id if who else "", roles=who.roles if who else (),
                          client_id=config.client_id(), scope="all", channel=channel, calling_agent=calling_agent,
                          trace_id=uuid.uuid4().hex)
