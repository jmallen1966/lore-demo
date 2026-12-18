"""Channel records in the lake: the source area's slack.channels path, one JSON file per channel id, written by this
process the way a source system's pull would write them. This is the one place outside app/adapters that holds a
bucket client, allowed by name in tests/test_layers.py: the core treats the source area as read-only, so the pull
that fills it cannot go through the core."""
from __future__ import annotations

import json

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


class LakeRecords:
    def __init__(self, *, endpoint: str | None, region: str | None, bucket: str, access_key: str | None,
                 secret_key: str | None, sources: str, path: str) -> None:
        self._bucket = bucket
        self._prefix = f"{sources.strip('/')}/{path.strip('/')}/"
        self._s3 = boto3.client("s3", endpoint_url=endpoint, region_name=region, aws_access_key_id=access_key,
                                aws_secret_access_key=secret_key,
                                config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 5}))

    def key(self, channel_id: str) -> str:
        return f"{self._prefix}{channel_id}.json"

    def get(self, channel_id: str) -> dict | None:
        try:
            body = self._s3.get_object(Bucket=self._bucket, Key=self.key(channel_id))["Body"].read()
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise
        return json.loads(body)

    def put(self, channel_id: str, record: dict) -> None:
        body = json.dumps(record, ensure_ascii=False, indent=1).encode("utf-8")
        self._s3.put_object(Bucket=self._bucket, Key=self.key(channel_id), Body=body, ContentType="application/json")
