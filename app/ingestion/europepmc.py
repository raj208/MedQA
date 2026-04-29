"""Europe PMC fetcher.

Cleaner than PubMed: single JSON endpoint, no two-stage flow.
Docs: https://europepmc.org/RestfulWebService
"""
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential
from app.ingestion.schema import Article

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
async def fetch_europepmc(query: str, max_results: int = 20) -> list[Article]:
    """Fetch up to `max_results` articles from Europe PMC."""
    params = {
        "query": query,
        "format": "json",
        "pageSize": max_results,
        "resultType": "core",  # includes abstracts
        "sort": "relevance",
    }

    async with httpx.AsyncClient() as client:
        resp = await client.get(BASE, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

    articles = []
    for item in data.get("resultList", {}).get("result", []):
        abstract = item.get("abstractText", "").strip()
        if not abstract:
            continue

        # Europe PMC may have records without a PMID — fall back to its own ID
        source_id = item.get("pmid") or item.get("id")
        if not source_id:
            continue

        # Build a clickable URL — prefer PMC, then DOI, then PubMed
        if item.get("pmcid"):
            url = f"https://europepmc.org/article/PMC/{item['pmcid']}"
        elif item.get("doi"):
            url = f"https://doi.org/{item['doi']}"
        elif item.get("pmid"):
            url = f"https://pubmed.ncbi.nlm.nih.gov/{item['pmid']}/"
        else:
            url = f"https://europepmc.org/article/MED/{source_id}"

        # Authors come as a single string like "Smith J, Doe A."
        author_str = item.get("authorString", "")
        authors = [a.strip() for a in author_str.split(",") if a.strip()]

        # Dates come in various formats; we just take what's there
        published_date = item.get("firstPublicationDate") or item.get("pubYear")

# Tier detection — Cochrane reviews and meta-analyses get tier 2
        journal_lower = (item.get("journalTitle", "") or "").lower()
        title_lower = (item.get("title", "") or "").lower()

        if "cochrane database" in journal_lower:
            tier = 2
            authority = "Cochrane"
        elif "systematic review" in title_lower or "meta-analysis" in title_lower:
            tier = 2
            authority = "Systematic Review"
        else:
            tier = 3
            authority = "Europe PMC"

        articles.append(Article(
            source_id=str(source_id),
            source="europepmc",
            url=url,
            title=item.get("title", "").strip(),
            abstract=abstract,
            authors=authors,
            published_date=published_date,
            journal=item.get("journalTitle"),
            doi=item.get("doi"),
            keywords=[],
            source_tier=tier,
            source_authority=authority,
        ))

    return articles