"""Tables: DynamoDB when the env var names a table (deployed), local JSON files otherwise."""
import json
import os
import threading
from decimal import Decimal

_lock = threading.Lock()
LOCAL_DIR = os.environ.get("LOCAL_DIR", ".")


class Table:
    def __init__(self, env_name, local_name):
        self.name = os.environ.get(env_name)
        self.path = os.path.join(LOCAL_DIR, local_name)
        self._t = None
        if self.name:
            import boto3
            self._t = boto3.resource("dynamodb").Table(self.name)

    def _load(self):
        if os.path.exists(self.path):
            with open(self.path) as f:
                return json.load(f)
        return {}

    def _save(self, data):
        with open(self.path, "w") as f:
            json.dump(data, f, indent=2)

    def put(self, item):
        if self._t:
            self._t.put_item(Item=item)
            return
        with _lock:
            data = self._load()
            data[item["id"]] = item
            self._save(data)

    def get(self, key):
        if self._t:
            return self._t.get_item(Key={"id": key}).get("Item")
        with _lock:
            return self._load().get(key)

    def list_all(self):
        if self._t:
            resp = self._t.scan()
            items = resp["Items"]
            while "LastEvaluatedKey" in resp:
                resp = self._t.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
                items += resp["Items"]
            return items
        with _lock:
            return list(self._load().values())

    def delete(self, key):
        if self._t:
            self._t.delete_item(Key={"id": key})
            return
        with _lock:
            data = self._load()
            data.pop(key, None)
            self._save(data)


notices = Table("TABLE_NAME", "local_notices.json")
users = Table("USERS_TABLE", "local_users.json")


def json_default(o):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    raise TypeError(f"Not serializable: {type(o)}")
