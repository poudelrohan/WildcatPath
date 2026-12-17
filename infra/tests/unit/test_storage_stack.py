import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

from infra.storage_stack import StorageStack


def make_template() -> Template:
    app = cdk.App()
    stack = StorageStack(app, "TestStorage", env=cdk.Environment(region="us-east-1"))
    return Template.from_stack(stack)


def test_bucket_keeps_data_when_stack_is_deleted():
    t = make_template()
    t.has_resource("AWS::S3::Bucket", {"DeletionPolicy": "Retain", "UpdateReplacePolicy": "Retain"})


def test_bucket_is_private_versioned_and_expires_old_versions():
    t = make_template()
    t.has_resource_properties("AWS::S3::Bucket", {
        "VersioningConfiguration": {"Status": "Enabled"},
        "PublicAccessBlockConfiguration": {
            "BlockPublicAcls": True,
            "BlockPublicPolicy": True,
            "IgnorePublicAcls": True,
            "RestrictPublicBuckets": True,
        },
        "LifecycleConfiguration": {
            "Rules": Match.array_with([
                Match.object_like({"NoncurrentVersionExpiration": {"NoncurrentDays": 365}})
            ])
        },
    })


def test_pages_table_has_url_key_hash_index_and_is_retained():
    t = make_template()
    t.has_resource("AWS::DynamoDB::Table", {
        "DeletionPolicy": "Retain",
        "Properties": Match.object_like({
            "KeySchema": [{"AttributeName": "url", "KeyType": "HASH"}],
            "BillingMode": "PAY_PER_REQUEST",
            "GlobalSecondaryIndexes": [Match.object_like({"IndexName": "by-content-hash"})],
        }),
    })