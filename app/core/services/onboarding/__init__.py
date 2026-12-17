"""Source onboarding (architecture.md, section 13): connect a source, define how it maps to the standard schema, and
load it. One module per capability group, inventory (Explore's listing), mapping and ingest, over what they share
in common; this module assembles their operations for the composition root."""
from __future__ import annotations

from ....shared.lake import Lake
from ....shared.settings import Settings
from ...ports.graph import GraphStore
from ...ports.objectstore import ObjectStore
from ...ports.vector import Embedder, VectorStore
from ...registry import Operation
from . import ingest, inventory, mapping


def operations(sources: ObjectStore, workspace: ObjectStore, graph: GraphStore, lake: Lake,
               settings: Settings | None = None, vectors: VectorStore | None = None,
               embedder: Embedder | None = None) -> list[Operation]:
    return [inventory.operation(sources, workspace, lake),
            *mapping.operations(sources, workspace, lake),
            *ingest.operations(sources, workspace, graph, lake, settings, vectors, embedder)]
