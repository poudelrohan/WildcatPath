from aws_cdk import (
    CfnOutput,
    RemovalPolicy,
    Stack,
    Tags,
    aws_s3 as s3,
)
from constructs import Construct


class InfraStack(Stack):
    """Practice stack: one private S3 bucket.

    Later this becomes the real storage stack that holds crawled B-CU pages.
    """

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        bucket = s3.Bucket(
            self,
            "HelloBucket",
            # Nobody on the internet can read it, even by mistake.
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            # Refuse any request that isn't encrypted in transit (HTTPS only).
            enforce_ssl=True,
            # Keep old copies of a file when it is overwritten or deleted.
            versioned=True,
            # Practice only: delete the bucket and its files on `cdk destroy`.
            # The real data bucket will use RemovalPolicy.RETAIN instead.
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        # Label everything in this stack so Cost Explorer can show project spend.
        Tags.of(self).add("project", "wildcatpath")

        # Print the bucket's AWS-generated name after deploy.
        CfnOutput(self, "BucketName", value=bucket.bucket_name)
