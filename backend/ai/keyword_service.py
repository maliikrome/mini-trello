"""Keyword retrieval using PostgreSQL full-text search."""

import re

from django.contrib.postgres.search import (
    SearchQuery,
    SearchRank,
    SearchVector,
)

from .models import Chunk

# With an OR query, generic words would match every chunk (for example
# "task" appears in every task document). Remove them so only meaningful
# terms drive keyword retrieval.
STOPWORDS = {
    "a", "about", "after", "all", "also", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "between", "board",
    "both", "but", "by", "can", "comment", "comments", "contain", "contains",
    "containing", "could", "description", "descriptions", "did", "do", "does",
    "done", "each", "explain", "find", "for", "from", "get", "give", "had",
    "has", "have", "having", "he", "her", "here", "hers", "him", "his", "how",
    "i", "if", "in", "into", "involve", "involved", "involves", "involving",
    "is", "it", "its", "just", "list", "me", "mention", "mentioned",
    "mentioning", "mentions", "more", "most", "must", "my", "no", "nor",
    "not", "note", "notes", "of", "on", "only", "or", "other", "our", "out",
    "over", "own", "please", "related", "same", "say", "she", "should",
    "show", "so", "some", "such", "task", "tasks", "tell", "than", "that",
    "the", "their", "theirs", "them", "then", "there", "these", "they",
    "this", "those", "through", "to", "too", "under", "until", "up", "very",
    "was", "we", "were", "what", "when", "where", "which", "while", "who",
    "whom", "whose", "why", "will", "with", "would", "you", "your", "yours",
}


def build_search_query(question):
    """Turn a natural-language question into an OR websearch query.

    PostgreSQL's default plain/websearch search uses AND semantics, so a
    question like "Django deadline" fails when "deadline" is absent even
    though the task mentions Django. Joining meaningful words with OR lets
    ranking prefer chunks that match more terms.
    """
    words = re.findall(r"[A-Za-z0-9]+", question.lower())
    terms = []  # keep meaningful words only, ignoring stopwords and duplicates
    seen = set() # keep ones not repeated in the query
    for word in words:
        if len(word) < 2 or word in STOPWORDS or word in seen:
            continue
        seen.add(word)
        terms.append(word)

    if not terms: # nothing to search
        return None

    return SearchQuery(
        " OR ".join(terms),
        config="english",
        search_type="websearch",
    )


def retrieve_keyword_chunks(question, top_k=5):
    """Retrieve task chunks using PostgreSQL full-text search."""
    search_query = build_search_query(question)
    if search_query is None:
        return []

    search_vector = SearchVector(
        "content",
        config="english",
    )

    results = (
        Chunk.objects
        .annotate(search_vector=search_vector)
        .filter(search_vector=search_query)
        .annotate(rank=SearchRank("search_vector", search_query))
        .order_by("-rank")[:top_k]
    )

    return [
        {
            "chunk": chunk,
            "rank": float(chunk.rank),
        }
        for chunk in results
    ]
