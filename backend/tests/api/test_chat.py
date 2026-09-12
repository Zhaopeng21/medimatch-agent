import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from medimatch.ai.schemas import PatientContext, TriageDecision
from medimatch.api.dependencies import get_current_user
from medimatch.server import app
from medimatch.services.chat_service import ChatService, get_chat_service
from medimatch.services.rate_limiter import RateLimitExceededError, get_rate_limiter


def fake_reply(state):
    return {
        "messages": [*state["messages"], AIMessage(content="How long has this been happening?")],
        "patient_context": PatientContext(primary_symptom="test symptom"),
        "decision": TriageDecision(status="INQUIRING", reply_or_reason="test"),
    }


class ChatApiTests(unittest.TestCase):
    def setUp(self):
        self.runner = Mock(side_effect=fake_reply)
        self.service = ChatService(runner=self.runner)
        self.user = SimpleNamespace(id=uuid4())
        app.dependency_overrides[get_chat_service] = lambda: self.service
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.pop(get_chat_service, None)
        app.dependency_overrides.pop(get_current_user, None)
        self.service.clear_all()

    def test_real_adapter_response_and_follow_up(self):
        first_message_id = str(uuid4())
        first = self.client.post(
            "/api/v1/chat",
            json={"message": "Hello", "message_id": first_message_id},
            headers={"X-Request-ID": "acceptance-request-1"},
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers["Cache-Control"], "no-store")
        self.assertEqual(first.headers["X-Request-ID"], "acceptance-request-1")
        self.assertIn("X-Process-Time", first.headers)
        body = first.json()
        self.assertEqual(body["message_id"], first_message_id)
        self.assertEqual(body["triage_status"], "INQUIRING")
        self.assertEqual(body["patient_context"]["primary_symptom"], "test symptom")
        second = self.client.post("/api/v1/chat", json={
            "message": "Two days", "session_id": body["session_id"],
        })
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["session_id"], body["session_id"])
        self.assertEqual(len(self.runner.call_args.args[0]["messages"]), 4)

    def test_duplicate_message_id_reuses_response_without_invoking_agent_twice(self):
        message_id = str(uuid4())
        payload = {"message": "Hello", "message_id": message_id}

        first = self.client.post("/api/v1/chat", json=payload)
        second = self.client.post("/api/v1/chat", json=payload)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json(), first.json())
        self.assertEqual(self.runner.call_count, 1)

    def test_missing_and_invalid_token_never_invoke_ai(self):
        app.dependency_overrides.pop(get_current_user)
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            response = self.client.post("/api/v1/chat", json={"message": "Hello"}, headers=headers)
            self.assertEqual(response.status_code, 401)
        self.runner.assert_not_called()

    def test_rejects_blank_long_messages_and_bad_session_ids(self):
        for payload in (
            {"message": ""}, {"message": "  \n "},
            {"message": "x" * 4001},
            {"message": "Hello", "session_id": "not-a-uuid"},
        ):
            self.assertEqual(self.client.post("/api/v1/chat", json=payload).status_code, 422)
        self.runner.assert_not_called()

    def test_unknown_session_is_not_silently_recreated(self):
        response = self.client.post("/api/v1/chat", json={
            "message": "Hello", "session_id": str(uuid4()),
        })
        self.assertEqual(response.status_code, 404)
        self.runner.assert_not_called()

    def test_another_user_cannot_read_or_delete_conversation(self):
        session_id = self.client.post("/api/v1/chat", json={"message": "Hello"}).json()["session_id"]
        self.user = SimpleNamespace(id=uuid4())
        self.assertEqual(self.client.post("/api/v1/chat", json={
            "message": "Follow-up", "session_id": session_id,
        }).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/v1/chat/{session_id}").status_code, 404)
        self.assertEqual(self.runner.call_count, 1)

    def test_delete_removes_context(self):
        session_id = self.client.post("/api/v1/chat", json={"message": "Hello"}).json()["session_id"]
        response = self.client.delete(f"/api/v1/chat/{session_id}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertEqual(self.client.post("/api/v1/chat", json={
            "message": "Hello", "session_id": session_id,
        }).status_code, 404)

    def test_failure_returns_safe_error(self):
        self.runner.side_effect = RuntimeError("private symptoms and API credentials")
        with self.assertLogs("medimatch.services.chat_service", level="WARNING") as logs:
            response = self.client.post("/api/v1/chat", json={"message": "private symptoms"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private symptoms", response.text)
        self.assertNotIn("credentials", response.text)
        self.assertNotIn("private symptoms", str(logs.output))
        self.assertNotIn("credentials", str(logs.output))

    def test_rate_limit_returns_429_and_retry_after_without_invoking_ai(self):
        limiter = Mock()
        limiter.check.side_effect = RateLimitExceededError(37)
        app.dependency_overrides[get_rate_limiter] = lambda: limiter
        self.addCleanup(app.dependency_overrides.pop, get_rate_limiter, None)

        response = self.client.post("/api/v1/chat", json={"message": "Hello"})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "37")
        self.assertIn("37 seconds", response.json()["detail"])
        self.runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
