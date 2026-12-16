"""Safe entry points for indexing used by signals and management commands."""

import logging

from .models import Chunk
from .rag_service import index_task

LOGGER = logging.getLogger("mini_trello.ai")


def delete_task_chunks(task_id):
    """Remove all chunks that belong to a deleted task."""
    try:
        Chunk.objects.filter(
            source_type="task",
            source_id=task_id,
        ).delete()
    except Exception:
        LOGGER.exception("RAG chunk cleanup failed task=%s", task_id)


def reindex_task_by_id(task_id):
    """Reindex a task after a database change without breaking the request.

    Indexing depends on Ollama. If embedding is unavailable, the original
    task/comment write must still succeed, so failures are logged instead
    of raised.
    """
    from api.models import Task

    try:
        task = Task.objects.get(pk=task_id)
    except Task.DoesNotExist:
        delete_task_chunks(task_id)
        return

    try:
        index_task(task)
    except Exception:
        LOGGER.exception("RAG indexing failed task=%s", task_id)
