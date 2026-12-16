"""Route a task question to SQL or RAG and log the answer."""

import time

from django.conf import settings

from . import sql_service
from .models import RagQuery
from .question_router import classify_question
from .rag_service import run_rag
from .services import PromptInjection, is_prompt_injection


def _format_tasks(tasks):
    if not tasks:
        return None

    answer_lines = ["Here are the matching tasks:"]
    for task in tasks:
        answer_lines.append(
            f"- {task['title']} "
            f"(Priority: {task['priority']}, "
            f"Status: {task['status']})"
        )
    return "\n".join(answer_lines)


def _sources_from_tasks(tasks):
    return [
        {
            "type": "task",
            "id": task["id"],
            "title": task["title"],
        }
        for task in tasks
    ]


def _task_word(count):
    return "task" if count == 1 else "tasks"


def _answer_with_sql(route, question, started):
    operation = route["operation"]
    value = route.get("value")
    tasks = None

    if operation == "count_by_status":
        count = sql_service.count_tasks_by_status(value)
        answer = (
            f"You have {count} {_task_word(count)} "
            f"with status '{value}'."
        )
        tasks = []
    elif operation == "count_excluding_status":
        count = sql_service.count_tasks_excluding_status(value)
        answer = (
            f"You have {count} {_task_word(count)} "
            f"not in status '{value}'."
        )
        tasks = []
    elif operation == "count_by_priority":
        count = sql_service.count_tasks_by_priority(value)
        answer = (
            f"You have {count} {_task_word(count)} "
            f"with priority '{value}'."
        )
        tasks = []
    elif operation == "list_by_status":
        tasks = sql_service.get_tasks_by_status(value)
    elif operation == "list_excluding_status":
        tasks = sql_service.get_tasks_excluding_status(value)
    elif operation == "list_by_priority":
        tasks = sql_service.get_tasks_by_priority(value)
    elif operation == "list_all":
        tasks = sql_service.get_all_tasks()
    else:
        return None

    if tasks is not None and operation not in (
        "count_by_status",
        "count_excluding_status",
        "count_by_priority",
    ):
        answer = _format_tasks(tasks)
        if answer is None:
            answer = "No tasks found matching your question."
    elif tasks is None:
        return None

    latency_ms = int((time.perf_counter() - started) * 1000)
    sources = _sources_from_tasks(tasks or [])
    retrieved = [
        {
            "source_type": "task",
            "source_id": task["id"],
            "title": task["title"],
        }
        for task in (tasks or [])
    ]

    RagQuery.objects.create(
        mode="sql",
        question=question,
        answer=answer,
        retrieved=retrieved,
        latency_ms=latency_ms,
        retrieval_ms=latency_ms,
        generation_ms=0,
    )

    return {
        "answer": answer,
        "mode": "sql",
        "route": "sql",
        "sources": sources,
        "latency_ms": latency_ms, #total time taken to answer the question in milliseconds
        "retrieval_ms": latency_ms,  #time taken to fetch and rank chunks
        "generation_ms": 0, # time taken by llm to generate an answer
    }


def answer_task_question(question, rag_mode=None):
    """Answer a question and return answer text plus diagnostic metadata."""
    if is_prompt_injection(question):
        raise PromptInjection("That question can't be processed.")

    started = time.perf_counter() # start a high resolution timer to measure latency

    route = classify_question(question)

    if route["source"] == "sql":
        result = _answer_with_sql(route, question, started)
        if result is not None:
            return result

    mode = rag_mode or getattr(settings, "RAG_MODE", "hybrid")
    return run_rag(question, mode=mode)
