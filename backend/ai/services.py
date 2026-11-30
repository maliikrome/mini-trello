"""Conversation logic for the AI assistant.

The model call, validation and field collection all come from the Day 2
standalone assistant module, so nothing is duplicated here.
"""

import assistant

from .models import Conversation, Message

MAX_MESSAGE_LENGTH = 500

STATUS_COLLECTING = "collecting"
STATUS_COMPLETE = "complete"


class ConversationNotFound(Exception):
    """The requested conversation id does not exist."""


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


def chat(conversation_id=None, message=""):
    """Run one turn, persist it, and return the API payload."""
    conversation = get_or_create_conversation(conversation_id)

    collected_fields = dict(conversation.collected_fields or {})
    for field in assistant.FIELDS:
        collected_fields.setdefault(field, None)

    messages = _load_history(conversation)
    saved_messages = len(messages)

    try:
        result = assistant.process_turn(collected_fields, messages, message)
    except assistant.OllamaError as exc:
        raise AssistantUnavailable(str(exc)) from exc

    Message.objects.bulk_create(
        Message(
            conversation=conversation,
            role=item["role"],
            content=item["content"],
        )
        for item in messages[saved_messages:]
    )

    conversation.collected_fields = collected_fields
    conversation.save(update_fields=["collected_fields"])

    return {
        "conversation_id": conversation.pk,
        "reply": result["reply"],
        "status": STATUS_COMPLETE if result["complete"] else STATUS_COLLECTING,
    }
