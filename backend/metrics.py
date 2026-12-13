"""CloudWatch custom metrics through Embedded Metric Format: just print a JSON line from Lambda."""
import json
import time


def emit(name, value=1):
    print(json.dumps({
        "_aws": {"Timestamp": int(time.time() * 1000),
                 "CloudWatchMetrics": [{"Namespace": "NoticeRadar", "Dimensions": [[]],
                                        "Metrics": [{"Name": name, "Unit": "Count"}]}]},
        name: value,
    }))
