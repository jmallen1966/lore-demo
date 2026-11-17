"""No answer key (DESIGN.md, "No answer key"): a package holds only incident data, and the walk's loader
opens only incident files."""
import pytest

from lore import config
from lore.rules import walk
from lore.store.base import RECORD_FILES
from lore.store.local import LocalStore


class OnlyIncidentData(LocalStore):
    """A record store that refuses every file that is not incident data."""

    def __init__(self):
        super().__init__(config.RECORDS_DIR)
        self.opened: list[str] = []

    def read_text(self, incident_id: str, filename: str) -> str:
        assert filename in walk.INCIDENT_FILES, f"the walk opened {filename}, which is not incident data"
        self.opened.append(filename)
        return super().read_text(incident_id, filename)


def _incidents() -> list[str]:
    return LocalStore(config.RECORDS_DIR).list_incidents()


def test_packages_hold_only_incident_files():
    root = config.RECORDS_DIR / "incidents"
    extra = sorted(f"{d.name}/{f.name}" for d in root.iterdir() if d.is_dir() for f in d.iterdir()
                   if f.name not in RECORD_FILES)
    assert not extra, f"files in a package that are not incident data: {extra}"


@pytest.mark.parametrize("incident_id", _incidents() or [pytest.param("none", marks=pytest.mark.skip("no local records"))])
def test_meta_holds_only_the_ticket_header(incident_id):
    meta = LocalStore(config.RECORDS_DIR).read_json(incident_id, "meta.json")
    assert set(meta) <= {"id", "title", "start", "end", "service"}, f"labels in meta.json: {set(meta)}"


@pytest.mark.parametrize("incident_id", _incidents() or [pytest.param("none", marks=pytest.mark.skip("no local records"))])
def test_the_walk_reads_incident_data_only(incident_id):
    store = OnlyIncidentData()
    src = walk.record_sources(incident_id, store=store)
    walk.walk_input(src)
    assert set(store.opened) <= set(walk.INCIDENT_FILES)
