"""End-to-end tests for POST /api/ai/chat/ with Ollama mocked out."""

import pytest
from rest_framework.test import APIClient

import assistant
from ai.models import Conversation
from api.models import Task

URL = "/api/ai/chat/"


def fields(**overrides):
    """What the model would extract when the user gave everything."""
    data = {
        "title": "Buy roses",
        "description": "",
        "priority": "low",
        "category": "Shopping",
        "dueDate": "tomorrow",
    }
    data.update(overrides)
    return data


@pytest.fixture
def client(db):
    return APIClient()


@pytest.fixture
def model(monkeypatch):
    """Queue of fake model replies, one per turn."""

    def use(*replies):
        queue = list(replies)

        def fake_ask_qwen(messages, collected_fields):
            if not queue:
                raise AssertionError("the model was called more times than expected")
            return queue.pop(0)

        monkeypatch.setattr(assistant, "ask_qwen", fake_ask_qwen)

    return use


def post(client, payload):
    return client.post(URL, payload, format="json")


def test_all_fields_in_one_message_creates_task_without_questions(client, model):
    model(fields())

    response = post(client, {"message": "buy roses tomorrow, low, shopping"})
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "created"
    assert body["reply"] == "All set - I have everything I need."
    assert body["task"]["title"] == "Buy roses"
    assert Task.objects.count() == 1
    assert Conversation.objects.get().finished is True


def test_missing_priority_asks_for_priority(client, model):
    model(fields(priority=None))

    body = post(client, {"message": "buy roses tomorrow"}).json()

    assert body["status"] == "collecting"
    assert body["reply"] == assistant.FALLBACK_QUESTIONS["priority"]
    assert "task" not in body
    assert Task.objects.count() == 0


def test_user_changes_title(client, model):
    model(fields(category=None))
    conversation_id = post(client, {"message": "buy roses tomorrow"}).json()[
        "conversation_id"
    ]

    model(fields(title="Buy red roses"))
    body = post(
        client, {"conversation_id": conversation_id, "message": "Shopping"}
    ).json()

    assert body["status"] == "created"
    assert Task.objects.get().title == "Buy red roses"


def test_invalid_priority_asks_again(client, model):
    model(fields(priority="urgent"))

    body = post(client, {"message": "buy roses tomorrow, urgent"}).json()

    assert body["status"] == "collecting"
    assert body["reply"] == assistant.FALLBACK_QUESTIONS["priority"]
    assert Task.objects.count() == 0
    assert Conversation.objects.get().collected_fields["priority"] is None


def test_past_due_date_is_rejected(client, model):
    model(fields(dueDate="1 January 2020"))

    body = post(client, {"message": "buy roses on 1 January 2020"}).json()

    assert body["status"] == "collecting"
    assert body["reply"] == assistant.FALLBACK_QUESTIONS["dueDate"]
    assert "task" not in body
    assert Task.objects.count() == 0
    assert Conversation.objects.get().finished is False


def test_unrelated_question_creates_no_task(client, model):
    model(fields(title=None, description=None, priority=None, category=None, dueDate=None))

    body = post(client, {"message": "what is the weather today?"}).json()

    assert body["status"] == "collecting"
    assert body["reply"] == assistant.FALLBACK_QUESTIONS["title"]
    assert Task.objects.count() == 0


def test_409_after_conversation_created(client, model):
    model(fields())
    first = post(client, {"message": "buy roses tomorrow, low, shopping"}).json()

    response = post(
        client,
        {"conversation_id": first["conversation_id"], "message": "add another one"},
    )

    assert response.status_code == 409
    assert "start a new one" in response.json()["detail"].lower()
    assert Task.objects.count() == 1


def test_503_when_ollama_is_down(client, monkeypatch):
    def ollama_is_down(messages, collected_fields):
        raise assistant.OllamaError("connection refused")

    monkeypatch.setattr(assistant, "ask_qwen", ollama_is_down)

    response = post(client, {"message": "buy roses tomorrow"})

    assert response.status_code == 503
    assert Task.objects.count() == 0
