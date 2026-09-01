import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from medimatch.database.models.feedback import Feedback
from medimatch.database.models.medicine_favourite import MedicineFavourite
from medimatch.database.models.user import User
from medimatch.database.session import Base, get_db
from medimatch.server import app


test_engine = create_engine(
    "sqlite+pysqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


class UserContentApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jwt_secret_patch = patch(
            "medimatch.core.security.JWT_SECRET_KEY",
            "test-only-secret-that-is-longer-than-32-characters",
        )
        cls.jwt_secret_patch.start()
        Base.metadata.create_all(bind=test_engine)
        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()
        cls.jwt_secret_patch.stop()

    def setUp(self):
        with TestSessionLocal() as db:
            db.execute(delete(Feedback))
            db.execute(delete(MedicineFavourite))
            db.execute(delete(User))
            db.commit()

    def token_for(self, email: str) -> str:
        self.client.post(
            "/api/v1/users/register",
            json={"email": email, "password": "password-long-enough"},
        )
        response = self.client.post(
            "/api/v1/users/login",
            json={"email": email, "password": "password-long-enough"},
        )
        return response.json()["access_token"]

    def test_favourite_create_list_search_duplicate_and_delete(self):
        token = self.token_for("favourite@example.com")
        headers = {"Authorization": f"Bearer {token}"}

        created = self.client.post(
            "/api/v1/favourites",
            json={"active_ingredient": "paracetamol"},
            headers=headers,
        )
        duplicate = self.client.post(
            "/api/v1/favourites",
            json={"active_ingredient": "Paracetamol"},
            headers=headers,
        )
        listed = self.client.get(
            "/api/v1/favourites",
            params={"q": "para"},
            headers=headers,
        )
        deleted = self.client.delete(
            f"/api/v1/favourites/{created.json()['id']}",
            headers=headers,
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["medicine"]["active_ingredient"], "Paracetamol")
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(listed.json()["total"], 1)
        self.assertEqual(deleted.status_code, 204)

    def test_favourite_must_reference_frozen_catalogue(self):
        token = self.token_for("invalid@example.com")
        response = self.client.post(
            "/api/v1/favourites",
            json={"active_ingredient": "invented medicine"},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 404)

    def test_feedback_create_update_list_and_delete_is_scoped_to_owner(self):
        owner_token = self.token_for("feedback-owner@example.com")
        other_token = self.token_for("feedback-other@example.com")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}

        created = self.client.post(
            "/api/v1/feedback",
            json={
                "category": "technical",
                "message": "The medicine search button did not respond on my browser.",
            },
            headers=owner_headers,
        )
        listed = self.client.get("/api/v1/feedback/me", headers=owner_headers)
        updated = self.client.put(
            f"/api/v1/feedback/{created.json()['id']}",
            json={
                "category": "general",
                "message": "The updated feedback message contains enough useful detail.",
            },
            headers=owner_headers,
        )
        forbidden_update = self.client.put(
            f"/api/v1/feedback/{created.json()['id']}",
            json={
                "category": "general",
                "message": "Another user must not be able to update this feedback.",
            },
            headers={"Authorization": f"Bearer {other_token}"},
        )
        forbidden_delete = self.client.delete(
            f"/api/v1/feedback/{created.json()['id']}",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        deleted = self.client.delete(
            f"/api/v1/feedback/{created.json()['id']}",
            headers=owner_headers,
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["status"], "pending")
        self.assertEqual(listed.json()["total"], 1)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["category"], "general")
        self.assertEqual(forbidden_update.status_code, 404)
        self.assertEqual(forbidden_delete.status_code, 404)
        self.assertEqual(deleted.status_code, 204)


if __name__ == "__main__":
    unittest.main()
