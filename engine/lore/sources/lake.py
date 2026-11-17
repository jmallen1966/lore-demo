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
