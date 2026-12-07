"""
Mini Trello - standalone AI task assistant (Day 2 deliverable).

A terminal assistant that holds a real conversation with Qwen through Ollama,
collects the five task fields, and only calls create_task() once the data is
valid. Qwen proposes; this file approves.

Loop, one turn at a time:
    user message -> append to history -> send full history to Qwen
    -> Qwen returns JSON {action, message, task, missing_fields}
    -> Python validates and normalizes it into collected_fields
    -> Python either asks the next question or calls create_task()

Run:
    .venv\\Scripts\\python.exe assistant.py

Requires Ollama running locally with the model pulled (ollama pull qwen3.5:2b).
"""
# assistant.py uses requests to call Ollama, which is a local HTTP server. It also uses dateparser
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

import dateparser
import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:2b")
TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0.2"))
DEBUG = os.getenv("DEBUG_AI") == "1"

REQUEST_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "300"))  # cold start is slow
MAX_ATTEMPTS = 2               # one retry when the model returns broken JSON
MAX_HISTORY_MESSAGES = 14      # context trimming, system prompt excluded
MAX_TURNS = 20                 # safety stop for a confused conversation

FIELDS = ("title", "description", "priority", "category", "dueDate")

# What to ask for, in order. Description comes last because it is skippable.
ASK_ORDER = ("title", "priority", "category", "dueDate", "description")

VALID_PRIORITIES = ("high", "medium", "low")

VALID_CATEGORIES = {
    "work": "Work",
    "shopping": "Shopping",
    "personal": "Personal",
    "health": "Health",
    "learning": "Learning",
}

SKIP_WORDS = {
    "skip",
    "none",
    "no",
    "nothing",
    "no description",
    "i don't want a description",
    "i do not want a description",
}

FALLBACK_QUESTIONS = {    "title": (
        "What would you like to name this task?\n"
        "Example: Complete CS Assignment"
    ),
    "description": (
        "Would you like to add any additional details?\n"
        "Example: Cover chapters 1 to 5.\n"
        "Type 'skip' if you have nothing to add."
    ),
    "priority": (
        "What priority should this task have?\n"
        "Choose: High, Medium, or Low."
    ),
    "category": (
        "Which category does this task belong to?\n"
        "Choose: Work, Shopping, Personal, Health, or Learning."
    ),
    "dueDate": (
        "When should this task be completed?\n"
        "Examples: tomorrow, next Monday, 28 November, or 15 December 2026."
    ),
}

# Words that prove a question is really about a given field.
FIELD_KEYWORDS = {
    "title": ("title", "name", "call this"),
    "description": ("description", "detail", "note"),
    "priority": ("priority",),
    "category": ("category",),
    "dueDate": ("due", "deadline", "when", "date"),
}

# ---------------------------------------------------------------------------
# The prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """
You are the task assistant inside Mini Trello.

You talk to the user, collect five task fields, and return JSON only.

FIELDS
1. title
2. description
3. priority
4. category
5. dueDate

GENERAL RULES
- Read the entire conversation, including assistant questions and user replies.
- Use the assistant's questions to understand the context of the user's answers.
- Combine information from different user messages.
- Extract only information explicitly provided by the user.
- Never invent missing information.
- If a field is missing, use null.
- Never change a field the user has already answered unless they correct it.

CONTEXTUAL ANSWER RULES
- Pay close attention to the assistant's most recent question.
- When the assistant asks for a specific field, interpret the user's next
  reply as the answer to that field.
- Do not ignore short answers.
- Do not require the user to repeat the field name.
- Examples:
  Assistant: What priority should this task have?
  User: High
  -> "priority": "high"

  Assistant: Which category does this task belong to?
  User: Learning
  -> "category": "Learning"

  Assistant: Would you like to add a description?
  User: White roses and red roses only
  -> "description": "White roses and red roses only"

  Assistant: When should this task be completed?
  User: Tomorrow
  -> "dueDate": "tomorrow"

