from django.urls import path

from .views import ChatView, AskView

urlpatterns = [
    path("chat/", ChatView.as_view(), name="ai-chat"),
    path("ask/", AskView.as_view(), name="ai-ask"),
]