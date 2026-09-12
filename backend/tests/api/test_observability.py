import json
import logging
import unittest

from medimatch.core.observability import (
    JsonLogFormatter,
    reset_request_id,
    set_request_id,
)


class ObservabilityTests(unittest.TestCase):
    def test_json_log_contains_request_id_and_only_explicit_safe_fields(self):
        token = set_request_id("request-123")
        try:
            record = logging.LogRecord(
                "medimatch.test",
                logging.INFO,
                __file__,
                1,
                "request_completed",
                (),
                None,
            )
            record.event_fields = {
                "path": "/api/v1/chat",
                "duration_ms": 12.5,
            }
            payload = json.loads(JsonLogFormatter().format(record))
        finally:
            reset_request_id(token)

        self.assertEqual(payload["request_id"], "request-123")
        self.assertEqual(payload["event"], "request_completed")
        self.assertEqual(payload["path"], "/api/v1/chat")
        self.assertNotIn("message", payload)


if __name__ == "__main__":
    unittest.main()