- If the user answers a different field instead, put that information into the
  appropriate field.
- Never assume an answer the user has not given.

TITLE
- Every task description must produce a short, meaningful title.
- Never return null for title once the user has described a task.
- "I need to complete my computer science assignment"
  becomes "Complete Computer Science Assignment".
- If the user gives a title explicitly, preserve it.
- If the user changes the title later, use the newest one.

DESCRIPTION
- Only extract a description when the user explicitly provides additional
  details about the task.
- Never generate a description automatically.
- Never use the task title or the first task sentence as the description.
- If the user declines a description, return an empty string "".

PRIORITY
- Only high, medium, or low. Always lowercase.

CATEGORY
- Only Work, Shopping, Personal, Health, or Learning.

DUEDATE
- Copy the user's date expression exactly as written.
- Do not convert it into another date expression.
  "the day after tomorrow" stays "the day after tomorrow".
- If no due date is mentioned, use null.

OUTPUT FORMAT
Return one JSON object and nothing else: no markdown, no explanation, no code
fences.

{
  "title": null,
  "description": null,
  "priority": null,
  "category": null,
  "dueDate": null
}

- Fill only the fields the user has given in the conversation.
- Use null for anything you do not know.
- Do not ask questions and do not talk to the user. The application asks the
  questions; you only extract values.

EXAMPLES
Example 1 - the user gives several fields at once:
User: I need to finish my Django assignment by Monday. It's high priority.
Reply:
{"title": "Finish Django Assignment", "description": null, "priority": "high", "category": null, "dueDate": "Monday"}

Example 2 - a short answer to the application's question:
Assistant: Which category does this task belong to?
User: Learning
Reply:
{"title": "Finish Django Assignment", "description": null, "priority": "high", "category": "Learning", "dueDate": "Monday"}
""".strip()

# ---------------------------------------------------------------------------
# Talking to Ollama
# ---------------------------------------------------------------------------


class OllamaError(RuntimeError):
    """Anything that stops us from getting a usable answer from the model."""


LOGGER = logging.getLogger("mini_trello.ai")

if not LOGGER.handlers:
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False
    log_handler = logging.FileHandler(
        os.getenv("AI_LOG_FILE", str(Path(__file__).with_name("ai_calls.log"))),
        encoding="utf-8",
    )
    log_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    )
    LOGGER.addHandler(log_handler)


def call_ollama(messages):
    """Send the conversation to Ollama and return the raw message content."""
    payload = {
        "model": MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "format": "json",
        "options": {"temperature": TEMPERATURE},
    }

    if DEBUG:
        print("\n[debug] request:", json.dumps(payload, indent=2))

    started = time.monotonic()

    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/chat", json=payload, timeout=REQUEST_TIMEOUT
        )
    except requests.exceptions.ConnectionError:
        LOGGER.warning(
            "model=%s http_status=unreachable duration=%.2fs error=connection",
            MODEL,
            time.monotonic() - started,
        )
        raise OllamaError(
            f"Could not reach Ollama at {OLLAMA_URL}. "
            "Is it running? Start it with: ollama serve"
        )
    except requests.exceptions.Timeout:
        LOGGER.warning(
            "model=%s http_status=timeout duration=%.2fs timeout=%ss",
            MODEL,
            time.monotonic() - started,
            REQUEST_TIMEOUT,
        )
        raise OllamaError(
            "Ollama took too long to answer. Try a shorter message."
        )
    except requests.exceptions.RequestException as exc:
        LOGGER.warning(
            "model=%s http_status=error duration=%.2fs error=%s",
            MODEL,
            time.monotonic() - started,
            exc,
        )
        raise OllamaError(f"Request to Ollama failed: {exc}")

    duration = time.monotonic() - started

    if response.status_code == 404:
        LOGGER.warning(
            "model=%s http_status=404 duration=%.2fs error=missing_model",
            MODEL,
            duration,
        )
        raise OllamaError(
            f"Model '{MODEL}' is not installed. Run: ollama pull {MODEL}"
        )
    if response.status_code != 200:
        LOGGER.warning(
            "model=%s http_status=%s duration=%.2fs",
            MODEL,
            response.status_code,
            duration,
        )
        raise OllamaError(
            f"Ollama returned HTTP {response.status_code}: {response.text[:200]}"
        )

    try:
        data = response.json()
        content = data["message"]["content"]
    except (ValueError, KeyError, TypeError):
        LOGGER.warning(
            "model=%s http_status=200 duration=%.2fs error=unexpected_body",
            MODEL,
            duration,
        )
        raise OllamaError("Ollama sent a response in an unexpected format.")

    LOGGER.info(
        "model=%s http_status=200 duration=%.2fs prompt_tokens=%s eval_tokens=%s",
        MODEL,
        duration,
        data.get("prompt_eval_count"),
        data.get("eval_count"),
    )

    if DEBUG:
        print("\n[debug] raw content:", content)

    return content


def extract_first_object(text):
    """Return the first balanced {...} block in text, or None."""
    start = text.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False

    for index, char in enumerate(text[start:], start):
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]

    return None


def parse_json(content):
    """Parse the model's reply into a dict, tolerating fences and chatter."""
    if not isinstance(content, str):
        return None

    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()

    for candidate in (text, extract_first_object(text)):
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data

    return None


