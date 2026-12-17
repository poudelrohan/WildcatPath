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
)
from constructs import Construct

from infra.storage_stack import StorageStack

REPO_ROOT = Path(__file__).resolve().parents[2]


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
    """The crawler: fetch_page Lambda now, the Step Functions workflow next."""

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

        # Least privilege: write only under raw/www/, read/write only the Pages table.
        storage.bucket.grant_put(self.fetch_page, "raw/www/*")
        storage.pages_table.grant_read_write_data(self.fetch_page)

        Tags.of(self).add("project", "wildcatpath")