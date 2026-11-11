"""S3-compatible record store: the RustFS lake on this VM (LORE_STORE=s3).

Records live at s3://<LORE_S3_BUCKET>/<LORE_S3_PREFIX>incidents/<incident_id>/<file>, the same layout as
data/records/. Records never change once generated, so reads are cached in memory.
"""
from __future__ import annotations

import threading

from .. import config
from .base import RecordStore


def _client():
    import boto3
    from botocore.config import Config
    return boto3.client(
        "s3",
        endpoint_url=config.env("LORE_S3_ENDPOINT"),
        region_name=config.env("LORE_S3_REGION", "us-east-1"),
        aws_access_key_id=config.env("LORE_S3_ACCESS_KEY"),
        aws_secret_access_key=config.env("LORE_S3_SECRET_KEY"),
        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 5}),
    )


class S3Store(RecordStore):
    name = "s3"

    def __init__(self, bucket: str | None = None, prefix: str | None = None):
        missing = [k for k in ("LORE_S3_ENDPOINT", "LORE_S3_ACCESS_KEY", "LORE_S3_SECRET_KEY") if not config.env(k)]
        if missing:
            raise RuntimeError(f"LORE_STORE=s3 needs {', '.join(missing)}")
        self.bucket = bucket or config.env("LORE_S3_BUCKET", "lore-demo")
        p = config.env("LORE_S3_PREFIX", "") if prefix is None else prefix
        self.prefix = (p.strip("/") + "/") if p.strip("/") else ""
        self.s3 = _client()
        self._cache: dict[str, str] = {}
        self._lock = threading.Lock()

    def _key(self, incident_id: str, filename: str) -> str:
        if "/" in incident_id or ".." in incident_id or "/" in filename or ".." in filename:
            raise ValueError("bad record path")
        return f"{self.prefix}incidents/{incident_id}/{filename}"

    def ensure_bucket(self) -> None:
        names = {b["Name"] for b in self.s3.list_buckets()["Buckets"]}
        if self.bucket not in names:
            self.s3.create_bucket(Bucket=self.bucket)

    def list_incidents(self) -> list[str]:
        out, token = [], None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": f"{self.prefix}incidents/", "Delimiter": "/"}
            if token:
                kw["ContinuationToken"] = token
            resp = self.s3.list_objects_v2(**kw)
            out += [cp["Prefix"].rstrip("/").split("/")[-1] for cp in resp.get("CommonPrefixes", [])]
            if not resp.get("IsTruncated"):
                return sorted(out)
            token = resp["NextContinuationToken"]

    def read_text(self, incident_id: str, filename: str) -> str:
        key = self._key(incident_id, filename)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        try:
            body = self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read().decode()
        except self.s3.exceptions.NoSuchKey:
            raise FileNotFoundError(f"{incident_id}/{filename}") from None
        with self._lock:
            self._cache[key] = body
        return body

    def write_text(self, incident_id: str, filename: str, text: str) -> None:
        key = self._key(incident_id, filename)
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=text.encode(),
                           ContentType="application/json" if filename.endswith((".json", ".jsonl")) else "text/markdown")
        with self._lock:
            self._cache[key] = text


def upload_records() -> dict:
    """Copy data/records/ into the lake, byte for byte, and check every file reads back the same."""
    from .local import LocalStore
    from .base import RECORD_FILES
    local, lake = LocalStore(), S3Store()
    lake.ensure_bucket()
    n = 0
    for inc in local.list_incidents():
        for f in RECORD_FILES:
            if local.exists(inc, f):
                lake.write_text(inc, f, local.read_text(inc, f))
                n += 1
    fresh = S3Store()
    bad = [f"{i}/{f}" for i in local.list_incidents() for f in RECORD_FILES
           if local.exists(i, f) and fresh.read_text(i, f) != local.read_text(i, f)]
    return {"bucket": lake.bucket, "prefix": lake.prefix, "files": n,
            "incidents": len(fresh.list_incidents()), "mismatched": bad}
