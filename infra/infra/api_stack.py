from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Stack,
    Tags,
    aws_apigatewayv2 as apigw,
    aws_apigatewayv2_authorizers as authorizers,
    aws_apigatewayv2_integrations as integrations,
    aws_dynamodb as dynamodb,
    aws_iam as iam,
    aws_lambda as _lambda,
    aws_logs as logs,
)
from constructs import Construct

from infra.auth_stack import SITE_ORIGINS, AuthStack
from infra.bundling import lambda_code
from infra.knowledge_stack import KnowledgeStack

# Model settings the chat Lambda reads (ADR 0004). Created and changed with
# scripts/set_chat_settings.py, not by CDK, so switching models needs no deploy.
SETTINGS_PREFIX = "/wildcatpath/chat/"

# Cost brakes (ADR 0004). Each question: 2 Knowledge Base searches ($0.002) + 2 model calls.
USER_DAILY_LIMIT = 30  # questions per person per day (UTC)
GLOBAL_DAILY_LIMIT = 300  # questions for everyone per day: at most ~$0.60/day in searches
THROTTLE_RATE = 5  # requests per second, steady, for the whole API (the site loads lists too)
THROTTLE_BURST = 10
CHAT_THROTTLE_RATE = 2  # ...and tighter for POST /chat, which costs money
CHAT_THROTTLE_BURST = 5

# Bedrock models the chat Lambda may call, if the provider setting is "bedrock".
# Cross-region inference profiles need the profile and the model in every region it routes to.
APPROVED_BEDROCK_MODELS = ["anthropic.claude-haiku-5-5"]


