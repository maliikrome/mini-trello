from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from ai.hybrid_service import retrieve_hybrid_chunks
from ai.question_router import classify_question
from ai.rag_service import index_task, retrieve_relevant_chunks
from api.models import Comment, Task


TASKS = [
    {
        "name": "django",
        "title": "Django Assignment",
        "description": "Complete the Django REST Framework assignment.",
        "priority": "high",
        "category": "Learning",
        "due_date": "2027-01-15",
        "status": "todo",
        "comments": [
            "Submit through the student portal.",
            "Use serializers and viewsets.",
        ],
    },
    {
        "name": "grocery",
        "title": "Grocery list",
        "description": "",
        "priority": "high",
        "category": "Shopping",
        "due_date": "2027-01-08",
        "status": "todo",
        "comments": ["shopping for milk, eggs, and bread"],
    },
    {
        "name": "login",
        "title": "Fix login bug",
        "description": "Users cannot log in after resetting their password.",
        "priority": "high",
        "category": "Work",
        "due_date": "2026-12-20",
        "status": "in_progress",
        "comments": [
            "Reproduced on Chrome.",
            "Token expiry seems wrong after the reset.",
        ],
    },
    {
        "name": "deploy",
        "title": "Deploy staging server",
        "description": "Prepare the staging environment for the client demo.",
        "priority": "medium",
        "category": "Work",
        "due_date": "2026-12-28",
        "status": "todo",
        "comments": [
            "Use Docker compose to start the services.",
            "Ask DevOps for credentials.",
        ],
    },
    {
        "name": "clean_code",
        "title": "Read Clean Code",
        "description": "Read the first five chapters.",
        "priority": "low",
        "category": "Learning",
        "due_date": "2027-02-01",
        "status": "todo",
        "comments": ["Take notes on naming and functions."],
    },
    {
        "name": "dentist",
        "title": "Dentist appointment",
        "description": "",
        "priority": "medium",
        "category": "Health",
        "due_date": "2026-12-18",
        "status": "todo",
        "comments": [
            "Bring the insurance card.",
            "Ask about the filling.",
        ],
    },
    {
        "name": "passport",
        "title": "Renew passport",
        "description": "Renew before the summer trip.",
        "priority": "high",
        "category": "Personal",
        "due_date": "2027-03-10",
        "status": "todo",
        "comments": [
            "Need new passport photos.",
            "Book an appointment at the office.",
        ],
    },
    {
        "name": "taxes",
        "title": "Prepare tax documents",
        "description": "Collect everything the accountant asked for.",
        "priority": "high",
        "category": "Personal",
        "due_date": "2027-01-31",
        "status": "todo",
        "comments": [
            "Find W-2 forms and receipts.",
            "Email the PDF bundle.",
        ],
    },
    {
        "name": "meeting",
        "title": "Team meeting notes",
        "description": "Notes from the quarterly planning meeting.",
        "priority": "medium",
        "category": "Work",
        "due_date": "2026-12-10",
        "status": "done",
        "comments": [
            "Discussed the Q1 budget.",
            "Vendor payments are delayed.",
        ],
    },
    {
        "name": "portfolio",
        "title": "Update portfolio website",
        "description": "Add recent projects and a contact form.",
        "priority": "medium",
        "category": "Personal",
        "due_date": "2027-01-20",
        "status": "in_progress",
        "comments": [
            "Use the new screenshots.",
            "Check mobile layout.",
        ],
    },
    {
        "name": "gift",
        "title": "Buy birthday gift for Sara",
        "description": "",
        "priority": "medium",
        "category": "Shopping",
        "due_date": "2026-12-22",
        "status": "todo",
        "comments": [
            "She likes ceramic mugs.",
            "Keep it under 30 dollars.",
        ],
    },
    {
        "name": "payments",
        "title": "Refactor payment service",
        "description": "Split payment processing into smaller modules.",
        "priority": "high",
        "category": "Work",
        "due_date": "2027-01-05",
        "status": "in_progress",
        "comments": [
            "Add retries for failed payments.",
            "Write tests for refunds.",
        ],
    },
    {
        "name": "blog",
        "title": "Django blog tutorial",
        "description": "Build a simple blog with Django.",
        "priority": "low",
        "category": "Learning",
        "due_date": "2027-02-15",
        "status": "todo",
        "comments": [
            "Follow the official tutorial.",
            "Deploy it to a free host.",
        ],
    },
    {
        "name": "mobile",
        "title": "Launch mobile app",
        "description": "Coordinate the production release of the mobile app.",
        "priority": "high",
        "category": "Work",
        "due_date": "2027-01-25",
        "status": "todo",
        "comments": [
            "Coordinate the production release of the mobile app.",
            "Freeze the release branch on Friday.",
            "Notify the support team about the rollout.",
            "Prepare the release notes and screenshots.",
            "Check the analytics dashboard after launch.",
            "Verify push notifications on both platforms.",
            "Run the smoke tests on the staging build.",
            "Confirm the app store metadata is complete.",
            "Schedule the deployment window with operations.",
            "Send the final build to the QA team.",
            "Collect sign-off from the product owner.",
            "The release password is stored in the shared vault.",
        ],
    },
    {
        "name": "party",
        "title": "Grocery shopping for party",
        "description": "Buy supplies for the New Year party.",
        "priority": "medium",
        "category": "Shopping",
        "due_date": "2026-12-31",
        "status": "todo",
        "comments": [
            "Get snacks and drinks.",
            "Remember ice and cups.",
        ],
    },
]