def request_messages(messages, collected_fields):
    """
    Build the payload sent to Qwen: system prompt, a state line, then history.

    The state line matters because history gets windowed, and because a small
    model forgets what it already collected. It is also what stops Qwen from
    re-asking a field the user already answered.
    """
    history = messages[1:]

    if len(history) > MAX_HISTORY_MESSAGES:
        history = history[-MAX_HISTORY_MESSAGES:]

        # Never start the kept history with an assistant message.
        while history and history[0]["role"] != "user":
            history.pop(0)

    state = {
        "role": "system",
        "content": (
            "Collected fields so far: "
            + json.dumps(collected_fields, ensure_ascii=False)
            + ". Ask only about fields that are still null."
        ),
    }
    return [messages[0], state] + history


def ask_qwen(messages, collected_fields):
    """Ask Qwen for the next JSON turn, retrying once on unusable output."""
    payload = request_messages(messages, collected_fields)

    for attempt in range(1, MAX_ATTEMPTS + 1):
        content = call_ollama(payload)
        data = parse_json(content)

        if data is not None:
            return data

        if attempt == MAX_ATTEMPTS:
            break

        if DEBUG:
            print(f"[debug] attempt {attempt} was not valid JSON, retrying")

        payload = payload + [
            {"role": "assistant", "content": content},
            {
                "role": "user",
                "content": (
                    "That reply was not valid JSON. Return only the JSON object "
                    "described in the instructions, with no other text."
                ),
            },
        ]

    raise OllamaError(
        "Qwen did not return usable JSON. Try rephrasing what you said."
    )

# ---------------------------------------------------------------------------
# Validation and normalization (Django is the authority, not the model)
# ---------------------------------------------------------------------------


def normalize_priority(value):
    if not isinstance(value, str):
        return None

    value = value.strip().lower()
    matches = [
        priority
        for priority in VALID_PRIORITIES
        if re.search(rf"\b{priority}\b", value)
    ]

    # Accept the answer only if exactly one priority was mentioned.
    if len(matches) == 1:
        return matches[0]

    return None


def normalize_category(value):
    if not isinstance(value, str):
        return None

    lowered = value.strip().lower()

    # Accept the answer only if exactly one category was mentioned.
    matches = [
        canonical
        for key, canonical in VALID_CATEGORIES.items()
        if re.search(rf"\b{key}\b", lowered)
    ]

    if len(matches) == 1:
        return matches[0]

    return None


