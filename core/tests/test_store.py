from datetime import datetime, timedelta, timezone

import pytest

from tests.fake_table import FakeTable
from wildcatpath_core.store import (
    UserStore,
    is_conversation_id,
    new_conversation_id,
)

NOW = datetime(2026, 12, 18, 14, 0, tzinfo=timezone.utc)
SOURCES = [{"number": 1, "url": "https://www.cookman.edu/osas/tuition.html"}]


@pytest.fixture
def store():
    return UserStore(FakeTable(page_size=3))  # tiny pages: every query must follow paging


def test_conversation_ids_sort_by_time_and_are_checked():
    first, later = new_conversation_id(NOW), new_conversation_id(NOW + timedelta(seconds=1))
    assert first < later
    assert is_conversation_id(first)
    assert not is_conversation_id("../USER#someone-else")
    assert not is_conversation_id(None)


def test_new_profile_has_empty_memory_and_memory_on(store):
    assert store.profile("alice") == {"memory": {}, "memory_enabled": True}


def test_memory_round_trip_keeps_a_float_gpa(store):
    memory = {"gpa": {"value": 3.4, "said_at": "t"}, "major": {"value": "Computer Science", "said_at": "t"}}
    store.save_memory("alice", memory)
    assert store.profile("alice")["memory"] == memory


def test_memory_switch(store):
    store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    store.set_memory_enabled("alice", False)
    assert store.profile("alice") == {"memory": {"major": {"value": "CS", "said_at": "t"}},
                                      "memory_enabled": False}


def test_turns_are_saved_and_read_back_in_order(store):
    chat = new_conversation_id(NOW)
    store.save_turn("alice", chat, "How much is tuition?", "It's $7,268 [1].", SOURCES, NOW)
    store.save_turn("alice", chat, "And fees?", "Fees are $499 [1].", SOURCES, NOW + timedelta(minutes=1))

    messages = store.messages("alice", chat)
    assert [(m["role"], m["text"]) for m in messages] == [
        ("student", "How much is tuition?"), ("wildcatpath", "It's $7,268 [1]."),
        ("student", "And fees?"), ("wildcatpath", "Fees are $499 [1]."),
    ]
    assert messages[1]["sources"] == SOURCES
    assert [m["text"] for m in store.recent_messages("alice", chat, 2)] == ["And fees?", "Fees are $499 [1]."]

    (conversation,) = store.conversations("alice")
    assert conversation["title"] == "How much is tuition?"  # first question, kept
    assert conversation["updated_at"] == (NOW + timedelta(minutes=1)).isoformat()


def test_long_question_titles_are_cut(store):
    chat = new_conversation_id(NOW)
    store.save_turn("alice", chat, "word " * 50, "a", [], NOW)
    assert len(store.conversation("alice", chat)["title"]) == 80


def test_chats_list_most_recently_used_first(store):
    old, new = new_conversation_id(NOW), new_conversation_id(NOW + timedelta(seconds=5))
    store.save_turn("alice", old, "old", "a", [], NOW)
    store.save_turn("alice", new, "new", "a", [], NOW + timedelta(seconds=5))
    store.save_turn("alice", old, "old again", "a", [], NOW + timedelta(seconds=9))
    assert [c["title"] for c in store.conversations("alice")] == ["old", "new"]


def test_students_never_see_each_other(store):
    chat = new_conversation_id(NOW)
    store.save_turn("alice", chat, "mine", "a", [], NOW)
    store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    assert store.conversations("bob") == []
    assert store.messages("bob", chat) == []
    assert store.conversation("bob", chat) is None
    assert store.profile("bob")["memory"] == {}


def test_delete_one_chat_keeps_the_others_and_memory(store):
    a, b = new_conversation_id(NOW), new_conversation_id(NOW + timedelta(seconds=1))
    store.save_turn("alice", a, "a", "a", [], NOW)
    store.save_turn("alice", b, "b", "b", [], NOW)
    store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})

    store.delete_conversation("alice", a)
    assert [c["id"] for c in store.conversations("alice")] == [b]
    assert store.messages("alice", a) == []
    assert len(store.messages("alice", b)) == 2
    assert store.profile("alice")["memory"]


def test_delete_all_chats_keeps_memory(store):
    for i in range(4):
        store.save_turn("alice", new_conversation_id(NOW + timedelta(seconds=i)), "q", "a", [], NOW)
    store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    store.delete_all_conversations("alice")
    assert store.conversations("alice") == []
    assert store.profile("alice")["memory"] == {"major": {"value": "CS", "said_at": "t"}}


def test_clear_memory_keeps_chats(store):
    chat = new_conversation_id(NOW)
    store.save_turn("alice", chat, "q", "a", [], NOW)
    store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    store.clear_memory("alice")
    assert store.profile("alice")["memory"] == {}
    assert len(store.conversations("alice")) == 1


def test_delete_everything_only_touches_that_student(store):
    store.save_turn("alice", new_conversation_id(NOW), "q", "a", [], NOW)
    store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    store.save_turn("bob", new_conversation_id(NOW), "q", "a", [], NOW)

    store.delete_everything("alice")
    assert not [k for k in store.table.items if k[0] == "USER#alice"]
    assert len(store.conversations("bob")) == 1


def test_empty_user_id_is_refused(store):
    with pytest.raises(ValueError):
        store.profile("")
