"""An in-memory stand-in for the boto3 DynamoDB Table calls that store.py makes.

It also rejects Python floats, like the real table does, so a missing Decimal
conversion fails in tests instead of in AWS.
"""

import copy


def _check_no_floats(value, path="item"):
    if isinstance(value, float):
        raise TypeError(f"Float types are not supported. Use Decimal types instead ({path})")
    if isinstance(value, dict):
        for k, v in value.items():
            _check_no_floats(v, f"{path}.{k}")
    if isinstance(value, list):
        for i, v in enumerate(value):
            _check_no_floats(v, f"{path}[{i}]")


class FakeTable:
    def __init__(self, page_size=1000):
        self.items: dict[tuple[str, str], dict] = {}
        self.page_size = page_size  # small values test query paging

    def get_item(self, Key):
        item = self.items.get((Key["pk"], Key["sk"]))
        return {"Item": copy.deepcopy(item)} if item else {}

    def put_item(self, Item):
        _check_no_floats(Item)
        self.items[(Item["pk"], Item["sk"])] = copy.deepcopy(Item)

    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues):
        # store.py only uses "SET <name> = :value"
        name, placeholder = (part.strip() for part in UpdateExpression.removeprefix("SET ").split("="))
        value = ExpressionAttributeValues[placeholder]
        _check_no_floats(value)
        item = self.items.setdefault((Key["pk"], Key["sk"]), dict(Key))
        item[name] = copy.deepcopy(value)

    def query(self, KeyConditionExpression, ExpressionAttributeValues, ScanIndexForward=True,
              Limit=None, ExclusiveStartKey=None):
        assert KeyConditionExpression == "pk = :pk AND begins_with(sk, :prefix)"
        pk, prefix = ExpressionAttributeValues[":pk"], ExpressionAttributeValues[":prefix"]
        matches = sorted((i for (p, s), i in self.items.items() if p == pk and s.startswith(prefix)),
                         key=lambda i: i["sk"], reverse=not ScanIndexForward)
        if ExclusiveStartKey:
            keys = [i["sk"] for i in matches]
            matches = matches[keys.index(ExclusiveStartKey["sk"]) + 1:]
        size = min(Limit or self.page_size, self.page_size)
        page = {"Items": copy.deepcopy(matches[:size])}
        if len(matches) > size:
            page["LastEvaluatedKey"] = {"pk": pk, "sk": matches[size - 1]["sk"]}
        return page

    def batch_writer(self):
        table = self

        class Batch:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def delete_item(self, Key):
                table.items.pop((Key["pk"], Key["sk"]), None)

        return Batch()
