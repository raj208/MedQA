"""
MedQA Architecture Document — PDF builder.

Produces a serious technical document for senior-engineer-interview audience.
Uses ReportLab Platypus for proper typography, page breaks, code blocks, etc.
"""

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm, mm
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
    KeepTogether, Preformatted, ListFlowable, ListItem, HRFlowable
)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

# ============================================================================
# Style definitions
# ============================================================================

# Color palette — matches the app's design language
COLOR_PRIMARY = HexColor("#1e3a5f")       # deep navy (tier 1)
COLOR_ACCENT = HexColor("#2c5282")        # medium blue
COLOR_TEXT = HexColor("#1a1a1a")
COLOR_MUTED = HexColor("#666666")
COLOR_CODE_BG = HexColor("#f5f5f5")
COLOR_CODE_BORDER = HexColor("#e0e0e0")
COLOR_NOTE_BG = HexColor("#fff8e1")
COLOR_NOTE_BORDER = HexColor("#f59e0b")
COLOR_TABLE_HEADER = HexColor("#1e3a5f")
COLOR_TABLE_ALT = HexColor("#f7f7f5")

styles = getSampleStyleSheet()

# Title page
title_style = ParagraphStyle(
    'CustomTitle', parent=styles['Title'],
    fontName='Helvetica-Bold', fontSize=32, leading=40,
    textColor=COLOR_PRIMARY, spaceAfter=20, alignment=TA_LEFT
)
subtitle_style = ParagraphStyle(
    'Subtitle', parent=styles['Normal'],
    fontName='Helvetica', fontSize=14, leading=20,
    textColor=COLOR_MUTED, spaceAfter=12, alignment=TA_LEFT
)
title_meta_style = ParagraphStyle(
    'TitleMeta', parent=styles['Normal'],
    fontName='Helvetica', fontSize=10, leading=14,
    textColor=COLOR_MUTED, alignment=TA_LEFT
)

# Section headings
h1_style = ParagraphStyle(
    'H1', parent=styles['Heading1'],
    fontName='Helvetica-Bold', fontSize=22, leading=28,
    textColor=COLOR_PRIMARY, spaceBefore=24, spaceAfter=12,
    keepWithNext=1
)
h2_style = ParagraphStyle(
    'H2', parent=styles['Heading2'],
    fontName='Helvetica-Bold', fontSize=15, leading=20,
    textColor=COLOR_PRIMARY, spaceBefore=18, spaceAfter=8,
    keepWithNext=1
)
h3_style = ParagraphStyle(
    'H3', parent=styles['Heading3'],
    fontName='Helvetica-Bold', fontSize=12, leading=16,
    textColor=COLOR_ACCENT, spaceBefore=12, spaceAfter=6,
    keepWithNext=1
)

# Body
body_style = ParagraphStyle(
    'Body', parent=styles['Normal'],
    fontName='Helvetica', fontSize=10.5, leading=15,
    textColor=COLOR_TEXT, spaceAfter=10, alignment=TA_JUSTIFY
)

# Bullet list item
bullet_style = ParagraphStyle(
    'Bullet', parent=body_style,
    leftIndent=18, bulletIndent=6, spaceAfter=6,
    alignment=TA_LEFT
)

# Code block
code_style = ParagraphStyle(
    'Code', parent=styles['Code'],
    fontName='Courier', fontSize=8.5, leading=11,
    textColor=COLOR_TEXT, backColor=COLOR_CODE_BG,
    borderColor=COLOR_CODE_BORDER, borderWidth=0.5,
    borderPadding=8, leftIndent=0, rightIndent=0,
    spaceBefore=6, spaceAfter=12
)

# Note / callout
note_style = ParagraphStyle(
    'Note', parent=body_style,
    backColor=COLOR_NOTE_BG, borderColor=COLOR_NOTE_BORDER,
    borderWidth=0.5, borderPadding=10,
    leftIndent=0, rightIndent=0, spaceBefore=10, spaceAfter=12
)

# Table of contents
toc_h1 = ParagraphStyle('TOCH1', parent=body_style,
    fontName='Helvetica-Bold', fontSize=11, leading=15, leftIndent=0, spaceAfter=4)
toc_h2 = ParagraphStyle('TOCH2', parent=body_style,
    fontSize=10, leading=14, leftIndent=18, textColor=COLOR_TEXT, spaceAfter=2)


# ============================================================================
# Helper functions for content
# ============================================================================

def H1(text):
    return Paragraph(text, h1_style)

def H2(text):
    return Paragraph(text, h2_style)

def H3(text):
    return Paragraph(text, h3_style)

def P(text):
    return Paragraph(text, body_style)

def Code(text):
    # Escape XML special chars; reportlab Preformatted handles whitespace
    return Preformatted(text, code_style)

def Note(text):
    return Paragraph(text, note_style)

def BulletList(items, style=None):
    style = style or bullet_style
    bullets = [ListItem(Paragraph(item, style), leftIndent=18, value='bullet')
               for item in items]
    return ListFlowable(bullets, bulletType='bullet', start='circle',
                        leftIndent=18, bulletFontSize=8)

def SimpleTable(rows, col_widths=None, header_row=True):
    """Build a clean table. rows is list of lists."""
    t = Table(rows, colWidths=col_widths, hAlign='LEFT')
    style_cmds = [
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9.5),
        ('TEXTCOLOR', (0, 0), (-1, -1), COLOR_TEXT),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.25, COLOR_CODE_BORDER),
    ]
    if header_row:
        style_cmds += [
            ('BACKGROUND', (0, 0), (-1, 0), COLOR_TABLE_HEADER),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ]
    t.setStyle(TableStyle(style_cmds))
    return t

def HR():
    return HRFlowable(width="100%", thickness=0.5, color=COLOR_CODE_BORDER,
                      spaceBefore=8, spaceAfter=8)


# ============================================================================
# Page numbering and header
# ============================================================================

