import os
from pathlib import Path

import aws_cdk as cdk

from infra.api_stack import ApiStack
from infra.auth_stack import AuthStack
from infra.crawler_stack import CrawlerStack
from infra.knowledge_stack import KnowledgeStack
from infra.storage_stack import StorageStack


def google_client_id(app: cdk.App) -> str:
    """The Google OAuth client ID: from `-c google_client_id=...`, else the repo's .env.

    Not a secret (it shows in the sign-in page URL), but it is account-specific,
    so it stays out of git. The client *secret* is in Secrets Manager.
    """
    from_context = app.node.try_get_context("google_client_id")
    if from_context:
        return from_context
    env_file = Path(__file__).resolve().parents[1] / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith("GOOGLE_CLIENT_ID="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return os.environ.get("GOOGLE_CLIENT_ID", "missing-google-client-id")


app = cdk.App()

env = cdk.Environment(region="us-east-1")

storage = StorageStack(app, "WildcatPath-Storage", env=env)
CrawlerStack(app, "WildcatPath-Crawler", storage=storage, env=env)
knowledge = KnowledgeStack(app, "WildcatPath-Knowledge", storage=storage, env=env)
auth = AuthStack(app, "WildcatPath-Auth", google_client_id=google_client_id(app), env=env)
ApiStack(app, "WildcatPath-Api", auth=auth, knowledge=knowledge, env=env)

app.synth()
