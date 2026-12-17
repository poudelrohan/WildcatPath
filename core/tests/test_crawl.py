import pytest

from wildcatpath_core.crawl import (
    clean_key_for,
    content_hash,
    has_changed,
    is_in_scope,
    normalize_url,
    raw_key_for,
)

TUITION = "https://www.cookman.edu/osas/tuition.html"
CALENDAR = "https://www.cookman.edu/registrar/_files/Official%202026-2027%20Academic%20Calendar_BCU.pdf"


# --- normalize_url ---------------------------------------------------------

def test_normalize_keeps_a_normal_url_unchanged():
    assert normalize_url(TUITION) == TUITION


def test_normalize_upgrades_http_lowercases_host_and_drops_fragment():
    assert normalize_url("http://WWW.Cookman.edu/osas/tuition.html#fees") == TUITION


def test_normalize_turns_folder_url_into_index_page():
    assert normalize_url("https://www.cookman.edu/campus-safety/") == (
        "https://www.cookman.edu/campus-safety/index.html"
    )


@pytest.mark.parametrize("bad", [
    "https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5017",  # catalog: not crawled
    "https://evil.example.com/osas/tuition.html",
    "mailto:itsupport@cookman.edu",
    "https://www.cookman.edu/osas/tuition.html?x=1",
])
def test_normalize_rejects_other_sites_and_query_strings(bad):
    with pytest.raises(ValueError):
        normalize_url(bad)


# --- is_in_scope -----------------------------------------------------------

@pytest.mark.parametrize("url", [
    TUITION,
    CALENDAR,
    "https://www.cookman.edu/currentstudents/book-smart.html",
    "https://www.cookman.edu/distance/index.html",
])
def test_in_scope(url):
    assert is_in_scope(url)


@pytest.mark.parametrize("url", [
    "https://www.cookman.edu/directory/index.html",          # left out on purpose
    "https://www.cookman.edu/news/2023/11/some-story.html",  # left out on purpose
    "https://www.cookman.edu/osas/_files/logo.png",          # not a page or PDF
    "https://catalog.cookman.edu/index.php?catoid=51",       # another site
])
def test_out_of_scope(url):
    assert not is_in_scope(url)


# --- S3 keys ---------------------------------------------------------------

def test_raw_key_mirrors_the_site_path():
    assert raw_key_for(TUITION) == "raw/www/osas/tuition.html"


def test_raw_key_decodes_spaces_in_file_names():
    assert raw_key_for(CALENDAR) == (
        "raw/www/registrar/_files/Official 2026-2027 Academic Calendar_BCU.pdf"
    )


def test_same_url_always_gives_same_key():
    assert raw_key_for("http://www.cookman.edu/osas/tuition.html#top") == raw_key_for(TUITION)


def test_raw_key_rejects_path_tricks():
    with pytest.raises(ValueError):
        raw_key_for("https://www.cookman.edu/osas/%2e%2e/%2e%2e/secret.html")


def test_clean_key_swaps_folder_and_adds_md():
    assert clean_key_for("raw/www/osas/tuition.html") == "clean/www/osas/tuition.html.md"


def test_clean_keys_never_collide_for_html_and_pdf_with_same_name():
    assert clean_key_for("raw/www/x/form.html") != clean_key_for("raw/www/x/form.pdf")


# --- change detection ------------------------------------------------------

def test_content_hash_is_stable_and_labelled():
    assert content_hash(b"hello") == content_hash(b"hello")
    assert content_hash(b"hello").startswith("sha256:")
    assert content_hash(b"hello") != content_hash(b"hello!")


def test_new_page_counts_as_changed():
    assert has_changed(None, content_hash(b"page"))


def test_same_content_is_not_changed():
    h = content_hash(b"page")
    assert not has_changed(h, h)