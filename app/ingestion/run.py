"""Top-level ingestion script.

Run with:  python -m app.ingestion.run

Fetches articles from all sources for a list of seed medical topics,
deduplicates them, and writes JSON files to data/raw/.
"""
import asyncio
import json
from pathlib import Path
from app.core.config import settings
from app.ingestion.pubmed import fetch_pubmed
from app.ingestion.europepmc import fetch_europepmc
from app.ingestion.schema import Article
from app.ingestion.curated import fetch_curated

# Seed queries covering primary-care and common-presenting clinical topics.
# Each query is phrased to maximize PubMed/Europe PMC retrieval relevance.
SEED_QUERIES = [
    # ----- Respiratory (already had these) -----
    "common cold treatment adult",
    "acute cough management primary care",
    "viral upper respiratory infection treatment",
    "acute pharyngitis antibiotic",
    "community acquired pneumonia treatment",
    "acute bronchitis adult management",
    "asthma exacerbation adult treatment",

    # ----- Endocrine / metabolic -----
    "type 2 diabetes management guidelines",
    "diabetic ketoacidosis treatment",
    "hypothyroidism treatment levothyroxine",
    "hyperthyroidism management",
    "obesity management adult",

    # ----- Cardiovascular -----
    "hypertension first line treatment",
    "atrial fibrillation rate control",
    "heart failure management guidelines",
    "stable angina pharmacotherapy",
    "dyslipidemia statin therapy",

    # ----- Gastrointestinal -----
    "gastroenteritis treatment adult",
    "gastroesophageal reflux disease treatment",
    "peptic ulcer disease management",
    "irritable bowel syndrome treatment",
    "acute diarrhea adult management",

    # ----- Obstetrics / gynaecology (the gap your test query exposed) -----
    "hyperemesis gravidarum treatment",
    "nausea vomiting pregnancy management",
    "gestational diabetes management",
    "preeclampsia treatment guidelines",
    "urinary tract infection pregnancy",

    # ----- Paediatrics -----
    "pediatric fever management",
    "pediatric acute otitis media treatment",
    "childhood asthma management",
    "pediatric gastroenteritis dehydration",

    # ----- Infectious / antibiotic -----
    "uncomplicated urinary tract infection treatment",
    "cellulitis antibiotic treatment",
    "acute sinusitis treatment guidelines",
    "tuberculosis treatment regimen",

    # ----- Mental health -----
    "major depressive disorder first line treatment",
    "generalized anxiety disorder treatment",
    "insomnia management adult",

    # ----- Pain / musculoskeletal -----
    "acute low back pain management",
    "osteoarthritis pharmacotherapy",
    "migraine acute treatment",

    # ----- Dermatology -----
    "atopic dermatitis treatment adult",
    "acne vulgaris treatment guidelines",

    # ----- Other common presentations -----
    "anemia iron deficiency treatment",
    "allergic rhinitis management",
    "vertigo treatment adult",
]

# How many articles to pull per query per source
PER_QUERY_LIMIT = 10


def _dedupe(articles: list[Article]) -> list[Article]:
    """Drop duplicates. Prefer the first occurrence (PubMed runs first)."""
    seen_keys = set()
    out = []
    for a in articles:
        # Prefer DOI as the dedup key; fall back to (source, source_id);
        # last resort: title (lowered, whitespace-collapsed)
        if a.doi:
            key = ("doi", a.doi.lower())
        elif a.source_id:
            key = ("sid", a.source, a.source_id)
        else:
            key = ("title", " ".join(a.title.lower().split()))

        if key in seen_keys:
            continue
        seen_keys.add(key)
        out.append(a)
    return out


async def fetch_all() -> list[Article]:
    """Fetch from every source for every seed query."""
    all_articles: list[Article] = []

    for query in SEED_QUERIES:
        print(f"\n[query] {query}")

        # PubMed
        try:
            pm = await fetch_pubmed(query, max_results=PER_QUERY_LIMIT)
            print(f"  pubmed:    {len(pm)} articles")
            all_articles.extend(pm)
        except Exception as e:
            print(f"  pubmed:    ERROR {e}")

        # Europe PMC
        try:
            epmc = await fetch_europepmc(query, max_results=PER_QUERY_LIMIT)
            print(f"  europepmc: {len(epmc)} articles")
            all_articles.extend(epmc)
        except Exception as e:
            print(f"  europepmc: ERROR {e}")

        # Be nice to the APIs — small pause between queries
        await asyncio.sleep(1.0)

    # Curated guidelines — always loaded, no query needed
    print("\n[curated guidelines]")
    try:
        curated = fetch_curated()
        print(f"  loaded: {len(curated)} curated entries")
        all_articles.extend(curated)
    except Exception as e:
        print(f"  curated: ERROR {e}")
    return all_articles


def save_articles(articles: list[Article], out_dir: Path) -> None:
    """Write each article as its own JSON file: data/raw/{source}_{id}.json"""
    out_dir.mkdir(parents=True, exist_ok=True)
    for a in articles:
        # Sanitize source_id for filename safety
        safe_id = "".join(c if c.isalnum() else "_" for c in a.source_id)
        path = out_dir / f"{a.source}_{safe_id}.json"
        path.write_text(json.dumps(a.model_dump(), indent=2, ensure_ascii=False))


async def main():
    print("Starting ingestion...")
    print(f"Seed queries: {len(SEED_QUERIES)}")
    print(f"Limit per source per query: {PER_QUERY_LIMIT}")

    raw = await fetch_all()
    print(f"\nTotal fetched (with duplicates): {len(raw)}")

    deduped = _dedupe(raw)
    print(f"After dedupe: {len(deduped)}")

    save_articles(deduped, settings.data_raw_dir)
    print(f"\nSaved {len(deduped)} articles to {settings.data_raw_dir}")

    # Quick breakdown by source
    by_source: dict[str, int] = {}
    for a in deduped:
        by_source[a.source] = by_source.get(a.source, 0) + 1
    print("\nBy source:")
    for src, n in sorted(by_source.items()):
        print(f"  {src}: {n}")


if __name__ == "__main__":
    asyncio.run(main())