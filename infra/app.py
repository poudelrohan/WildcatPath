import aws_cdk as cdk

from infra.storage_stack import StorageStack

app = cdk.App()

env = cdk.Environment(region="us-east-1")

StorageStack(app, "WildcatPath-Storage", env=env)

app.synth()