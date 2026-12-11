from __future__ import annotations

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.ports.objectstore import ObjectInfo, ReadOnly


class S3ObjectStore:
    """One bucket, under one key prefix. `read_only` makes the client's source area unwritable by construction."""

    def __init__(self, *, endpoint: str, region: str | None, bucket: str, access_key: str, secret_key: str,
                 prefix: str = "", read_only: bool = False):
        self.bucket = bucket
        self.prefix = prefix.strip("/") + "/" if prefix.strip("/") else ""
        self.read_only = read_only
        self._s3 = boto3.client("s3", endpoint_url=endpoint, region_name=region, aws_access_key_id=access_key,
                                aws_secret_access_key=secret_key,
                                config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 5}))

    def put(self, key: str, body: bytes) -> None:
        if self.read_only:
            raise ReadOnly(key)
        self._s3.put_object(Bucket=self.bucket, Key=self.prefix + key, Body=body)

    def get(self, key: str) -> bytes | None:
        try:
            return self._s3.get_object(Bucket=self.bucket, Key=self.prefix + key)["Body"].read()
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise

    def head(self, key: str) -> ObjectInfo | None:
        try:
            h = self._s3.head_object(Bucket=self.bucket, Key=self.prefix + key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise
        version = h.get("VersionId") or ""
        return ObjectInfo(key, h["ContentLength"], h["LastModified"].isoformat(), "" if version == "null" else version)

    def list(self, prefix: str = "") -> list[ObjectInfo]:
        out = []
        for page in self._s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=self.prefix + prefix):
            for o in page.get("Contents", []):
                out.append(ObjectInfo(o["Key"][len(self.prefix):], o["Size"], o["LastModified"].isoformat()))
        return sorted(out, key=lambda i: i.key)

    def delete(self, key: str) -> None:
        if self.read_only:
            raise ReadOnly(key)
        self._s3.delete_object(Bucket=self.bucket, Key=self.prefix + key)
