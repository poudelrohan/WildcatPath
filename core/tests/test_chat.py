from wildcatpath_core.chat import (
    MAX_QUESTION_CHARS,
    NO_SOURCES_ANSWER,
    answer_question,
    cited_numbers,
    clean_question,
)
from wildcatpath_core.prompts import REWRITE_PROMPT, SYSTEM_PROMPT

HELP_DESK = "https://www.cookman.edu/cit/client-services/help-desk.html"
CONTACTS = "https://www.cookman.edu/osas/contacts.html"


def result(chunk_id, url, text, score=0.5):
    return {"content": {"text": text}, "metadata": {"source_url": url, "_chunk_id": chunk_id}, "score": score}


class FakeModel:
    """Answers the rewrite prompt with keywords, the system prompt with a canned answer."""

    def __init__(self, keywords="CIT help desk", answer="Contact the CIT Help Desk [2]."):
        self.keywords, self.answer, self.calls = keywords, answer, []

    def __call__(self, system, user_message, max_tokens):
        self.calls.append((system, user_message, max_tokens))
        return self.keywords if system == REWRITE_PROMPT else self.answer


def fake_search(index):
    queries = []

    def search(query):
        queries.append(query)
        return index.get(query, [])

    search.queries = queries
    return search


def test_rewrite_finds_the_page_the_question_missed_and_only_cited_sources_return():
    search = fake_search({
        "email problems?": [result("c1", CONTACTS, "Student accounts contacts")],
        "CIT help desk": [result("h1", HELP_DESK, "itsupport@cookman.edu")],
    })
    model = FakeModel()
    reply = answer_question("email problems?", search=search, complete=model, today="2026-12-17")

    assert search.queries == ["email problems?", "CIT help desk"]
    assert reply.keywords == "CIT help desk"
    assert [s.url for s in reply.sources] == [HELP_DESK]  # [1] contacts was not cited
    system, user_message, _ = model.calls[-1]
    assert system == SYSTEM_PROMPT
    assert "Today's date: 2026-12-17" in user_message
    assert "itsupport@cookman.edu" in user_message


def test_no_rewrite_searches_once():
    search = fake_search({"q": [result("a", HELP_DESK, "x")]})
    model = FakeModel(answer="See [1].")
    reply = answer_question("q", search=search, complete=model, today="2026-12-17", rewrite=False)
    assert search.queries == ["q"]
    assert len(model.calls) == 1
    assert [s.number for s in reply.sources] == [1]


def test_nothing_found_skips_the_answer_model():
    model = FakeModel()
    reply = answer_question("q", search=fake_search({}), complete=model, today="2026-12-17")
    assert reply.answer == NO_SOURCES_ANSWER
    assert reply.sources == []
    assert [c[0] for c in model.calls] == [REWRITE_PROMPT]


def test_chatty_rewrite_reply_keeps_first_line_only():
    search = fake_search({})
    answer_question("q", search=search, complete=FakeModel(keywords="tuition fees\nHere is why..."),
                    today="2026-12-17")
    assert search.queries == ["q", "tuition fees"]


def test_cited_numbers_reads_all_citation_styles():
    assert cited_numbers("A [1]. B [2][3]. C [1, 4]. No [x].") == {1, 2, 3, 4}
    assert cited_numbers("I only answer questions about B-CU.") == set()


def test_clean_question_trims_and_caps_length():
    assert clean_question("  how   much\nis tuition? ") == "how much is tuition?"
    assert len(clean_question("a" * 5000)) == MAX_QUESTION_CHARS


def test_facts_from_the_rewrite_come_back_with_the_answer():
    search = fake_search({"CIT help desk": [result("h1", HELP_DESK, "itsupport@cookman.edu")]})
    model = FakeModel(keywords='{"keywords": "CIT help desk", "facts": {"major": "Computer Science"}}')
    reply = answer_question("I'm a CS major, how do I reach the help desk?", search=search,
                            complete=model, today="2026-12-18")
    assert reply.keywords == "CIT help desk"
    assert reply.facts == {"major": "Computer Science"}


def test_no_rewrite_means_no_facts():
    reply = answer_question("q", search=fake_search({}), complete=FakeModel(), today="2026-12-18",
                            rewrite=False)
    assert reply.facts == {}

def test_memory_and_recent_messages_reach_the_model():
    search = fake_search({"q": [result("a", HELP_DESK, "x")]})
    model = FakeModel(keywords='{"keywords": "spring add drop deadline", "facts": {}}', answer="See [1].")
    history = [
        {"role": "student", "text": "When is the fall add/drop deadline?"},
        {"role": "wildcatpath", "text": "It ends August 28 [1]. " + "x" * 600},
    ]
    memory = {"major": {"value": "Computer Science", "said_at": "t"}}
    answer_question("q", search=search, complete=model, today="2026-12-18",
                    memory=memory, history=history)

    (_, rewrite_input, _), (_, answer_input, _) = model.calls
    assert rewrite_input.startswith("<earlier>\nStudent: When is the fall add/drop deadline?")
    assert rewrite_input.endswith("New message: q")
    assert "<student>\nMajor: Computer Science\n</student>" in answer_input
    assert "<conversation>\nStudent: When is the fall" in answer_input
    assert "x" * 600 not in answer_input  # long earlier answers are shortened


def test_first_message_with_no_memory_has_no_extra_blocks():
    search = fake_search({"q": [result("a", HELP_DESK, "x")]})
    model = FakeModel(answer="See [1].")
    answer_question("q", search=search, complete=model, today="2026-12-18")
    (_, rewrite_input, _), (_, answer_input, _) = model.calls
    assert rewrite_input == "q"
    assert "<student>" not in answer_input and "<conversation>" not in answer_input


def test_only_the_last_six_messages_are_sent():
    search = fake_search({"q": [result("a", HELP_DESK, "x")]})
    model = FakeModel(answer="See [1].")
    history = [{"role": "student", "text": f"message {i}"} for i in range(10)]
    answer_question("q", search=search, complete=model, today="2026-12-18", history=history)
    answer_input = model.calls[-1][1]
    assert "message 3" not in answer_input and "message 4" in answer_input and "message 9" in answer_input
