from rest_framework import viewsets

from .models import Comment, Task
from .serializers import CommentSerializer, TaskSerializer


class TaskViewSet(viewsets.ModelViewSet):
    queryset = Task.objects.all()
    serializer_class = TaskSerializer
    # Indexing is handled by ai.signals so every code path that saves or
    # deletes a task keeps the RAG index in sync.


class CommentViewSet(viewsets.ModelViewSet):
    queryset = Comment.objects.all()
    serializer_class = CommentSerializer

    def get_queryset(self):
        task_id = self.request.query_params.get('task')

        if task_id:
            return Comment.objects.filter(task_id=task_id)

        return Comment.objects.none()
