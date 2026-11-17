"""Read and write any key in the lake: the S3 bucket when LORE_STORE=s3, else a local folder
(data/state/lake/) with the same key layout."""
from __future__ import annotations

from pathlib import Path

from .. import config
from ..store import get_store


def _s3():
    st = get_store()
    return st if st.name == "s3" else None


def _local(key: str) -> Path:
    if ".." in key or key.startswith("/"):
        raise ValueError("bad lake key")
    return config.STATE_DIR / "lake" / key


def put(key: str, text: str) -> str:
    st = _s3()
    if st:
        st.ensure_bucket()
        st.s3.put_object(Bucket=st.bucket, Key=st.prefix + key, Body=text.encode(), ContentType="application/json")
        return f"s3://{st.bucket}/{st.prefix}{key}"
    p = _local(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return str(p)


def get(key: str) -> str | None:
    st = _s3()
    if st:
        try:
            return st.s3.get_object(Bucket=st.bucket, Key=st.prefix + key)["Body"].read().decode()
        except st.s3.exceptions.NoSuchKey:
            return None
    p = _local(key)
    return p.read_text() if p.exists() else None


def keys(prefix: str) -> list[str]:
    """Every key under a prefix, relative to the lake's root."""
    st = _s3()
    if st:
        out, token = [], None
        while True:
            kw = {"Bucket": st.bucket, "Prefix": st.prefix + prefix}
            if token:
                kw["ContinuationToken"] = token
            r = st.s3.list_objects_v2(**kw)
            out += [o["Key"][len(st.prefix):] for o in r.get("Contents", [])]
            if not r.get("IsTruncated"):
                return sorted(out)
            token = r["NextContinuationToken"]
    root = config.STATE_DIR / "lake"
    return sorted(str(p.relative_to(root)) for p in root.glob(prefix + "**/*") if p.is_file()) if root.exists() else []


def where() -> str:
    """Where the lake is: the bucket's URI, or the local folder."""
    st = _s3()
    return f"s3://{st.bucket}/{st.prefix}" if st else str(config.STATE_DIR / "lake") + "/"


def info() -> dict:
    """What the lake is: the store, its endpoint and bucket."""
    st = _s3()
    if st:
        return {"store": "s3", "endpoint": st.s3.meta.endpoint_url, "bucket": st.bucket, "prefix": st.prefix}
    return {"store": "local", "endpoint": str(config.STATE_DIR / "lake"), "bucket": "", "prefix": ""}


def list_dir(prefix: str = "") -> dict:
    """One level of the lake under a prefix: its folders and its files (key, size, modified)."""
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    if ".." in prefix or prefix.startswith("/"):
        raise ValueError("bad lake prefix")
    st = _s3()
    folders: list[str] = []
    files: list[dict] = []
    if st:
        token = None
        while True:
            kw = {"Bucket": st.bucket, "Prefix": st.prefix + prefix, "Delimiter": "/"}
            if token:
                kw["ContinuationToken"] = token
            r = st.s3.list_objects_v2(**kw)
            folders += [p["Prefix"][len(st.prefix):] for p in r.get("CommonPrefixes", [])]
            files += [{"key": o["Key"][len(st.prefix):], "size": o["Size"],
                       "modified": o["LastModified"].isoformat(), "etag": o.get("ETag", "")} for o in r.get("Contents", [])]
            if not r.get("IsTruncated"):
                break
            token = r["NextContinuationToken"]
    else:
        from datetime import datetime, timezone
        base = config.STATE_DIR / "lake" / prefix
        if base.is_dir():
            for p in sorted(base.iterdir()):
                k = prefix + p.name
                if p.is_dir():
                    folders.append(k + "/")
                else:
                    s = p.stat()
                    files.append({"key": k, "size": s.st_size,
                                  "modified": datetime.fromtimestamp(s.st_mtime, timezone.utc).isoformat(),
                                  "etag": str(s.st_mtime_ns)})
    for f in files:
        f["created"] = created(f["key"], f.pop("etag"))
    return {"prefix": prefix, "folders": sorted(folders), "files": sorted(files, key=lambda f: f["key"])}


def delete(key: str) -> None:
    st = _s3()
    if st:
        st.s3.delete_object(Bucket=st.bucket, Key=st.prefix + key)
        return
    p = _local(key)
    if p.exists():
        p.unlink()


# ------------------------------------------------------------------ when a record's data was created

_created_cache: dict[tuple[str, str], str | None] = {}


def created_of(rec) -> str | None:
    """When the data in a record was created, from the record itself: a ticket's opened time, an episode's first
    event, a page's or a manifest's creation, a channel's creation (epoch seconds)."""
    if not isinstance(rec, dict):
        return None
    for k in ("opened_at", "first_event_time", "created_at", "made_at", "pulled_at"):
        if isinstance(rec.get(k), str) and rec[k]:
            return rec[k]
    ch = rec.get("channel")
    if isinstance(ch, dict) and isinstance(ch.get("created"), (int, float)):
        from datetime import datetime, timezone
        return datetime.fromtimestamp(ch["created"], timezone.utc).isoformat()
    return None


def created(key: str, version: str) -> str | None:
    """The record's created time, read once per version of the object."""
    import json
    ck = (key, version)
    if ck not in _created_cache:
        try:
            _created_cache[ck] = created_of(json.loads(get(key) or "null")) if key.endswith(".json") else None
        except ValueError:
            _created_cache[ck] = None
    return _created_cache[ck]