QUESTIONS = [
    ("What is the Django Assignment about?", "django", "REST Framework"),
    ("Which task is about fixing the sign-in problem?", "login", "log in"),
    ("Which task mentions token expiry?", "login", "token expiry"),
    ("Which task involves vendor payments?", "meeting", "vendor payments"),
    ("Where do I build a blog using Django?", "blog", "blog"),
    ("Which high priority work task is about payments?", "payments", "payment"),
    ("What should I buy for Sara's birthday?", "gift", "ceramic"),
    ("Which task needs passport photos?", "passport", "photos"),
    ("What is related to Docker?", "deploy", "Docker"),
    ("Which task discusses the Q1 budget?", "meeting", "budget"),
    ("What did I write about refunds?", "payments", "refunds"),
    ("Which task mentions an insurance card?", "dentist", "insurance"),
    ("Where is the release password?", "mobile", "shared vault"),
    ("Which task is about mobile app production?", "mobile", "production"),
    ("What is related to the client demo?", "deploy", "client demo"),
    ("Which task involves ceramic mugs?", "gift", "ceramic"),
    ("What do I need for the New Year party?", "party", "snacks"),
]


UNANSWERABLE = [
    "What is the capital of France?",
    "Which task is about learning Spanish?",
    "What is my car insurance renewal date?",
    "Who won the football match yesterday?",
]


ROUTER_CASES = [
    ("Which tasks are not done?", "sql"),
    ("How many high priority tasks do I have?", "sql"),
    ("Show me all tasks", "sql"),
    ("Which tasks are about Docker?", "rag"),
    ("What is my Django assignment about?", "rag"),
    ("Which task is about fixing the sign-in problem?", "rag"),
]


def rank_of(results, task_id):
    for position, result in enumerate(results, start=1):
        if result["chunk"].source_id == task_id:
            return position
    return None


