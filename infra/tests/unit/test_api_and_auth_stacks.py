import json

import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

from infra.api_stack import GLOBAL_DAILY_LIMIT, USER_DAILY_LIMIT, ApiStack
from infra.auth_stack import GOOGLE_SECRET_NAME, AuthStack
from infra.knowledge_stack import KnowledgeStack
from infra.storage_stack import StorageStack


def make_templates():
    app = cdk.App()
    env = cdk.Environment(account="111111111111", region="us-east-1")
    storage = StorageStack(app, "TestStorage", env=env)
    knowledge = KnowledgeStack(app, "TestKnowledge", storage=storage, env=env)
    auth = AuthStack(app, "TestAuth", google_client_id="abc.apps.googleusercontent.com", env=env)
    api = ApiStack(app, "TestApi", auth=auth, knowledge=knowledge, env=env)
    return Template.from_stack(auth), Template.from_stack(api)


def test_sign_in_is_google_only_on_the_lite_plan():
    auth, _ = make_templates()
    auth.has_resource_properties("AWS::Cognito::UserPool", {
        "UserPoolTier": "LITE",
        "AdminCreateUserConfig": {"AllowAdminCreateUserOnly": True},  # no self sign-up with passwords
    })
    auth.has_resource_properties("AWS::Cognito::UserPoolClient", {
        "SupportedIdentityProviders": ["Google"],
        "AllowedOAuthFlows": ["code"],
        "GenerateSecret": False,
    })
    auth.has_resource_properties("AWS::Cognito::UserPoolDomain", {"Domain": "wildcatpath-dev"})


def test_google_secret_comes_from_secrets_manager_not_the_template():
    auth, _ = make_templates()
    (idp,) = auth.find_resources("AWS::Cognito::UserPoolIdentityProvider").values()
    secret = json.dumps(idp["Properties"]["ProviderDetails"]["client_secret"])
    assert f"resolve:secretsmanager:{GOOGLE_SECRET_NAME}" in secret


def test_chat_route_needs_a_cognito_token():
    _, api = make_templates()
    api.has_resource_properties("AWS::ApiGatewayV2::Route", {
        "RouteKey": "POST /chat",
        "AuthorizationType": "JWT",
    })
    api.has_resource_properties("AWS::ApiGatewayV2::Authorizer", {"AuthorizerType": "JWT"})
    assert len(api.find_resources("AWS::ApiGatewayV2::Route")) == 1  # nothing else is open


def test_api_is_throttled_and_daily_limits_are_set():
    _, api = make_templates()
    api.has_resource_properties("AWS::ApiGatewayV2::Stage", {
        "StageName": "$default",
        "DefaultRouteSettings": Match.object_like({"ThrottlingRateLimit": 2, "ThrottlingBurstLimit": 5}),
    })
    api.has_resource_properties("AWS::Lambda::Function", {"Environment": {"Variables": Match.object_like({
        "USER_DAILY_LIMIT": str(USER_DAILY_LIMIT),
        "GLOBAL_DAILY_LIMIT": str(GLOBAL_DAILY_LIMIT),
    })}})
    api.has_resource_properties("AWS::DynamoDB::Table", {
        "TimeToLiveSpecification": {"AttributeName": "expires_at", "Enabled": True},
        "BillingMode": "PAY_PER_REQUEST",
    })


def test_chat_lambda_permissions_are_narrow():
    _, api = make_templates()
    policies = api.find_resources("AWS::IAM::Policy")
    actions = set()
    for policy in policies.values():
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
            found = statement["Action"]
            actions.update([found] if isinstance(found, str) else found)
    assert actions == {"dynamodb:UpdateItem", "bedrock:Retrieve", "ssm:GetParameters", "bedrock:InvokeModel"}
    # The only wildcards allowed: our settings prefix, and "any region" for an approved model
    # (cross-region inference routes the call to another US region).
    allowed = json.dumps(policies).replace("parameter/wildcatpath/chat/*", "").replace(
        "arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-5-5", "")
    assert "*" not in allowed


def test_each_lambda_ships_its_own_code():
    """Regression: the chat Lambda once got fetch_page's zip (same asset hash)."""
    from infra.crawler_stack import CrawlerStack

    app = cdk.App()
    env = cdk.Environment(account="111111111111", region="us-east-1")
    storage = StorageStack(app, "S", env=env)
    knowledge = KnowledgeStack(app, "K", storage=storage, env=env)
    auth = AuthStack(app, "A", google_client_id="abc.apps.googleusercontent.com", env=env)
    crawler_stack = CrawlerStack(app, "C", storage=storage, env=env)
    api_stack = ApiStack(app, "P", auth=auth, knowledge=knowledge, env=env)
    crawler, api = Template.from_stack(crawler_stack), Template.from_stack(api_stack)

    def code_key(template):
        (fn,) = template.find_resources("AWS::Lambda::Function").values()
        return fn["Properties"]["Code"]["S3Key"]

    assert code_key(crawler) != code_key(api)
