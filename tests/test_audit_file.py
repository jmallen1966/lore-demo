"""The file-backed audit log: append-only, hash-chained, and the chain continues across a restart."""
import json

from app.adapters.files.audit import FIRST, FileAuditSink, verify
from app.core.ports.audit import AuditRecord


def record(n: int, **more) -> AuditRecord:
    return AuditRecord(time=f"2026-12-10T10:00:0{n}+00:00", user_id="dev-admin", calling_agent="", channel="web",
                       operation="explore_get_entity", outcome="ok", target_ids=(f"e{n}",), trace_id="t", event="entity_read",
                       **more)


def test_records_chain_and_the_chain_survives_a_restart(tmp_path):
    path = tmp_path / "audit" / "audit.jsonl"
    sink = FileAuditSink(path)
    sink.append(record(1))
    sink.append(record(2, detail={"problems": 2}))
    lines = [json.loads(l) for l in path.read_text().splitlines()]
    assert lines[0]["prev"] == FIRST and lines[1]["prev"] == lines[0]["hash"]
    assert lines[1]["target_ids"] == ["e2"] and lines[1]["detail"] == {"problems": 2} and lines[1]["outcome"] == "ok"
    assert set(lines[0]) == {"time", "user_id", "calling_agent", "channel", "operation", "outcome", "target_ids", "trace_id",
                             "event", "detail", "prev", "hash"}                     # names, ids, outcomes, times; no values
    FileAuditSink(path).append(record(3))                                           # a new process continues the chain
    assert verify(path) == (3, None)


def test_a_changed_or_removed_line_breaks_the_chain_where_it_happened(tmp_path):
    path = tmp_path / "audit.jsonl"
    sink = FileAuditSink(path)
    for n in range(1, 5):
        sink.append(record(n))
    lines = path.read_text().splitlines()
    tampered = {**json.loads(lines[1]), "outcome": "denied"}
    path.write_text("\n".join([lines[0], json.dumps(tampered, sort_keys=True, separators=(",", ":"))] + lines[2:]) + "\n")
    assert verify(path) == (1, 2)
    path.write_text("\n".join([lines[0]] + lines[2:]) + "\n")                        # a line removed
    assert verify(path) == (1, 2)


def test_the_running_stack_writes_the_file_sink_unless_told_otherwise(monkeypatch, tmp_path):
    from app.wiring import build_audit
    from app.adapters.fakes.audit import InMemoryAuditSink
    assert isinstance(build_audit(), InMemoryAuditSink)                             # conftest pins fake
    monkeypatch.setenv("LORE_AUDIT_SINK", "file")
    (tmp_path / "lore.toml").write_text(f'[audit]\npath = "{tmp_path / "audit.jsonl"}"\n')
    monkeypatch.setenv("LORE_SETTINGS", str(tmp_path / "lore.toml"))
    sink = build_audit()
    assert isinstance(sink, FileAuditSink) and sink.path == tmp_path / "audit.jsonl"      # the path is the settings file's


def test_two_writers_on_one_file_share_one_chain(tmp_path):
    """The API and the MCP server are two processes writing the same file."""
    path = tmp_path / "audit.jsonl"
    a, b = FileAuditSink(path), FileAuditSink(path)
    a.append(record(1))
    b.append(record(2))
    a.append(record(3))
    b.append(record(4))
    assert verify(path) == (4, None)


def test_a_line_longer_than_the_tail_window_does_not_stop_the_next_start(tmp_path):
    path = tmp_path / "audit.jsonl"
    FileAuditSink(path).append(record(1, detail={f"k{i}": "x" * 60 for i in range(2000)}))   # about 140 KB
    assert path.stat().st_size > 65536
    FileAuditSink(path).append(record(2))                                                      # reopens and continues
    assert verify(path) == (2, None)
