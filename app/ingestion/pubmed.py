"""PubMed fetcher using NCBI E-utilities.

Two-stage flow:
  1. esearch -> list of PMIDs matching the query
  2. efetch  -> XML payload with title, abstract, authors, etc.

Docs: https://www.ncbi.nlm.nih.gov/books/NBK25501/
"""
import httpx
from lxml import etree
from tenacity import retry, stop_after_attempt, wait_exponential
from app.ingestion.schema import Article

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
PUBMED_URL = "https://pubmed.ncbi.nlm.nih.gov"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
async def _esearch(client: httpx.AsyncClient, query: str, max_results: int) -> list[str]:
    """Return a list of PMIDs for the query."""
    params = {
        "db": "pubmed",
        "term": query,
        "retmax": max_results,
        "retmode": "json",
        # Sort by relevance, not recency — we want the best evidence
        "sort": "relevance",
    }
    resp = await client.get(f"{EUTILS_BASE}/esearch.fcgi", params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()["esearchresult"]["idlist"]


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
async def _efetch(client: httpx.AsyncClient, pmids: list[str]) -> bytes:
    """Return raw XML bytes for the requested PMIDs."""
    params = {
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
    }
    resp = await client.get(f"{EUTILS_BASE}/efetch.fcgi", params=params, timeout=60)
    resp.raise_for_status()
    return resp.content


def _text(node, xpath: str) -> str:
    """Extract joined text from the first matching element, or empty string."""
    found = node.xpath(xpath)
    if not found:
        return ""
    el = found[0]
    return "".join(el.itertext()).strip() if hasattr(el, "itertext") else str(el).strip()


def _parse_xml(xml_bytes: bytes) -> list[Article]:
    """Convert PubMed's XML response into Article objects."""
    root = etree.fromstring(xml_bytes)
    articles = []

    for art in root.xpath("//PubmedArticle"):
        pmid = _text(art, ".//PMID")
        if not pmid:
            continue

        title = _text(art, ".//ArticleTitle")
        # Abstracts can be split across multiple <AbstractText> blocks
        abstract_parts = art.xpath(".//Abstract/AbstractText")
        abstract = " ".join("".join(p.itertext()).strip() for p in abstract_parts).strip()

        # Skip articles without an abstract — useless for RAG
        if not abstract:
            continue

        authors = []
        for author in art.xpath(".//Author"):
            last = _text(author, "./LastName")
            initials = _text(author, "./Initials")
            if last:
                authors.append(f"{last} {initials}".strip())

        # Build ISO date from year/month/day if available
        year = _text(art, ".//PubDate/Year")
        month = _text(art, ".//PubDate/Month") or "01"
        day = _text(art, ".//PubDate/Day") or "01"
        # Months sometimes come as "Jan", "Feb" — normalize crudely
        month_map = {
            "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04",
            "May": "05", "Jun": "06", "Jul": "07", "Aug": "08",
            "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
        }
        month = month_map.get(month, month if month.isdigit() else "01")
        published_date = f"{year}-{month.zfill(2)}-{day.zfill(2)}" if year else None

        journal = _text(art, ".//Journal/Title")
        doi = ""
        for id_node in art.xpath(".//ArticleId"):
            if id_node.get("IdType") == "doi":
                doi = id_node.text or ""
                break

        keywords = [
            _text(kw, ".") for kw in art.xpath(".//MeshHeading/DescriptorName")
        ]
        keywords = [k for k in keywords if k]

# Detect tier from journal/keywords
        journal_lower = (journal or "").lower()
        keywords_lower = " ".join(keywords).lower()

        if "cochrane database" in journal_lower:
            tier = 2
            authority = "Cochrane"
        elif "systematic review" in keywords_lower or "meta-analysis" in keywords_lower:
            tier = 2
            authority = "Systematic Review"
        else:
            tier = 3
            authority = "PubMed"

        articles.append(Article(
            source_id=pmid,
            source="pubmed",
            url=f"{PUBMED_URL}/{pmid}/",
            title=title,
            abstract=abstract,
            authors=authors,
            published_date=published_date,
            journal=journal,
            doi=doi,
            keywords=keywords,
            source_tier=tier,
            source_authority=authority,
        ))

    return articles


async def fetch_pubmed(query: str, max_results: int = 20) -> list[Article]:
    """Fetch up to `max_results` articles matching `query` from PubMed.

    Returns articles that have a non-empty abstract.
    """
    async with httpx.AsyncClient() as client:
        pmids = await _esearch(client, query, max_results)
        if not pmids:
            return []
        xml = await _efetch(client, pmids)
        return _parse_xml(xml)