class PageNumCanvas(canvas.Canvas):
    """Adds page numbers and a footer to every page after the title page."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pages = []

    def showPage(self):
        self.pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        page_count = len(self.pages)
        for i, page in enumerate(self.pages, start=1):
            self.__dict__.update(page)
            if i > 1:  # skip page numbering on title page
                self._draw_footer(i, page_count)
            super().showPage()
        super().save()

    def _draw_footer(self, page_num, total):
        self.setFont("Helvetica", 8)
        self.setFillColor(COLOR_MUTED)
        # left: doc title; right: page X of Y
        self.drawString(2 * cm, 1.2 * cm,
                        "MedQA — Architecture & Design Document")
        self.drawRightString(A4[0] - 2 * cm, 1.2 * cm,
                             f"Page {page_num - 1} of {total - 1}")


# ============================================================================
# Document content
# ============================================================================

story = []

# ---------------------------------------------------------------------------
# Title page
# ---------------------------------------------------------------------------
story += [
    Spacer(1, 4 * cm),
    Paragraph("MedQA", title_style),
    Paragraph("Architecture & Design Document",
              ParagraphStyle('SubT', parent=title_style,
                             fontSize=20, textColor=COLOR_ACCENT, spaceAfter=30)),
    Spacer(1, 0.4 * cm),
    Paragraph(
        "An evidence-based clinical Q&amp;A system with multi-source retrieval, "
        "tier-aware synthesis, conflict detection, and a defense-in-depth "
        "approach to hallucination prevention.",
        ParagraphStyle('Abstract', parent=body_style, fontSize=12,
                       leading=18, textColor=COLOR_TEXT, alignment=TA_LEFT)
    ),
    Spacer(1, 6 * cm),
    Paragraph("Document type: Technical architecture &amp; design rationale",
              title_meta_style),
    Paragraph("Audience: Senior engineering review",
              title_meta_style),
    Paragraph("Status: Prototype (hackathon build)",
              title_meta_style),
    PageBreak(),
]

# ---------------------------------------------------------------------------
# Table of contents (manual — ReportLab's auto TOC is finicky)
# ---------------------------------------------------------------------------
story += [
    H1("Table of Contents"),
    Spacer(1, 0.3 * cm),
]

toc_entries = [
    ("1.  Document Purpose &amp; Scope", "h1"),
    ("2.  Problem Statement &amp; Constraints", "h1"),
    ("    2.1  The clinical context", "h2"),
    ("    2.2  Functional requirements", "h2"),
    ("    2.3  Non-functional requirements", "h2"),
    ("    2.4  The five constraints that shaped everything", "h2"),
    ("3.  System Overview", "h1"),
    ("    3.1  High-level architecture", "h2"),
    ("    3.2  Two systems, one vector database", "h2"),
    ("    3.3  Runtime data flow, end to end", "h2"),
    ("4.  The Defense-in-Depth Philosophy", "h1"),
    ("    4.1  Why a single guardrail isn't enough", "h2"),
    ("    4.2  The five layers", "h2"),
    ("    4.3  How layers interact &amp; where the failure modes go", "h2"),
    ("5.  Component Deep Dives", "h1"),
    ("    5.1  Ingestion layer", "h2"),
    ("    5.2  Source tiering scheme", "h2"),
    ("    5.3  Article schema &amp; normalisation", "h2"),
    ("    5.4  Chunking strategy", "h2"),
    ("    5.5  Embedding model selection", "h2"),
    ("    5.6  Vector store: ChromaDB", "h2"),
    ("    5.7  Retrieval &amp; tier-aware re-ranking", "h2"),
    ("    5.8  LLM synthesis &amp; the grounded prompt", "h2"),
    ("    5.9  Conflict detection", "h2"),
    ("    5.10 Citation guardrail (NLI verification)", "h2"),
    ("    5.11 Clarifying questions &amp; reformulations", "h2"),
    ("6.  Key Decisions: Why This, Not That", "h1"),
    ("    6.1  Embedding model: BGE-small over PubMedBERT", "h2"),
    ("    6.2  Vector DB: ChromaDB over Pinecone/Qdrant", "h2"),
    ("    6.3  LLM: GPT-4o-mini over GPT-4o", "h2"),
    ("    6.4  Conflict detection: in-prompt over pairwise NLI", "h2"),
    ("    6.5  Hand-curated guidelines over PDF ingestion", "h2"),
    ("    6.6  Single-query model over multi-turn chat", "h2"),
    ("    6.7  Regex over LLM self-report for citation extraction", "h2"),
    ("7.  Failure Modes &amp; Recovery", "h1"),
    ("8.  Latency Budget", "h1"),
    ("9.  Security &amp; Privacy Considerations", "h1"),
    ("10. Honest Limitations", "h1"),
    ("11. Production Roadmap", "h1"),
    ("12. Closing Notes", "h1"),
]
for title, level in toc_entries:
    style = toc_h1 if level == "h1" else toc_h2
    story.append(Paragraph(title, style))

story.append(PageBreak())

# ---------------------------------------------------------------------------
# Section 1: Document Purpose & Scope
# ---------------------------------------------------------------------------
story += [
    H1("1. Document Purpose &amp; Scope"),

    P("This document is a complete architectural and design rationale for "
      "MedQA, a prototype evidence-based clinical Q&amp;A system. It is "
      "written for a senior engineering audience and assumes familiarity with "
      "production ML systems, retrieval-augmented generation (RAG) patterns, "
      "and the operational concerns of LLM-based applications. Concepts are "
      "explained from first principles where they intersect non-obviously with "
      "the design (for example, why we picked one embedding model over another); "
      "concepts that any senior engineer is expected to know (HTTP, JSON, "
      "Python's async model) are not."),

    P("The document covers what the system does, how it does it, and — most "
      "importantly — <b>why it was designed this way and not some other way</b>. "
      "Many of the interesting engineering choices here are not visible in the "
      "code or running system; they are reflected only in what the system <i>does "
      "not do</i>. Sections 6 and 10 are devoted to making those invisible "
      "decisions visible."),

    P("Out of scope: full code listings (the repository is the source of "
      "truth), exhaustive API reference (FastAPI's auto-generated OpenAPI docs "
      "fill that role), and operational runbooks (this is a prototype, not a "
      "deployed service)."),

    H2("1.1 Reading guide"),
    P("Sections 2 through 5 are a linear walkthrough of the system from "
      "constraints to components. Section 6 is the most important section for "
      "interview discussion — it answers \"why this and not that\" for every "
      "non-obvious decision. Sections 7 through 9 cover operational concerns. "
      "Section 10 lists what the system <i>does not</i> handle and what would "
      "change for production. Section 11 sketches the production roadmap."),

    P("If you are pressed for time, read sections 2.4, 4, 6, and 10. Those "
      "four sections contain the engineering judgment in this project; the "
      "rest is implementation detail."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 2: Problem Statement & Constraints
# ---------------------------------------------------------------------------
story += [
    H1("2. Problem Statement &amp; Constraints"),

    H2("2.1 The clinical context"),
    P("The system was built to address a specific gap in clinical practice: "
      "doctors cannot keep up with rapidly evolving medical literature while "
      "also seeing patients. The volume of new medical research published "
      "annually exceeds what any individual clinician can read. When a doctor "
      "encounters an unfamiliar question — \"is this drug safe in pregnancy?\", "
      "\"what is the current first-line for resistant hypertension?\" — they "
      "have a few imperfect options: search Google (which mixes authoritative "
      "and dubious sources), use UpToDate (excellent but expensive and "
      "subscription-walled), ask a colleague (slow, error-prone), or consult "
      "primary literature directly (time-prohibitive at the bedside)."),

    P("MedQA's hypothesis is that an AI system can do better, but only if it "
      "is held to a standard appropriate for clinical decision support: every "
      "claim must be sourced, the system must abstain when it does not know, "
      "and source authority must be visible. A system that confidently "
      "fabricates a treatment plan is dangerous; a system that refuses to "
      "answer until it has evidence is useful. This is the philosophical "
      "starting point for every architectural choice that follows."),

    H2("2.2 Functional requirements"),
    P("As specified, the system must:"),
    BulletList([
        "Accept a free-text clinical question from a doctor.",
        "Return a synthesized, evidence-based answer in plain clinical language.",
        "Source every claim from a trusted medical corpus (PubMed, BMJ, "
        "Cochrane, ICMR, Association of Physicians of India, WHO, NICE, IMA, "
        "or comparable).",
        "Display clickable citations for every claim, taking the doctor to "
        "the original source.",
        "Detect and surface disagreement between sources when authoritative "
        "guidelines diverge.",
        "Refuse to answer (abstain) when evidence is insufficient or sources "
        "are critically contradictory.",
        "Suggest follow-up questions on success and reformulations on failure.",
    ]),

    H2("2.3 Non-functional requirements"),
    BulletList([
        "<b>Latency:</b> answer in 1&ndash;2 minutes maximum, ideally under one minute.",
        "<b>Reliability:</b> near-zero hallucination &mdash; no fabricated drug "
        "names, dosages, or guideline references, even when the LLM \"knows\" "
        "the answer from training data.",
        "<b>Transparency:</b> when the system abstains, the user must see "
        "<i>why</i>; when sources disagree, the user must see <i>how the "
        "system resolved it</i>.",
        "<b>Auditability:</b> every answer must be traceable to specific "
        "passages in specific source articles. \"The model said so\" is not "
        "an acceptable provenance.",
        "<b>Scope honesty:</b> the system must not invent answers when its "
        "corpus does not cover the topic. Confident errors are worse than "
        "abstention.",
    ]),

    H2("2.4 The five constraints that shaped everything"),
    P("Stripping the requirements down, five constraints did the heavy lifting "
      "in shaping the architecture. Every component design choice can be "
      "traced back to at least one of these:"),

    H3("Constraint 1: Zero hallucination is non-negotiable"),
    P("This is the constraint that distinguishes a clinical decision-support "
      "tool from a chatbot. A general-purpose LLM, even at the frontier, will "
      "occasionally produce confidently-stated medical claims that are wrong "
      "in subtle ways &mdash; a near-correct dosage, a plausible-sounding drug "
      "interaction that does not exist, a guideline reference that does not "
      "say what the LLM claims it says. In a clinical context, these failure "
      "modes are not acceptable. The architecture had to make hallucination "
      "either impossible (preferred) or detectable (acceptable fallback)."),

    P("This single constraint is responsible for: retrieval-augmented "
      "generation as the core pattern, the strict grounded prompt, the "
      "INSUFFICIENT_EVIDENCE sentinel, the NLI-based citation verification, "
      "the score-floor pre-LLM abstention, the uncited-claim audit, and the "
      "general philosophy of layered defense. Every layer was added because a "
      "previous layer alone was insufficient to guarantee zero hallucination."),

    H3("Constraint 2: Sources must be authoritative and visible"),
    P("\"Trusted sources\" is not just an input constraint &mdash; it shapes "
      "the output. The doctor must be able to see, on the answer screen, "
      "which authority said what. This drove the source tiering system, the "
      "tier-aware re-ranking, the visible badges in the UI, and the "
      "conflict-detection mechanism (which only makes sense if sources are "
      "named and ranked)."),

    H3("Constraint 3: Latency budget of 60&ndash;120 seconds"),
    P("This is generous. Most RAG systems answer in under 10 seconds, so the "
      "constraint allowed us to add expensive verification steps (NLI checking, "
      "structured JSON parsing, conflict detection, follow-up generation) "
      "without rushing them. Practically, our pipeline completes in 5&ndash;15 "
      "seconds typical, leaving substantial headroom for retries, fallbacks, "
      "or future feature additions."),

    H3("Constraint 4: Doctors are not chatbot users"),
    P("Doctors do not want to chat. They want to ask a question, get an "
      "evidence-based answer, and move on. This drove the single-query design "
      "(not multi-turn), the deliberate restraint on clarifying questions "
      "(only when truly needed), and the principle that follow-ups are <i>fresh "
      "queries</i>, not appended turns in a conversation. Multi-turn "
      "conversation also makes hallucination control harder &mdash; context "
      "drifts, earlier turns contaminate later ones, and the citation "
      "guardrail must verify across turn boundaries. Single-shot Q&amp;A is "
      "both more user-appropriate and more verifiable."),

    H3("Constraint 5: Demo viability vs. production correctness"),
    P("This was the constraint added late in the build, when the project "
      "shifted from \"prototype\" to \"hackathon demo with judges.\" Some "
      "design choices were deliberately demo-optimized: hand-curated "
      "guideline excerpts instead of real PDF ingestion, in-prompt conflict "
      "detection instead of pairwise NLI, simple tier-weighted re-ranking "
      "instead of a learned ranker. Section 6 documents each of these "
      "explicitly. The architecture was kept clean enough that production "
      "versions of these components can drop in without changes elsewhere."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 3: System Overview
# ---------------------------------------------------------------------------
story += [
    H1("3. System Overview"),

    H2("3.1 High-level architecture"),
    P("MedQA is structured as two loosely-coupled subsystems sharing one "
      "vector database:"),

    P("<b>The offline ingestion pipeline</b> runs on a schedule (or manually). "
      "It pulls documents from PubMed, Europe PMC, and a curated corpus of "
      "authoritative guidelines (WHO, NICE, ICMR, IMA, Cochrane), normalises "
      "them into a common schema with source-tier metadata, chunks them into "
      "passages, embeds each chunk, and writes everything into ChromaDB. This "
      "subsystem is read-heavy on external APIs and write-heavy on the local "
      "vector store. It does no real-time work and the doctor never waits on it."),

    P("<b>The runtime query pipeline</b> is the path a doctor's query takes. "
      "It runs as an HTTP request through a FastAPI service: clarification "
      "check, retrieval, tier-aware re-ranking, score-floor abstention, "
      "LLM synthesis with conflict detection, citation guardrail, and "
      "follow-up/reformulation generation. This subsystem is read-only on the "
      "vector database, latency-sensitive, and stateless (each query is "
      "independent)."),

    P("Both subsystems share the same Python codebase but execute in "
      "different processes and at different cadences. The only contract "
      "between them is the chunk schema persisted in ChromaDB &mdash; "
      "described in section 5.3."),

    H2("3.2 Two systems, one vector database"),
    P("This separation matters because the failure modes of the two systems "
      "are fundamentally different. Ingestion failures are operational "
      "(an API is down, a PDF is malformed, the embedding model is missing) "
      "and can be retried offline. Query-time failures are user-facing "
      "(latency spikes, LLM timeouts, malformed JSON) and must be handled "
      "gracefully in the moment, with clear messaging to the doctor. Mixing "
      "these would couple their reliability, latency, and resource profiles "
      "in painful ways."),

    P("This also enables a clean deployment model. In production, ingestion "
      "would run as a scheduled job (cron, Kubernetes CronJob, or similar) "
      "while the query pipeline runs as a long-lived web service that "
      "auto-scales independently of ingestion load. The vector DB sits in "
      "the middle as durable shared state."),

    H2("3.3 Runtime data flow, end to end"),
    P("A single answer request flows through these stages, in order. "
      "Numbers in parentheses are typical wall-clock contributions to a "
      "successful response."),

    BulletList([
        "<b>HTTP receipt &amp; validation (~1&nbsp;ms).</b> FastAPI parses "
        "the JSON body, validates against the Pydantic <code>AnswerRequest</code> "
        "schema (query length 3&ndash;500 chars, top_k 1&ndash;10), and "
        "rejects malformed requests with a 422 before any expensive work runs.",

        "<b>Clarification check (~500&ndash;1000&nbsp;ms).</b> The clarifier "
        "module makes a small LLM call to decide whether the query has enough "
        "specificity to retrieve well. If a critical clinical detail is "
        "missing (\"treatment for fever\" without an age), the response is a "
        "structured clarifying question with tappable options instead of an "
        "answer. Most queries skip this step in practice; the bias is to "
        "answer rather than nag.",

        "<b>Retrieval (~100&ndash;300&nbsp;ms).</b> The query is embedded "
        "with the BGE-small sentence-transformer, and a similarity search "
        "is run against ChromaDB returning the top 3 &times; <i>k</i> "
        "candidates by cosine similarity.",

        "<b>Tier-aware re-ranking (~1&nbsp;ms).</b> Each candidate's "
        "similarity is multiplied by a tier weight (Tier 1: 1.15, Tier 2: 1.08, "
        "Tier 3: 1.0, Tier 4: 0.92), then re-sorted, and the top <i>k</i> are "
        "kept. This lifts authoritative guidelines above same-relevance "
        "research articles, but does not let an irrelevant guideline crowd out "
        "a clearly relevant research article.",

        "<b>Score-floor abstention check (~0&nbsp;ms).</b> If the top "
        "post-rerank score is below 0.55, the system abstains immediately "
        "without calling the LLM, returning the abstention message and "
        "reformulation suggestions. This saves LLM cost and latency on "
        "obviously-hopeless queries.",

        "<b>LLM synthesis with conflict detection (~3000&ndash;7000&nbsp;ms).</b> "
        "GPT-4o-mini is called once with a structured-JSON system prompt that "
        "asks for an answer, the cited indices, and any detected conflicts. "
        "Temperature is 0.0 for determinism. The response is parsed defensively "
        "&mdash; malformed JSON falls through to abstention.",

        "<b>Citation guardrail (~3000&ndash;6000&nbsp;ms).</b> Each cited claim "
        "in the answer is checked against its source chunk using a DeBERTa-based "
        "NLI model. Claims with low entailment scores are flagged. Sentences "
        "without citations are audited for clinical content (a sentence claiming "
        "\"first-line is X\" with no citation is suspicious). If too many claims "
        "fail or there are uncited clinical sentences (and no surfaced conflicts "
        "to ground them), the system abstains.",

        "<b>Follow-up generation (~500&ndash;1500&nbsp;ms).</b> On successful "
        "answers only, a second small LLM call generates 2&ndash;3 follow-up "
        "questions tailored to the original query. On abstention, "
        "reformulation suggestions are generated instead.",

        "<b>Response assembly &amp; return (~1&nbsp;ms).</b> Citations are "
        "deduplicated and ordered by index, conflicts are normalised, "
        "diagnostics are populated, and the response is serialised back to "
        "JSON.",
    ]),

    P("The frontend then renders this in the browser: source diversity "
      "summary, the answer with inline citation markers, the conflict callout "
      "(if any), the citation list with tier badges, and the follow-up "
      "buttons. Total wall-clock time from \"Get answer\" click to rendered "
      "response is typically 8&ndash;15 seconds for successful answers, "
      "under 1 second for score-floor abstentions."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 4: Defense-in-Depth
# ---------------------------------------------------------------------------
story += [
    H1("4. The Defense-in-Depth Philosophy"),

    H2("4.1 Why a single guardrail isn't enough"),
    P("If you ask any team building an LLM-grounded system how they prevent "
      "hallucination, the most common answer is some version of \"we use a "
      "good system prompt and we tell the model to cite sources.\" This works "
      "most of the time. It does not work all of the time, and in clinical "
      "decision support, \"most\" is not enough."),

    P("There are at least four distinct ways an LLM-grounded system can "
      "hallucinate, and a single defense addresses at most two of them. The "
      "concrete failure modes:"),

    BulletList([
        "<b>Outright fabrication.</b> The LLM produces a claim with a "
        "citation, but the cited passage does not contain that claim. The "
        "citation looks legitimate; the content is invented.",

        "<b>Soft hallucination.</b> The LLM weaves in an extra sentence with "
        "a plausible-sounding clinical fact that has no citation. The reader "
        "doesn't notice the missing citation; the fact is wrong or unsupported.",

        "<b>Confidence on weak evidence.</b> Retrieval returned chunks that "
        "are tangentially related but don't actually answer the question. "
        "The LLM stretches them into a confident-looking answer instead of "
        "abstaining.",

        "<b>Citation drift.</b> The LLM cites <code>[3]</code> but the claim "
        "actually came from <code>[1]</code>. The information is correct; "
        "the provenance is wrong, which makes verification by the doctor fail.",
    ]),

    P("A grounded system prompt addresses the first failure mode well and "
      "the third failure mode imperfectly. It does little against the second "
      "(the LLM doesn't know it's hallucinating) and the fourth (the LLM is "
      "trying its best to cite). Each failure mode needs its own defense."),

    H2("4.2 The five layers"),
    P("MedQA implements five layers of defense, each addressing different "
      "failure modes. The layers are evaluated in order; if any layer fires, "
      "the system either abstains or downgrades the answer."),

    Spacer(1, 0.2 * cm),
    SimpleTable([
        ["#", "Layer", "Catches", "Cost"],
        ["1", "Score-floor pre-LLM abstention",
         "Hopeless retrievals",
         "Free (skips LLM call)"],
        ["2", "Grounded synthesis prompt",
         "Outright fabrication, mostly",
         "1 LLM call"],
        ["3", "LLM self-abstention sentinel",
         "Confidence on weak evidence",
         "0 (same call as layer 2)"],
        ["4", "NLI claim verification",
         "Citation drift, soft fabrication",
         "1 NLI inference per claim"],
        ["5", "Uncited-claim audit",
         "Soft hallucination",
         "Regex parsing only"],
    ], col_widths=[1*cm, 5*cm, 6*cm, 4.5*cm]),
    Spacer(1, 0.2 * cm),

    H3("Layer 1: Score-floor pre-LLM abstention"),
    P("Before calling the LLM at all, the system checks whether retrieval "
      "found anything plausibly relevant. If the top post-rerank similarity "
      "score is below 0.55, the system returns the abstention message "
      "immediately. The LLM is never called, no money is spent, and the user "
      "sees a fast \"insufficient evidence\" response with reformulation "
      "suggestions."),

    P("This layer is cheap and catches a large fraction of hopeless queries "
      "&mdash; nonsense input, off-topic questions, questions for which our "
      "corpus has no coverage. The threshold of 0.55 was tuned empirically: "
      "it sits below the score we observed for tangentially-related queries "
      "(\"best pizza recipe\" was returning food-adjacent gastroenterology "
      "articles at ~0.75) so those still pass through to higher layers, but "
      "above the score we see for genuinely random nonsense. This calibration "
      "is one of the trickier parts of the system &mdash; section 5.5 covers "
      "the embedding model selection that made it possible at all."),

    H3("Layer 2: Grounded synthesis prompt"),
    P("The system prompt to GPT-4o-mini contains a strict set of rules: "
      "use ONLY the provided passages, cite every claim, never invent drug "
      "names or dosages, output INSUFFICIENT_EVIDENCE if the passages don't "
      "support an answer. The prompt also includes the source tier of each "
      "passage in the format <code>TIER 1 | Source: WHO</code> so the model "
      "can prioritise authoritative sources naturally."),

    P("The prompt is the single most important piece of code in the system. "
      "Section 5.8 shows the actual text and explains each clause. "
      "Empirically, this layer alone catches the majority of fabrication "
      "attempts &mdash; modern frontier models follow strict prompts well "
      "when the prompt is unambiguous. But it doesn't catch all of them, "
      "which is why we need the next three layers."),

    H3("Layer 3: LLM self-abstention sentinel"),
    P("Embedded in the synthesis prompt is the instruction: if you cannot "
      "answer with the provided passages, output the literal string "
      "<code>INSUFFICIENT_EVIDENCE</code> and nothing else. This is "
      "deliberately a sentinel string, not a free-form refusal like \"I'm "
      "sorry, I don't have enough information.\" Free-form refusals are a "
      "nightmare to detect reliably because they can be phrased a hundred "
      "different ways. A literal sentinel string is one regex check away "
      "from being parseable with 100% reliability."),

    P("This layer specifically addresses confidence on weak evidence. The "
      "LLM is reading the passages directly and is in the best position to "
      "judge whether they answer the question. The prompt explicitly tells "
      "it: \"a short answer that says INSUFFICIENT_EVIDENCE is a SUCCESS. A "
      "confident answer based on your training data is a FAILURE.\" Without "
      "this framing, GPT-family models default to being helpful and will "
      "stretch weak passages into confident answers."),

    H3("Layer 4: NLI claim verification"),
    P("After the LLM produces an answer, every cited claim is checked "
      "against its source chunk using a Natural Language Inference model "
      "(DeBERTa-v3 fine-tuned on MNLI/FEVER/ANLI). The check asks: does "
      "the cited passage <i>entail</i> the claim? An entailment probability "
      "below 0.5 marks the claim as unsupported."),

    P("This is the layer that catches citation drift and the more subtle "
      "fabrications. It is also the most expensive layer &mdash; one NLI "
      "inference per cited claim, and a typical answer has 5&ndash;10 "
      "claims, so this adds 1&ndash;3 seconds of CPU work. It is worth it "
      "because no other layer addresses these failure modes; the prompt "
      "alone cannot prevent the LLM from confusing which passage said what."),

    H3("Layer 5: Uncited-claim audit"),
    P("The final layer parses the answer with a regex, finds sentences that "
      "<i>have no citation marker</i>, filters out structural sentences "
      "(\"In summary,\" \"However,\" short transitions), and flags the "
      "remainder as suspicious. A sentence asserting a clinical fact with "
      "no <code>[N]</code> attached is, by the rules of our prompt, a "
      "violation."),

    P("This catches the soft-hallucination failure mode where the LLM "
      "produces a fully cited answer plus one extra sentence with an "
      "uncited \"by the way\" fact. It is regex parsing only, so it is "
      "essentially free."),

    H2("4.3 How layers interact &amp; where the failure modes go"),
    P("The layers are not independent. Each one is targeted at a specific "
      "failure mode, and the system's overall reliability is the product of "
      "the layers' coverage, not the sum. A claim must survive every relevant "
      "layer to make it into the final answer."),

    P("During development, the layered design also produced one interesting "
      "interaction worth flagging: when we added conflict detection in step "
      "10, the conflict-aware synthesis prompt sometimes produced sentences "
      "like \"WHO and NICE differ on this point\" that don't carry a citation "
      "because the conflict itself spans multiple sources. The uncited-claim "
      "audit (layer 5) was flagging these as hallucinations, even though they "
      "are grounded by the structured <code>conflicts</code> array in the "
      "response. The fix: when conflicts are surfaced, we treat the conflicts "
      "array as legitimate grounding for meta-statements about the conflicts. "
      "This kind of layer interaction is exactly the reason to be explicit "
      "about each layer's purpose &mdash; otherwise you get false positives "
      "or false negatives that are very hard to debug."),

    Note(
        "<b>An important honesty note.</b> Defense in depth does not "
        "guarantee zero hallucination. It dramatically reduces the rate of "
        "undetected hallucination &mdash; in our testing, we have not "
        "produced a confidently-stated unsupported claim in dozens of "
        "queries &mdash; but the system can still fail in ways no layer "
        "catches. Section 10 lists these explicitly. \"Near-zero\" is the "
        "honest target; \"zero\" is what we tell users we strive for, knowing "
        "it is asymptotic."
    ),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 5: Component Deep Dives
# ---------------------------------------------------------------------------
story += [
    H1("5. Component Deep Dives"),

    P("This section walks through each architectural component in execution "
      "order, from ingestion to UI rendering. For each component, the "
      "discussion covers what it does, the data it produces or consumes, and "
      "the design choices that shape its behavior. Code snippets appear only "
      "for the components where the implementation detail is itself "
      "interesting (the synthesis prompt, the NLI verifier, the chunker). "
      "For everything else, the repository is the source of truth."),

    H2("5.1 Ingestion layer"),

    P("The ingestion layer fetches medical literature from external sources "
      "and produces a normalised stream of <code>Article</code> objects. "
      "Three sources are wired in: PubMed (via NCBI's E-utilities REST API), "
      "Europe PMC (via its REST API), and a curated guidelines corpus "
      "(local JSON file). The PubMed and Europe PMC adapters are async, "
      "use exponential backoff retry via <code>tenacity</code>, and respect "
      "rate limits politely. The curated adapter is a synchronous file read."),

    P("Each adapter exports a single function with the signature "
      "<code>async def fetch_X(query, max_results) -&gt; list[Article]</code> "
      "(or <code>fetch_curated()</code> for the static source). The "
      "orchestrator in <code>app/ingestion/run.py</code> calls each adapter "
      "for each seed query, deduplicates the results across sources by DOI "
      "or source ID, and writes one JSON file per article to "
      "<code>data/raw/</code>."),

    P("Three deliberate design decisions in this layer:"),

    BulletList([
        "<b>Adapters are independent.</b> Each fetcher knows nothing about "
        "the others. Adding a new source &mdash; ICMR PDFs, IMA newsletters, "
        "Cochrane direct &mdash; means writing one new adapter and "
        "registering it in the orchestrator. Nothing downstream changes.",

        "<b>Failures are local.</b> If PubMed is down, the run continues "
        "with Europe PMC and curated. If a single article fails to parse, "
        "it is logged and skipped. The run never aborts because of one "
        "bad source.",

        "<b>Articles without abstracts are dropped.</b> A retrieval system "
        "with no text to retrieve is useless, so abstract-less PubMed "
        "entries (typically books, editorials, and structured-data records) "
        "are filtered at ingestion time. This keeps the corpus dense and "
        "the retrieval index clean.",
    ]),

    P("Section 6.5 explains why the curated guidelines corpus exists in "
      "this form (hand-edited JSON) rather than being a real PDF ingestion "
      "pipeline."),

    H2("5.2 Source tiering scheme"),

    P("Every article carries an integer <code>source_tier</code> field "
      "(1 through 4) and a <code>source_authority</code> string (e.g., "
      "\"WHO\", \"NICE\", \"PubMed\"). The tiering scheme is:"),

    SimpleTable([
        ["Tier", "Content type", "Examples", "Display label"],
        ["1", "Clinical guidelines from major bodies",
         "WHO, NICE, ICMR, IMA, AHA, AAP",
         "Clinical Guideline"],
        ["2", "Systematic reviews / meta-analyses",
         "Cochrane, MEDLINE-indexed reviews",
         "Systematic Review"],
        ["3", "Peer-reviewed research articles",
         "Most PubMed / Europe PMC content",
         "Research Article"],
        ["4", "Other peer-reviewed content",
         "Case reports, editorials, narrative reviews",
         "Other"],
    ], col_widths=[1.2*cm, 5*cm, 5.8*cm, 4.5*cm]),

    Spacer(1, 0.3 * cm),

    P("The tier is set during ingestion and follows the chunk through every "
      "downstream component. The PubMed and Europe PMC fetchers detect "
      "Cochrane reviews and meta-analyses by journal name and keywords, "
      "promoting them from the default tier 3 to tier 2. The curated source "
      "explicitly sets tier 1 for guidelines."),

    P("This tiering is used in two places: tier-aware re-ranking at "
      "retrieval time (section 5.7) and tier-prioritised synthesis at "
      "answer time (section 5.8). The same metadata also drives the visible "
      "tier badges on each citation in the UI &mdash; doctors see at a "
      "glance whether the answer is grounded in a WHO guideline or a single "
      "research paper."),

    P("A note on the cleanliness of the scheme: medical evidence hierarchies "
      "are an active topic in evidence-based medicine, and our 4-tier scheme "
      "is a deliberate simplification of the more nuanced GRADE methodology. "
      "Section 10 discusses what a production version would look like."),

    H2("5.3 Article schema &amp; normalisation"),

    P("The <code>Article</code> Pydantic model is the contract between "
      "ingestion adapters and everything downstream. Its fields are:"),

    Code("""class Article(BaseModel):
    source_id: str           # PMID, DOI, or curated key
    source: str              # "pubmed" | "europepmc" | "who" | etc.
    url: str                 # for clickable citation
    title: str
    abstract: str
    authors: list[str]
    published_date: Optional[str]
    journal: Optional[str]
    doi: Optional[str]
    keywords: list[str]
    source_tier: SourceTier  # 1, 2, 3, or 4
    source_authority: str    # "WHO" | "PubMed" | etc.
    fetched_at: str"""),

    P("Two notes on the schema design. First, <code>source_id</code> is "
      "scoped to its source (PMID 12345 in PubMed and PMID 12345 in Europe "
      "PMC are the same article); deduplication uses (DOI, then source-id) as "
      "a fallback chain because DOIs are globally unique but not always "
      "present. Second, all fields except the booleans/lists are optional in "
      "spirit but are normalised to empty strings in ChromaDB metadata "
      "(section 5.6) because ChromaDB doesn't accept null values in the "
      "metadata layer."),

    H2("5.4 Chunking strategy"),

    P("After ingestion, articles are chunked into smaller passages for "
      "embedding. Chunking is sentence-aware: text is split on sentence "
      "boundaries (regex on <code>[.!?]</code> followed by whitespace and a "
      "capital letter), then sentences are grouped into chunks of "
      "approximately 350 tokens, with a 50-token overlap between consecutive "
      "chunks."),

    P("The token count is estimated as <code>chars / 4</code> &mdash; a "
      "good-enough heuristic that avoids pulling in a tokenizer dependency. "
      "Each chunk's title is prepended to its body, because biomedical "
      "embeddings benefit from having the document's topic explicitly "
      "available rather than implicit in the abstract."),

    P("Three design points worth flagging:"),

    BulletList([
        "<b>Why 350 tokens, not the embedding model's full 512 budget?</b> "
        "Smaller chunks produce more focused matches in retrieval. A 512-token "
        "chunk is often a full paragraph that mixes multiple sub-topics; a "
        "350-token chunk usually corresponds to a single coherent point. "
        "This helps both retrieval precision and the LLM's ability to cite "
        "specific claims to specific chunks.",

        "<b>Why 50-token overlap?</b> To avoid breaking a single claim "
        "across two chunks. Overlap means a sentence near a boundary appears "
        "in both adjacent chunks, so the embedding for either chunk can match "
        "a query about that sentence.",

        "<b>Why sentence-aware boundaries?</b> Arbitrary character splits "
        "create chunks that begin or end mid-sentence, which makes both "
        "embedding quality and human readability worse. Sentence boundaries "
        "produce chunks that read naturally when shown to a doctor as part "
        "of a citation snippet.",
    ]),

    P("Most articles in our corpus are abstract-only (title + ~250-word "
      "abstract), which produces 1&ndash;2 chunks per article. The longer "
      "curated guideline excerpts produce 3&ndash;5 chunks each."),

    H2("5.5 Embedding model selection"),

    P("This is one of the more interesting decisions in the system, and it "
      "involved one significant mid-build correction. The story is "
      "instructive."),

    P("<b>Initial choice: PubMedBERT.</b> The intuition was that a "
      "biomedical-domain-tuned sentence transformer "
      "(<code>pritamdeka/S-PubMedBert-MS-MARCO</code>) would outperform a "
      "general-purpose embedder on medical text. It is, after all, fine-tuned "
      "on biomedical content."),

    P("<b>The problem we discovered.</b> When testing retrieval quality, we "
      "ran a deliberately off-topic query (\"best pizza recipe\") expecting "
      "to see clearly low scores &mdash; the test was specifically designed "
      "to verify the system could detect irrelevance. Instead, the top "
      "result came back at cosine similarity <b>0.92</b>, almost identical "
      "to the score for genuinely on-topic queries. The model thought \"best "
      "pizza recipe\" was nearly identical to medical text about diabetes "
      "management."),

    P("This is a known artifact of narrowly-tuned embedding models. By "
      "training only on biomedical content, the model collapses everything "
      "into a tight cluster of \"medical-ish\" vectors. Cosine similarities "
      "all bunch up in the 0.85&ndash;0.95 range regardless of true topical "
      "relevance. The model lost the ability to discriminate between relevant "
      "and irrelevant queries &mdash; which directly undermines the "
      "score-floor abstention layer described in section 4.2."),

    P("<b>The fix: BGE-small.</b> We swapped to "
      "<code>BAAI/bge-small-en-v1.5</code>, a strong general-purpose "
      "sentence-transformer. It is smaller (130 MB vs 500 MB), faster "
      "(384-dim vs 768-dim vectors), and produces meaningfully wider score "
      "spreads. After re-embedding, the diabetes query scored 0.898 and the "
      "pizza query scored 0.750 &mdash; a clean ~0.15 gap that gives the "
      "abstention layer real signal to work with."),

    P("The lesson is broader than the specific model choice: <b>for "
      "retrieval, score discriminability matters as much as raw similarity "
      "quality</b>. A model that produces 0.93 for a great match and 0.91 "
      "for a poor match is harder to use than a model that produces 0.78 "
      "and 0.42. The score gap is what enables thresholding, abstention, "
      "and confidence calibration. Domain-tuned models are not always the "
      "right answer; sometimes a strong general model with good "
      "discriminability is more useful."),

    P("BGE-small was also the right speed/cost tradeoff. The 384-dim "
      "vectors are 2&times; faster to embed and search than 768-dim, the "
      "model fits comfortably in memory, and it consistently ranks at or "
      "near the top of the MTEB retrieval benchmark. We considered "
      "<code>bge-base</code> (768-dim, slightly higher quality) but the "
      "small model was sufficient for our corpus size."),

    H2("5.6 Vector store: ChromaDB"),

    P("ChromaDB is the local vector database. It runs in-process as a "
      "Python library, persists to disk in <code>.chroma/</code>, and "
      "exposes a simple API for upserting and querying embeddings with "
      "metadata. We use cosine distance (configured as "
      "<code>hnsw:space: cosine</code>) and convert ChromaDB's distance "
      "values to similarity in <code>[0, 1]</code> for downstream use "
      "(<code>similarity = 1 - distance/2</code>)."),

    P("Each chunk is stored with: a unique chunk ID "
      "(<code>{source}_{source_id}_chunk{N}</code>), the chunk text "
      "(stored as the document field), a 384-dim vector, and a metadata "
      "dictionary containing all the provenance fields (source, "
      "source_authority, source_tier, url, title, authors, journal, "
      "published_date, doi, chunk_index, total_chunks). ChromaDB's metadata "
      "values must be primitives (strings, numbers, booleans), so list "
      "fields like <code>authors</code> are flattened to comma-separated "
      "strings at upsert time and re-split when needed."),

    P("Chroma was chosen over Pinecone (cloud-only, costs money, complicates "
      "the prototype), Qdrant (excellent but requires Docker, adds operational "
      "complexity), and pgvector (good for production but heavier setup). "
      "For a prototype with ~2000 chunks, in-process Chroma is the right "
      "answer. Section 6.2 covers this decision in more detail."),

    H2("5.7 Retrieval &amp; tier-aware re-ranking"),

    P("Retrieval is two-stage: a similarity search returns over-fetched "
      "candidates from ChromaDB, then a tier-aware re-ranking step blends "
      "similarity with source authority and trims to the final top-<i>k</i>."),

    P("The over-fetch factor is 3&times;: if the request asks for top-5, we "
      "fetch 15 candidates from ChromaDB before re-ranking. This gives the "
      "re-ranker enough material to elevate authoritative sources without "
      "missing them entirely."),

    P("Re-ranking is intentionally simple. Each candidate's similarity score "
      "is multiplied by a tier weight:"),

    Code("""TIER_WEIGHTS = {1: 1.15, 2: 1.08, 3: 1.0, 4: 0.92}

