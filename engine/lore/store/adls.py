"""Azure Data Lake record store: not built.

Milestone 8 was skipped because the data lake settings (ADLS_ACCOUNT_URL, ADLS_FILESYSTEM, and a
signed-in Azure identity or ADLS_SAS_TOKEN) were not present when the demo was built. The local
record store is used instead. See PROGRESS.md.
"""
from __future__ import annotations

from .base import RecordStore


class AdlsStore(RecordStore):
    name = "adls"

    def __init__(self):
        raise RuntimeError("LORE_STORE=adls is not available: the data lake store was not built because the "
                           "data lake settings were absent at build time. Use LORE_STORE=local.")

    def list_incidents(self) -> list[str]:  # pragma: no cover
        raise NotImplementedError

    def read_text(self, incident_id: str, filename: str) -> str:  # pragma: no cover
        raise NotImplementedError

    def write_text(self, incident_id: str, filename: str, text: str) -> None:  # pragma: no cover
        raise NotImplementedError