def normalize_due_date(date_text):
    """Return (iso_date, problem). Exactly one of the two is None."""
    cleaned_text = date_text.lower().strip().rstrip(".")

    # Periods that do not identify a particular day.
    if cleaned_text in {"next week", "next month", "this week", "this month"}:
        return None, (
            "I need a specific day - for example 'tomorrow', "
            "'next Monday' or '15 December'."
        )

    today = datetime.now()

    if cleaned_text == "today":
        parsed_date = today
    elif cleaned_text == "tomorrow":
        parsed_date = today + timedelta(days=1)
    elif cleaned_text in {"the day after tomorrow", "day after tomorrow"}:
        parsed_date = today + timedelta(days=2)
    else:
        weekdays = {
            "monday": 0,
            "tuesday": 1,
            "wednesday": 2,
            "thursday": 3,
            "friday": 4,
            "saturday": 5,
            "sunday": 6,
        }

        weekday_match = re.fullmatch(
            r"(?:next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
            cleaned_text,
        )

        if weekday_match:
            target_weekday = weekdays[weekday_match.group(1)]
            days_ahead = (target_weekday - today.weekday()) % 7

            # If today is the requested weekday, use its next occurrence.
            if days_ahead == 0:
                days_ahead = 7

            parsed_date = today + timedelta(days=days_ahead)
        else:
            parsed_date = dateparser.parse(
                date_text,
                settings={
                    "RELATIVE_BASE": today,
                    "PREFER_DATES_FROM": "future",
                    "DATE_ORDER": "DMY",
                },
            )

    if parsed_date is None:
        return None, (
            "I couldn't read that date - try 'tomorrow', "
            "'next Friday' or '15 December'."
        )

    return parsed_date.strftime("%Y-%m-%d"), None


def apply_extraction(collected_fields, data):
    """
    Merge whatever Qwen extracted into collected_fields.

    Returns a list of problems worth telling the user about (for example an
    ambiguous due date). Never overwrites a known value with None.
    """
    problems = []

    task = data.get("task")
    if not isinstance(task, dict):
        # Tolerate a flat reply: {"title": ..., "priority": ...}
        task = {field: data.get(field) for field in FIELDS}

    for field in FIELDS:
        value = task.get(field)

        if field == "title":
            if isinstance(value, str) and value.strip():
                collected_fields[field] = value.strip()

        elif field == "description":
            if isinstance(value, str):
                if value.strip():
                    collected_fields[field] = value.strip()
                elif value == "" and collected_fields.get(field) is None:
                    # The model reports a declined description as "".
                    collected_fields[field] = ""

        elif field == "priority":
            normalized = normalize_priority(value)
            if normalized:
                collected_fields[field] = normalized

        elif field == "category":
            normalized = normalize_category(value)
            if normalized:
                collected_fields[field] = normalized

        elif field == "dueDate":
            if value is None:
                continue
            parsed, problem = normalize_due_date(str(value))
            if parsed:
                collected_fields[field] = parsed
            elif problem:
                problems.append(problem)

    return problems


def missing_fields(collected_fields):
    return [field for field in FIELDS if collected_fields.get(field) is None]


def next_missing_field(collected_fields):
    for field in ASK_ORDER:
        if collected_fields.get(field) is None:
            return field
    return None


LEAD_INS = (
    "i need to ",
    "i need ",
    "i want to ",
    "i want ",
    "i have to ",
    "i must ",
    "i should ",
    "please ",
    "can you ",
    "could you ",
    "remind me to ",
    "add a task to ",
    "add a task for ",
    "create a task to ",
    "create a task for ",
)

CLAUSE_BREAKS = (
    " by ",
    " on ",
    " before ",
    " due ",
    " because ",
    " so that ",
    " - ",
    " - ",
    ",",
)


