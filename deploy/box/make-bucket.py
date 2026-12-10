"""Makes the lake's bucket on the box's own object store if it is not there yet. Infrastructure set-up for the
testers' assembly only; at a client the store and its bucket are theirs."""
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

s3 = boto3.client("s3", endpoint_url=os.environ["LORE_S3_ENDPOINT"], region_name=os.environ.get("LORE_S3_REGION"),
                  aws_access_key_id=os.environ["LORE_S3_ACCESS_KEY"], aws_secret_access_key=os.environ["LORE_S3_SECRET_KEY"],
                  config=Config(s3={"addressing_style": "path"}))
bucket = os.environ["LORE_S3_BUCKET"]
try:
    s3.head_bucket(Bucket=bucket)
    print(f"bucket {bucket}: present")
except ClientError:
    s3.create_bucket(Bucket=bucket)
    print(f"bucket {bucket}: made")
