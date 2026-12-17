from aws_cdk import (
    CfnOutput,
    Stack,
    Tags,
    aws_bedrock as bedrock,
    aws_iam as iam,
)
from constructs import Construct

from infra.storage_stack import StorageStack

# What the Knowledge Base reads from the data bucket (ADR 0003).
# raw/catalog/ is empty until the catalog pages are saved by hand.
INCLUDE_PREFIXES = ["raw/www/", "raw/catalog/"]

# Where the .metadata.json files live, so raw/ stays "exact downloads" (ADR 0001).
METADATA_PREFIX = "meta/"


class KnowledgeStack(Stack):
    """The search index: a Bedrock Managed Knowledge Base over the data bucket.

    Bedrock does the parsing, chunking, embeddings and vector store.
    We give it a read-only role and tell it which S3 prefixes to index.
    Decision: docs/decisions/0003-managed-knowledge-base.md
    """

    def __init__(
        self, scope: Construct, construct_id: str, *, storage: StorageStack, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        bucket = storage.bucket

        # --- The role Bedrock uses to read our bucket ---
        # Only Bedrock can use it, and only for a Knowledge Base in this account
        # (the conditions stop other accounts from tricking Bedrock into using it).
        role = iam.Role(
            self,
            "KnowledgeBaseRole",
            role_name="wildcatpath-knowledge-base",
            assumed_by=iam.ServicePrincipal(
                "bedrock.amazonaws.com",
                conditions={
                    "StringEquals": {"aws:SourceAccount": self.account},
                    "ArnLike": {
                        "aws:SourceArn": f"arn:aws:bedrock:{self.region}:{self.account}:knowledge-base/*"
                    },
                },
            ),
        )
        # Read-only: list the bucket, read raw/ and meta/. No write, no delete.
        role.add_to_policy(iam.PolicyStatement(
            actions=["s3:ListBucket"],
            resources=[bucket.bucket_arn],
        ))
        role.add_to_policy(iam.PolicyStatement(
            actions=["s3:GetObject"],
            resources=[bucket.arn_for_objects("raw/*"), bucket.arn_for_objects("meta/*")],
        ))

        # --- The Knowledge Base itself ---
        # MANAGED type: no vector store to create. Managed embeddings can't be
        # changed later; switching means a new Knowledge Base and a re-sync.
        self.knowledge_base = bedrock.CfnKnowledgeBase(
            self,
            "KnowledgeBase",
            name="wildcatpath",
            description="B-CU web pages and catalog, for the WildcatPath chatbot",
            role_arn=role.role_arn,
            knowledge_base_configuration=bedrock.CfnKnowledgeBase.KnowledgeBaseConfigurationProperty(
                type="MANAGED",
                managed_knowledge_base_configuration=bedrock.CfnKnowledgeBase.ManagedKnowledgeBaseConfigurationProperty(
                    embedding_model_type="MANAGED",
                ),
            ),
        )
        # The role's permissions must exist before Bedrock checks them.
        self.knowledge_base.node.add_dependency(role)

        # --- The data source: our S3 bucket, through the managed S3 connector ---
        # connector_parameters is plain JSON passed to Bedrock, so it uses the
        # API's camelCase names.
        self.data_source = bedrock.CfnDataSource(
            self,
            "S3DataSource",
            name="wildcatpath-s3",
            knowledge_base_id=self.knowledge_base.attr_knowledge_base_id,
            data_source_configuration=bedrock.CfnDataSource.DataSourceConfigurationProperty(
                type="MANAGED_KNOWLEDGE_BASE_CONNECTOR",
                managed_knowledge_base_connector_configuration=bedrock.CfnDataSource.ManagedKnowledgeBaseConnectorConfigurationProperty(
                    connector_parameters={
                        "type": "S3",
                        "version": "1",
                        "connectionConfiguration": {
                            "bucketName": bucket.bucket_name,
                            "bucketOwnerAccountId": self.account,
                        },
                        "filterConfiguration": {"inclusionPrefixes": INCLUDE_PREFIXES},
                        "metadataFilesPrefix": METADATA_PREFIX,
                    },
                    # Safety net: a sync that would delete more than 15% of the
                    # indexed documents stops instead (e.g. after a broken crawl).
                    deletion_protection_configuration=bedrock.CfnDataSource.DeletionProtectionConfigurationProperty(
                        deletion_protection_status="ENABLED",
                        deletion_protection_threshold=15,
                    ),
                ),
            ),
        )

        Tags.of(self).add("project", "wildcatpath")
        CfnOutput(self, "KnowledgeBaseId", value=self.knowledge_base.attr_knowledge_base_id)
        CfnOutput(self, "DataSourceId", value=self.data_source.attr_data_source_id)
