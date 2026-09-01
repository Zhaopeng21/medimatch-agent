import unittest

from fastapi.testclient import TestClient

from medimatch.api.dependencies import get_current_user
from medimatch.server import app


class MedicineEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.pop(get_current_user, None)

    def test_catalogue_requires_authentication(self):
        response = self.client.get("/api/v1/medicines")

        self.assertEqual(response.status_code, 401)

    def test_catalogue_supports_search_and_returns_evidence_notice(self):
        app.dependency_overrides[get_current_user] = lambda: object()

        response = self.client.get("/api/v1/medicines", params={"q": "Canesten"})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["items"][0]["active_ingredient"], "Clotrimazole")
        self.assertIn("not a prescribing recommendation", body["evidence_notice"])

    def test_unknown_medicine_returns_not_found(self):
        app.dependency_overrides[get_current_user] = lambda: object()

        response = self.client.get("/api/v1/medicines/not-a-real-medicine")

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
