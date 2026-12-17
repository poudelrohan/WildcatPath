import json

import aws_cdk as cdk
from aws_cdk.assertions import Template

from infra.crawler_stack import CrawlerStack, load_seed_urls
from infra.storage_stack import StorageStack


def make_workflow_definition() -> dict:
    """Build the stacks in memory and return the crawl workflow's definition."""
    app = cdk.App()
    env = cdk.Environment(region="us-east-1")
    storage = StorageStack(app, "TestStorage", env=env)
    crawler = CrawlerStack(app, "TestCrawler", storage=storage, env=env)
    machines = Template.from_stack(crawler).find_resources("AWS::StepFunctions::StateMachine")
    (machine,) = machines.values()
    # The definition is split around AWS placeholders (ARNs, names); fill them with "X".
    parts = machine["Properties"]["DefinitionString"]["Fn::Join"][1]
    return json.loads("".join(p if isinstance(p, str) else "X" for p in parts))


def test_seed_list_is_loaded():
    urls = load_seed_urls()
    assert len(urls) >= 200
    assert all(u.startswith("https://www.cookman.edu/") for u in urls)
    assert len(urls) == len(set(urls)), "duplicate URLs in config/www-seed-urls.txt"


def test_crawl_is_polite_one_page_at_a_time_with_a_pause():
    crawl_each = make_workflow_definition()["States"]["CrawlEachUrl"]
    assert crawl_each["MaxConcurrency"] == 1
    assert crawl_each["ItemProcessor"]["States"]["PauseBetweenPages"]["Seconds"] >= 1


def test_one_failed_page_does_not_stop_the_crawl():
    fetch = make_workflow_definition()["States"]["CrawlEachUrl"]["ItemProcessor"]["States"]["FetchOnePage"]
    assert fetch["Catch"][0]["Next"] == "MarkFailed"


def test_fetch_page_can_write_pages_and_their_metadata_files_only():
    app = cdk.App()
    env = cdk.Environment(region="us-east-1")
    storage = StorageStack(app, "TestStorage", env=env)
    crawler = CrawlerStack(app, "TestCrawler", storage=storage, env=env)
    policies = json.dumps(Template.from_stack(crawler).find_resources("AWS::IAM::Policy"))
    assert "/raw/www/*" in policies
    assert "/meta/raw/www/*" in policies
    assert "/raw/catalog/*" not in policies  # catalog pages are uploaded by hand
