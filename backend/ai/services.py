"""Conversation logic for the AI assistant.

The model call, validation and field collection all come from the Day 2
standalone assistant module, so nothing is duplicated here. Tasks are saved
through the existing TaskSerializer.
"""

import logging
import re
import time

import assistant
from api.serializers import TaskSerializer

from .models import Conversation, Message

MAX_MESSAGE_LENGTH = 500

# Reuses the handler configured by the assistant module, so model calls and
# chat turns land in the same file.
LOGGER = logging.getLogger("mini_trello.ai")

STATUS_COLLECTING = "collecting"
STATUS_CREATED = "created"

# Cheap guard against the obvious prompt-injection attempts.
INJECTION_PATTERNS = (
    r"ignore (all |any )?(your |the )?(previous |prior |above )?(instructions|rules|prompt)",
    r"disregard (all |any )?(your |the )?(previous |prior |above )?(instructions|rules|prompt)",
    r"forget (all |any )?(your |the )?(previous |prior |above )?(instructions|rules|prompt)",
    r"reveal (your |the )?(system prompt|instructions)",
    r"you are now",
    r"developer mode",
    r"jailbreak",
)


def is_prompt_injection(message):
    lowered = message.lower()
    return any(re.search(pattern, lowered) for pattern in INJECTION_PATTERNS)


class PromptInjection(Exception):
    """The message looks like an attempt to override the instructions."""


class ConversationNotFound(Exception):
    """The requested conversation id does not exist."""


class ConversationFinished(Exception):
    """The conversation already produced a task."""


class AssistantUnavailable(Exception):
    """Ollama is down, timed out, or the model is not installed."""


def _load_history(conversation):
    """Rebuild the messages list the assistant expects from the database."""
    messages = [{"role": "system", "content": assistant.SYSTEM_PROMPT}]
    messages.extend(
        {"role": message.role, "content": message.content}
        for message in conversation.messages.all()
    )
    return messages


def get_or_create_conversation(conversation_id=None):
    if conversation_id is None:
        return Conversation.objects.create(
            collected_fields=assistant.empty_collected_fields()
        )

    try:
        return Conversation.objects.get(pk=conversation_id)
    except Conversation.DoesNotExist:
        raise ConversationNotFound(
            f"Conversation {conversation_id} does not exist."
        )


def _create_task(collected_fields):
    """Validate the collected fields and save them through TaskSerializer."""
    task_data, errors = assistant.create_task(collected_fields)

    if errors:
        return None, errors

    serializer = TaskSerializer(data=task_data)
    serializer.is_valid(raise_exception=True)
    return serializer.save(), []


def chat(conversation_id=None, message=""):
    """Run one turn, persist it, and return the API payload."""
    if is_prompt_injection(message):
        LOGGER.warning("chat rejected reason=prompt_injection")
        raise PromptInjection("That message can't be processed.")

    started = time.monotonic()
    conversation = get_or_create_conversation(conversation_id)

    if conversation.finished:
        raise ConversationFinished(
            f"Conversation {conversation.pk} is finished."
        )

    collected_fields = dict(conversation.collected_fields or {})
    for field in assistant.FIELDS:
        collected_fields.setdefault(field, None)

    messages = _load_history(conversation)
    saved_messages = len(messages)

    try:
        result = assistant.process_turn(collected_fields, messages, message)
    except assistant.OllamaError as exc:
        raise AssistantUnavailable(str(exc)) from exc

    task = None

    if result["complete"]:
        task, errors = _create_task(collected_fields)

        if errors:
            # A rejected value (for example a past due date) is cleared so the
            # user is asked for it again instead of seeing "all set".
            if any("due date" in error.lower() for error in errors):
                collected_fields["dueDate"] = None

            field = assistant.next_missing_field(collected_fields)
            result = {
                "reply": assistant.FALLBACK_QUESTIONS[field],
                "problems": result["problems"] + errors,
                "complete": False,
            }

            # Replace the "all set" line process_turn stored with the question.
            messages[-1] = {"role": "assistant", "content": result["reply"]}
        else:
            conversation.finished = True

    Message.objects.bulk_create(
        Message(
            conversation=conversation,
            role=item["role"],
            content=item["content"],
        )
        for item in messages[saved_messages:]
    )

    conversation.collected_fields = collected_fields
    conversation.save(update_fields=["collected_fields", "finished"])

    payload = {
        "conversation_id": conversation.pk,
        "reply": result["reply"],
        "status": STATUS_CREATED if task else STATUS_COLLECTING,
    }

    if task:
        payload["task"] = TaskSerializer(task).data

    LOGGER.info(
        "chat conversation=%s status=%s duration=%.2fs task=%s",
        conversation.pk,
        payload["status"],
        time.monotonic() - started,
        task.pk if task else None,
    )

    return payload
