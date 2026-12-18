from aws_cdk import (
    CfnOutput,
    RemovalPolicy,
    SecretValue,
    Stack,
    Tags,
    aws_cognito as cognito,
)
from constructs import Construct

# Hosted sign-in page: https://<prefix>.auth.us-east-1.amazoncognito.com
# The Google OAuth client lists this address, so changing it means editing that client too.
SIGN_IN_DOMAIN_PREFIX = "wildcatpath-dev"

# The Google client secret lives in Secrets Manager (created once by
# scripts/set_chat_settings.py from .env), never in git or in the template.
GOOGLE_SECRET_NAME = "wildcatpath/google-oauth-client-secret"

# Where the website runs. Sign-in sends people back to "<origin>/", and the chat
# API accepts browser calls (CORS) only from these. Add the Amplify URL once it exists.
SITE_ORIGINS = [
    "http://localhost:5173",  # `npm run dev` in web/
    "https://preview-udvq--wildcatpath.amplify.app",  # Amplify `preview` environment
    "https://wildcatpath.amplify.app",  # Amplify `production` environment
]

# Where the sign-in page may send people back to, with their code.
CALLBACK_URLS = [
    "http://localhost:8765/callback",  # scripts/get_token.py, for testing with curl
    *[f"{origin}/" for origin in SITE_ORIGINS],
]


class AuthStack(Stack):
    """Sign-in: a Cognito user pool where people sign in with any Google account.

    No passwords of our own: Cognito's hosted page sends people to Google and
    gives them back a token the chat API checks. Decision: docs/decisions/0004-chat-api-and-sign-in.md
    """

    def __init__(
        self, scope: Construct, construct_id: str, *, google_client_id: str, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.user_pool = cognito.UserPool(
            self,
            "UserPool",
            user_pool_name="wildcatpath-users",
            feature_plan=cognito.FeaturePlan.LITE,  # $0.0055 per monthly active user
            self_sign_up_enabled=False,  # no email/password accounts: Google only
            sign_in_aliases=cognito.SignInAliases(email=True),
            standard_attributes=cognito.StandardAttributes(
                email=cognito.StandardAttribute(required=True, mutable=True),
            ),
            account_recovery=cognito.AccountRecovery.NONE,  # Google handles passwords
            removal_policy=RemovalPolicy.RETAIN,  # keep users if the stack is deleted
        )

        google = cognito.UserPoolIdentityProviderGoogle(
            self,
            "Google",
            user_pool=self.user_pool,
            client_id=google_client_id,
            client_secret_value=SecretValue.secrets_manager(GOOGLE_SECRET_NAME),
            scopes=["openid", "email", "profile"],
            attribute_mapping=cognito.AttributeMapping(
                email=cognito.ProviderAttribute.GOOGLE_EMAIL,
                fullname=cognito.ProviderAttribute.GOOGLE_NAME,
            ),
        )

        self.domain = self.user_pool.add_domain(
            "SignInDomain",
            cognito_domain=cognito.CognitoDomainOptions(domain_prefix=SIGN_IN_DOMAIN_PREFIX),
        )

        # The app (website or test script) that asks people to sign in.
        # No client secret: a browser app can't keep one.
        self.client = self.user_pool.add_client(
            "WebClient",
            user_pool_client_name="wildcatpath-web",
            generate_secret=False,
            supported_identity_providers=[cognito.UserPoolClientIdentityProvider.GOOGLE],
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[cognito.OAuthScope.OPENID, cognito.OAuthScope.EMAIL, cognito.OAuthScope.PROFILE],
                callback_urls=CALLBACK_URLS,
                logout_urls=CALLBACK_URLS,
            ),
            prevent_user_existence_errors=True,
        )
        # The client may only list Google once Google exists in the pool.
        self.client.node.add_dependency(google)

        Tags.of(self).add("project", "wildcatpath")
        CfnOutput(self, "UserPoolId", value=self.user_pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId", value=self.client.user_pool_client_id)
        CfnOutput(self, "SignInUrl", value=self.domain.base_url())
