import aws_cdk as cdk

from infra.crawler_stack import CrawlerStack
from infra.knowledge_stack import KnowledgeStack
from infra.storage_stack import StorageStack

app = cdk.App()

env = cdk.Environment(region="us-east-1")

storage = StorageStack(app, "WildcatPath-Storage", env=env)
CrawlerStack(app, "WildcatPath-Crawler", storage=storage, env=env)
KnowledgeStack(app, "WildcatPath-Knowledge", storage=storage, env=env)

app.synth()