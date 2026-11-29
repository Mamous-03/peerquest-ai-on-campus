"""Idempotent AWS setup script for PeerQuest (team11) in eu-central-1."""

from pathlib import Path
import sys
from typing import Optional

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import dotenv_values

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"

ALLOWED_REGION = "eu-central-1"
DEFAULT_DYNAMODB_TABLE = "team11-peerquest-memory"
DEFAULT_S3_BUCKET = "team11-peerquest-notes"

PUBLIC_ACCESS_BLOCK = {
    "BlockPublicAcls": True,
    "IgnorePublicAcls": True,
    "BlockPublicPolicy": True,
    "RestrictPublicBuckets": True,
}


def _resolve_team11_name(raw_name: Optional[str], default_name: str) -> str:
    """Enforce team11- resource naming prefix."""
    candidate = (raw_name or "").strip()
    if candidate.startswith("team11-"):
        return candidate
    return default_name


def load_setup_config(env_path: Optional[Path] = None) -> tuple[str, str, str, str, str]:
    """Load AWS credentials and team11 resource names strictly from backend/.env."""
    resolved_env = env_path or ENV_PATH
    if not resolved_env.exists():
        raise RuntimeError(
            "Missing backend/.env. Copy backend/.env.example to backend/.env and configure team11 keys."
        )

    values = dotenv_values(resolved_env)
    access_key = (values.get("AWS_ACCESS_KEY_ID") or "").strip()
    secret_key = (values.get("AWS_SECRET_ACCESS_KEY") or "").strip()
    if not access_key or not secret_key:
        raise RuntimeError(
            "Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY in backend/.env."
        )

    region = ALLOWED_REGION
    table_name = _resolve_team11_name(
        values.get("DYNAMODB_TABLE_NAME"), DEFAULT_DYNAMODB_TABLE
    )
    bucket_name = _resolve_team11_name(
        values.get("S3_BUCKET_NAME"), DEFAULT_S3_BUCKET
    )
    return access_key, secret_key, region, table_name, bucket_name


def ensure_dynamodb_table(
    session: boto3.Session, region: str, table_name: str
) -> tuple[str, str]:
    """Ensure the single-table DynamoDB resource exists and is ACTIVE."""
    ddb = session.client(
        "dynamodb",
        region_name=region,
        config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 1}),
    )

    try:
        desc = ddb.describe_table(TableName=table_name)
        status = desc.get("Table", {}).get("TableStatus", "UNKNOWN")
        if status == "CREATING":
            ddb.get_waiter("table_exists").wait(TableName=table_name)
        return "EXISTS", f"Table {table_name} is ACTIVE in {region}."
    except ClientError as exc:
        err_code = str(exc.response.get("Error", {}).get("Code", ""))
        if err_code == "ResourceNotFoundException":
            try:
                ddb.create_table(
                    TableName=table_name,
                    AttributeDefinitions=[
                        {"AttributeName": "pk", "AttributeType": "S"},
                        {"AttributeName": "sk", "AttributeType": "S"},
                    ],
                    KeySchema=[
                        {"AttributeName": "pk", "KeyType": "HASH"},
                        {"AttributeName": "sk", "KeyType": "RANGE"},
                    ],
                    BillingMode="PAY_PER_REQUEST",
                )
                ddb.get_waiter("table_exists").wait(TableName=table_name)
                return (
                    "CREATED",
                    f"Created table {table_name} (PAY_PER_REQUEST) and confirmed ACTIVE.",
                )
            except ClientError as create_exc:
                create_code = str(create_exc.response.get("Error", {}).get("Code", ""))
                if create_code == "ResourceInUseException":
                    ddb.get_waiter("table_exists").wait(TableName=table_name)
                    return "EXISTS", f"Table {table_name} is ACTIVE in {region}."
                if create_code in ("AccessDeniedException", "AccessDenied"):
                    return "ACCESS_DENIED", str(create_exc)
                return "ERROR", str(create_exc)
            except BotoCoreError as create_exc:
                return "ERROR", str(create_exc)

        if err_code in (
            "AccessDeniedException",
            "AccessDenied",
            "UnrecognizedClientException",
        ):
            return "ACCESS_DENIED", str(exc)
        return "ERROR", str(exc)
    except BotoCoreError as exc:
        return "ERROR", str(exc)


def ensure_s3_bucket(
    session: boto3.Session, region: str, bucket_name: str
) -> tuple[str, str]:
    """Ensure the private S3 lecture-notes bucket exists in eu-central-1."""
    s3 = session.client(
        "s3",
        region_name=region,
        config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 1}),
    )

    def apply_public_access_block() -> str:
        try:
            s3.put_public_access_block(
                Bucket=bucket_name,
                PublicAccessBlockConfiguration=PUBLIC_ACCESS_BLOCK,
            )
            return "Public access blocked."
        except ClientError as pab_exc:
            pab_code = str(pab_exc.response.get("Error", {}).get("Code", ""))
            if pab_code in ("AccessDenied", "AccessDeniedException", "403"):
                return "Public access block skipped (AccessDenied)."
            return f"Public access block note: {pab_exc}"
        except BotoCoreError as pab_exc:
            return f"Public access block note: {pab_exc}"

    try:
        s3.head_bucket(Bucket=bucket_name)
        pab_note = apply_public_access_block()
        return "EXISTS", f"Bucket {bucket_name} exists in {region}. {pab_note}"
    except ClientError as exc:
        err_code = str(exc.response.get("Error", {}).get("Code", ""))
        if err_code in ("404", "NoSuchBucket", "NotFound", "403", "AccessDenied", "Forbidden"):
            try:
                s3.create_bucket(
                    Bucket=bucket_name,
                    CreateBucketConfiguration={"LocationConstraint": region},
                )
                s3.get_waiter("bucket_exists").wait(Bucket=bucket_name)
                pab_note = apply_public_access_block()
                return "CREATED", f"Created bucket {bucket_name} in {region}. {pab_note}"
            except ClientError as create_exc:
                create_code = str(create_exc.response.get("Error", {}).get("Code", ""))
                if create_code == "BucketAlreadyOwnedByYou":
                    pab_note = apply_public_access_block()
                    return (
                        "EXISTS",
                        f"Bucket {bucket_name} already owned by you in {region}. {pab_note}",
                    )
                if create_code in ("AccessDenied", "AccessDeniedException", "403"):
                    return "ACCESS_DENIED", str(create_exc)
                return "ERROR", str(create_exc)
            except BotoCoreError as create_exc:
                return "ERROR", str(create_exc)
        return "ERROR", str(exc)
    except BotoCoreError as exc:
        return "ERROR", str(exc)


def main() -> int:
    """Run idempotent DynamoDB and S3 provisioning for PeerQuest team11."""
    try:
        access_key, secret_key, region, table_name, bucket_name = load_setup_config(
            ENV_PATH
        )
    except RuntimeError as exc:
        print(f"[CONFIG_ERROR] {exc}")
        return 1

    # Explicit credentials avoid ~/.aws fallback.
    session = boto3.Session(
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
    )

    ddb_status, ddb_detail = ensure_dynamodb_table(session, region, table_name)
    s3_status, s3_detail = ensure_s3_bucket(session, region, bucket_name)

    print(f"[DynamoDB] {table_name} ({region}): {ddb_status} | {ddb_detail}")
    print(f"[S3]       {bucket_name} ({region}): {s3_status} | {s3_detail}")

    if ddb_status in ("CREATED", "EXISTS") and s3_status in ("CREATED", "EXISTS"):
        return 0
    if ddb_status == "ACCESS_DENIED" or s3_status == "ACCESS_DENIED":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
