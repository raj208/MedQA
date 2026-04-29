"""Quick CLI to test retrieval against the loaded ChromaDB.

Run with:  python -m app.retrieval.test_query "your medical question"
"""
import sys
from app.retrieval.vectorstore import query, collection_stats


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m app.retrieval.test_query \"your question\"")
        sys.exit(1)

    q = " ".join(sys.argv[1:])
    print(f"Query: {q}\n")

    stats = collection_stats()
    print(f"Collection has {stats['count']} chunks.\n")

    results = query(q, top_k=5)
    if not results:
        print("No results.")
        return

    for i, r in enumerate(results, 1):
        print(f"--- Result {i}  (score={r['score']:.3f}) ---")
        print(f"Title: {r['title']}")
        print(f"Source: {r['source']}  |  URL: {r['url']}")
        print(f"Text: {r['text'][:300]}{'...' if len(r['text']) > 300 else ''}")
        print()


if __name__ == "__main__":
    main()