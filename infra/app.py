import aws_cdk as cdk

from infra.crawler_stack import CrawlerStack
from infra.storage_stack import StorageStack

app = cdk.App()

env = cdk.Environment(region="us-east-1")

storage = StorageStack(app, "WildcatPath-Storage", env=env)
CrawlerStack(app, "WildcatPath-Crawler", storage=storage, env=env)

app.synth()