import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from medimatch.database.models.admin_audit_log import AdminAuditLog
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


class AdminApiTests(unittest.TestCase):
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
            db.execute(delete(AdminAuditLog))
            db.execute(delete(User))
            db.commit()

    def register_and_login(self, email: str, *, role: str = "user") -> tuple[str, str]:
        response = self.client.post(
            "/api/v1/users/register",
            json={"email": email, "password": "password-long-enough"},
        )
        user_id = response.json()["id"]
        if role == "admin":
            with TestSessionLocal() as db:
                user = db.scalar(select(User).where(User.email == email))
                user.role = "admin"
                db.commit()
        login = self.client.post(
            "/api/v1/users/login",
            json={"email": email, "password": "password-long-enough"},
        )
        return user_id, login.json()["access_token"]

    def test_normal_user_cannot_access_admin_dashboard(self):
        _, token = self.register_and_login("member@example.com")

        response = self.client.get(
            "/api/v1/admin/dashboard",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_dashboard_and_user_search(self):
        _, token = self.register_and_login("admin@example.com", role="admin")
        self.register_and_login("search.target@example.com")

        dashboard = self.client.get(
            "/api/v1/admin/dashboard",
            headers={"Authorization": f"Bearer {token}"},
        )
        users = self.client.get(
            "/api/v1/admin/users",
            params={"q": "search.target"},
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.json()["total_users"], 2)
        self.assertFalse(dashboard.json()["rag_management_enabled"])
        self.assertEqual(users.json()["total"], 1)

    def test_admin_can_deactivate_user_and_action_is_audited(self):
        _, token = self.register_and_login("admin@example.com", role="admin")
        target_id, _ = self.register_and_login("target@example.com")

        response = self.client.patch(
            f"/api/v1/admin/users/{target_id}",
            json={"is_active": False},
            headers={"Authorization": f"Bearer {token}"},
        )
        logs = self.client.get(
            "/api/v1/admin/audit-logs",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_active"])
        self.assertEqual(logs.json()[0]["action"], "user.deactivated")

    def test_admin_cannot_deactivate_self(self):
        admin_id, token = self.register_and_login("admin@example.com", role="admin")

        response = self.client.patch(
            f"/api/v1/admin/users/{admin_id}",
            json={"is_active": False},
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()
