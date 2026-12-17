import shutil
from pathlib import Path

import jsii
from aws_cdk import (
    BundlingOptions,
    DockerImage,
    Duration,
    ILocalBundling,
    Stack,
    Tags,
    aws_lambda as _lambda,
    aws_logs as logs,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as tasks,
)
from constructs import Construct

from infra.storage_stack import StorageStack

REPO_ROOT = Path(__file__).resolve().parents[2]
SEED_FILE = REPO_ROOT / "config" / "www-seed-urls.txt"
PAUSE_BETWEEN_PAGES = Duration.seconds(1)  # politeness: docs/crawl-scope.md


def load_seed_urls() -> list[str]:
    """Read config/www-seed-urls.txt: one URL per line, blank lines and # comments ignored."""
    lines = SEED_FILE.read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


@jsii.implements(ILocalBundling)
class CopyHandlerAndCore:
    """Builds the Lambda zip on this laptop (no Docker): the handler + wildcatpath_core.

    Our code only uses the Python standard library and boto3 (already in Lambda),
    so there is nothing to pip install. Just copy two folders.
    """

    def __init__(self, function_dir: str) -> None:
        self.function_dir = REPO_ROOT / "functions" / function_dir

    def try_bundle(self, output_dir: str, *, image=None, **kwargs) -> bool:
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "tests")
        shutil.copytree(self.function_dir, output_dir, dirs_exist_ok=True, ignore=ignore)
        shutil.copytree(
            REPO_ROOT / "core" / "wildcatpath_core",
            Path(output_dir) / "wildcatpath_core",
            ignore=ignore,
        )
        return True


def lambda_code(function_dir: str) -> _lambda.Code:
    return _lambda.Code.from_asset(
        str(REPO_ROOT),
        exclude=["**/*"],  # the asset hash comes from the bundled output instead
        asset_hash_type=None,
        bundling=BundlingOptions(
            image=DockerImage.from_registry("unused"),  # required, never used
            local=CopyHandlerAndCore(function_dir),
        ),
    )


class CrawlerStack(Stack):
    """The crawler: the fetch_page Lambda and the workflow that runs it over every URL."""

    def __init__(
        self, scope: Construct, construct_id: str, *, storage: StorageStack, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.fetch_page = _lambda.Function(
            self,
            "FetchPage",
            function_name="wildcatpath-fetch-page",
            runtime=_lambda.Runtime.PYTHON_3_13,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=lambda_code("fetch_page"),
            memory_size=256,
            timeout=Duration.seconds(60),
            environment={
                "BUCKET_NAME": storage.bucket.bucket_name,
                "TABLE_NAME": storage.pages_table.table_name,
            },
            log_group=logs.LogGroup(
                self,
                "FetchPageLogs",
                log_group_name="/aws/lambda/wildcatpath-fetch-page",
                retention=logs.RetentionDays.TWO_WEEKS,
            ),
        )

        # Least privilege: write only under raw/www/ (and its meta/ sidecar files),
        # read/write only the Pages table.
        storage.bucket.grant_put(self.fetch_page, "raw/www/*")
        storage.bucket.grant_put(self.fetch_page, "meta/raw/www/*")
        storage.pages_table.grant_read_write_data(self.fetch_page)

        # --- The crawl workflow (Step Functions) ---
        # 1. Start with the seed list, baked in at deploy time.
        load_urls = sfn.Pass(
            self,
            "LoadSeedUrls",
            result=sfn.Result.from_array([{"url": u} for u in load_seed_urls()]),
        )

        # 2. For each URL: fetch it, then pause. One at a time.
        fetch = tasks.LambdaInvoke(
            self,
            "FetchOnePage",
            lambda_function=self.fetch_page,
            payload=sfn.TaskInput.from_object({"url.$": "$.url"}),
            payload_response_only=True,  # keep just the handler's return value
        )
        fetch.add_retry(
            errors=["States.ALL"],
            interval=Duration.seconds(10),
            backoff_rate=3,
            max_attempts=2,
        )
        mark_failed = sfn.Pass(
            self,
            "MarkFailed",
            parameters={"url.$": "$.url", "result": "failed", "error.$": "$.error.Error"},
        )
        fetch.add_catch(mark_failed, result_path="$.error")  # one bad page never stops the crawl

        pause = sfn.Wait(
            self, "PauseBetweenPages", time=sfn.WaitTime.duration(PAUSE_BETWEEN_PAGES)
        )
        fetch.next(pause)
        mark_failed.next(pause)

        crawl_each = sfn.Map(self, "CrawlEachUrl", max_concurrency=1)
        crawl_each.item_processor(fetch)

        # 3. Save what happened to runs/<start time>.json.
        save_summary = tasks.CallAwsService(
            self,
            "SaveRunSummary",
            service="s3",
            action="putObject",
            parameters={
                "Bucket": storage.bucket.bucket_name,
                "Key.$": "States.Format('runs/{}.json', $$.Execution.StartTime)",
                "Body.$": "$",  # the list itself; S3 stores it as JSON
                "ContentType": "application/json",
            },
            iam_resources=[storage.bucket.arn_for_objects("runs/*")],
        )

        self.crawl = sfn.StateMachine(
            self,
            "CrawlWww",
            state_machine_name="wildcatpath-crawl-www",
            definition_body=sfn.DefinitionBody.from_chainable(
                load_urls.next(crawl_each).next(save_summary)
            ),
            timeout=Duration.hours(1),
        )

        Tags.of(self).add("project", "wildcatpath")