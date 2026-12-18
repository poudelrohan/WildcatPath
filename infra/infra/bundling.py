"""Builds Lambda zips on this laptop (no Docker): a handler folder + wildcatpath_core.

Our code only uses the Python standard library and boto3 (already in Lambda),
so there is nothing to pip install. Just copy two folders.
"""

import hashlib
import shutil
from pathlib import Path

import jsii
from aws_cdk import AssetHashType, BundlingOptions, DockerImage, ILocalBundling
from aws_cdk import aws_lambda as _lambda

REPO_ROOT = Path(__file__).resolve().parents[2]


@jsii.implements(ILocalBundling)
class CopyHandlerAndCore:
    """Copies functions/<name>/ and core/wildcatpath_core/ into the zip (tests left out)."""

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


def code_fingerprint(function_dir: str) -> str:
    """sha256 of every file that goes in the zip: functions/<name>/ and core/wildcatpath_core/.

    CDK can't compute this itself: we hand it an empty source folder and copy the
    files in during bundling, so its own hash (and its build cache) was the same
    for every Lambda. 2026-12-18 bug: the chat Lambda shipped fetch_page's code.
    """
    digest = hashlib.sha256()
    for folder in (REPO_ROOT / "functions" / function_dir, REPO_ROOT / "core" / "wildcatpath_core"):
        for path in sorted(folder.rglob("*")):
            if path.is_file() and not ({"__pycache__", "tests"} & set(path.parts)) and path.suffix != ".pyc":
                digest.update(str(path.relative_to(REPO_ROOT)).encode())
                digest.update(path.read_bytes())
    return digest.hexdigest()


def lambda_code(function_dir: str) -> _lambda.Code:
    return _lambda.Code.from_asset(
        str(REPO_ROOT),
        exclude=["**/*"],  # nothing from the source folder itself; bundling copies the files
        asset_hash_type=AssetHashType.CUSTOM,
        asset_hash=code_fingerprint(function_dir),
        bundling=BundlingOptions(
            image=DockerImage.from_registry("unused"),  # required, never used
            local=CopyHandlerAndCore(function_dir),
        ),
    )
