import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from medimatch.core.security import verify_password
from medimatch.database.models.user import User
from medimatch.database.session import Base, get_db
from medimatch.server import app
from medimatch.services.rate_limiter import (
    RateLimitExceededError,
    RateLimiterUnavailableError,
    get_rate_limiter,
)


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

    def test_register_rate_limit_rejects_request_before_creating_user(self):
        class LimitedRegistration:
            def check(self, **_kwargs):
                raise RateLimitExceededError(retry_after=42)

        app.dependency_overrides[get_rate_limiter] = lambda: LimitedRegistration()
        self.addCleanup(app.dependency_overrides.pop, get_rate_limiter, None)

        response = self.client.post(
            "/api/v1/users/register",
            json={"email": "limited@example.com", "password": "correct-password"},
        )

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "42")
        self.assertIn("wait 42 seconds", response.json()["detail"])
        with TestSessionLocal() as db:
            self.assertIsNone(db.scalar(select(User)))

    def test_login_returns_bearer_token_for_valid_credentials(self):
        self.client.post(
            "/api/v1/users/register",
            json={
                "email": "Login.User@Example.com",
                "password": "correct-password",
            },
        )

        response = self.client.post(
            "/api/v1/users/login",
            json={
                "email": "login.user@example.com",
                "password": "correct-password",
            },
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["access_token"])
        self.assertEqual(body["token_type"], "bearer")
        self.assertEqual(body["expires_in"], 1800)

    def test_login_rejects_incorrect_password(self):
        self.client.post(
            "/api/v1/users/register",
            json={
                "email": "login@example.com",
                "password": "correct-password",
            },
        )

        response = self.client.post(
            "/api/v1/users/login",
            json={
                "email": "login@example.com",
                "password": "wrong-password",
            },
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(),
            {"detail": "Incorrect email or password."},
        )
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_login_rate_limit_rejects_request_before_authentication(self):
        class LimitedLogin:
            def check(self, **_kwargs):
                raise RateLimitExceededError(retry_after=17)

        app.dependency_overrides[get_rate_limiter] = lambda: LimitedLogin()
        self.addCleanup(app.dependency_overrides.pop, get_rate_limiter, None)

        response = self.client.post(
            "/api/v1/users/login",
            json={"email": "unknown@example.com", "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "17")
        self.assertIn("wait 17 seconds", response.json()["detail"])

    def test_auth_endpoint_reports_unavailable_request_protection_safely(self):
        class UnavailableLimiter:
            def check(self, **_kwargs):
                raise RateLimiterUnavailableError

        app.dependency_overrides[get_rate_limiter] = lambda: UnavailableLimiter()
        self.addCleanup(app.dependency_overrides.pop, get_rate_limiter, None)

        response = self.client.post(
            "/api/v1/users/login",
            json={"email": "unknown@example.com", "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"detail": "Request protection is temporarily unavailable. Please try again shortly."},
        )

    def test_me_returns_current_user_for_valid_token(self):
        self.client.post(
            "/api/v1/users/register",
            json={
                "email": "me@example.com",
                "password": "correct-password",
                "display_name": "Current User",
            },
        )
        login_response = self.client.post(
            "/api/v1/users/login",
            json={
                "email": "me@example.com",
                "password": "correct-password",
            },
        )
        token = login_response.json()["access_token"]

        response = self.client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "me@example.com")
        self.assertEqual(response.json()["display_name"], "Current User")
        self.assertNotIn("password_hash", response.json())

    def test_me_rejects_missing_or_invalid_token(self):
        missing_response = self.client.get("/api/v1/users/me")
        invalid_response = self.client.get(
            "/api/v1/users/me",
            headers={"Authorization": "Bearer not-a-valid-token"},
        )

        self.assertEqual(missing_response.status_code, 401)
        self.assertEqual(invalid_response.status_code, 401)
        self.assertEqual(
            missing_response.json(),
            {"detail": "Could not validate credentials."},
        )

    def test_registered_user_can_use_and_clear_chat_with_real_jwt(self):
        from langchain_core.messages import AIMessage
        from medimatch.services.chat_service import ChatService, get_chat_service

        def reply(state):
            return {**state, "messages": [AIMessage(content="Connected through JWT.")]}

        service = ChatService(runner=reply)
        app.dependency_overrides[get_chat_service] = lambda: service
        self.addCleanup(app.dependency_overrides.pop, get_chat_service, None)
        self.addCleanup(service.clear_all)
        credentials = {"email": "chat@example.com", "password": "correct-password"}
        self.assertEqual(self.client.post("/api/v1/users/register", json=credentials).status_code, 201)
        token = self.client.post("/api/v1/users/login", json=credentials).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        response = self.client.post("/api/v1/chat", headers=headers, json={"message": "Hello"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["assistant_message"], "Connected through JWT.")
        session_id = response.json()["session_id"]
        self.assertEqual(self.client.delete(f"/api/v1/chat/{session_id}", headers=headers).status_code, 204)

    def test_user_can_update_profile_and_change_password(self):
        self.client.post(
            "/api/v1/users/register",
            json={"email": "settings@example.com", "password": "old-password"},
        )
        login = self.client.post(
            "/api/v1/users/login",
            json={"email": "settings@example.com", "password": "old-password"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        profile = self.client.patch(
            "/api/v1/users/me",
            json={"display_name": "Updated Name"},
            headers=headers,
        )
        password = self.client.put(
            "/api/v1/users/me/password",
            json={"current_password": "old-password", "new_password": "new-password"},
            headers=headers,
        )
        old_login = self.client.post(
            "/api/v1/users/login",
            json={"email": "settings@example.com", "password": "old-password"},
        )
        new_login = self.client.post(
            "/api/v1/users/login",
            json={"email": "settings@example.com", "password": "new-password"},
        )

        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["display_name"], "Updated Name")
        self.assertEqual(password.status_code, 204)
        self.assertEqual(old_login.status_code, 401)
        self.assertEqual(new_login.status_code, 200)

    def test_user_can_soft_deactivate_account_with_password(self):
        self.client.post(
            "/api/v1/users/register",
            json={"email": "deactivate@example.com", "password": "correct-password"},
        )
        login = self.client.post(
            "/api/v1/users/login",
            json={"email": "deactivate@example.com", "password": "correct-password"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        response = self.client.request(
            "DELETE",
            "/api/v1/users/me",
            json={"password": "correct-password"},
            headers=headers,
        )
        me = self.client.get("/api/v1/users/me", headers=headers)

        self.assertEqual(response.status_code, 204)
        self.assertEqual(me.status_code, 403)


if __name__ == "__main__":
    unittest.main()
