
import requests
import json
import dateparser
from datetime import datetime, timedelta
import re


print("Starting Mini Trello Assistant...")



# 1. INSTRUCTIONS FOR QWEN
system_prompt = """
You are an information extraction assistant for Mini Trello.

Extract these five fields from the user's messages:
1. title
2. description
3. priority
4. category
5. dueDate


GENERAL RULES:
- Read the entire conversation, including assistant questions and user replies.
- Use assistant questions to understand the context of the user's answers.
- Combine information from different user messages.
- Extract only information explicitly provided by the user.
- Never invent missing information.
- If a field is missing, use null.
- A short answer such as "High", "Medium", or "Low" must be interpreted using the context of the assistant's previous question.
- If the assistant asks for priority and the user replies "High", extract priority as "high".
- If the assistant asks for category and the user replies "Learning", extract category as "Learning".
- Do not treat assistant-provided examples or suggestions as information supplied by the user.
- Return only valid JSON.
- Do not include explanations.

CONTEXTUAL ANSWER RULES:

- Pay close attention to the assistant's most recent question.
- When the assistant asks the user for a specific field, interpret the user's next reply as an answer to that field.
- Extract that reply into the field the assistant asked about.
- Do not ignore short answers.
- Do not require the user to repeat the field name.
- For example:

  Assistant: What priority should this task have?
  User: High 
  Extract: "priority": "high"

  Assistant: Which category does this task belong to?
  User: Learning
  Extract: "category": "Learning"

  Assistant: Would you like to add a description?
  User: White roses and red roses only
  Extract: "description": "White roses and red roses only"

  Assistant: When should this task be completed?
  User: Tomorrow
  Extract: "dueDate": "tomorrow"

- If the user provides information for a different field instead, extract that information into the appropriate field.
- Never assume an answer if the user has not provided one.


TITLE:
- Every message describing a task must produce a title.
- Generate a short, meaningful title from the task.
- Never return null for title if the user has described a task.
- Example: "I need to complete my computer science assignment"
  becomes "Complete Computer Science Assignment".
- If the user explicitly provides a title, preserve it.

DESCRIPTION:
- Only extract a description if the user explicitly provides
  additional details about the task.
- Never generate a description automatically.
- Never use the task title or initial task sentence as
  the description.
- If no additional details are provided, return null.
- If the user says they do not want a description, return null.

PRIORITY:
- Only use high, medium, or low.
- Always use lowercase.

CATEGORY:
- Only use Work, Shopping, Personal, Health, or Learning.

DUEDATE:
- Extract the date expression exactly as the user wrote it.
- Do not convert it into another date expression.
- For example, if the user says "the day after tomorrow",
  return "the day after tomorrow", not "tomorrow".
- If no due date is mentioned, use null.

Return this exact JSON structure:

{
    "title": null,
    "description": null,
    "priority": null,
    "category": null,
    "dueDate": null
}
IMPORTANT EXTRACTION RULES:

1. Only extract information explicitly provided by the user.

2. Never guess or assume a task's priority or category.

3. Do not infer category from the activity itself.

4. For example:
   - "I need to garden my plants" does NOT tell you the category.
   - Return category as null.

5. If the user does not explicitly mention a field,
   return null for that field.

6. A field should only be considered complete
   when the user has explicitly provided its value.
"""

# 2. SEND REQUEST TO QWEN
def extract_task_fields(messages):

    response = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": "qwen3.5:2b",
            "messages": messages,
            "stream": False,
            "think": False,
            "format": "json",
            "options": {
                "temperature": 0.2
            }
        },
        timeout=120
    )

    response.raise_for_status()

    data = response.json()

    qwen_data = json.loads(data["message"]["content"])

    return qwen_data



# 3. DATE NORMALIZATION
def normalize_due_date(date_text):

    cleaned_text = date_text.lower().strip().rstrip(".")

    # Periods that do not identify a particular day
    ambiguous_phrases = [
        "next week",
        "next month",
        "this week",
        "this month"
    ]

    if cleaned_text in ambiguous_phrases:
        return "NEEDS_CLARIFICATION"

    today = datetime.now()

    # Handle common relative dates
    if cleaned_text == "today":

        parsed_date = today

    elif cleaned_text == "tomorrow":

        parsed_date = today + timedelta(days=1)

    elif cleaned_text in [
        "the day after tomorrow",
        "day after tomorrow"
    ]:

        parsed_date = today + timedelta(days=2)

    else:

        # Handle weekdays explicitly
        weekdays = {
            "monday": 0,
            "tuesday": 1,
            "wednesday": 2,
            "thursday": 3,
            "friday": 4,
            "saturday": 5,
            "sunday": 6
        }

        weekday_match = re.fullmatch(
            r"(?:next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
            cleaned_text
        )

        if weekday_match:

            weekday_name = weekday_match.group(1)

            target_weekday = weekdays[weekday_name]

            days_ahead = (
                target_weekday - today.weekday()
            ) % 7

            # If today is the requested weekday,
            # use its next occurrence.
            if days_ahead == 0:
                days_ahead = 7

            parsed_date = today + timedelta(days=days_ahead)

        else:

            parsed_date = dateparser.parse(
                date_text,
                settings={
                    "RELATIVE_BASE": today,
                    "PREFER_DATES_FROM": "future",
                    "DATE_ORDER": "DMY"
                }
            )

    if parsed_date is None:
        return None

    return parsed_date.strftime("%Y-%m-%d")

