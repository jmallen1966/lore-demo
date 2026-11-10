"""Agent adapters. Vendor A always runs on the loop adapter; Vendor B on the loop adapter or,
with LORE_VENDOR_B_ADAPTER=managed, on Claude Managed Agents."""
from __future__ import annotations

from .. import config
from .base import Adapter

_adapters: dict[str, Adapter] = {}
_override: dict[str, Adapter] = {}


def adapter_name(agent: str) -> str:
    if agent == "vendor_b" and config.vendor_b_adapter() == "managed":
        return "managed"
    return "loop"


def get_adapter(agent: str) -> Adapter:
    if agent in _override:
        return _override[agent]
    name = adapter_name(agent)
    if name not in _adapters:
        if name == "managed":
            from .managed import ManagedAdapter
            _adapters[name] = ManagedAdapter()
        else:
            from .loop import LoopAdapter
            _adapters[name] = LoopAdapter()
    return _adapters[name]


def set_adapter(agent: str, adapter: Adapter | None) -> None:
    """Tests install a stub adapter here. Stubs never feed the demo."""
    if adapter is None:
        _override.pop(agent, None)
    else:
        _override[agent] = adapter
