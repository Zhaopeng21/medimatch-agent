from unittest.mock import Mock
import unittest

import fakeredis
from langchain_core.messages import AIMessage, HumanMessage
from redis.exceptions import ConnectionError

from medimatch.ai.schemas import PatientContext, TriageDecision
from medimatch.services.chat_service import ChatError
from medimatch.services.redis_chat_service import RedisChatService


def reply(state):
    context = state["patient_context"]
    if not context.primary_symptom:
        context.primary_symptom = state["messages"][-1].content
    return {
        "messages": [*state["messages"], AIMessage(content="Tell me more.")],
        "patient_context": context,
        "decision": TriageDecision(status="INQUIRING", reply_or_reason="test"),
    }


class RedisChatServiceTests(unittest.TestCase):
    def setUp(self):
        self.client = fakeredis.FakeRedis(decode_responses=True)

    def service(self, *, runner=reply, ttl_seconds=1800):
        return RedisChatService(
            client=self.client,
            key_prefix="test-medimatch",
            runner=runner,
            ttl_seconds=ttl_seconds,
        )

    def test_workers_share_conversation_with_native_ttl(self):
        first_worker = self.service()
        second_runner = Mock(side_effect=reply)
        second_worker = self.service(runner=second_runner)

        first = first_worker.send("owner", "headache", None)
        second_worker.send("owner", "two days", first.session_id)

        state = second_runner.call_args.args[0]
        self.assertEqual(state["patient_context"].primary_symptom, "headache")
        self.assertEqual(
            [message.content for message in state["messages"] if isinstance(message, HumanMessage)],
            ["headache", "two days"],
        )
        ttl = self.client.ttl(f"test-medimatch:chat:session:{first.session_id}")
        self.assertGreater(ttl, 0)
        self.assertLessEqual(ttl, 1800)

    def test_owner_isolation_delete_and_shutdown_do_not_leak_or_clear_shared_state(self):
        first_worker = self.service()
        second_worker = self.service()
        first = first_worker.send("owner", "headache", None)

        with self.assertRaises(ChatError) as forbidden:
            second_worker.send("other", "follow-up", first.session_id)
        self.assertEqual(forbidden.exception.status_code, 404)

        second_worker.clear_all()
        second_worker.send("owner", "follow-up", first.session_id)
        first_worker.delete("owner", first.session_id)
        with self.assertRaises(ChatError) as deleted:
            second_worker.send("owner", "again", first.session_id)
        self.assertEqual(deleted.exception.status_code, 404)

    def test_expired_or_missing_redis_key_is_not_recreated(self):
        service = self.service(ttl_seconds=30)
        first = service.send("owner", "headache", None)
        self.client.delete(f"test-medimatch:chat:session:{first.session_id}")

        with self.assertRaises(ChatError) as expired:
            service.send("owner", "two days", first.session_id)
        self.assertEqual(expired.exception.status_code, 404)

    def test_redis_connection_failure_returns_safe_service_error(self):
        unavailable = Mock()
        unavailable.lock.side_effect = ConnectionError("private redis address")
        service = RedisChatService(
            client=unavailable,
            key_prefix="test-medimatch",
            runner=reply,
        )

        with self.assertRaises(ChatError) as error:
            service.send("owner", "private symptom", None)
        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn("redis address", error.exception.detail)
        self.assertNotIn("symptom", error.exception.detail)

    def test_invalid_stored_state_returns_safe_service_error(self):
        service = self.service()
        session_id = "invalid-state"
        self.client.set(
            f"test-medimatch:chat:session:{session_id}",
            '{"owner_id":"owner","messages":[{"role":"system","content":"secret"}]}',
            ex=1800,
        )

        with self.assertRaises(ChatError) as error:
            service.send("owner", "private symptom", session_id)

        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn("secret", error.exception.detail)
        self.assertNotIn("symptom", error.exception.detail)


if __name__ == "__main__":
    unittest.main()
