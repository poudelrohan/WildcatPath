from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Stack,
    Tags,
    aws_dynamodb as dynamodb,
    aws_s3 as s3,
)
from constructs import Construct


class StorageStack(Stack):
    """Long-lived data: the document bucket and the crawl-state table.

    Everything here is RETAIN: deleting the stack never deletes the data.
    Decisions: docs/decisions/0001-s3-layout.md and 0002-dynamodb-crawl-state.md
    """

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # --- S3: raw/, clean/, runs/ all live in this one bucket (ADR 0001) ---
        self.bucket = s3.Bucket(
            self,
            "DataBucket",
            bucket_name=f"wildcatpath-data-{self.account}",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            versioned=True,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="expire-old-versions",
                    noncurrent_version_expiration=Duration.days(365),
                    abort_incomplete_multipart_upload_after=Duration.days(7),
                )
            ],
            removal_policy=RemovalPolicy.RETAIN,
        )

        # --- DynamoDB: one item per crawled URL (ADR 0002) ---
        self.pages_table = dynamodb.Table(
            self,
            "PagesTable",
            table_name="wildcatpath-pages",
            partition_key=dynamodb.Attribute(
                name="url", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.pages_table.add_global_secondary_index(
            index_name="by-content-hash",
            partition_key=dynamodb.Attribute(
                name="content_hash", type=dynamodb.AttributeType.STRING
            ),
            projection_type=dynamodb.ProjectionType.KEYS_ONLY,
        )

        Tags.of(self).add("project", "wildcatpath")
        CfnOutput(self, "BucketName", value=self.bucket.bucket_name)
        CfnOutput(self, "PagesTableName", value=self.pages_table.table_name)