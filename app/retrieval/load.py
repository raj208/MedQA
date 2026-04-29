"""Load all raw articles into ChromaDB.

Run with:  python -m app.retrieval.load
Or:        python -m app.retrieval.load --reset   (to wipe first)
"""
import argparse
import json
from app.core.config import settings
from app.ingestion.schema import Article
from app.retrieval.chunker import chunk_article
from app.retrieval.vectorstore import upsert_chunks, collection_stats, reset_collection


def load_all(reset: bool = False, batch_size: int = 64) -> None:
    if reset:
        print("Resetting collection...")
        reset_collection()

    raw_dir = settings.data_raw_dir
    files = sorted(raw_dir.glob("*.json"))
    print(f"Found {len(files)} article files in {raw_dir}")

    if not files:
        print("Nothing to load. Did you run Step 2's ingestion?")
        return

    # Chunk everything first so we know the total count before embedding
    all_chunks = []
    for f in files:
        try:
            article = Article(**json.loads(f.read_text()))
            chunks = chunk_article(article)
            all_chunks.extend(chunks)
        except Exception as e:
            print(f"  skip {f.name}: {e}")

    print(f"Total chunks to embed: {len(all_chunks)}")
    if not all_chunks:
        return

    # Upsert in batches so we get progress bar updates and don't load
    # the entire embedding matrix into memory at once
    for i in range(0, len(all_chunks), batch_size):
        batch = all_chunks[i:i + batch_size]
        print(f"\nBatch {i // batch_size + 1}: chunks {i}..{i + len(batch) - 1}")
        upsert_chunks(batch)

    stats = collection_stats()
    print(f"\nDone. Collection '{stats['name']}' has {stats['count']} chunks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true",
                        help="Wipe the collection before loading")
    args = parser.parse_args()
    load_all(reset=args.reset)