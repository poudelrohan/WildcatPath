import json

import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

from infra.api_stack import (
    CHAT_THROTTLE_BURST,
    CHAT_THROTTLE_RATE,
    GLOBAL_DAILY_LIMIT,
    THROTTLE_BURST,
    THROTTLE_RATE,
    USER_DAILY_LIMIT,
    ApiStack,
)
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


EXPECTED_ROUTES = {
    "POST /chat",
    "GET /conversations", "DELETE /conversations",
    "GET /conversations/{id}", "DELETE /conversations/{id}",
    "GET /memory", "PATCH /memory", "DELETE /memory",
    "DELETE /me",
}


def test_every_route_needs_a_cognito_token_and_nothing_else_is_open():
    _, api = make_templates()
    routes = api.find_resources("AWS::ApiGatewayV2::Route").values()
    assert {r["Properties"]["RouteKey"] for r in routes} == EXPECTED_ROUTES
    assert all(r["Properties"]["AuthorizationType"] == "JWT" for r in routes)
    api.has_resource_properties("AWS::ApiGatewayV2::Authorizer", {"AuthorizerType": "JWT"})


def test_api_is_throttled_chat_more_tightly_and_daily_limits_are_set():
    _, api = make_templates()
    api.has_resource_properties("AWS::ApiGatewayV2::Stage", {
        "StageName": "$default",
        "DefaultRouteSettings": Match.object_like(
            {"ThrottlingRateLimit": THROTTLE_RATE, "ThrottlingBurstLimit": THROTTLE_BURST}),
        "RouteSettings": {"POST /chat": {
            "ThrottlingRateLimit": CHAT_THROTTLE_RATE, "ThrottlingBurstLimit": CHAT_THROTTLE_BURST}},
    })
    assert CHAT_THROTTLE_RATE <= THROTTLE_RATE
    api.has_resource_properties("AWS::Lambda::Function", {"Environment": {"Variables": Match.object_like({
        "USER_DAILY_LIMIT": str(USER_DAILY_LIMIT),
        "GLOBAL_DAILY_LIMIT": str(GLOBAL_DAILY_LIMIT),
    })}})
    api.has_resource_properties("AWS::DynamoDB::Table", {
        "TableName": "wildcatpath-usage",
        "TimeToLiveSpecification": {"AttributeName": "expires_at", "Enabled": True},
        "BillingMode": "PAY_PER_REQUEST",
    })


def test_users_table_is_kept_on_delete_and_keyed_by_student():
    _, api = make_templates()
    (table,) = [t for t in api.find_resources("AWS::DynamoDB::Table").values()
                if t["Properties"]["TableName"] == "wildcatpath-users"]
    assert table["DeletionPolicy"] == "Retain"
    assert table["Properties"]["KeySchema"] == [
        {"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}]
    assert table["Properties"]["TimeToLiveSpecification"] == {"AttributeName": "expires_at", "Enabled": True}


def permissions(api, function_name):
    """The IAM actions a Lambda's role is allowed, by function name."""
    functions = api.find_resources("AWS::Lambda::Function")
    (role_ref,) = [f["Properties"]["Role"]["Fn::GetAtt"][0] for f in functions.values()
                   if f["Properties"]["FunctionName"] == function_name]
    actions, policies = set(), {}
    for name, policy in api.find_resources("AWS::IAM::Policy").items():
        if {"Ref": role_ref} in policy["Properties"]["Roles"]:
            policies[name] = policy
            for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
                found = statement["Action"]
                actions.update([found] if isinstance(found, str) else found)
    return actions, policies


def test_chat_lambda_permissions_are_narrow():
    _, api = make_templates()
    actions, policies = permissions(api, "wildcatpath-chat")
    assert actions == {
        "dynamodb:UpdateItem", "dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem",
        "bedrock:Retrieve", "ssm:GetParameters", "bedrock:InvokeModel",
    }  # no deletes: only the account Lambda deletes
    # The only wildcards allowed: our settings prefix, and "any region" for an approved model
    # (cross-region inference routes the call to another US region).
    allowed = json.dumps(policies).replace("parameter/wildcatpath/chat/*", "").replace(
        "arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-5-5", "")
    assert "*" not in allowed


def test_account_lambda_can_only_touch_the_users_table():
    _, api = make_templates()
    actions, policies = permissions(api, "wildcatpath-account")
    assert actions == {"dynamodb:GetItem", "dynamodb:Query", "dynamodb:UpdateItem",
                       "dynamodb:DeleteItem", "dynamodb:BatchWriteItem"}
    assert "*" not in json.dumps(policies)
    assert "UsersTable" in json.dumps(policies) and "UsageTable" not in json.dumps(policies)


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

    def code_keys(template):
        return [f["Properties"]["Code"]["S3Key"]
                for f in template.find_resources("AWS::Lambda::Function").values()]

    keys = code_keys(crawler) + code_keys(api)
    assert len(keys) == 3 and len(set(keys)) == 3  # fetch_page, chat, account: all different


def test_website_can_sign_in_and_call_the_api():
    from infra.auth_stack import SITE_ORIGINS

    app = cdk.App()
    env = cdk.Environment(account="111111111111", region="us-east-1")
    storage = StorageStack(app, "S", env=env)
    knowledge = KnowledgeStack(app, "K", storage=storage, env=env)
    auth_stack = AuthStack(app, "A", google_client_id="abc.apps.googleusercontent.com", env=env)
    api_stack = ApiStack(app, "P", auth=auth_stack, knowledge=knowledge, env=env)
    auth, api = Template.from_stack(auth_stack), Template.from_stack(api_stack)

    (client,) = auth.find_resources("AWS::Cognito::UserPoolClient").values()
    for origin in SITE_ORIGINS:
        assert f"{origin}/" in client["Properties"]["CallbackURLs"]
        assert f"{origin}/" in client["Properties"]["LogoutURLs"]

    (http_api,) = api.find_resources("AWS::ApiGatewayV2::Api").values()
    cors = http_api["Properties"]["CorsConfiguration"]
    assert cors["AllowOrigins"] == SITE_ORIGINS  # never "*"
    assert set(cors["AllowMethods"]) == {"GET", "POST", "PATCH", "DELETE"}