class ApiStack(Stack):
    """The chat API, signed-in users only.

    POST /chat: the chat Lambda counts the question, searches the Knowledge Base,
    asks the model, and saves the chat and any facts the student shared.
    Saved chats and memory (list, open, edit, delete): the account Lambda.
    Decisions: docs/decisions/0004-chat-api-and-sign-in.md, 0005-memory-and-saved-chats.md
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        auth: AuthStack,
        knowledge: KnowledgeStack,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # --- Daily question counters (ADR 0004): no question text, just counts ---
        self.usage_table = dynamodb.Table(
            self,
            "UsageTable",
            table_name="wildcatpath-usage",
            partition_key=dynamodb.Attribute(name="pk", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="expires_at",  # DynamoDB deletes old counters for free
            removal_policy=RemovalPolicy.DESTROY,  # only counters: nothing worth keeping
        )

        # --- Memory and saved chats (ADR 0005): one partition per student ---
        self.users_table = dynamodb.Table(
            self,
            "UsersTable",
            table_name="wildcatpath-users",
            partition_key=dynamodb.Attribute(name="pk", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="sk", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="expires_at",  # chats unused for 180 days go away
            removal_policy=RemovalPolicy.RETAIN,  # student data: never lost to a cdk destroy
        )

        # --- The chat Lambda ---
        knowledge_base_id = knowledge.knowledge_base.attr_knowledge_base_id
        self.chat = _lambda.Function(
            self,
            "Chat",
            function_name="wildcatpath-chat",
            runtime=_lambda.Runtime.PYTHON_3_13,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=lambda_code("chat"),
            memory_size=512,
            timeout=Duration.seconds(28),  # API Gateway gives up at 30 s
            environment={
                "KNOWLEDGE_BASE_ID": knowledge_base_id,
                "USAGE_TABLE": self.usage_table.table_name,
                "USERS_TABLE": self.users_table.table_name,
                "SETTINGS_PREFIX": SETTINGS_PREFIX,
                "USER_DAILY_LIMIT": str(USER_DAILY_LIMIT),
                "GLOBAL_DAILY_LIMIT": str(GLOBAL_DAILY_LIMIT),
            },
            log_group=logs.LogGroup(
                self,
                "ChatLogs",
                log_group_name="/aws/lambda/wildcatpath-chat",
                retention=logs.RetentionDays.TWO_WEEKS,
                removal_policy=RemovalPolicy.DESTROY,
            ),
        )

        # Least privilege: count questions, search our one Knowledge Base,
        # read our settings, call only approved Bedrock models.
        self.usage_table.grant(self.chat, "dynamodb:UpdateItem")
        # Read memory and recent messages, save the new turn and facts. No deletes.
        self.users_table.grant(
            self.chat, "dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem", "dynamodb:UpdateItem"
        )
        self.chat.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:Retrieve"],
            resources=[f"arn:aws:bedrock:{self.region}:{self.account}:knowledge-base/{knowledge_base_id}"],
        ))
        self.chat.add_to_role_policy(iam.PolicyStatement(
            actions=["ssm:GetParameters"],
            resources=[f"arn:aws:ssm:{self.region}:{self.account}:parameter{SETTINGS_PREFIX}*"],
        ))
        model_arns = []
        for model in APPROVED_BEDROCK_MODELS:
            model_arns.append(f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/us.{model}")
            model_arns.append(f"arn:aws:bedrock:*::foundation-model/{model}")
        self.chat.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel"],
            resources=model_arns,
        ))

        # --- The account Lambda: saved chats and memory, nothing else ---
        self.account_lambda = _lambda.Function(
            self,
            "Account",
            function_name="wildcatpath-account",
            runtime=_lambda.Runtime.PYTHON_3_13,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=lambda_code("account"),
            memory_size=256,
            timeout=Duration.seconds(10),
            environment={"USERS_TABLE": self.users_table.table_name},
            log_group=logs.LogGroup(
                self,
                "AccountLogs",
                log_group_name="/aws/lambda/wildcatpath-account",
                retention=logs.RetentionDays.TWO_WEEKS,
                removal_policy=RemovalPolicy.DESTROY,
            ),
        )
        self.users_table.grant(
            self.account_lambda,
            "dynamodb:GetItem",
            "dynamodb:Query",
            "dynamodb:UpdateItem",
            "dynamodb:DeleteItem",
            "dynamodb:BatchWriteItem",
        )

        # --- The HTTP API: every route needs a token ---
        authorizer = authorizers.HttpJwtAuthorizer(
            "CognitoAuthorizer",
            jwt_issuer=f"https://cognito-idp.{self.region}.amazonaws.com/{auth.user_pool.user_pool_id}",
            jwt_audience=[auth.client.user_pool_client_id],
        )
        self.api = apigw.HttpApi(
            self,
            "ChatApi",
            api_name="wildcatpath-chat",
            create_default_stage=False,  # we make it below, with throttling
            # Lets the website call /chat from the browser. API Gateway answers the
            # browser's OPTIONS check itself, without the token or the Lambda.
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=SITE_ORIGINS,
                allow_methods=[
                    apigw.CorsHttpMethod.GET,
                    apigw.CorsHttpMethod.POST,
                    apigw.CorsHttpMethod.PATCH,
                    apigw.CorsHttpMethod.DELETE,
                ],
                allow_headers=["authorization", "content-type"],
                max_age=Duration.hours(1),
            ),
        )
        stage = self.api.add_stage(
            "DefaultStage",
            stage_name="$default",
            auto_deploy=True,
            throttle=apigw.ThrottleSettings(rate_limit=THROTTLE_RATE, burst_limit=THROTTLE_BURST),
        )
        routes = self.api.add_routes(
            path="/chat",
            methods=[apigw.HttpMethod.POST],
            integration=integrations.HttpLambdaIntegration("ChatIntegration", self.chat),
            authorizer=authorizer,
        )
        account_integration = integrations.HttpLambdaIntegration("AccountIntegration", self.account_lambda)
        for path, methods in {
            "/conversations": [apigw.HttpMethod.GET, apigw.HttpMethod.DELETE],
            "/conversations/{id}": [apigw.HttpMethod.GET, apigw.HttpMethod.DELETE],
            "/memory": [apigw.HttpMethod.GET, apigw.HttpMethod.PATCH, apigw.HttpMethod.DELETE],
            "/me": [apigw.HttpMethod.DELETE],
        }.items():
            self.api.add_routes(
                path=path, methods=methods, integration=account_integration, authorizer=authorizer
            )

        # Tighter throttling for POST /chat only. CDK has no setting for one
        # route's limits, so set it on the stage directly; the route must exist first.
        cfn_stage = stage.node.default_child
        cfn_stage.add_property_override("RouteSettings", {
            "POST /chat": {
                "ThrottlingRateLimit": CHAT_THROTTLE_RATE,
                "ThrottlingBurstLimit": CHAT_THROTTLE_BURST,
            },
        })
        for route in routes:
            cfn_stage.node.add_dependency(route)

        Tags.of(self).add("project", "wildcatpath")
        CfnOutput(self, "ChatUrl", value=f"{self.api.api_endpoint}/chat")
        CfnOutput(self, "ApiUrl", value=self.api.api_endpoint)
