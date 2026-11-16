"""The walk's agents never see the answer key (DESIGN.md, "The agents never see the answer key").

Two guards: the walk's loader opens only incident-data files, and no answer-key value appears in the text the
walk sends to the model.
"""
import pytest

from lore import config, seed
from lore.rules import walk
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
    have = set(LocalStore(config.RECORDS_DIR).list_incidents())
    return [i["id"] for i in seed.incidents() if i["id"] in have]


def _answer_key(inc: dict) -> list[str]:
    """Values only the answer key holds: expected action labels, the cause label, the judge's notes, the summary."""
    values = [inc["cause"], inc.get("summary") or ""]
    for dp in inc["decision_points"]:
        values.append(dp["team"]["action"])
        values += [a["action"] for a in dp.get("also_acceptable", []) if isinstance(a, dict) and a.get("action")]
        values.append(dp.get("skip_reason") or "")
    return [v for v in values if v and len(v) > 3]


@pytest.mark.parametrize("incident_id", _incidents() or [pytest.param("none", marks=pytest.mark.skip("no local records"))])
def test_the_walk_reads_incident_data_only(incident_id):
    store = OnlyIncidentData()
    src = walk.record_sources(incident_id, store=store)
    _, _, base = walk.walk_input(src)
    assert "decisions.json" not in store.opened
    leaked = [v for v in _answer_key(seed.incident(incident_id)) if v.lower() in base.lower()]
    assert not leaked, f"answer-key values in the walk's input: {leaked}"
    for marker in ("team record", "incident review", " decision: "):
        assert marker not in base, f"harness entry in the walk's input: {marker!r}"