# 4. VALIDATE PRIORITY
def normalize_priority(value):
    if not isinstance(value, str):
        return None

    value = value.strip().lower()

    valid_priorities = ["high", "medium", "low"]

    # Find priority words in the user's answer
    matches = [
        priority
        for priority in valid_priorities
        if re.search(rf"\b{priority}\b", value)
    ]

    # Accept the answer only if exactly one priority was mentioned
    if len(matches) == 1:
        return matches[0]

    return None
# 5. VALIDATE CATEGORY
def normalize_category(value):

    if not isinstance(value, str):
        return None

    valid_categories = {
        "work": "Work",
        "shopping": "Shopping",
        "personal": "Personal",
        "health": "Health",
        "learning": "Learning"
    }

    return valid_categories.get(value.strip().lower())



# 6. STORE TASK INFORMATION


collected_fields = {
    "title": None,
    "description": None,
    "priority": None,
    "category": None,
    "dueDate": None
}

# 7. UPDATE COLLECTED INFORMATION
def update_collected_fields(qwen_data):

    for field, value in qwen_data.items():

        # Ignore missing or empty values
        if value is None :
            continue

        if field == "priority":

            normalized = normalize_priority(value)

            if normalized:
                collected_fields[field] = normalized

        elif field == "category":

            normalized = normalize_category(value)

            if normalized:
                collected_fields[field] = normalized

        elif field == "dueDate":

            normalized = normalize_due_date(value)

            if normalized == "NEEDS_CLARIFICATION":
                print(
                    "\nAssistant: Please provide a specific day "
                    "or date instead."
                )

            elif normalized is not None:
                collected_fields[field] = normalized

        elif field == "title":

            if isinstance(value, str) and value.strip():
                collected_fields[field] = value.strip()

        elif field == "description":

            if isinstance(value, str) and value.strip():
                collected_fields[field] = value.strip()



# 8. STORE CONVERSATION
messages = [
    {
        "role": "system",
        "content": system_prompt
    }
]

# 9. WELCOME USER
print("\nAssistant: Welcome to Mini Trello!")
print("What task would you like to create?")
print("Describe your task and include as many details as possible.")
print("\nExample:")
print(
    "I need to complete my computer science assignment "
    "by Friday. It is high priority and belongs to Learning."
)

user_message = input("\nYou: ").strip()

if not user_message:
    print("Assistant: Please describe a task.")
    raise SystemExit

messages.append({
    "role": "user",
    "content": user_message
})

# 10. INITIAL EXTRACTION
print("\nAssistant: Let me understand your task...")
qwen_data = extract_task_fields(messages)
print("\nInitial Qwen extraction:", qwen_data)

# Check whether Qwen identified the task information
if qwen_data.get("title") is None:
    print("Qwen did not identify the task title.")

if qwen_data.get("description") is None:
    print("No additional description was identified.")

# Save information extracted by Qwen
update_collected_fields(qwen_data)

print("\nInformation collected so far:", collected_fields)

# 11. QUESTIONS FOR MISSING INFORMATION
questions = {

    "title":
        "What would you like to name this task?\n"
        "Example: Complete CS Assignment",

    "description":
        "Would you like to add any additional details?\n"
        "Example: Cover chapters 1 to 5.\n"
        "Type 'skip' if you have nothing to add.",

    "priority":
        "What priority should this task have?\n"
        "Choose: High, Medium, or Low.",

    "category":
        "Which category does this task belong to?\n"
        "Choose: Work, Shopping, Personal, Health, or Learning.",

    "dueDate":
        "When should this task be completed?\n"
        "Examples: tomorrow, next Monday, 28 November, "
        "or 15 December 2026."
}


# 12. CONVERSATION LOOP


while True:

    missing_fields = [
        field for field, value in collected_fields.items()
        if value is None
    ]

    # Stop when all fields have been collected
    if not missing_fields:
        print("\nAll task information has been collected!")
        break

    # Ask for the next missing field
    next_field = missing_fields[0]
    print("\nAssistant:", questions[next_field])
    user_reply = input("\nYou: ").strip()

    if not user_reply:

        print("Assistant: Please provide an answer.")

        continue

    # Handle optional description
    if next_field == "description" and user_reply.lower() in [
        "skip",
        "none",
        "no",
        "nothing",
        "no description",
        "i don't want a description",
        "i do not want a description"
    ]:

        collected_fields["description"] = ""

        print("\nDescription skipped.")

        continue

    # Add the reply to conversation history
    messages.append({
        "role": "user",
        "content": user_reply
    })

    # Ask Qwen to extract information from the full conversation
    print("\nAssistant: Let me process that information...")

    qwen_data = extract_task_fields(messages)

    print("Updated Qwen extraction:", qwen_data)

    # First, update fields extracted by Qwen
    update_collected_fields(qwen_data)

    # Then, directly save the answer to the question Python asked
    if next_field == "priority":

        normalized_priority = normalize_priority(user_reply)

        if normalized_priority:
            collected_fields["priority"] = normalized_priority
            print("Priority saved:", normalized_priority)

        else:
            print("Invalid priority. Please enter High, Medium, or Low.")

    print("Current collected fields:", collected_fields)

# 13. FINAL TASK
print("FINAL TASK INFORMATION")
print(json.dumps(collected_fields, indent=4))


