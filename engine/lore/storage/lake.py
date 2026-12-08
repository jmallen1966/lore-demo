"""Read and write any key in the lake: the S3 bucket when LORE_STORE=s3, else a local folder
(data/state/lake/) with the same key layout."""
from __future__ import annotations

import json
from pathlib import Path

from .. import config
from ..observability import telemetry
from . import get_store


def _s3():
    st = get_store()
    return st if st.name == "s3" else None


def _local(key: str) -> Path:
    if ".." in key or key.startswith("/"):
        raise ValueError("bad lake key")
    return config.STATE_DIR / "lake" / key


META = ".meta.json"   # local folder only: the object metadata S3 keeps with an object, in a file beside it


def put(key: str, text: str, data_date: str | None = None) -> str:
    """Write an object. data_date, when the writer knows it, is when the record's data was created (a ticket's
    opening, an episode's first event, ...), kept as the object's metadata."""
    zone = key.split("/", 1)[0]
    telemetry.count("lore.storage.writes", description="objects written to the lake", **{"lore.zone": zone})
    telemetry.count("lore.storage.written", len(text.encode()), "By", "bytes written to the lake", **{"lore.zone": zone})
    st = _s3()
    if st:
        st.ensure_bucket()
        st.s3.put_object(Bucket=st.bucket, Key=st.prefix + key, Body=text.encode(), ContentType="application/json",
                         Metadata={"data-date": data_date} if data_date else {})
        return f"s3://{st.bucket}/{st.prefix}{key}"
    p = _local(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    side = p.with_name(p.name + META)
    if data_date:
        side.write_text(json.dumps({"data-date": data_date}))
    elif side.exists():
        side.unlink()
    return str(p)


def data_date(key: str) -> str | None:
    """The data date stamped on an object when it was written, if any (one metadata request; the body is not read)."""
    st = _s3()
    if st:
        try:
            return st.s3.head_object(Bucket=st.bucket, Key=st.prefix + key).get("Metadata", {}).get("data-date")
        except Exception:
            return None
    side = _local(key).with_name(_local(key).name + META)
    return json.loads(side.read_text()).get("data-date") if side.exists() else None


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
    base = root / prefix.rsplit("/", 1)[0] if "/" in prefix else root   # a prefix may end partway into a name
    if not base.exists():
        return []
    return sorted(k for p in base.rglob("*") if p.is_file() and not p.name.endswith(META)
                  and (k := str(p.relative_to(root))).startswith(prefix))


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
                elif p.name.endswith(META):
                    continue
                else:
                    s = p.stat()
                    files.append({"key": k, "size": s.st_size,
                                  "modified": datetime.fromtimestamp(s.st_mtime, timezone.utc).isoformat(),
                                  "etag": str(s.st_mtime_ns)})
    for f in files:
        f.pop("etag", None)
        f["data_date"] = data_date(f["key"])
    return {"prefix": prefix, "folders": sorted(folders), "files": sorted(files, key=lambda f: f["key"])}


def delete(key: str) -> None:
    st = _s3()
    if st:
        st.s3.delete_object(Bucket=st.bucket, Key=st.prefix + key)
        return
    p = _local(key)
    for q in (p, p.with_name(p.name + META)):
        if q.exists():
            q.unlink()
