from django.core.management.base import BaseCommand

from api.models import Task
from ai.rag_service import index_task

# this file's purpose is to index the task but never let indexing break the write thta triggered it
class Command(BaseCommand):

    help = "Index all tasks into the RAG database"

    def handle(self, *args, **kwargs):

        tasks = Task.objects.all()

        total_tasks = tasks.count()

        self.stdout.write(
            f"Found {total_tasks} tasks."
        )

        successful = 0
        failed = 0

        for task in tasks:

            try:
                chunks_count = index_task(task)

                successful += 1

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Indexed Task {task.id}: "
                        f"{chunks_count} chunks"
                    )
                )

            except Exception as error:

                failed += 1

                self.stdout.write(
                    self.style.ERROR(
                        f"Failed to index Task {task.id}: {error}"
                    )
                )

        self.stdout.write("\nIndexing completed.")

        self.stdout.write(
            f"Total tasks: {total_tasks}"
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Successful: {successful}"
            )
        )

        self.stdout.write(
            self.style.ERROR(
                f"Failed: {failed}"
            )
        )