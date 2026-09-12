import unittest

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

    def test_chat_requires_authentication(self):
        response = self.client.post(
            "/api/v1/chat",
            json={"message": "Hello"},
        )

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
