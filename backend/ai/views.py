from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from .rag_service import ask_mini_trello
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

class AskInputSerializer(serializers.Serializer): # validates incoming question
    question = serializers.CharField(
        max_length=1000,
        trim_whitespace=True
    )


class AskView(APIView):  # recieves the http post request 
    """POST /api/ai/ask/ - answer a question using RAG."""

    def post(self, request):

        serializer = AskInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        question = serializer.validated_data["question"]

        try:
            answer = ask_mini_trello(question) #executes your complete rag pipeline

        except Exception:
            return Response(
                {"detail": "The RAG assistant is unavailable right now."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {"question": question, "answer": answer},
            status=status.HTTP_200_OK,
        ) # the api returns the question and generated answer as json 
