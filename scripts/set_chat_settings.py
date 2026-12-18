"""Copy the chat settings from .env into AWS (run once, and again to switch models).

Writes, without printing any secret:
  SSM /wildcatpath/chat/provider     <- WILDCATPATH_PROVIDER         (String)
  SSM /wildcatpath/chat/model-id     <- WILDCATPATH_MODEL_ID         (String)
  SSM /wildcatpath/chat/base-url     <- WILDCATPATH_OPENAI_BASE_URL  (String)
  SSM /wildcatpath/chat/api-key      <- WILDCATPATH_OPENAI_API_KEY   (SecureString, encrypted)
  Secrets Manager wildcatpath/google-oauth-client-secret <- GOOGLE_CLIENT_SECRET

The chat Lambda re-reads the SSM values every 5 minutes, so a model switch
takes effect without a deploy. Secrets Manager costs $0.40/month for the one
secret; Cognito needs the Google secret from there (CloudFormation can't read
an SSM SecureString for it).

Run from the repo root:
    AWS_PROFILE=wildcatpath-dev python scripts/set_chat_settings.py           # dry run
    AWS_PROFILE=wildcatpath-dev python scripts/set_chat_settings.py --write
"""

import sys
from pathlib import Path

import boto3

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PREFIX = "/wildcatpath/chat/"  # same as infra/infra/api_stack.py
GOOGLE_SECRET_NAME = "wildcatpath/google-oauth-client-secret"  # same as infra/infra/auth_stack.py

PARAMETERS = [  # (SSM name, .env key, secure?)
    ("provider", "WILDCATPATH_PROVIDER", False),
    ("model-id", "WILDCATPATH_MODEL_ID", False),
    ("base-url", "WILDCATPATH_OPENAI_BASE_URL", False),
    ("api-key", "WILDCATPATH_OPENAI_API_KEY", True),
]


def read_env() -> dict:
    values = {}
    for line in (REPO_ROOT / ".env").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def main(write: bool) -> None:
    env = read_env()
    missing = [key for _, key, _ in PARAMETERS if not env.get(key)] + (
        [] if env.get("GOOGLE_CLIENT_SECRET") else ["GOOGLE_CLIENT_SECRET"])
    if missing:
        sys.exit(f"Missing in .env: {', '.join(missing)}")

    ssm = boto3.client("ssm")
    for name, key, secure in PARAMETERS:
        shown = "(hidden)" if secure else env[key]
        print(f"{'set' if write else 'would set'} {SETTINGS_PREFIX}{name} = {shown}")
        if write:
            ssm.put_parameter(
                Name=SETTINGS_PREFIX + name,
                Value=env[key],
                Type="SecureString" if secure else "String",
                Overwrite=True,
            )

    print(f"{'set' if write else 'would set'} secret {GOOGLE_SECRET_NAME} = (hidden)")
    if write:
        secrets = boto3.client("secretsmanager")
        try:
            secrets.put_secret_value(SecretId=GOOGLE_SECRET_NAME, SecretString=env["GOOGLE_CLIENT_SECRET"])
        except secrets.exceptions.ResourceNotFoundException:
            secrets.create_secret(
                Name=GOOGLE_SECRET_NAME,
                SecretString=env["GOOGLE_CLIENT_SECRET"],
                Description="Google OAuth client secret for WildcatPath sign-in (Cognito)",
                Tags=[{"Key": "project", "Value": "wildcatpath"}],
            )


if __name__ == "__main__":
    main(write="--write" in sys.argv)
