"""Keep the RAG index in sync with tasks and comments."""

from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from api.models import Comment, Task

from .indexing import delete_task_chunks, reindex_task_by_id


@receiver(post_save, sender=Task)      # receiver is the decorator that connects the signal to the function
def task_saved(sender, instance, **kwargs):
    # Wait until the surrounding transaction commits so indexing always sees
    # the stored row (and never indexes rolled-back data).
    transaction.on_commit(  # means wait until the save is permanent before doing the indexing
        lambda task_id=instance.pk: reindex_task_by_id(task_id)
    )


@receiver(post_delete, sender=Task)
def task_deleted(sender, instance, **kwargs):
    transaction.on_commit(
        lambda task_id=instance.pk: delete_task_chunks(task_id)
    )


@receiver(post_save, sender=Comment)
def comment_saved(sender, instance, **kwargs):
    task_id = instance.task_id
    transaction.on_commit(
        lambda: reindex_task_by_id(task_id)
    )


@receiver(post_delete, sender=Comment)
def comment_deleted(sender, instance, **kwargs):
    task_id = instance.task_id
    transaction.on_commit(
        lambda: reindex_task_by_id(task_id)
    )