class Command(BaseCommand):
    help = (
        "Compare simple vs hybrid retrieval on a temporary synthetic board. "
        "Everything runs in a transaction that is rolled back, so real tasks "
        "are never modified."
    )

    def handle(self, *args, **options):
        self.original_threshold = settings.RAG_MIN_SIMILARITY

        try:
            with transaction.atomic():
                self._run_eval()
                transaction.set_rollback(True)
        finally:
            settings.RAG_MIN_SIMILARITY = self.original_threshold

        self.stdout.write(
            self.style.WARNING(
                "\nTransaction rolled back. No synthetic tasks were saved."
            )
        )

    def _run_eval(self):
        tasks = {}

        for spec in TASKS:
            task = Task.objects.create(
                title=spec["title"],
                description=spec["description"],
                priority=spec["priority"],
                category=spec["category"],
                due_date=spec["due_date"],
                status=spec["status"],
            )
            for text in spec["comments"]:
                Comment.objects.create(task=task, text=text)
            index_task(task)
            tasks[spec["name"]] = task

        self.stdout.write("TASK IDS: " + str({name: task.id for name, task in tasks.items()}))

        self.stdout.write("\nCHUNK COUNTS")
        from ai.models import Chunk

        for name, task in tasks.items():
            count = Chunk.objects.filter(
                source_type="task", source_id=task.id
            ).count()
            self.stdout.write(f"  {name:11} {count}")

        # Ranking metrics: ignore the threshold so we can see true ordering.
        settings.RAG_MIN_SIMILARITY = 0.0

        simple_hits = {1: 0, 3: 0, 5: 0}
        hybrid_hits = {1: 0, 3: 0, 5: 0}
        simple_mrr = 0.0
        hybrid_mrr = 0.0
        simple_irrelevant = 0
        hybrid_irrelevant = 0

        self.stdout.write("\nRETRIEVAL DETAILS")

        for question, expected_name, keyword in QUESTIONS:
            expected_id = tasks[expected_name].id

            simple_results = retrieve_relevant_chunks(question, top_k=5)
            hybrid_results = retrieve_hybrid_chunks(question, top_k=5)

            simple_rank = rank_of(simple_results, expected_id)
            hybrid_rank = rank_of(hybrid_results, expected_id)

            for k in simple_hits:
                if simple_rank is not None and simple_rank <= k:
                    simple_hits[k] += 1
                if hybrid_rank is not None and hybrid_rank <= k:
                    hybrid_hits[k] += 1

            if simple_rank:
                simple_mrr += 1 / simple_rank
            if hybrid_rank:
                hybrid_mrr += 1 / hybrid_rank

            simple_irrelevant += sum(
                1 for result in simple_results
                if result["chunk"].source_id != expected_id
            )
            hybrid_irrelevant += sum(
                1 for result in hybrid_results
                if result["chunk"].source_id != expected_id
            )

            simple_keyword = any(
                keyword.lower() in result["chunk"].content.lower()
                for result in simple_results
            )
            hybrid_keyword = any(
                keyword.lower() in result["chunk"].content.lower()
                for result in hybrid_results
            )

            self.stdout.write(
                f"  {question[:47]:49} | exp {expected_name:10} | "
                f"S rank {str(simple_rank):4} kw {str(simple_keyword):5} | "
                f"H rank {str(hybrid_rank):4} kw {str(hybrid_keyword):5}"
            )

        total = len(QUESTIONS)
        self.stdout.write("\nRETRIEVAL METRICS")
        self.stdout.write(
            "  SIMPLE  hit@1={}/{} hit@3={}/{} hit@5={}/{} MRR={:.3f} "
            "avg_irrelevant={:.2f}".format(
                simple_hits[1], total, simple_hits[3], total,
                simple_hits[5], total, simple_mrr / total,
                simple_irrelevant / total,
            )
        )
        self.stdout.write(
            "  HYBRID  hit@1={}/{} hit@3={}/{} hit@5={}/{} MRR={:.3f} "
            "avg_irrelevant={:.2f}".format(
                hybrid_hits[1], total, hybrid_hits[3], total,
                hybrid_hits[5], total, hybrid_mrr / total,
                hybrid_irrelevant / total,
            )
        )

        # Does a long task keep its answer-bearing chunk in the context?
        mobile_question = "Where is the release password?"
        mobile_simple = retrieve_relevant_chunks(mobile_question, top_k=5)
        mobile_hybrid = retrieve_hybrid_chunks(mobile_question, top_k=5)

        self.stdout.write("\nLONG TASK CHECK")
        self.stdout.write(
            "  mobile chunks stored: "
            + str(Chunk.objects.filter(
                source_type="task", source_id=tasks["mobile"].id
            ).count())
        )
        self.stdout.write(
            "  simple answer in context: "
            + str(any(
                "shared vault" in r["chunk"].content.lower()
                for r in mobile_simple
            ))
        )
        self.stdout.write(
            "  hybrid answer in context: "
            + str(any(
                "shared vault" in r["chunk"].content.lower()
                for r in mobile_hybrid
            ))
        )

        # Refusal behaviour at the real configured threshold.
        settings.RAG_MIN_SIMILARITY = self.original_threshold

        self.stdout.write(
            f"\nUNANSWERABLE QUESTIONS AT THRESHOLD {self.original_threshold}"
        )
        for question in UNANSWERABLE:
            simple = retrieve_relevant_chunks(question, top_k=5)
            hybrid = retrieve_hybrid_chunks(question, top_k=5)
            self.stdout.write(
                f"  {question:50} | simple_results={len(simple)} "
                f"hybrid_results={len(hybrid)}"
            )

        # Router accuracy.
        router_correct = 0
        self.stdout.write("\nROUTER CHECK")
        for question, expected_source in ROUTER_CASES:
            route = classify_question(question)
            correct = route["source"] == expected_source
            router_correct += int(correct)
            self.stdout.write(
                f"  {question:50} | expected {expected_source:3} "
                f"got {route['source']:3} | {'OK' if correct else 'WRONG'}"
            )
        self.stdout.write(
            f"  router accuracy: {router_correct}/{len(ROUTER_CASES)}"
        )
