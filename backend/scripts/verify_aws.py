"""Verify local team11 AWS credentials and Bedrock model access in eu-central-1."""

from pathlib import Path
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import dotenv_values, load_dotenv

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"

MODELS = [
    "eu.amazon.nova-pro-v1:0",
    "eu.amazon.nova-lite-v1:0",
    "eu.amazon.nova-micro-v1:0",
    "eu.amazon.nova-2-lite-v1:0",
]


def load_team_config(env_path: Path) -> tuple[str, str, str]:
    """Load AWS credentials strictly from backend/.env to avoid ~/.aws profile fallback."""
    if not env_path.exists():
        print(
            "Missing backend/.env. Copy backend/.env.example to backend/.env and paste your team11 keys."
        )
        sys.exit(1)

    load_dotenv(dotenv_path=env_path, override=True)
    values = dotenv_values(env_path)
    access_key = (values.get("AWS_ACCESS_KEY_ID") or "").strip()
    secret_key = (values.get("AWS_SECRET_ACCESS_KEY") or "").strip()
    region = (values.get("AWS_DEFAULT_REGION") or "eu-central-1").strip() or "eu-central-1"

    if not access_key or not secret_key:
        print(
            "Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY in backend/.env. "
            "Copy backend/.env.example to backend/.env and paste your team11 keys."
        )
        sys.exit(1)

    return access_key, secret_key, region


def extract_text(response: dict) -> str:
    """Extract concatenated text blocks from a Bedrock Converse API response."""
    blocks = response.get("output", {}).get("message", {}).get("content", [])
    return " ".join(
        block["text"].strip()
        for block in blocks
        if isinstance(block, dict) and "text" in block
    ).strip()


def verify_sts(session: boto3.Session, region: str) -> None:
    """Verify AWS STS caller identity for the configured session."""
    try:
        identity = session.client("sts", region_name=region).get_caller_identity()
    except (BotoCoreError, ClientError) as exc:
        print(f"STS FAIL | {exc}")
        sys.exit(1)

    print(
        f"STS OK | Account: {identity.get('Account')} | ARN: {identity.get('Arn')} | Region: {region}"
    )


def verify_models(session: boto3.Session, region: str) -> int:
    """Probe each EU Bedrock inference profile and return the count of passing models."""
    brt = session.client("bedrock-runtime", region_name=region)
    ok_count = 0

    for model_id in MODELS:
        try:
            response = brt.converse(
                modelId=model_id,
                messages=[{"role": "user", "content": [{"text": "Reply with OK only."}]}],
                inferenceConfig={"maxTokens": 32, "temperature": 0.0},
            )
            text = extract_text(response)
            print(f"[OK]   {model_id} -> {text}")
            ok_count += 1
        except (BotoCoreError, ClientError, Exception) as exc:
            print(f"[FAIL] {model_id} -> {exc}")

    return ok_count


def main() -> int:
    """Run AWS STS and Bedrock verification for team11."""
    access_key, secret_key, region = load_team_config(ENV_PATH)
    # Pass keys explicitly to Session so boto3 never falls back to ~/.aws or shell env vars.
    session = boto3.Session(
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
    )
    verify_sts(session, region)
    ok_count = verify_models(session, region)
    print(f"Summary: {ok_count}/{len(MODELS)} Bedrock models responded.")
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
