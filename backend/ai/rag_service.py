# this file is responsible for preparing task documents, splitting docs into chus, embedding them into vectors,retrieving relevant information, generating answers
 #We're importing LangChain's text-splitting utility.It saves us from manually writing logic to divide documents.
import hashlib
import requests
import numpy as np
from django.db import transaction
from langchain_text_splitters import RecursiveCharacterTextSplitter
from .models import Chunk,RagQuery
import time

def prepare_task_document(task):  #convert django Task object into a text document that can later be split into chunks and embedded.
    """
    Convert a Django Task object into a text document
    that can later be split into chunks and embedded.
    """

    comments = task.comment.all()

    comment_text = "\n".join(
        f"- {comment.text}" for comment in comments
    )

    document = f"""
Task: {task.title}

Description: {task.description}

Priority: {task.priority}

Status: {task.status}

Due Date: {task.due_date}

Comments:
{comment_text}
"""

    return document.strip()

# this is used to divide the document into smaller chunks for embedding and retrieval
def chunk_task_document(document): #split document into chunks      using LangChain's RecursiveCharacterTextSplitter. It ensures that chunks are of manageable size and overlap slightly for context.

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", " ", ""]
    )

    chunks = text_splitter.split_text(document)

    return chunks

def generate_embedding(text): #convert chunks into vectors     using Ollama's nomic-embed-text model. These vectors are stored in the database for later retrieval.
    """
    Convert text into a numerical embedding
    using Ollama's nomic-embed-text model.
    """

    response = requests.post(               #We send an HTTP POST request to Ollama.
        "http://localhost:11434/api/embed",
        json={
            "model": "nomic-embed-text",
            "input": text
        },
        timeout=60
    )

    response.raise_for_status()

    embedding = response.json()["embeddings"][0]

    return embedding


def index_task(task):   #store chunks and embeddings in the database.
    """
    Prepare a task, generate embeddings for its chunks,
    and save them in the PostgreSQL Chunk table.
    """

    # Step 1: Convert the task into a text document
    document = prepare_task_document(task)

    # Step 2: Split the document into chunks
    chunks = chunk_task_document(document)

    if not chunks:
        raise ValueError("No chunks were generated for this task.")

    # Step 3: Generate embeddings and prepare database records
    chunk_records = []

    for index, chunk_text in enumerate(chunks):  #It gives us both the chunk and its position.

        embedding = generate_embedding(chunk_text)

        content_hash = hashlib.sha256(     #It creates a fingerprint of the chunk's text. Later, we can compare fingerprints to detect whether task content has changed.
            chunk_text.encode("utf-8")
        ).hexdigest()

        chunk_records.append(
            Chunk(
                source_type="task",
                source_id=task.id,
                content=chunk_text,
                embedding=embedding,
                metadata={
                    "title": task.title,
                    "priority": task.priority,
                    "status": task.status,
                    "due_date": str(task.due_date),
                },
                content_hash=content_hash,
                embedding_model="nomic-embed-text",
                dimensions=len(embedding),
                chunk_index=index,
            )
        )

    # Step 4: Replace existing chunks for this task
    # Only replace them after all embeddings are generated.
    with transaction.atomic():   #A database transaction ensures that the deletion and insertion either both succeed or both roll back.

        Chunk.objects.filter(
            source_type="task",
            source_id=task.id
        ).delete()

        Chunk.objects.bulk_create(chunk_records) #Instead of sending a separate database insertion query for every chunk, Django can insert multiple records together.


    return len(chunk_records)

#this function accept a user's question, convert it into an embedding, compare it with stored chunk embeddings, and return the most relevant chunks.
def retrieve_relevant_chunks(question, top_k=5): #find relevant chunks using cosine similarity
    """
    Find the most relevant task chunks using
    cosine similarity.
    """

    # Step 1: Convert the question into an embedding
    question_embedding = generate_embedding(question)

    # Step 2: Fetch stored chunks from PostgreSQL
    stored_chunks = Chunk.objects.all()

    results = []

    # Step 3: Compare the question with every stored chunk
    for chunk in stored_chunks:

        chunk_embedding = chunk.embedding
        # this calculates cosine similarity between the question embedding and the chunk embedding. Cosine similarity measures how similar two vectors are, regardless of their magnitude. It ranges from -1 (completely opposite) to 1 (identical).
        question_vector = np.array(question_embedding)
        chunk_vector = np.array(chunk.embedding)

        denominator = (
            np.linalg.norm(question_vector)
            * np.linalg.norm(chunk_vector)
        )

        if denominator == 0:
            continue

        similarity = np.dot(
            question_vector,
            chunk_vector
        ) / denominator
        results.append({
            "chunk": chunk,
            "similarity": float(similarity)
        })

    # Step 4: Sort by similarity (highest first)
    results.sort(
        key=lambda item: item["similarity"],
        reverse=True
    )

    # Step 5: Return the top matching chunks
    return results[:top_k]


def generate_rag_answer(question, retrieved_chunks):   #send retrieved context and question to qwen

    # Step 1: Extract the text from retrieved chunks
    context = "\n\n".join(
        result["chunk"].content
        for result in retrieved_chunks
    )

    # Step 2: Create instructions for Qwen
   


    system_prompt = """
You are Mini Trello AI.

You answer questions about tasks using only the
provided context.

Each task has these fields:
- Task: the exact task title
- Description
- Priority
- Status
- Due Date
- Comments

Instructions:

1. Read every task record.
2. Understand what information the user is asking for.
3. Identify the relevant field.
4. Check that field in EVERY task record.
5. Return ALL tasks that match the question.
6. Use the exact task titles from the context.
7. Do not confuse Priority with Status.
8. Do not confuse Due Date with Created Date.
9. Never invent information.
10. If no tasks match, say so.

Examples:

Question: Which tasks are high priority?
Check Priority: high.

Question: Which tasks are completed?
Check Status: done.

Question: Which tasks are still in progress?
Check Status: in_progress.

Question: Which tasks are low priority?
Check Priority: low.

Answer clearly and concisely.
"""


    # Step 3: Send the question and context to Qwen
    response = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": "qwen3.5:2b",
            "stream": False,
            "think": False,
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": f"""Context:
                    {context}

                    Question:
                    {question}

                    Answer:"""
                }
            ]
        },
         timeout=120
     )

    response.raise_for_status()

    answer = response.json()["message"]["content"]

    return answer

def ask_mini_trello(question):  #orchestrate retrieval,generation and logging

    # Step 1: Start measuring execution time
    start_time = time.perf_counter()

    # Step 2: Retrieve relevant chunks
    results = retrieve_relevant_chunks(question,)

    # Step 3: Generate an answer using retrieved context
    answer = generate_rag_answer(question, results)

    # Step 4: Prepare retrieval information for database storage
    retrieved_data = []

    for result in results:
        chunk = result["chunk"]

        retrieved_data.append({
            "chunk_id": chunk.id,
            "source_type": chunk.source_type,
            "source_id": chunk.source_id,
            "similarity": result["similarity"],
        })

    # Step 5: Calculate execution time in milliseconds
    latency = int((time.perf_counter() - start_time) * 1000)

    # Step 6: Save the question, answer, and retrieval details
    RagQuery.objects.create(
        mode="simple",
        question=question,
        answer=answer,
        retrieved=retrieved_data,
        latency_ms=latency,
    )

    return answer