def derive_title(text):
    """
    Build a title from the user's own words.

    Fallback for when the small model extracts priority and date but forgets
    the title, which leaves the conversation stuck on "what should I call it".
    """
    title = " ".join(text.split())
    lowered = title.lower()

    for lead in LEAD_INS:
        if lowered.startswith(lead):
            title = title[len(lead):]
            lowered = title.lower()
            break

    for marker in CLAUSE_BREAKS:
        index = lowered.find(marker)
        if index != -1:
            title = title[:index]
            lowered = title.lower()

    title = title.strip(" .,!?:;-")

    if len(title.split()) < 2:
        return None

    return (title[0].upper() + title[1:])[:100]


def apply_direct_answer(collected_fields, field, text):
    """
    If the model ignored the answer to the question it just asked, take the
    answer straight from the user's words. Only fills fields still empty.
    """
    if not field or collected_fields.get(field) is not None:
        return

    text = text.strip()
    if not text:
        return

    lowered = text.lower()

    if field == "description":
        collected_fields["description"] = "" if lowered in SKIP_WORDS else text

    elif field == "priority":
        normalized = normalize_priority(text)
        if normalized:
            collected_fields["priority"] = normalized

    elif field == "category":
        normalized = normalize_category(text)
        if normalized:
            collected_fields["category"] = normalized

    elif field == "dueDate":
        parsed, _ = normalize_due_date(text)
        if parsed:
            collected_fields["dueDate"] = parsed

    elif field == "title":
        if lowered in SKIP_WORDS:
            return
        cleaned = re.sub(r"^(call it|name it|title:)\s*", "", text, flags=re.I)
        cleaned = cleaned.strip(" .")
        if cleaned:
            collected_fields["title"] = cleaned[:100]


