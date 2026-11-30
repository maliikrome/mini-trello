from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

import assistant
from ai.models import Conversation
from api.models import Task

COLLECTED = {
    "title": "Buy roses",
    "description": "",
    "priority": "low",
    "category": "Shopping",
    "dueDate": "tomorrow",
}


def extracted(**overrides):
    data = dict(COLLECTED)
    data.update(overrides)
    return data


class ChatEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def post(self, payload):
        return self.client.post("/api/ai/chat/", payload, format="json")

    def test_complete_creates_task_and_returns_created(self):
        with mock.patch("assistant.ask_qwen", return_value=extracted()):
            response = self.post({"message": "buy roses tomorrow, low, shopping"})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "created")
        self.assertIn("task", body)
        self.assertEqual(body["task"]["title"], "Buy roses")
        self.assertEqual(Task.objects.count(), 1)
        self.assertTrue(Conversation.objects.get().finished)

    def test_finished_conversation_returns_409(self):
        with mock.patch("assistant.ask_qwen", return_value=extracted()):
            first = self.post({"message": "buy roses tomorrow, low, shopping"})

        conversation_id = first.json()["conversation_id"]
        response = self.post({"conversation_id": conversation_id, "message": "hi"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Task.objects.count(), 1)

    def test_code_picks_the_question_not_the_model(self):
        model_says = extracted(category=None, description=None)
        model_says.update(
            {"message": "What priority should this task have?", "action": "ask"}
        )
        with mock.patch("assistant.ask_qwen", return_value=model_says):
            response = self.post({"message": "buy roses tomorrow"})

        body = response.json()
        self.assertEqual(body["status"], "collecting")
        self.assertEqual(body["reply"], assistant.FALLBACK_QUESTIONS["category"])
        self.assertNotIn("priority", body["reply"].lower())
        self.assertNotIn("due date", body["reply"].lower())

    def test_collected_fields_are_never_overwritten_with_nothing(self):
        with mock.patch("assistant.ask_qwen", return_value=extracted(category=None)):
            first = self.post({"message": "buy roses tomorrow, low"})
        conversation_id = first.json()["conversation_id"]

        # Model comes back with nulls, an empty description and a bad priority.
        junk = {
            "title": None,
            "description": "",
            "priority": "urgent",
            "category": None,
            "dueDate": None,
        }
        with mock.patch("assistant.ask_qwen", return_value=junk):
            self.post({"conversation_id": conversation_id, "message": "Shopping"})

        stored = Conversation.objects.get(pk=conversation_id).collected_fields
        self.assertEqual(stored["title"], "Buy roses")
        self.assertEqual(stored["priority"], "low")
        self.assertEqual(stored["category"], "Shopping")
        self.assertEqual(stored["description"], "")

    def test_past_due_date_asks_again_and_saves_no_task(self):
        with mock.patch(
            "assistant.ask_qwen", return_value=extracted(dueDate="1 January 2020")
        ):
            response = self.post({"message": "buy roses on 1 January 2020"})

        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["status"], "collecting")
        self.assertEqual(body["reply"], assistant.FALLBACK_QUESTIONS["dueDate"])
        self.assertNotIn("task", body)
        self.assertEqual(Task.objects.count(), 0)
        self.assertFalse(Conversation.objects.get().finished)

    def test_valid_change_is_still_applied(self):
        with mock.patch("assistant.ask_qwen", return_value=extracted(category=None)):
            first = self.post({"message": "buy roses tomorrow, low"})
        conversation_id = first.json()["conversation_id"]

        with mock.patch(
            "assistant.ask_qwen",
            return_value=extracted(title="Buy red roses", category="Shopping"),
        ):
            self.post({"conversation_id": conversation_id, "message": "Shopping"})

        stored = Conversation.objects.get(pk=conversation_id).collected_fields
        self.assertEqual(stored["title"], "Buy red roses")
