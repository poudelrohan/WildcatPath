"""Crawler rules: which URLs we crawl, and where each one is stored in S3.

Pure functions only: no network, no AWS. Decisions: docs/crawl-scope.md and
docs/decisions/0001-s3-layout.md.
"""

import hashlib
from urllib.parse import unquote, urlsplit, urlunsplit

SITE_HOST = "www.cookman.edu"

# Sections of www.cookman.edu we crawl (docs/crawl-scope.md).
ALLOWED_SECTIONS = (
    "academics/",
    "admissionsaid/",
    "aid/",
    "campus-safety/",
    "cit/",
    "commencement/",
    "currentstudents/",
    "distance/",
    "library/",
    "osas/",
    "payment-center/",
    "registrar/",
    "sciences-engineering-mathematics/",
    "studentexperience/",
)

# File types worth downloading. Everything else (images, CSS, Word files...) is skipped.
ALLOWED_EXTENSIONS = (".html", ".pdf")


def normalize_url(url: str) -> str:
    """Return one canonical spelling of a www.cookman.edu URL.

    - https only, lowercase host, no #fragment
    - a folder URL ("/osas/") points at its index page ("/osas/index.html")
    Raises ValueError for anything that isn't a plain www.cookman.edu page.
    """
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or host != SITE_HOST:
        raise ValueError(f"not a {SITE_HOST} URL: {url!r}")
    if parts.query:
        raise ValueError(f"unexpected query string: {url!r}")
    path = parts.path or "/"
    if path.endswith("/"):
        path += "index.html"
    return urlunsplit(("https", SITE_HOST, path, "", ""))


def is_in_scope(url: str) -> bool:
    """True if this URL is something the crawler should fetch."""
    try:
        url = normalize_url(url)
    except ValueError:
        return False
    path = unquote(urlsplit(url).path).lstrip("/")
    return path.startswith(ALLOWED_SECTIONS) and path.lower().endswith(ALLOWED_EXTENSIONS)


def raw_key_for(url: str) -> str:
    """S3 key for the downloaded file: raw/www/<path on the site>.

    The path is URL-decoded, so "%20" becomes a space, exactly like the file name
    B-CU gave it. The same URL always gives the same key, so re-crawling overwrites
    instead of duplicating.
    """
    path = unquote(urlsplit(normalize_url(url)).path).lstrip("/")
    if not path or ".." in path.split("/"):
        raise ValueError(f"unsafe path in {url!r}")
    return f"raw/www/{path}"


def clean_key_for(raw_key: str) -> str:
    """S3 key for the Markdown version: swap raw/ for clean/ and add .md."""
    if not raw_key.startswith("raw/"):
        raise ValueError(f"not a raw key: {raw_key!r}")
    return "clean/" + raw_key.removeprefix("raw/") + ".md"


def content_hash(data: bytes) -> str:
    """Fingerprint of a file's bytes. Same bytes means same hash."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def has_changed(previous_hash: str | None, new_hash: str) -> bool:
    """True if the page is new or its content is different from last time."""
    return previous_hash != new_hash