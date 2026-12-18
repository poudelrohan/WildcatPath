from datetime import date, datetime, timezone

import pytest

from wildcatpath_core.limits import counter_update, expires_at, global_key, user_key

DAY = date(2026, 12, 17)


def test_keys_are_per_user_per_day_and_global_per_day():
    assert user_key("abc-123", DAY) == "user#abc-123#2026-12-17"
    assert global_key(DAY) == "all#2026-12-17"
    assert user_key("abc-123", date(2026, 12, 18)) != user_key("abc-123", DAY)


@pytest.mark.parametrize("bad", ["", "a#b"])
def test_bad_user_ids_are_rejected(bad):
    with pytest.raises(ValueError):
        user_key(bad, DAY)


def test_counters_expire_two_days_after_the_day_starts_utc():
    assert datetime.fromtimestamp(expires_at(DAY), tz=timezone.utc) == datetime(
        2026, 12, 19, tzinfo=timezone.utc
    )


def test_update_adds_one_only_below_the_limit():
    update = counter_update(30, DAY)
    assert update["UpdateExpression"].startswith("ADD question_count :one")
    assert "question_count < :limit" in update["ConditionExpression"]
    assert "attribute_not_exists(question_count)" in update["ConditionExpression"]
    assert update["ExpressionAttributeValues"][":limit"] == 30
    assert update["ExpressionAttributeValues"][":one"] == 1


def test_limit_must_be_positive():
    with pytest.raises(ValueError):
        counter_update(0, DAY)


def test_refund_takes_one_back_but_never_below_zero():
    from wildcatpath_core.limits import refund_update

    update = refund_update()
    assert update["ExpressionAttributeValues"][":minus"] == -1
    assert "question_count > :zero" in update["ConditionExpression"]