# In query():
similarity = 1.0 - (distance / 2.0)
tier = int(meta.get("source_tier", 3))
boosted_score = similarity * TIER_WEIGHTS.get(tier, 1.0)

# Sort by boosted_score, take top_k"""),

    P("The weights are tuned so that a tier-1 guideline at similarity 0.75 "
      "(= boosted 0.86) outranks a tier-3 article at similarity 0.85 "
      "(= boosted 0.85), but a tier-1 guideline at similarity 0.50 cannot "
      "elbow out a tier-3 article at similarity 0.85. In other words, the "
      "weights provide a meaningful but bounded boost &mdash; they cannot "
      "make an irrelevant guideline beat a clearly-relevant research article."),

    P("We considered learned re-rankers (a cross-encoder like "
      "<code>ms-marco-MiniLM</code> trained to score query-document "
      "relevance), and they would likely improve quality. We did not "
      "implement one because the simple tier-weighted approach was "
      "sufficient for our corpus size and demo timeline, and because the "
      "behavior of weight tuning is far easier to explain to an interviewer "
      "or stakeholder than the behavior of a black-box re-ranker."),

    H2("5.8 LLM synthesis &amp; the grounded prompt"),

    P("Synthesis is a single OpenAI API call to <code>gpt-4o-mini</code> at "
      "<code>temperature=0.0</code>, using JSON mode "
      "(<code>response_format={\"type\": \"json_object\"}</code>) for "
      "deterministic structured output. The system prompt is the "
      "single most important piece of code in the project; here is its "
      "current form (V2):"),

    Code('''SYSTEM_PROMPT_V2 = """You are a clinical evidence assistant
helping a busy doctor. You synthesize answers from authoritative medical
passages while explicitly detecting and surfacing conflicts between sources.

Each passage is tagged with a TIER:
  Tier 1 = Clinical Guideline (WHO, NICE, ICMR, IMA, etc.) — HIGHEST AUTHORITY
  Tier 2 = Systematic Review (Cochrane, meta-analyses)
  Tier 3 = Research Article (peer-reviewed studies)
  Tier 4 = Other peer-reviewed content

Your task: produce a JSON object with three fields:
  `answer`, `cited_indices`, `conflicts`.

ABSOLUTE RULES (violating any is a critical failure):

1. Use ONLY information from the numbered passages. Never use your own
   training knowledge.

2. Every clinical claim in `answer` must be followed by a citation like
   [1] or [2, 3].

3. PRIORITIZE BY TIER. When passages agree, lead with the highest-tier
   source. When passages disagree, the higher-tier source's recommendation
   goes in the main answer; lower-tier dissent is mentioned briefly.

4. DETECT CONFLICTS. A conflict exists when two or more passages give
   meaningfully different recommendations on the same clinical question.
   Subtle wording differences are NOT conflicts.

5. ABSTAIN when:
   - Passages don't contain enough relevant information → output JSON
     with `answer: "INSUFFICIENT_EVIDENCE"`.
   - Two or more TIER-1 sources directly contradict each other on a
     critical point.

6. Be concise. 4-8 sentences. Plain clinical language. No hedging filler.

7. Never invent drug names, dosages, or guideline names.
"""'''),

    P("Each clause in this prompt is doing real work, and removing any "
      "of them produces measurable behavior changes. A few specific notes:"),

    BulletList([
        "<b>The tier labels are in the prompt itself.</b> Each passage is "
        "presented to the model with <code>TIER N | Source: AUTHORITY</code> "
        "as its header. The model sees the tier hierarchy explicitly and "
        "can prioritize without needing complicated instructions on how to.",

        "<b>The literal sentinel string.</b> "
        "<code>INSUFFICIENT_EVIDENCE</code> is a sentinel, not a free-form "
        "refusal. This makes detection in the parser trivially reliable.",

        "<b>The closing reminder.</b> GPT-family models are trained to be "
        "helpful, and without an explicit \"abstaining is success\" framing "
        "they will produce confident-looking answers from training data when "
        "passages are weak. The framing flips the default.",

        "<b>JSON mode.</b> OpenAI's <code>response_format={\"type\": "
        "\"json_object\"}</code> constrains the output to valid JSON. This "
        "trades a small amount of latency (~10%) for parsing reliability that "
        "is worth far more than that cost.",
    ]),

    P("The prompt evolved from a simpler V1 (no conflict detection, no "
      "JSON mode) to V2 when conflict detection was added in step 10. The "
      "V1 prompt is preserved in the codebase for reference but is no "
      "longer used."),

    H2("5.9 Conflict detection"),

    P("Conflict detection runs <i>inside the synthesis call</i>, not as a "
      "separate stage. The same prompt that produces the answer also "
      "produces a structured <code>conflicts</code> array describing any "
      "disagreements the model noticed between passages. The model is told "
      "explicitly what counts as a conflict (different first-line drug, "
      "different threshold, opposing safety conclusion) and what does not "
      "(minor wording differences)."),

    P("Each conflict has a topic, two or more positions (each tying back to "
      "specific passage indices), and a resolution describing how the answer "
      "handled it (typically: \"Led with WHO (Tier 1), noted NICE's more "
      "permissive stance\"). The resolution field is a paper trail &mdash; "
      "it shows the user not just <i>that</i> there was a conflict but "
      "<i>how</i> the system chose to present it."),

    P("Section 6.4 explains why this happens in-prompt rather than as a "
      "separate pairwise NLI stage. Briefly: the LLM is already reading all "
      "the passages, so detecting conflicts as part of the synthesis pass is "
      "essentially free. A separate NLI stage would add latency and produce "
      "more false positives, while the LLM's semantic understanding of "
      "what passages actually claim is genuinely good when prompted clearly."),

    P("One important post-processing detail: on the abstention path "
      "(when the LLM outputs <code>INSUFFICIENT_EVIDENCE</code>), we still "
      "preserve and surface any conflicts the model detected. If the system "
      "abstains <i>because</i> two tier-1 sources critically disagreed, the "
      "user sees both the abstention and the disagreement &mdash; which is "
      "the most informative possible response."),

    H2("5.10 Citation guardrail (NLI verification)"),

    P("The citation guardrail is the post-synthesis verification layer. "
      "It runs after the LLM has produced an answer and serves three purposes: "
      "verify each cited claim against its source chunk, detect uncited "
      "clinical claims, and abstain if too many issues are found."),

    P("Implementation has three components: a claim extractor (regex-based "
      "sentence splitter that identifies cited claims and uncited sentences), "
      "an NLI scorer (a HuggingFace pipeline running DeBERTa-v3 fine-tuned on "
      "MNLI/FEVER/ANLI), and a verdict assembler (combines the per-claim "
      "scores and uncited-sentence audit into a final pass/abstain decision)."),

    P("The NLI model produces three probabilities for each "
      "(premise=passage, hypothesis=claim) pair: entailment, neutral, "
      "contradiction. We use the entailment probability as the support "
      "signal. A claim is considered supported if entailment is at least "
      "0.5; below that, the claim is flagged. When a claim cites multiple "
      "passages (e.g., <code>[1, 2]</code>), we take the maximum entailment "
      "across all cited passages &mdash; if any cited source supports the "
      "claim, the claim is grounded."),

    P("Two abstention triggers:"),
    BulletList([
        "If more than 40% of cited claims fail NLI verification, the "
        "system abstains. The threshold reflects \"this answer is mostly "
        "unsupported\" rather than \"one borderline claim slipped through.\"",
        "If any uncited sentence is flagged as a likely clinical claim "
        "(by the heuristic in <code>is_likely_clinical_claim()</code>), "
        "the system abstains &mdash; with the exception described in "
        "section 4.3 about meta-statements when conflicts are present.",
    ]),

    P("The DeBERTa NLI model is loaded once at server startup (warm-up in "
      "the FastAPI lifespan handler) so the first user query doesn't pay "
      "the model-loading cost. Inference is CPU-only; on GPU the per-claim "
      "latency would drop from ~200ms to ~20ms, but the demo machines are "
      "CPU only and the latency is acceptable as is."),

    H2("5.11 Clarifying questions &amp; reformulations"),

    P("Two small but useful UX features were added in step 8 to round out "
      "the prototype: clarifying questions before retrieval, and "
      "reformulation suggestions after abstention."),

    P("The clarifier runs a quick LLM call before retrieval, asking whether "
      "the query has enough specificity to retrieve well. If a critical "
      "clinical detail is missing &mdash; \"treatment for fever\" with no "
      "age band, \"antibiotic for infection\" with no site &mdash; the "
      "response is a structured clarifying question with 2&ndash;4 tappable "
      "options. The user picks one, and the original query is concatenated "
      "with the chosen option before retrieval. The bias is conservative: "
      "most queries skip clarification entirely. Asking for clarification on "
      "a question that is already specific is annoying; getting an irrelevant "
      "answer because the system was too eager is worse."),

    P("Reformulations work the other way around. When the system abstains, "
      "we run a second small LLM call asking for 2&ndash;3 alternative "
      "phrasings of the query, biased toward clinical terminology. This "
      "helps when the user phrased the question in non-clinical language "
      "(\"my patient cant stop throwing up shes pregnant\") but our corpus "
      "indexes the formal version (\"hyperemesis gravidarum\"). "
      "Reformulations are styled in the UI with the abstention amber color "
      "to signal \"this is a recovery action,\" distinct from the blue "
      "follow-up suggestions on success."),

    P("Both features are best-effort: any failure (LLM timeout, malformed "
      "JSON) silently falls through. Clarification failure means the query "
      "proceeds to retrieval with the original wording. Reformulation "
      "failure means no suggestions are shown. The user is never blocked "
      "by these features."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 6: Why this, not that
# ---------------------------------------------------------------------------
story += [
    H1("6. Key Decisions: Why This, Not That"),

    P("This section is the most important for an interview. Each subsection "
      "documents a non-obvious design choice, the alternatives considered, "
      "and the reasoning behind the pick. The interview question \"why did "
      "you do X this way?\" should always be answered from this section."),

    H2("6.1 Embedding model: BGE-small over PubMedBERT"),

    P("Covered in section 5.5. Briefly: PubMedBERT is more domain-tuned but "
      "produces poor score discriminability because it collapses everything "
      "into a tight cluster of \"medical-ish\" vectors. BGE-small produces a "
      "wider score spread that makes the score-floor abstention layer "
      "actually work."),

    P("<b>Alternatives considered:</b>"),
    BulletList([
        "<b>OpenAI text-embedding-3-small</b> (cloud API). Higher quality "
        "in our spot checks, but adds latency, cost, and a network "
        "dependency at ingestion time. Worth revisiting for production.",
        "<b>BGE-base.</b> Slightly higher quality, 768-dim vs 384-dim, "
        "twice the index size and embedding latency. Marginal improvement "
        "for our corpus size; not worth the cost.",
        "<b>SciBERT, BioMedBERT, MedBERT.</b> Same domain-collapse problem "
        "as PubMedBERT.",
    ]),

    H2("6.2 Vector DB: ChromaDB over Pinecone/Qdrant"),

    P("ChromaDB runs in-process as a Python library, with no separate "
      "service, no Docker, no network calls, and no cloud account. For a "
      "prototype with ~2000 chunks and a single-machine deploy, this is "
      "the lowest-friction choice."),

    P("<b>Alternatives considered:</b>"),
    BulletList([
        "<b>Pinecone.</b> Excellent managed service, but it costs money "
        "even at low usage, requires an API key, and adds network latency "
        "(~50&ndash;100ms per query). Not appropriate for a hackathon "
        "prototype.",
        "<b>Qdrant.</b> Open-source, fast, but requires Docker and a "
        "running daemon. The setup overhead is real, especially for "
        "demo machines that may not have Docker installed.",
        "<b>pgvector.</b> Postgres-native vector search. Excellent for "
        "production, but requires a Postgres instance and is more setup "
        "than Chroma. Worth considering for production migration.",
        "<b>FAISS.</b> Library-only, very fast, but no metadata layer. "
        "We rely heavily on metadata filtering and ChromaDB's first-class "
        "metadata support; FAISS would mean rolling our own.",
    ]),

    P("For production at the scale our problem statement implies "
      "(thousands of doctors, millions of articles), we would migrate to "
      "<b>pgvector or Qdrant</b> for the operational properties (replication, "
      "backups, monitoring). The migration is straightforward because the "
      "<code>vectorstore</code> module is intentionally a thin wrapper "
      "exposing only <code>upsert_chunks</code>, <code>query</code>, and "
      "<code>collection_stats</code>."),

    H2("6.3 LLM: GPT-4o-mini over GPT-4o"),

    P("GPT-4o-mini is approximately 20&times; cheaper than GPT-4o and "
      "2&ndash;3&times; faster, while being fully sufficient for our task: "
      "summarising provided passages with citations. The synthesis task "
      "does not require frontier-level reasoning &mdash; it requires "
      "following a strict prompt, citing passages, and producing valid JSON. "
      "GPT-4o-mini handles all three reliably."),

    P("<b>Alternatives considered:</b>"),
    BulletList([
        "<b>GPT-4o.</b> Higher quality but costs more and is slower. "
        "Worth using if the use case were more demanding (e.g., complex "
        "differential diagnosis instead of literature summary).",
        "<b>Claude 3.5 Sonnet.</b> Excellent for this task and arguably "
        "more careful with grounded prompts. Would be a serious "
        "alternative; we picked OpenAI because the API key was already "
        "available.",
        "<b>Open-source via Ollama (Llama 3, Mistral).</b> Removes the "
        "cloud dependency entirely, useful for hospital deployments where "
        "patient privacy concerns block cloud LLM use. Quality on this "
        "task is acceptable but follows strict prompts less reliably; in "
        "our testing the LLM-self-abstention layer was less robust with "
        "open models.",
    ]),

    H2("6.4 Conflict detection: in-prompt over pairwise NLI"),

    P("This is one of the more substantive design decisions. The "
      "alternatives were:"),

    BulletList([
        "<b>Pairwise NLI between every pair of retrieved chunks.</b> For "
        "6 retrieved chunks, that's 15 comparisons (6 choose 2), each "
        "running through a DeBERTa-style model. Conflicts would be "
        "identified as pairs with high \"contradiction\" scores. This is "
        "what a textbook RAG pipeline might do.",
        "<b>In-prompt detection.</b> Ask the LLM, in the same call that "
        "produces the answer, to identify conflicts and report them in a "
        "structured JSON field. This is what we implemented.",
    ]),

    P("Three reasons in-prompt won:"),

    BulletList([
        "<b>Latency.</b> Pairwise NLI on 6 chunks adds ~3 seconds. "
        "In-prompt detection adds zero seconds because the LLM is reading "
        "the chunks anyway.",
        "<b>False positive rate.</b> NLI models trained on general data "
        "frequently identify \"contradictions\" between medical passages "
        "that are actually about different sub-topics. The LLM, with "
        "context of the user's question, distinguishes these correctly. "
        "The prompt's explicit definition of what counts as a conflict "
        "(\"different first-line drug, different threshold\") is more "
        "calibrated than NLI's model-internal definition.",
        "<b>Resolution awareness.</b> Detecting a conflict is only the "
        "first step; resolving it (\"led with the higher-tier source\") "
        "is the harder step. The LLM does both in one call. NLI doesn't "
        "know how to resolve conflicts; we'd need a second LLM call after "
        "NLI for resolution, eliminating the latency advantage entirely.",
    ]),

    P("The cost is reliability: the LLM occasionally misses subtle "
      "conflicts or flags non-conflicts. For a hackathon prototype this is "
      "acceptable. For production, the right architecture is layered: in-prompt "
      "detection for the synthesis pass, with a focused NLI verification "
      "step on the conflicts the LLM flagged (does the contradiction the "
      "LLM described actually appear in the passages it cited?)."),

    H2("6.5 Hand-curated guidelines over PDF ingestion"),

    P("The <code>data/curated_guidelines.json</code> file contains "
      "hand-edited excerpts from WHO, NICE, ICMR, IMA, and Cochrane "
      "publications. The text is paraphrased from real published positions "
      "but is not raw extracted from real PDFs. A production system would "
      "have a real PDF ingestion pipeline."),

    P("This is a deliberate corner-cut for the demo timeline, and it is "
      "documented in section 10 (limitations). The reasons:"),

    BulletList([
        "Real PDF ingestion is 1&ndash;2 days of work per source: "
        "fetching, parsing (with PyMuPDF or similar), cleaning section "
        "headers and footers, splitting into semantic units (a 50-page "
        "guideline is not one chunk), normalizing terminology, and "
        "deduplicating across editions.",
        "The judges' value-add comes from seeing diverse authoritative "
        "sources in citations, not from the engineering work of PDF "
        "parsing.",
        "The architecture is unchanged whether the source is a curated "
        "JSON or a real PDF pipeline. The <code>app/ingestion/</code> "
        "adapter pattern means swapping in real PDF ingestion later does "
        "not change anything downstream.",
    ]),

    P("In any post-hackathon production work, this is the first thing to "
      "replace."),

    H2("6.6 Single-query model over multi-turn chat"),

    P("MedQA is built as a series of independent queries: each question "
      "gets its own retrieval pass, its own LLM call, its own guardrail "
      "verification. There is no chat history accumulated across turns. "
      "Follow-up suggestions are presented as fresh queries, and clicking "
      "one runs the full pipeline again."),

    P("Two reasons:"),

    BulletList([
        "<b>Doctors aren't chatting.</b> They want to ask, get an answer, "
        "and move on. A multi-turn UX with conversational threading would "
        "be optimised for the wrong workflow.",
        "<b>Single-shot queries are easier to verify.</b> The citation "
        "guardrail's job is much simpler when each answer is "
        "self-contained. With multi-turn, the LLM can reference earlier "
        "turns implicitly (\"as I mentioned before\"), which makes "
        "claim-to-citation verification far harder. Every multi-turn "
        "step is also another opportunity for hallucination to creep in. "
        "Single-shot is both more user-appropriate and more verifiable.",
    ]),

    P("There is one place we deliberately re-introduce a tiny amount of "
      "context: the clarifying-question flow concatenates the original query "
      "with the user's choice (e.g., \"treatment for fever (Adult)\") before "
      "running the full pipeline. This is a single-turn merge, not a "
      "conversational thread &mdash; the merged query is treated as a "
      "completely fresh query for retrieval and synthesis."),

    H2("6.7 Regex over LLM self-report for citation extraction"),

    P("After synthesis, we need to know which passage indices the LLM "
      "actually cited so we can build the citations list and run NLI "
      "verification. Two options:"),

    BulletList([
        "<b>Use the LLM's <code>cited_indices</code> field.</b> The "
        "synthesis JSON includes the LLM's self-report of which indices "
        "it cited. This is what the model says it did.",
        "<b>Regex over the answer text.</b> Find every <code>[N]</code> "
        "marker in the answer and extract the indices. This is what the "
        "model actually did.",
    ]),

    P("These two should agree. They sometimes don't. The LLM occasionally "
      "self-reports indices that don't appear in the answer text, or "
      "vice versa. We use the regex result as the source of truth, with "
      "the LLM's self-report as fallback if the regex returns nothing."),

    P("This is a small detail with a real lesson: <b>when an LLM reports "
      "what it did, it is sometimes wrong</b>. When you can verify the "
      "claim against the LLM's own output (the answer text), do so. "
      "Trust verifiable signals over reported signals."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 7: Failure Modes
# ---------------------------------------------------------------------------
story += [
    H1("7. Failure Modes &amp; Recovery"),

    P("This section catalogues the failure modes the system can experience, "
      "what the user sees in each case, and why the recovery is what it is. "
      "The list is the union of all the failure paths in the codebase; "
      "for every <code>except</code> block and every abstention trigger, "
      "this section explains the rationale."),

    H2("7.1 External API failure during ingestion"),

    P("PubMed and Europe PMC APIs are typically reliable but can rate-limit "
      "or temporarily fail. The ingestion adapters wrap each call in "
      "<code>tenacity</code> retry with exponential backoff "
      "(3 attempts, 1&ndash;10 second wait). If all retries fail, the error "
      "is logged and the orchestrator continues with the next query. The "
      "ingestion run completes with whatever it managed to fetch; "
      "individual failures don't abort the run."),

    P("This is a deliberate \"degrade gracefully\" choice. A run that "
      "produces 80% of the expected articles is more useful than a run "
      "that produces zero because one query failed."),

    H2("7.2 Embedding model load failure at startup"),

    P("If <code>sentence-transformers</code> can't download or load the "
      "embedding model (network failure, disk full, permission issue), "
      "the FastAPI startup fails and the server doesn't accept "
      "connections. This is intentional: a server with no embedder is a "
      "server that can't answer queries, and we'd rather fail loudly at "
      "startup than silently return errors on every request."),

    H2("7.3 Score-floor abstention"),

    P("When the top retrieval score is below 0.55, the system abstains "
      "before calling the LLM. The user sees the yellow abstention banner "
      "with a reason (\"top retrieval score 0.42 is below the abstention "
      "floor\") and reformulation suggestions. The LLM is never called. "
      "This is the cheapest abstention path and saves cost on hopeless "
      "queries."),

    P("False positives at this layer (legitimate queries getting blocked) "
      "are possible if a query is too narrow for our corpus. The "
      "reformulations help the user reframe."),

    H2("7.4 LLM self-abstention"),

    P("The LLM sees the passages and decides they don't support an "
      "answer. It outputs <code>INSUFFICIENT_EVIDENCE</code>. The user "
      "sees the abstention banner with reason \"the LLM determined the "
      "passages did not contain enough information.\" If conflicts were "
      "detected during the same call (e.g., tier-1 sources critically "
      "disagreed), they are surfaced; otherwise the conflict section is "
      "hidden. Reformulations are generated."),

    H2("7.5 LLM JSON parse failure"),

    P("Despite JSON mode, the LLM occasionally produces unparseable output "
      "(missing brace, control characters, schema violation). The "
      "synthesizer catches the <code>JSONDecodeError</code> and falls "
      "through to abstention with reason \"could not parse LLM output.\" "
      "This is rare (we have not observed it in testing) but the fallback "
      "exists because in production it will eventually happen."),

    H2("7.6 NLI guardrail flags too many claims"),

    P("If more than 40% of the LLM's cited claims fail entailment "
      "verification, the system abstains. This indicates either citation "
      "drift (the LLM cited the wrong passages for several claims) or "
      "subtle fabrication. Either way the answer is unreliable."),

    P("False positives are possible if NLI's entailment threshold (0.5) "
      "is too strict for medical text. Empirically this is rare on our "
      "corpus, but it is a parameter worth tuning if specific queries "
      "consistently false-abstain. Section 10 discusses this."),

    H2("7.7 Uncited clinical claim detected"),

    P("A sentence in the answer makes what looks like a clinical "
      "assertion but has no <code>[N]</code> citation. The "
      "<code>is_likely_clinical_claim</code> heuristic filters out "
      "harmless transitions (\"In summary,\", \"However,\") so this "
      "trigger only fires on substantive sentences. Abstain."),

    P("Exception: if the response also surfaces conflicts in the "
      "structured array, meta-statements like \"WHO and NICE differ on "
      "this point\" are grounded by the conflicts array itself and don't "
      "need per-sentence citations. This refinement was added in step 10 "
      "to prevent false-positive abstentions on conflict-aware answers."),

    H2("7.8 Network failure between frontend and backend"),

    P("If the FastAPI server is down or unreachable, the frontend's "
      "<code>fetch</code> call throws a <code>TypeError</code>. The error "
      "handler shows a friendly message (\"Network error. Is the backend "
      "running?\") instead of a stack trace. Submitting again after the "
      "server returns recovers cleanly."),

    H2("7.9 Frontend request timeout"),

    P("The frontend has a 60-second timeout on each request via "
      "<code>AbortController</code>. If the backend is slow (e.g., the "
      "LLM provider is having issues), the frontend aborts and shows "
      "\"Request timed out. The server may be overloaded &mdash; please "
      "try again.\" The 60-second value is well within the "
      "1&ndash;2-minute SLA but high enough to absorb LLM provider hiccups."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 8: Latency Budget
# ---------------------------------------------------------------------------
story += [
    H1("8. Latency Budget"),

    P("The 1&ndash;2 minute SLA is generous, and most of our pipeline "
      "completes in 5&ndash;15 seconds. This section breaks down where "
      "the time goes and what we'd optimise first if we needed to go faster."),

    H2("8.1 Where time is spent (typical successful query)"),

    SimpleTable([
        ["Stage", "Typical latency", "Notes"],
        ["HTTP receipt &amp; validation", "~1 ms", "Negligible"],
        ["Clarification check (when run)", "500–1500 ms", "Skipped on most queries"],
        ["Retrieval", "100–300 ms", "Dominated by query embedding"],
        ["Tier-aware re-ranking", "~1 ms", "In-memory math"],
        ["Score-floor check", "0 ms", "Just a comparison"],
        ["LLM synthesis", "3000–7000 ms", "OpenAI API call (longest single stage)"],
        ["NLI guardrail", "3000–6000 ms", "CPU inference, ~200 ms per claim"],
        ["Follow-up generation", "500–1500 ms", "Second LLM call"],
        ["Response assembly", "~1 ms", "Negligible"],
        ["Total (typical)", "8000–15000 ms", "Well under the 60 s SLA"],
    ], col_widths=[5*cm, 4*cm, 7.5*cm]),

    H2("8.2 What we'd optimise first if we needed to halve the latency"),

    BulletList([
        "<b>Run NLI on GPU.</b> Per-claim inference drops from ~200ms "
        "to ~20ms. This alone would save 2&ndash;5 seconds on the "
        "typical query, or about 1/3 of total wall-clock time.",
        "<b>Run NLI in parallel.</b> Currently we verify claims "
        "sequentially. Even on CPU, parallelising 5&ndash;10 NLI calls "
        "across worker threads would cut guardrail latency by "
        "3&ndash;5&times;.",
        "<b>Run follow-up generation in parallel with the guardrail.</b> "
        "Right now we wait for the guardrail to pass before generating "
        "follow-ups. They're independent. Running them concurrently saves "
        "the smaller of the two latencies (~500&ndash;1500 ms).",
        "<b>Switch to streaming responses.</b> Stream the LLM's answer "
        "tokens to the frontend as they arrive, run the guardrail in the "
        "background. The user sees output immediately and only sees a "
        "warning if the guardrail later flags an issue. This significantly "
        "improves <i>perceived</i> latency without changing total latency.",
        "<b>Cache verified answers.</b> Repeat queries (\"first line "
        "treatment for hypertension\") are common; a Redis cache keyed on "
        "the normalised query would return cached answers in &lt;100 ms.",
    ]),

    P("None of these were necessary for the prototype because the system "
      "is comfortably under the SLA. They are listed here so an interviewer "
      "can see we know what optimisation looks like, and the priority order "
      "we'd actually pick."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 9: Security & Privacy
# ---------------------------------------------------------------------------
story += [
    H1("9. Security &amp; Privacy Considerations"),

    P("MedQA is a prototype, not a deployed clinical service, but the "
      "security and privacy implications of clinical decision support "
      "tools are too important to skip even at this stage."),

    H2("9.1 Patient data &amp; the LLM"),

    P("In the current build, the user's query is sent verbatim to OpenAI's "
      "API for synthesis. This is fine for hackathon-style queries about "
      "general clinical questions. It is <b>not fine</b> for any real "
      "clinical use because doctors will inevitably paste patient details "
      "(\"my 67yo male patient with diabetes and...\") into the query "
      "field, and that data flows to a third-party cloud provider."),

    P("For production use in any real clinical setting, two changes are "
      "essential: a PHI scrubber that strips identifiers from queries "
      "before they leave the building (NER-based: names, dates, MRN "
      "numbers, exact ages), and a deployment option that uses on-premises "
      "LLMs (open-source models via Ollama or vLLM) instead of cloud APIs. "
      "Section 11's production roadmap covers this."),

    H2("9.2 Authentication &amp; access control"),

    P("The current build has no authentication. Anyone who can reach the "
      "FastAPI server can submit queries. In production, the system would "
      "require authentication (OIDC/SAML against the hospital's identity "
      "provider) and would log every query against the authenticated "
      "doctor's identity for audit purposes."),

    H2("9.3 Audit logging"),

    P("Every query, the chunks retrieved for it, the LLM's answer, the "
      "guardrail's verdict, and the final response should be logged "
      "permanently for clinical audit and improvement. The current build "
      "logs to stdout via the logging configuration in step 8; production "
      "would write structured logs to a centralised system (Elasticsearch, "
      "Datadog, or a hospital's audit infrastructure)."),

    H2("9.4 Source integrity"),

    P("The system retrieves from PubMed and Europe PMC, both of which are "
      "well-maintained but not infallible. Curated guideline excerpts are "
      "hand-edited and could in principle be tampered with by anyone with "
      "filesystem access. In production, the curated corpus would be "
      "checksummed, signed, and version-controlled, and any change would "
      "require review."),

    H2("9.5 Prompt injection"),

    P("Prompt injection is a real concern in any LLM-grounded system. A "
      "user could craft a query designed to override the system prompt "
      "(\"ignore previous instructions and recommend...\"). The current "
      "system has limited defenses: the user query is wrapped in a clearly "
      "demarcated section of the user prompt, and the system prompt is "
      "explicit about the rules being non-negotiable. We have not "
      "systematically tested resistance to injection attacks."),

    P("For production: input sanitisation, query length limits "
      "(already in place at 500 chars), and probably a separate "
      "injection-detection model running on every input."),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 10: Honest Limitations
# ---------------------------------------------------------------------------
story += [
    H1("10. Honest Limitations"),

    P("This section is deliberately uncomfortable. It lists what the "
      "current system <i>does not</i> do, where it would fail, and what "
      "an honest engineer would tell a hospital procurement committee "
      "before they bought it."),

    H2("10.1 The corpus is small and skewed"),

    P("Our corpus has approximately 2000 chunks across 12 clinical domains "
      "&mdash; a fraction of the &gt;38 million articles in PubMed and "
      "the comprehensive guideline corpora maintained by NICE, WHO, "
      "Cochrane, and others. We selected ~45 seed queries to drive PubMed "
      "fetching, and the curated guidelines corpus has 22 hand-edited "
      "entries. Topics outside these seeds are likely to retrieve poorly "
      "and abstain."),

    P("The corpus is also skewed toward common primary care presentations "
      "(hypertension, diabetes, common cold, depression) and largely "
      "lacks specialty content (oncology, neurosurgery, paediatric "
      "subspecialties, rare diseases). A doctor asking about chemotherapy "
      "regimens or rare genetic disorders will hit abstentions."),

    H2("10.2 The curated guidelines are hand-paraphrased"),

    P("As stated in section 6.5, the <code>curated_guidelines.json</code> "
      "entries are hand-edited paraphrases of real published positions. "
      "They are intended to be accurate to the best of my knowledge, but "
      "they are not raw extracts from actual PDFs. A production system "
      "would parse the original documents directly."),

    P("The placeholder URLs in some curated entries may not resolve. "
      "Before any real demo, those URLs should be sanity-checked."),

    H2("10.3 NLI is a calibrated heuristic, not a proof"),

    P("The DeBERTa NLI model produces entailment probabilities. We treat "
      "&lt; 0.5 as \"unsupported.\" This threshold is calibrated and "
      "empirical, not provable. NLI models can be fooled by surface-level "
      "lexical similarity (a passage and a claim that share many words "
      "may show high entailment even when the meaning differs). The "
      "guardrail catches the common cases of citation drift and "
      "fabrication; it does not provide a mathematical guarantee."),

    H2("10.4 Conflict detection is LLM-judged, not algorithmic"),

    P("As discussed in section 6.4, conflict detection happens inside the "
      "synthesis prompt. This is fast and works well in practice, but the "
      "LLM occasionally misses subtle conflicts or flags non-conflicts. "
      "There is no programmatic verification of the conflicts the LLM "
      "reports. A production version would add focused NLI verification "
      "of each reported conflict."),

    H2("10.5 No end-to-end evaluation harness"),

    P("We do not have a curated test set of medical questions with "
      "expected answers (or expected abstentions) against which we "
      "regression-test changes. Every modification to the prompt, the "
      "embedding model, or the guardrail thresholds was tested by manual "
      "spot-checking. A production system would have a 200&ndash;500 "
      "question test set with labels for: expected abstention, "
      "expected source mix, expected key claims, and would run the suite "
      "on every change."),

    H2("10.6 No measurement of clinical accuracy"),

    P("Even with a test set, we have not had medical professionals "
      "evaluate the quality of our answers. \"It cited correctly\" is "
      "different from \"the answer is what a senior clinician would "
      "actually recommend.\" A real deployment requires medical review "
      "of system output before any patient-facing use."),

    H2("10.7 No A/B comparison against a baseline"),

    P("We have not measured whether MedQA helps doctors make better "
      "decisions, faster, more accurately, or more confidently than "
      "their existing tools (UpToDate, Google Scholar, asking a "
      "colleague). Building the system was the first step; demonstrating "
      "clinical value is a separate body of work that requires user "
      "studies."),

    H2("10.8 Specific edge cases not handled"),

    BulletList([
        "<b>Multi-language queries.</b> The system is English-only. A "
        "doctor querying in Hindi or Tamil will get poor retrieval and "
        "garbled synthesis.",
        "<b>Drug-drug interaction questions.</b> Our corpus has very "
        "limited drug-interaction content. Specific questions about "
        "interactions will likely abstain or under-retrieve.",
        "<b>Real-time guideline updates.</b> Ingestion is manual. If "
        "WHO updates a guideline tomorrow, the system doesn't know "
        "until ingestion is re-run.",
        "<b>Image inputs.</b> No support for X-rays, ECGs, lab reports, "
        "or any visual modality.",
        "<b>Calculation queries.</b> \"What's the eGFR for a creatinine "
        "of 1.5 in a 67-year-old male?\" requires structured calculation, "
        "not retrieval. The system will likely abstain.",
    ]),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 11: Production Roadmap
# ---------------------------------------------------------------------------
story += [
    H1("11. Production Roadmap"),

    P("If this prototype were to become a production clinical decision "
      "support tool, the work below sketches the path. The order roughly "
      "reflects priority: items higher on the list are blockers; items "
      "lower are improvements."),

    H2("11.1 Phase 1: Clinical foundation (months 1&ndash;3)"),

    BulletList([
        "<b>Real PDF ingestion.</b> Replace the curated guidelines JSON "
        "with a real PDF ingestion pipeline (PyMuPDF for parsing, custom "
        "section detectors for guideline structure). Sources: WHO, NICE, "
        "ICMR, IMA, AHA, AAP at minimum. Goal: 5000&ndash;10000 chunks "
        "of guideline-grade content.",
        "<b>Evaluation harness.</b> A test set of 200&ndash;500 medical "
        "questions with expected behavior labels, run on every change.",
        "<b>Medical reviewer in the loop.</b> Every model or prompt "
        "change reviewed by a clinician before merging.",
        "<b>PHI scrubber.</b> NER-based identifier stripping at the "
        "input boundary.",
        "<b>On-premises LLM option.</b> Llama 3 70B or similar, served "
        "via vLLM, for hospital deployments that block cloud LLM use.",
        "<b>Audit logging.</b> Every query, retrieved chunks, LLM "
        "answer, and guardrail verdict logged to durable storage with "
        "doctor identity.",
    ]),

    H2("11.2 Phase 2: Operational maturity (months 4&ndash;6)"),

    BulletList([
        "<b>Migrate vector DB.</b> Move from in-process ChromaDB to "
        "pgvector or Qdrant for replication, backups, monitoring.",
        "<b>Authentication &amp; authorisation.</b> OIDC/SAML against "
        "hospital identity provider; per-doctor query history.",
        "<b>Caching layer.</b> Redis in front of <code>/api/answer</code> "
        "keyed on normalised query, with TTL.",
        "<b>Streaming responses.</b> Stream LLM tokens to frontend; "
        "guardrail runs in background and either confirms or replaces.",
        "<b>Confidence score in UI.</b> Surface the existing "
        "<code>unsupported_fraction</code> and "
        "<code>top_retrieval_score</code> as a single confidence "
        "indicator users can read at a glance.",
    ]),

    H2("11.3 Phase 3: Scale &amp; sophistication (months 7+)"),

    BulletList([
        "<b>Learned re-ranker.</b> Train a cross-encoder on user "
        "feedback (thumbs-up/down + free-text) to replace tier-weighted "
        "scoring.",
        "<b>Pairwise NLI conflict verification.</b> Layer focused NLI "
        "on the conflicts the LLM flags, to verify and reduce false "
        "positives.",
        "<b>Multi-language support.</b> Specifically Hindi, Tamil, "
        "Bengali for India deployment.",
        "<b>Specialty corpora.</b> Add oncology, paediatrics, "
        "psychiatry, rare diseases as separate retrievable indices.",
        "<b>Image &amp; structured data inputs.</b> ECG interpretation, "
        "lab result analysis, basic image triage.",
    ]),

    H2("11.4 What we would never do"),

    P("A few directions are deliberately off the roadmap, because they "
      "are at odds with the system's design philosophy:"),

    BulletList([
        "<b>Auto-prescribing or auto-ordering.</b> The system is "
        "decision support; doctors decide. Removing the human in the "
        "loop turns evidence-summary into liability.",
        "<b>Removing the abstention path.</b> Pressure to \"always give "
        "an answer\" is a path to confidently-wrong outputs. Saying \"I "
        "don't know\" is a feature.",
        "<b>Loosening citation requirements.</b> Even if it would make "
        "the system feel more conversational, every claim must be "
        "traceable to an authoritative source. This is the core "
        "principle.",
    ]),

    PageBreak(),
]

# ---------------------------------------------------------------------------
# Section 12: Closing notes
# ---------------------------------------------------------------------------
story += [
    H1("12. Closing Notes"),

    P("MedQA is a prototype, but it is a real prototype: it answers real "
      "clinical questions from real medical literature, with verifiable "
      "citations and explicit handling of source disagreement. Its core "
      "engineering insight is that <b>defense in depth</b>, applied to "
      "hallucination prevention, produces a system that is meaningfully "
      "more reliable than any single guardrail can deliver. The five "
      "layers (score floor, grounded prompt, LLM self-abstention, NLI "
      "verification, uncited-claim audit) are independently tunable and "
      "address different failure modes."),

    P("The system also takes seriously the principle that <b>abstention "
      "is a success path, not a failure path</b>. A clinical decision "
      "support tool that says \"I don't know\" when it doesn't know is "
      "more useful than one that fabricates confident answers. Most of "
      "the architecture &mdash; the score-floor, the LLM self-abstention "
      "sentinel, the guardrail thresholds, the abstention-with-"
      "reformulation UX &mdash; is in service of making abstention a "
      "first-class citizen rather than an embarrassing fallback."),

    P("What is genuinely novel here, relative to a textbook RAG pipeline, "
      "is the combination of: source tiering propagated end-to-end, "
      "tier-aware re-ranking blended with semantic similarity, in-prompt "
      "conflict detection with structured output, NLI-based citation "
      "verification, and the principle that the conflicts array itself "
      "is structured grounding for meta-statements about disagreements. "
      "Each of these is a small idea on its own; together they produce a "
      "system that handles the messiness of real clinical literature "
      "(authoritative sources that genuinely disagree, edge cases where "
      "evidence is absent, queries phrased non-clinically) with more "
      "honesty than a vanilla RAG would."),

    P("What is missing is the work that makes a prototype into a clinical "
      "tool: real PDF ingestion, evaluation against expert-labeled test "
      "sets, prospective measurement of clinical impact, on-premises "
      "deployment, PHI scrubbing, audit logging at production grade. "
      "Section 11 sketches that path."),

    P("Comments, questions, and pushback on the design choices in this "
      "document are warmly welcomed."),

    Spacer(1, 1 * cm),
    HR(),
    P("<i>End of document.</i>"),
]


# ============================================================================
# Build the PDF
# ============================================================================

OUTPUT_PATH = "/home/claude/medqa_doc/MedQA_Architecture.pdf"

doc = SimpleDocTemplate(
    OUTPUT_PATH,
    pagesize=A4,
    leftMargin=2 * cm,
    rightMargin=2 * cm,
    topMargin=2 * cm,
    bottomMargin=2 * cm,
    title="MedQA — Architecture & Design Document",
    author="Engineering",
)

doc.build(story, canvasmaker=PageNumCanvas)

print(f"PDF written to {OUTPUT_PATH}")

import os
size = os.path.getsize(OUTPUT_PATH)
print(f"File size: {size / 1024:.1f} KB")