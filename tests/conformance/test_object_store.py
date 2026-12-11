"""One suite for every ObjectStore adapter. The fake always runs; S3 runs with LORE_LIVE_TESTS=1 against a
throwaway bucket on the configured endpoint, never the real lake bucket."""
import os
import uuid

import pytest

from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.ports.objectstore import ReadOnly


@pytest.fixture(params=["fake", "s3"])
def make(request):
    """make(read_only) gives a fresh, empty store."""
    if request.param == "fake":
        return lambda read_only=False: InMemoryObjectStore(read_only=read_only)
    from app.shared import config   # loads .env, so the LORE_S3_* settings are present
    if os.environ.get("LORE_LIVE_TESTS") != "1" or not os.environ.get("LORE_S3_ENDPOINT"):
        pytest.skip("live S3 test: set LORE_LIVE_TESTS=1 and the LORE_S3_* settings")
    from app.adapters.s3.objectstore import S3ObjectStore
    c = config.s3()
    import boto3
    s3 = boto3.client("s3", endpoint_url=c["endpoint"], region_name=c["region"], aws_access_key_id=c["access_key"],
                      aws_secret_access_key=c["secret_key"])
    bucket = "lore-demo-test"
    if bucket not in {b["Name"] for b in s3.list_buckets()["Buckets"]}:
        s3.create_bucket(Bucket=bucket)
    prefix = f"t-{uuid.uuid4().hex[:8]}"
    return lambda read_only=False: S3ObjectStore(**{**c, "bucket": bucket}, prefix=prefix, read_only=read_only)


def test_put_get_list_delete(make):
    s = make()
    assert s.get("a/b.json") is None and s.list("") == []
    s.put("a/b.json", b'{"x": 1}')
    s.put("a/c.json", b"zz")
    s.put("other.txt", b"!")
    assert s.get("a/b.json") == b'{"x": 1}'
    listed = s.list("a/")
    assert [i.key for i in listed] == ["a/b.json", "a/c.json"] and listed[0].size == 8 and listed[0].modified
    assert [i.key for i in s.list("")] == ["a/b.json", "a/c.json", "other.txt"]
    s.delete("a/b.json")
    assert s.get("a/b.json") is None and [i.key for i in s.list("a/")] == ["a/c.json"]


def test_head_gives_size_time_and_version_without_the_bytes(make):
    s = make()
    assert s.head("a/b.json") is None
    s.put("a/b.json", b'{"x": 1}')
    first = s.head("a/b.json")
    assert first.key == "a/b.json" and first.size == 8 and first.modified and isinstance(first.version_id, str)
    s.put("a/b.json", b'{"x": 22}')
    second = s.head("a/b.json")
    assert second.size == 9
    if first.version_id:                      # a store that keeps versions gives each write its own
        assert second.version_id and second.version_id != first.version_id


def test_read_only_refuses_writes(make):
    s = make(read_only=True)
    with pytest.raises(ReadOnly):
        s.put("k", b"v")
    with pytest.raises(ReadOnly):
        s.delete("k")
    assert s.list("") == []
