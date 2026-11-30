from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services


class ChatInputSerializer(serializers.Serializer):
    conversation_id = serializers.IntegerField(required=False, allow_null=True)
    message = serializers.CharField(max_length=services.MAX_MESSAGE_LENGTH)


class ChatView(APIView):
    """POST /api/ai/chat/ - one assistant turn."""

    def post(self, request):
        serializer = ChatInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            result = services.chat(**serializer.validated_data)
        except services.PromptInjection:
            return Response(
                {"detail": "That message can't be processed. Please describe a task."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except services.ConversationNotFound:
            return Response(
                {"detail": "Conversation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except services.ConversationFinished:
            return Response(
                {"detail": "This conversation is finished. Start a new one."},
                status=status.HTTP_409_CONFLICT,
            )
        except services.AssistantUnavailable:
            return Response(
                {"detail": "The assistant is unavailable right now."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(result, status=status.HTTP_200_OK)
