import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from medimatch.core.security import verify_password
from medimatch.database.models.user import User
from medimatch.database.session import Base, get_db
from medimatch.server import app


test_engine = create_engine(
    "sqlite+pysqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


class UserRegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=test_engine)
        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()

    def setUp(self):
        with TestSessionLocal() as db:
            db.execute(delete(User))
            db.commit()

    def test_register_user_hashes_password_and_returns_public_fields(self):
        response = self.client.post(
            "/api/v1/users/register",
            json={
                "email": "New.User@Example.com",
                "password": "correct-horse-battery-staple",
                "display_name": "New User",
            },
        )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["email"], "new.user@example.com")
        self.assertEqual(body["display_name"], "New User")
        self.assertTrue(body["is_active"])
        self.assertNotIn("password", body)
        self.assertNotIn("password_hash", body)

        with TestSessionLocal() as db:
            stored_user = db.scalar(select(User))
            self.assertIsNotNone(stored_user)
            self.assertNotEqual(
                stored_user.password_hash,
                "correct-horse-battery-staple",
            )
            self.assertTrue(
                verify_password(
                    "correct-horse-battery-staple",
                    stored_user.password_hash,
                )
            )

    def test_register_user_rejects_duplicate_email(self):
        payload = {
            "email": "duplicate@example.com",
            "password": "password-long-enough",
        }

        first_response = self.client.post("/api/v1/users/register", json=payload)
        second_response = self.client.post("/api/v1/users/register", json=payload)

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 409)
        self.assertEqual(
            second_response.json(),
            {"detail": "Email is already registered."},
        )

    def test_register_user_rejects_invalid_email(self):
        response = self.client.post(
            "/api/v1/users/register",
            json={
                "email": "not-an-email",
                "password": "password-long-enough",
            },
        )

        self.assertEqual(response.status_code, 422)

    def test_register_user_rejects_short_password(self):
        response = self.client.post(
            "/api/v1/users/register",
            json={
                "email": "user@example.com",
                "password": "short",
            },
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
