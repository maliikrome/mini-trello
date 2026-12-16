"""Rule-based router: structured questions go to SQL, semantic ones to RAG."""

import re

SEMANTIC_KEYWORDS = (
    "related to",
    "about",
    "mention",
    "contains",
    "involves",
    "involving",
    "explain",
    "describe",
)

STATUSES = {
    "done": ["done", "completed", "finished"],
    "in_progress": ["in progress", "ongoing"],
    "todo": ["to do", "todo", "not started"],
}

PRIORITIES = ["high", "medium", "low"]


def _contains_word(question, word):
    return re.search(rf"\b{re.escape(word)}\b", question) is not None


def _is_negated(question, keyword):
    """Check whether a status keyword is negated in the question.

    Examples: "not done", "aren't completed", "never finished".
    "unfinished" and "incomplete" are treated as negated done questions too.
    """
    if keyword in ("done", "completed", "finished"):
        if _contains_word(question, "unfinished") or _contains_word(
            question, "incomplete"
        ):
            return True

    match = re.search(rf"\b{re.escape(keyword)}\b", question)
    if not match:
        return False

    prefix = question[max(0, match.start() - 25):match.start()]
    return re.search(
        r"\b(not|never|no|isn't|aren't|wasn't|weren't|haven't|hasn't)\b",
        prefix,
    ) is not None


def classify_question(question):
    """Return a route describing how a question should be answered."""
    question = question.lower().strip()

    # Semantic questions should go to RAG.
    if any(keyword in question for keyword in SEMANTIC_KEYWORDS):
        return {"source": "rag"}

    is_count = re.search(
        r"\b(how many|count|number of)\b", question
    ) is not None

    # Check for a status question.
    for status, keywords in STATUSES.items():
        for keyword in keywords:
            matched = _contains_word(question, keyword)

            # "unfinished" / "incomplete" contain "finished" without being a
            # standalone word, so treat them as negated done questions.
            if (
                keyword == "finished"
                and status == "done"
                and (
                    _contains_word(question, "unfinished")
                    or _contains_word(question, "incomplete")
                )
            ):
                matched = True

            if not matched:
                continue

            negated = _is_negated(question, keyword)

            if negated and is_count:
                return {
                    "source": "sql",
                    "operation": "count_excluding_status",
                    "value": status,
                }
            if negated:
                return {
                    "source": "sql",
                    "operation": "list_excluding_status",
                    "value": status,
                }
            if is_count:
                return {
                    "source": "sql",
                    "operation": "count_by_status",
                    "value": status,
                }
            return {
                "source": "sql",
                "operation": "list_by_status",
                "value": status,
            }

    # Check for a priority question.
    for priority in PRIORITIES:
        if not _contains_word(question, priority):
            continue

        if is_count:
            return {
                "source": "sql",
                "operation": "count_by_priority",
                "value": priority,
            }
        return {
            "source": "sql",
            "operation": "list_by_priority",
            "value": priority,
        }

    # "Show me all tasks", "List every task", ...
    if re.search(r"\b(all|every)\s+(my\s+|the\s+)?tasks?\b", question):
        return {"source": "sql", "operation": "list_all"}

    # If no supported SQL pattern matches, use RAG.
    return {"source": "rag"}
