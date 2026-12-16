from django.db import models


class Conversation(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    collected_fields = models.JSONField(default=dict)
    finished = models.BooleanField(default=False)

    def __str__(self):
        return f"Conversation {self.pk}"


class Message(models.Model):
    ROLES = [
        ("user", "User"),
        ("assistant", "Assistant"),
    ]

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=10, choices=ROLES)
    content = models.TextField()

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.role}: {self.content[:40]}"


class Chunk(models.Model):
    source_type = models.CharField(max_length=20)
    source_id = models.IntegerField()

    content = models.TextField()
    embedding = models.JSONField()

    metadata = models.JSONField(default=dict)

    content_hash = models.CharField(max_length=64, blank=True)

    embedding_model = models.CharField(max_length=100)
    dimensions = models.PositiveIntegerField()

    chunk_index = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["source_type", "source_id"]),
        ]

    def __str__(self):
        return f"{self.source_type}:{self.source_id} - Chunk {self.chunk_index}"


class RagQuery(models.Model):
    mode = models.CharField(max_length=20)

    question = models.TextField()
    answer = models.TextField(blank=True)

    retrieved = models.JSONField(default=list)

    latency_ms = models.PositiveIntegerField(default=0)
    retrieval_ms = models.PositiveIntegerField(default=0)
    generation_ms = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.mode}: {self.question[:50]}"

