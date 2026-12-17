import pytest

from wildcatpath_core.answer import (
    context_block,
    search_filter,
    source_list,
    sources_from_results,
)

TUITION = "https://www.cookman.edu/osas/tuition.html"
AID = "https://www.cookman.edu/aid/fafsa-application.html"


def result(url, text, score):
    return {"content": {"text": text}, "metadata": {"source_url": url}, "score": score}


def test_chunks_from_one_page_share_one_number():
    sources = sources_from_results([
        result(TUITION, "Fall tuition", 0.7),
        result(AID, "FAFSA steps", 0.6),
        result(TUITION, "Summer tuition", 0.65),
    ])
    assert [(s.number, s.url) for s in sources] == [(1, TUITION), (2, AID)]
    assert sources[0].chunks == ["Fall tuition", "Summer tuition"]
    assert sources[0].best_score == 0.7


def test_missing_source_url_falls_back_to_s3_address():
    (source,) = sources_from_results([
        {"content": {"text": "x"}, "metadata": {"_source_uri": "s3://b/raw/www/a.html"}, "score": 0.1}
    ])
    assert source.url == "s3://b/raw/www/a.html"


def test_no_results_means_no_sources():
    assert sources_from_results([]) == []
    assert context_block([]) == ""


def test_context_and_source_list_use_the_same_numbers():
    sources = sources_from_results([result(TUITION, "Fall tuition", 0.7), result(AID, "FAFSA", 0.6)])
    assert context_block(sources) == f"[1] {TUITION}\nFall tuition\n\n[2] {AID}\nFAFSA"
    assert source_list(sources) == f"[1] {TUITION}\n[2] {AID}"


def test_no_year_means_no_filter():
    assert search_filter() is None


def test_year_filter_keeps_that_catalog_and_www_pages():
    f = search_filter("2024-2025")
    assert {"equals": {"key": "catalog_year", "value": "2024-2025"}} in f["orAll"]
    assert {"equals": {"key": "site", "value": "www"}} in f["orAll"]


@pytest.mark.parametrize("bad", ["2024-25", "2024", "24-25"])
def test_bad_year_is_rejected(bad):
    with pytest.raises(ValueError):
        search_filter(bad)


def test_prompt_is_written_and_wraps_sources_in_tags():
    from wildcatpath_core.prompts import SYSTEM_PROMPT, build_user_message

    assert "only" in SYSTEM_PROMPT and "unofficial" in SYSTEM_PROMPT
    message = build_user_message("  How much is tuition? ", "[1] https://x\ntext")
    assert message.startswith("<sources>\n[1] https://x\ntext\n</sources>")
    assert message.endswith("Student question: How much is tuition?")
