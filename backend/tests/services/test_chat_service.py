from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage

from medimatch.ai.schemas import PatientContext, TriageDecision
from medimatch.services.chat_service import ChatError, ChatService, invoke_workflow


def reply(state):
    context = state["patient_context"]
    if not context.primary_symptom:
        context.primary_symptom = state["messages"][-1].content
    return {
        "messages": [*state["messages"], AIMessage(content="Tell me more.")],
        "patient_context": context,
        "decision": TriageDecision(status="INQUIRING", reply_or_reason="test"),
    }


class ChatServiceTests(unittest.TestCase):
    def test_idempotent_message_is_processed_once_and_rejects_changed_content(self):
        runner = Mock(side_effect=reply)
        service = ChatService(runner=runner)
        message_id = str(uuid4())

        first = service.send("user", "headache", None, message_id=message_id)
        repeated = service.send("user", "headache", None, message_id=message_id)

        self.assertEqual(repeated, first)
        self.assertEqual(runner.call_count, 1)
        with self.assertRaises(ChatError) as conflict:
            service.send("user", "different text", None, message_id=message_id)
        self.assertEqual(conflict.exception.status_code, 409)

    def test_failed_idempotent_message_can_be_retried(self):
        runner = Mock(side_effect=RuntimeError("temporary"))
        service = ChatService(runner=runner)
        message_id = str(uuid4())

        with self.assertRaises(ChatError):
            service.send("user", "headache", None, message_id=message_id)
        runner.side_effect = reply
        service.send("user", "headache", None, message_id=message_id)

        self.assertEqual(runner.call_count, 2)

    def test_previous_context_and_full_conversation_are_passed_to_engine(self):
        runner = Mock(side_effect=reply)
        service = ChatService(runner=runner)
        first = service.send("user", "headache", None)
        service.send("user", "two days", first.session_id)
        state = runner.call_args.args[0]
        self.assertEqual(state["patient_context"].primary_symptom, "headache")
        self.assertEqual([m.content for m in state["messages"] if isinstance(m, HumanMessage)], ["headache", "two days"])

    def test_users_and_new_conversations_have_independent_contexts(self):
        service = ChatService(runner=reply)
        first = service.send("one", "headache", None)
        second = service.send("two", "cough", None)
        third = service.send("one", "knee pain", None)
        self.assertEqual(first.patient_context.primary_symptom, "headache")
        self.assertEqual(second.patient_context.primary_symptom, "cough")
        self.assertEqual(third.patient_context.primary_symptom, "knee pain")

    def test_expired_conversation_is_removed(self):
        clock = Mock(return_value=0)
        service = ChatService(runner=reply, clock=clock, ttl_seconds=30)
        first = service.send("user", "headache", None)
        clock.return_value = 31
        service.purge_expired()
        with self.assertRaises(ChatError) as error:
            service.send("user", "two days", first.session_id)
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(service._sessions, {})

    def test_session_and_turn_limits(self):
        service = ChatService(runner=reply, max_user_sessions=1, max_sessions=2, max_turns=1)
        first = service.send("one", "hello", None)
        with self.assertRaises(ChatError) as turns:
            service.send("one", "again", first.session_id)
        self.assertEqual(turns.exception.status_code, 409)
        with self.assertRaises(ChatError) as user_limit:
            service.send("one", "new", None)
        self.assertEqual(user_limit.exception.status_code, 429)
        service.send("two", "hello", None)
        with self.assertRaises(ChatError) as global_limit:
            service.send("three", "hello", None)
        self.assertEqual(global_limit.exception.status_code, 429)
        service.delete("one", first.session_id)
        service.send("one", "new", None)

    def test_failed_new_request_does_not_consume_session_capacity(self):
        runner = Mock(side_effect=RuntimeError("failed"))
        service = ChatService(runner=runner, max_sessions=1)
        with self.assertRaises(ChatError):
            service.send("user", "hello", None)
        self.assertEqual(service._sessions, {})
        runner.side_effect = reply
        service.send("user", "hello", None)

    def test_failed_follow_up_does_not_change_context_or_history(self):
        runner = Mock(side_effect=reply)
        service = ChatService(runner=runner)
        first = service.send("user", "headache", None)
        def fail(state):
            state["patient_context"].primary_symptom = "corrupted"
            state["messages"][0].content = "corrupted"
            raise RuntimeError("failed")
        runner.side_effect = fail
        with self.assertRaises(ChatError):
            service.send("user", "failed message", first.session_id)
        runner.side_effect = reply
        service.send("user", "two days", first.session_id)
        state = runner.call_args.args[0]
        self.assertEqual(state["patient_context"].primary_symptom, "headache")
        self.assertNotIn("failed message", [m.content for m in state["messages"]])
        self.assertNotEqual(state["messages"][0].content, "corrupted")

    def test_clear_while_in_flight_cannot_resurrect_conversation(self):
        entered, release = Event(), Event()
        service = ChatService(runner=reply)
        first = service.send("user", "hello", None)
        def slow(state):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test timed out")
            return reply(state)
        service._runner = slow
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(service.send, "user", "follow-up", first.session_id)
            try:
                self.assertTrue(entered.wait(3))
                with self.assertRaises(ChatError) as busy:
                    service.send("user", "duplicate", first.session_id)
                self.assertEqual(busy.exception.status_code, 409)
                service.delete("user", first.session_id)
            finally:
                release.set()
            with self.assertRaises(ChatError) as cleared:
                future.result(timeout=3)
            self.assertEqual(cleared.exception.status_code, 409)
        self.assertEqual(service._sessions, {})

    def test_actual_adapter_uses_existing_graph_with_tracing_disabled(self):
        with patch("medimatch.ai.agent.workflow.triage_workflow.invoke", return_value={}) as graph:
            with patch("medimatch.services.chat_service.tracing_context") as tracing:
                state = {"messages": [], "patient_context": PatientContext()}
                self.assertEqual(invoke_workflow(state), {})
                graph.assert_called_once_with(state)
                tracing.assert_called_once_with(enabled=False)

    def test_malformed_reply_is_not_saved(self):
        service = ChatService(runner=lambda state: {"messages": [HumanMessage(content="not an AI reply")]})
        with self.assertRaises(ChatError) as error:
            service.send("user", "hello", None)
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(service._sessions, {})


if __name__ == "__main__":
    unittest.main()
