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
