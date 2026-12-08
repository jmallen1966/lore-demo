"""The composition root: the one place adapters are chosen and the core is assembled. Entry points import this;
nothing else imports adapters. Configuration will pick the adapters per deployment; today it is the fakes."""
from __future__ import annotations

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.identity.stub import DevIdentity
from app.core.dispatcher import Dispatcher
from app.core.registry import Registry
from app.core.services.status import explore_get_status


def build_registry() -> Registry:
    r = Registry()
    r.register(explore_get_status)
    return r


registry = build_registry()
audit = InMemoryAuditSink()
identity = DevIdentity()
dispatcher = Dispatcher(registry, audit)
