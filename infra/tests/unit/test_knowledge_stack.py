import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

from infra.knowledge_stack import KnowledgeStack
from infra.storage_stack import StorageStack


def make_template() -> Template:
    app = cdk.App()
    env = cdk.Environment(account="111111111111", region="us-east-1")
    storage = StorageStack(app, "TestStorage", env=env)
    knowledge = KnowledgeStack(app, "TestKnowledge", storage=storage, env=env)
    return Template.from_stack(knowledge)


def test_knowledge_base_is_fully_managed():
    t = make_template()
    t.has_resource_properties("AWS::Bedrock::KnowledgeBase", {
        "KnowledgeBaseConfiguration": {
            "Type": "MANAGED",
            "ManagedKnowledgeBaseConfiguration": {"EmbeddingModelType": "MANAGED"},
        },
        # A managed KB must not have a vector store of our own.
        "StorageConfiguration": Match.absent(),
    })


def test_data_source_reads_our_bucket_with_metadata_files():
    t = make_template()
    (ds,) = t.find_resources("AWS::Bedrock::DataSource").values()
    config = ds["Properties"]["DataSourceConfiguration"]
    assert config["Type"] == "MANAGED_KNOWLEDGE_BASE_CONNECTOR"
    params = config["ManagedKnowledgeBaseConnectorConfiguration"]["ConnectorParameters"]
    assert params["type"] == "S3"
    assert params["metadataFilesPrefix"] == "meta/"
    assert params["filterConfiguration"]["inclusionPrefixes"] == ["raw/www/", "raw/catalog/"]


def test_role_can_only_be_used_by_bedrock_in_this_account():
    t = make_template()
    t.has_resource_properties("AWS::IAM::Role", {
        "AssumeRolePolicyDocument": {"Statement": [Match.object_like({
            "Principal": {"Service": "bedrock.amazonaws.com"},
            "Condition": {
                "StringEquals": {"aws:SourceAccount": "111111111111"},
                "ArnLike": {"aws:SourceArn": "arn:aws:bedrock:us-east-1:111111111111:knowledge-base/*"},
            },
        })]},
    })


def test_role_is_read_only():
    t = make_template()
    (policy,) = t.find_resources("AWS::IAM::Policy").values()
    actions = set()
    for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
        a = statement["Action"]
        actions.update(a if isinstance(a, list) else [a])
    assert actions == {"s3:ListBucket", "s3:GetObject"}
