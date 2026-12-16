"""Structured task queries used by the SQL route."""

from api.models import Task

TASK_FIELDS = ("id", "title", "status", "priority")


def count_tasks_by_status(status):
    """Count tasks having a particular status."""
    return Task.objects.filter(status=status).count()


def count_tasks_excluding_status(status):
    """Count tasks whose status is anything other than ``status``."""
    return Task.objects.exclude(status=status).count()


def count_tasks_by_priority(priority):
    """Count tasks having a particular priority."""
    return Task.objects.filter(priority=priority).count()


def get_tasks_by_status(status):
    """Retrieve tasks having a particular status."""
    return list(
        Task.objects.filter(status=status).values(*TASK_FIELDS)
    )


def get_tasks_excluding_status(status):
    """Retrieve tasks whose status is anything other than ``status``."""
    return list(
        Task.objects.exclude(status=status).values(*TASK_FIELDS)
    )


def get_tasks_by_priority(priority):
    """Retrieve tasks having a particular priority."""
    return list(
        Task.objects.filter(priority=priority).values(*TASK_FIELDS)
    )


def get_all_tasks():
    """Retrieve every task."""
    return list(Task.objects.values(*TASK_FIELDS))