def create_task(task_data):
    """
    The only place that may save a task. Returns (task, errors).

    Nothing reaches the database unless every check passes. In Day 3 this is
    where TaskSerializer.save() will be called - the checks stay the same.
    """
    errors = []

    title = (task_data.get("title") or "").strip()
    if not title:
        errors.append("A task needs a title.")
    elif len(title) > 100:
        errors.append("The title must be 100 characters or fewer.")

    if task_data.get("priority") not in VALID_PRIORITIES:
        errors.append("Priority must be high, medium, or low.")

    if task_data.get("category") not in VALID_CATEGORIES.values():
        errors.append(
            "Category must be Work, Shopping, Personal, Health, or Learning."
        )

    due_date = task_data.get("dueDate")
    if not due_date:
        errors.append("A due date is required.")
    else:
        try:
            parsed_due_date = datetime.strptime(due_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            errors.append("The due date must be a real YYYY-MM-DD date.")
        else:
            if parsed_due_date < datetime.now().date():
                errors.append("The due date cannot be in the past.")

    if errors:
        return None, errors

    task = {
        "title": title,
        # Matches the Django Task model field names, ready for Day 3.
        "description": task_data.get("description") or "",
        "priority": task_data["priority"],
        "category": task_data["category"],
        "due_date": due_date,
    }

    return task, []

# ---------------------------------------------------------------------------
# Conversation loop
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# One conversation turn, shared by the terminal app and the Django service
# ---------------------------------------------------------------------------


def empty_collected_fields():
    return {field: None for field in FIELDS}


def pending_field_from_messages(messages, collected_fields):
    """Work out which field the assistant last asked about."""
    for message in reversed(messages):
        if message["role"] != "assistant":
            continue

        lowered = message["content"].lower()

        for field in ASK_ORDER:
            if collected_fields.get(field) is not None:
                continue
            if any(keyword in lowered for keyword in FIELD_KEYWORDS[field]):
                return field

        return None

    return None


def process_turn(collected_fields, messages, user_message):
    """
    Run one assistant turn without printing anything.

    messages is the full history and is mutated: the user message and the
    assistant reply are appended. Raises OllamaError when the model is
    unusable. Returns {"reply": str, "problems": [str], "complete": bool}.
    """
    pending_field = pending_field_from_messages(messages, collected_fields)
    first_turn = not any(message["role"] == "user" for message in messages)

    # A skipped description is deterministic, no model call needed.
    if pending_field == "description" and user_message.lower() in SKIP_WORDS:
        collected_fields["description"] = ""
        messages.append({"role": "user", "content": user_message})
        reply = "No description then."
        messages.append({"role": "assistant", "content": reply})
        return {
            "reply": reply,
            "problems": [],
            "complete": not missing_fields(collected_fields),
        }

    messages.append({"role": "user", "content": user_message})

    data = ask_qwen(messages, collected_fields)

    problems = apply_extraction(collected_fields, data)

    # Safety nets for the small model: never let a field we just asked about
    # stay empty, and never stall waiting for a title.
    if pending_field:
        apply_direct_answer(collected_fields, pending_field, user_message)

    if first_turn and collected_fields["title"] is None:
        # Only invent a title when the model showed it understood a task;
        # an unrelated question must not become a task title.
        understood_task = any(
            collected_fields[field] is not None
            for field in ("priority", "category", "dueDate", "description")
        )
        derived = derive_title(user_message) if understood_task else None
        if derived:
            collected_fields["title"] = derived
            if DEBUG:
                print(f"[debug] derived title: {derived}")

    missing = missing_fields(collected_fields)

    # The application picks the question, never the model, so the reply always
    # matches the stored state.
    if not missing:
        reply = "All set - I have everything I need."
        messages.append({"role": "assistant", "content": reply})
        return {"reply": reply, "problems": problems, "complete": True}

    field = next_missing_field(collected_fields)
    question = FALLBACK_QUESTIONS[field]
    messages.append({"role": "assistant", "content": question})

    return {"reply": question, "problems": problems, "complete": False}


def main():
    collected_fields = empty_collected_fields()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    turns = 0

    print("Assistant: Welcome to Mini Trello!")
    print("What task would you like to create?")
    print("Describe your task and include as many details as possible.")
    print("\nExample:")
    print(
        "I need to complete my computer science assignment "
        "by Friday. It is high priority and belongs to Learning."
    )
    print("\nType 'quit' at any time to stop.")

    while turns < MAX_TURNS:
        try:
            user_message = input("\nYou: ").strip()
        except EOFError:
            print("\nAssistant: Input closed. Nothing was created.")
            return

        if not user_message:
            print("Assistant: Please describe a task.")
            continue

        if user_message.lower() in {"quit", "exit"}:
            print("Assistant: Bye. Nothing was created.")
            return

        print("Assistant is thinking...", end="\r", flush=True)
        try:
            result = process_turn(collected_fields, messages, user_message)
        except OllamaError as exc:
            print(" " * 32, end="\r", flush=True)
            print(f"\nAssistant: Sorry - {exc}")
            continue
        print(" " * 32, end="\r", flush=True)

        turns += 1

        for problem in result["problems"]:
            print(f"\nAssistant: {problem}")

        if not result["complete"]:
            print(f"\nAssistant: {result['reply']}")
            continue

        task, errors = create_task(collected_fields)

        if not errors:
            print(f"\nAssistant: {result['reply']}")
            print("\nFINAL TASK INFORMATION")
            print(json.dumps(task, indent=4))
            return

        for error in errors:
            print(f"\nAssistant: {error}")

        # Reject a bad due date so the user is asked for a new one.
        if any("due date" in error.lower() for error in errors):
            collected_fields["dueDate"] = None

        field = next_missing_field(collected_fields)
        question = FALLBACK_QUESTIONS[field]
        print(f"\nAssistant: {question}")
        messages.append({"role": "assistant", "content": question})

    print("\nAssistant: We seem to be going in circles. Let's start a new task.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAssistant: Cancelled. Nothing was created.")
