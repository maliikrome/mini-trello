
from .rag_service import retrieve_relevant_chunks
from .keyword_service import retrieve_keyword_chunks


def retrieve_hybrid_chunks(question, top_k=5, rrf_k=60):
    """
    Combine vector and keyword retrieval using
    Reciprocal Rank Fusion (RRF).
    """

    # Step 1: Retrieve results from both methods
    vector_results = retrieve_relevant_chunks(
        question,
        top_k=top_k
    )

    keyword_results = retrieve_keyword_chunks(
        question,
        top_k=top_k
    )

    # Step 2: Store combined results
    combined_results = {}

    # Step 3: Add vector search contributions
    for rank, result in enumerate(vector_results, start=1):

        chunk = result["chunk"]

        if chunk.id not in combined_results:
            combined_results[chunk.id] = {
                "chunk": chunk,
                "rrf_score": 0.0
            }

        combined_results[chunk.id]["rrf_score"] += (
            1 / (rrf_k + rank)
        )

    # Step 4: Add keyword search contributions
    for rank, result in enumerate(keyword_results, start=1):

        chunk = result["chunk"]

        if chunk.id not in combined_results:
            combined_results[chunk.id] = {
                "chunk": chunk,
                "rrf_score": 0.0
            }

        combined_results[chunk.id]["rrf_score"] += (
            1 / (rrf_k + rank)
        )

    # Step 5: Sort by combined RRF score
    results = list(combined_results.values())

    results.sort(
        key=lambda item: item["rrf_score"],
        reverse=True
    )

    # Step 6: Return the best matching chunks
    return results[:top_k]
