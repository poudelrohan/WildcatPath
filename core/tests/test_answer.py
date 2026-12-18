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
    message = build_user_message("  How much is tuition? ", "[1] https://x\ntext", today="2026-12-17")
    assert message.startswith("<sources>\n[1] https://x\ntext\n</sources>")
    assert "Today's date: 2026-12-17" in message
    assert message.endswith("Student question: How much is tuition?")


def chunk(chunk_id, score, url=TUITION):
    return {"content": {"text": chunk_id}, "metadata": {"source_url": url, "_chunk_id": chunk_id}, "score": score}


def test_merge_takes_turns_drops_repeats_and_stops_at_limit():
    from wildcatpath_core.answer import merge_results

    question = [chunk("a", 0.5), chunk("b", 0.4), chunk("e", 0.3)]
    keywords = [chunk("c", 0.9), chunk("a", 0.8), chunk("d", 0.7)]
    merged = merge_results(question, keywords, limit=4)
    # a, c (rank 1 of each), b (rank 2; keywords' "a" is a repeat), e (rank 3) -> limit 4
    assert [r["content"]["text"] for r in merged] == ["a", "c", "b", "e"]


def test_merge_keeps_the_questions_best_chunk_even_with_lower_score():
    from wildcatpath_core.answer import merge_results

    merged = merge_results([chunk("faq", 0.3)], [chunk("x", 0.9), chunk("y", 0.8)], limit=2)
    assert "faq" in [r["content"]["text"] for r in merged]


def test_merge_without_chunk_ids_uses_text():
    from wildcatpath_core.answer import merge_results

    same = {"content": {"text": "same"}, "metadata": {}, "score": 0.3}
    assert len(merge_results([same], [dict(same)], limit=5)) == 1


def test_rewrite_prompt_exists():
    from wildcatpath_core.prompts import REWRITE_PROMPT

    assert '{"keywords": "...", "facts": {...}}' in REWRITE_PROMPT
