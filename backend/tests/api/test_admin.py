import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from medimatch.database.models.admin_audit_log import AdminAuditLog
from medimatch.database.models.feedback import Feedback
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
            db.execute(delete(Feedback))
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

    def test_feedback_permissions_separate_submitters_from_admins(self):
        _, member_token = self.register_and_login("feedback.member@example.com")
        _, admin_token = self.register_and_login(
            "feedback.admin@example.com",
            role="admin",
        )

        member_admin_request = self.client.get(
            "/api/v1/admin/feedback",
            headers={"Authorization": f"Bearer {member_token}"},
        )
        admin_submit_request = self.client.post(
            "/api/v1/feedback",
            json={
                "category": "general",
                "message": "An administrator must not create ordinary user feedback.",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )

        self.assertEqual(member_admin_request.status_code, 403)
        self.assertEqual(admin_submit_request.status_code, 403)

    def test_admin_can_filter_process_and_resolve_feedback(self):
        member_id, member_token = self.register_and_login("submitter@example.com")
        admin_id, admin_token = self.register_and_login(
            "processor@example.com",
            role="admin",
        )
        member_headers = {"Authorization": f"Bearer {member_token}"}
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        first = self.client.post(
            "/api/v1/feedback",
            json={
                "category": "technical",
                "message": "The medicine search button did not respond in my browser.",
            },
            headers=member_headers,
        )
        self.client.post(
            "/api/v1/feedback",
            json={
                "category": "general",
                "message": "The account page could explain its privacy boundary more clearly.",
            },
            headers=member_headers,
        )
        feedback_id = first.json()["id"]

        filtered = self.client.get(
            "/api/v1/admin/feedback",
            params={"status": "pending", "category": "technical", "q": "button"},
            headers=admin_headers,
        )
        invalid_transition = self.client.patch(
            f"/api/v1/admin/feedback/{feedback_id}",
            json={"status": "resolved", "admin_response": "This is resolved now."},
            headers=admin_headers,
        )
        started = self.client.patch(
            f"/api/v1/admin/feedback/{feedback_id}",
            json={"status": "in_progress", "admin_response": None},
            headers=admin_headers,
        )
        missing_response = self.client.patch(
            f"/api/v1/admin/feedback/{feedback_id}",
            json={"status": "resolved", "admin_response": "short"},
            headers=admin_headers,
        )
        resolved = self.client.patch(
            f"/api/v1/admin/feedback/{feedback_id}",
            json={
                "status": "resolved",
                "admin_response": "We fixed the search interaction and verified it in the latest build.",
            },
            headers=admin_headers,
        )
        member_view = self.client.get("/api/v1/feedback/me", headers=member_headers)
        dashboard = self.client.get("/api/v1/admin/dashboard", headers=admin_headers)
        logs = self.client.get("/api/v1/admin/audit-logs", headers=admin_headers)

        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json()["total"], 1)
        self.assertEqual(filtered.json()["items"][0]["submitter"]["id"], member_id)
        self.assertEqual(invalid_transition.status_code, 409)
        self.assertEqual(started.status_code, 200)
        self.assertEqual(started.json()["handled_by_user_id"], admin_id)
        self.assertEqual(missing_response.status_code, 422)
        self.assertEqual(resolved.status_code, 200)
        self.assertIsNotNone(resolved.json()["resolved_at"])
        user_item = next(item for item in member_view.json()["items"] if item["id"] == feedback_id)
        self.assertIn("fixed the search", user_item["admin_response"])
        self.assertEqual(dashboard.json()["pending_feedback"], 1)
        self.assertEqual(dashboard.json()["resolved_feedback"], 1)
        self.assertEqual(logs.json()[0]["action"], "feedback.status_changed")

    def test_admin_can_remove_invalid_feedback_with_audited_reason(self):
        _, member_token = self.register_and_login("spam.submitter@example.com")
        _, admin_token = self.register_and_login("spam.admin@example.com", role="admin")
        created = self.client.post(
            "/api/v1/feedback",
            json={
                "category": "general",
                "message": "This record is an invalid product submission for moderation testing.",
            },
            headers={"Authorization": f"Bearer {member_token}"},
        )
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        removed = self.client.request(
            "DELETE",
            f"/api/v1/admin/feedback/{created.json()['id']}",
            json={"reason": "Confirmed spam submission with no product feedback."},
            headers=admin_headers,
        )
        listed = self.client.get("/api/v1/admin/feedback", headers=admin_headers)
        logs = self.client.get("/api/v1/admin/audit-logs", headers=admin_headers)

        self.assertEqual(removed.status_code, 204)
        self.assertEqual(listed.json()["total"], 0)
        self.assertEqual(logs.json()[0]["action"], "feedback.removed")
        self.assertEqual(
            logs.json()[0]["details"]["moderation_reason"],
            "Confirmed spam submission with no product feedback.",
        )


if __name__ == "__main__":
    unittest.main()
