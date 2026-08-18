import unittest
from uuid import UUID

from fastapi.testclient import TestClient

from medimatch.server import app


class ApiEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_check_returns_service_status(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "ok",
                "api_version": "v1",
            },
        )
        self.assertIn("X-Process-Time", response.headers)

    def test_demo_session_exists(self):
        response = self.client.get("/api/v1/sessions/demo-session")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["session_id"], "demo-session")

    def test_unknown_session_returns_not_found(self):
        response = self.client.get("/api/v1/sessions/unknown-session")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Session not found."})

    def test_message_limit_accepts_valid_value(self):
        response = self.client.get("/api/v1/messages", params={"limit": 20})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"limit": 20})

    def test_message_limit_rejects_value_above_maximum(self):
        response = self.client.get("/api/v1/messages", params={"limit": 200})

        self.assertEqual(response.status_code, 422)

    def test_chat_creates_session_for_valid_message(self):
        response = self.client.post(
            "/api/v1/chat",
            json={"message": "Hello"},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        UUID(body["session_id"])
        self.assertEqual(body["assistant_message"], "Test assistant received: Hello")

    def test_chat_reuses_existing_session(self):
        response = self.client.post(
            "/api/v1/chat",
            json={
                "message": "Follow-up message",
                "session_id": "existing-session",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["session_id"], "existing-session")

    def test_chat_rejects_empty_message(self):
        response = self.client.post(
            "/api/v1/chat",
            json={"message": ""},
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
