from wildcatpath_core.memory import MAX_NOTES, merge_facts, parse_rewrite

T1, T2 = "2026-12-18T10:00:00Z", "2026-12-20T09:00:00Z"


# ---- parse_rewrite ----


def test_json_reply_gives_keywords_and_facts():
    reply = '{"keywords": "computer science degree requirements", "facts": {"major": "Computer Science", "classification": "Junior"}}'
    keywords, facts = parse_rewrite(reply)
    assert keywords == "computer science degree requirements"
    assert facts == {"major": "Computer Science", "classification": "junior"}


def test_json_inside_code_fence_still_parses():
    reply = '```json\n{"keywords": "tuition", "facts": {}}\n```'
    assert parse_rewrite(reply) == ("tuition", {})


def test_plain_text_reply_falls_back_to_keywords_only():
    assert parse_rewrite("tuition fees 2026\nHere is why...") == ("tuition fees 2026", {})


def test_broken_json_falls_back_to_first_line():
    assert parse_rewrite('{"keywords": "tuition", "facts": {') == ('{"keywords": "tuition", "facts": {', {})


def test_bad_values_are_dropped():
    reply = """{"keywords": "k", "facts": {
        "gpa": 5.2, "classification": "super senior", "catalog_year": "2026-29",
        "courses": [{"code": "not a course"}, {"code": "cs340", "status": "in progress"}],
        "notes": ["", "  wants to graduate   in 2028 "], "favorite_color": "blue"}}"""
    _, facts = parse_rewrite(reply)
    assert facts == {
        "courses": [{"code": "CS 340", "status": "in_progress"}],
        "notes": ["wants to graduate in 2028"],
    }


def test_good_values_are_normalized():
    reply = '{"keywords": "k", "facts": {"gpa": "3.456", "catalog_year": "2026-27", "courses": [{"code": "MAT 231", "name": "Calculus I", "grade": "b+"}]}}'
    _, facts = parse_rewrite(reply)
    assert facts == {
        "gpa": 3.46,
        "catalog_year": "2026-2027",
        "courses": [{"code": "MAT 231", "name": "Calculus I", "grade": "B+", "status": "done"}],
    }


def test_null_means_remove():
    _, facts = parse_rewrite('{"keywords": "k", "facts": {"minor": null}}')
    assert facts == {"minor": None}


# ---- merge_facts ----


def test_first_facts_are_saved_with_when_they_were_said():
    memory = merge_facts({}, {"major": "Computer Science"}, T1)
    assert memory == {"major": {"value": "Computer Science", "said_at": T1}}


def test_newer_major_replaces_older_and_other_fields_stay():
    memory = merge_facts({}, {"major": "Computer Science", "classification": "junior"}, T1)
    memory = merge_facts(memory, {"major": "Information Technology"}, T2)
    assert memory["major"] == {"value": "Information Technology", "said_at": T2}
    assert memory["classification"] == {"value": "junior", "said_at": T1}


def test_same_course_updates_instead_of_repeating():
    memory = merge_facts({}, {"courses": [{"code": "CS 340", "name": "Operating Systems", "status": "in_progress"}]}, T1)
    memory = merge_facts(memory, {"courses": [{"code": "CS 340", "status": "done", "grade": "B"}]}, T2)
    assert memory["courses"] == {
        "CS 340": {"name": "Operating Systems", "status": "done", "grade": "B", "said_at": T2},
    }


def test_notes_skip_repeats_and_keep_the_newest():
    memory = merge_facts({}, {"notes": ["Works part-time"]}, T1)
    memory = merge_facts(memory, {"notes": ["works part-time", "wants to graduate in 2028"]}, T2)
    assert [n["text"] for n in memory["notes"]] == ["Works part-time", "wants to graduate in 2028"]

    many = {"notes": [f"note {i}" for i in range(MAX_NOTES + 5)]}
    assert len(merge_facts(memory, many, T2)["notes"]) == MAX_NOTES


def test_none_removes_a_field():
    memory = merge_facts({}, {"minor": "Mathematics"}, T1)
    assert "minor" not in merge_facts(memory, {"minor": None}, T2)


def test_no_facts_changes_nothing_and_old_memory_is_not_modified():
    memory = merge_facts({}, {"major": "Computer Science", "courses": [{"code": "CS 340"}]}, T1)
    before = repr(memory)
    assert merge_facts(memory, {}, T2) == memory
    merge_facts(memory, {"major": "Biology", "courses": [{"code": "CS 340", "status": "done"}]}, T2)
    assert repr(memory) == before

def test_memory_for_prompt_lists_each_fact():
    from wildcatpath_core.memory import memory_for_prompt

    memory = merge_facts({}, {
        "major": "Computer Science", "classification": "junior", "gpa": 3.4,
        "courses": [{"code": "MAT 231", "name": "Calculus I", "status": "done", "grade": "B+"},
                    {"code": "CS 340", "status": "in_progress"}],
        "notes": ["works part-time"],
    }, T1)
    assert memory_for_prompt(memory).splitlines() == [
        "Major: Computer Science",
        "Classification: junior",
        "GPA: 3.4",
        "Course: CS 340, taking now",
        "Course: MAT 231 (Calculus I), done, grade B+",
        "Note: works part-time",
    ]
    assert memory_for_prompt({}) == ""


def test_forget_one_field_course_or_note():
    from wildcatpath_core.memory import forget_facts

    memory = merge_facts({}, {"major": "Computer Science", "gpa": 3.4,
                              "courses": [{"code": "CS 340"}, {"code": "MAT 231"}],
                              "notes": ["works part-time"]}, T1)
    left = forget_facts(memory, [{"field": "gpa"}, {"course": "CS 340"}, {"note": "works part-time"},
                                 {"field": "password"}, "junk"])
    assert set(left) == {"major", "courses"}
    assert list(left["courses"]) == ["MAT 231"]
    assert "gpa" in memory  # the original is unchanged
    assert "courses" not in forget_facts(left, [{"course": "MAT 231"}])
