import unittest
from unittest.mock import Mock, patch

import requests

from medimatch.ai.tools.google_maps_tool import find_local_gp, find_urgent_care


class GoogleMapsReliabilityTests(unittest.TestCase):
    @patch("medimatch.ai.tools.google_maps_tool.sleep")
    @patch("medimatch.ai.tools.google_maps_tool.requests.post")
    def test_transient_timeout_is_retried_without_exposing_exception(self, post, sleep):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"places": []}
        post.side_effect = [requests.Timeout("private network details"), response]

        with patch("medimatch.ai.tools.google_maps_tool.GOOGLE_API_KEY", "configured"):
            with self.assertLogs("medimatch.ai.tools.google_maps_tool", level="WARNING") as logs:
                result = find_local_gp.invoke("Auckland")

        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once()
        self.assertIn("No clinics", result)
        self.assertNotIn("private network details", result)
        self.assertNotIn("private network details", str(logs.output))

    @patch("medimatch.ai.tools.google_maps_tool.requests.post")
    def test_non_retryable_http_error_returns_urgent_safe_fallback(self, post):
        response = Mock()
        error_response = Mock(status_code=400)
        response.raise_for_status.side_effect = requests.HTTPError(
            "private provider response",
            response=error_response,
        )
        post.return_value = response

        with patch("medimatch.ai.tools.google_maps_tool.GOOGLE_API_KEY", "configured"):
            result = find_urgent_care.invoke("Auckland")

        self.assertEqual(post.call_count, 1)
        self.assertIn("call 111", result)
        self.assertNotIn("private provider response", result)


if __name__ == "__main__":
    unittest.main()
