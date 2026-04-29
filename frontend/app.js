// MedQA frontend — single-file, vanilla JS, no dependencies.
//
// Flow:
//   submit -> /api/clarify -> [if needed: show options] -> /api/answer
//          -> render answer + citations + follow-ups

const ANSWER_URL = "/api/answer";
const CLARIFY_URL = "/api/clarify";
const TOP_K = 6;
const REQUEST_TIMEOUT_MS = 60_000;  // 60s — well under the 2-minute SLA

// ----- DOM refs -----
const form = document.getElementById("query-form");
const queryInput = document.getElementById("query-input");
const charCount = document.getElementById("char-count");
const submitBtn = document.getElementById("submit-btn");

const loadingEl = document.getElementById("loading");
const loadingStatus = document.getElementById("loading-status");
const loadingProgressBar = document.getElementById("loading-progress-bar");
const errorEl = document.getElementById("error");
const errorMessage = document.getElementById("error-message");
const resultEl = document.getElementById("result");
const clarifyEl = document.getElementById("clarify");

const clarifyPrompt = document.getElementById("clarify-prompt");
const clarifyOptions = document.getElementById("clarify-options");
const clarifySkip = document.getElementById("clarify-skip");

const abstainBanner = document.getElementById("abstain-banner");
const abstainReason = document.getElementById("abstain-reason");
const answerEl = document.getElementById("answer-text");
const citationsSection = document.getElementById("citations-section");
const citationsList = document.getElementById("citations-list");
const diagnosticsContent = document.getElementById("diagnostics-content");
const followupsSection = document.getElementById("followups-section");
const followupsList = document.getElementById("followups-list");
const reformulationsSection = document.getElementById("reformulations-section");
const reformulationsList = document.getElementById("reformulations-list");
const scrollTopBtn = document.getElementById("scroll-top");
const sourceDiversityEl = document.getElementById("source-diversity");
const conflictsSection = document.getElementById("conflicts-section");
const conflictsList = document.getElementById("conflicts-list");
const conflictsHeading = document.getElementById("conflicts-heading");

// ----- Character counter -----
queryInput.addEventListener("input", () => {
  const len = queryInput.value.length;
  charCount.textContent = `${len} / 500`;
  // Visual feedback near limit
  if (len > 450) {
    charCount.style.color = "var(--error-text)";
  } else {
    charCount.style.color = "";
  }
});

// ----- Loading status messages -----
const LOADING_MESSAGES = [
  "Searching trusted sources…",
  "Reading the most relevant articles…",
  "Synthesizing an evidence-based answer…",
  "Verifying every citation…",
];

let loadingTimer = null;

function startLoadingAnimation() {
  let i = 0;
  loadingStatus.textContent = LOADING_MESSAGES[0];

  // Reset progress bar animation
  if (loadingProgressBar) {
    loadingProgressBar.style.animation = "none";
    loadingProgressBar.offsetHeight; // trigger reflow
    loadingProgressBar.style.animation = "";
  }

  loadingTimer = setInterval(() => {
    i = (i + 1) % LOADING_MESSAGES.length;
    // Fade transition for status text
    loadingStatus.style.opacity = "0";
    setTimeout(() => {
      loadingStatus.textContent = LOADING_MESSAGES[i];
      loadingStatus.style.opacity = "1";
    }, 200);
  }, 2500);
}

function stopLoadingAnimation() {
  if (loadingTimer) { clearInterval(loadingTimer); loadingTimer = null; }
}

// ----- UI state helpers -----
function showOnly(el) {
  loadingEl.classList.add("hidden");
  errorEl.classList.add("hidden");
  resultEl.classList.add("hidden");
  clarifyEl.classList.add("hidden");
  if (el) el.classList.remove("hidden");
}

function showError(message) {
  errorMessage.textContent = message;
  showOnly(errorEl);
}

// ----- Scroll-to-top -----
window.addEventListener("scroll", () => {
  if (window.scrollY > 300) {
    scrollTopBtn.classList.remove("hidden");
  } else {
    scrollTopBtn.classList.add("hidden");
  }
}, { passive: true });

scrollTopBtn.addEventListener("click", () => {
  window.scrollTo({ top: 0, behavior: "smooth" });
});

// ----- Network helper with timeout -----
async function fetchJSON(url, body) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    if (!resp.ok) {
      const text = await resp.text();
      throw new Error(`Server returned ${resp.status}: ${text || "no detail"}`);
    }
    return await resp.json();
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("Request timed out. The server may be overloaded — please try again.");
    }
    if (err instanceof TypeError) {
      // Network error (server down, DNS, etc.)
      throw new Error("Network error. Is the backend running?");
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

// ----- Renderers -----

function renderAnswerWithCitations(answer, citationCount) {
  const escaped = answer
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  const withLinks = escaped.replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (match, group) => {
    const nums = group.split(",").map(n => parseInt(n.trim(), 10)).filter(Number.isFinite);
    return nums.map(n => {
      if (n >= 1 && n <= citationCount) {
        return `<a class="citation-marker" href="#citation-${n}">[${n}]</a>`;
      }
      return `<span class="citation-marker">[${n}]</span>`;
    }).join("");
  });

  const paragraphs = withLinks.split(/\n\s*\n/).map(p => p.trim()).filter(Boolean);
  return paragraphs.map(p => `<p>${p}</p>`).join("");
}

function renderCitations(citations) {
  citationsList.innerHTML = "";
  const sorted = [...citations].sort((a, b) => a.index - b.index);
  for (const c of sorted) {
    const li = document.createElement("li");
    li.id = `citation-${c.index}`;

    // Tier badge
    const tier = c.source_tier || 3;
    const tierLabel = escapeHtml(c.tier_label || "Research Article");
    const badgeHtml = `<span class="tier-badge tier-badge-${tier}">${tierLabel}</span>`;

    // Source authority label
    const authorityHtml = c.source_authority
      ? `<span class="citation-authority">${escapeHtml(c.source_authority)}</span>`
      : "";

    // Title link
    const titleLink = c.url
      ? `<a href="${c.url}" target="_blank" rel="noopener noreferrer">${escapeHtml(c.title)}</a>`
      : escapeHtml(c.title);

    const metaParts = [];
    if (c.authors) metaParts.push(truncate(c.authors, 80));
    if (c.journal) metaParts.push(c.journal);
    if (c.published_date) metaParts.push(c.published_date);
    if (c.source) metaParts.push(c.source);
    li.innerHTML = `
      <div class="citation-title">${badgeHtml}${authorityHtml}${titleLink}</div>
      <div class="citation-meta">${metaParts.map(escapeHtml).join(" \u00b7 ")}</div>
    `;
    citationsList.appendChild(li);
  }
}

function renderSourceDiversity(citations) {
  if (!citations || citations.length < 2) {
    sourceDiversityEl.classList.add("hidden");
    return;
  }
  // Count citations by tier_label
  const counts = {};
  for (const c of citations) {
    const label = c.tier_label || "Research Article";
    counts[label] = (counts[label] || 0) + 1;
  }
  // Build display string: "2 Clinical Guidelines · 1 Systematic Review"
  const parts = Object.entries(counts).map(([label, count]) => {
    const plural = count > 1 ? label + "s" : label;
    return `${count} ${escapeHtml(plural)}`;
  });
  sourceDiversityEl.innerHTML = `<strong>Sources:</strong> ${parts.join(' <span class="diversity-sep">\u00b7</span> ')}`;
  sourceDiversityEl.classList.remove("hidden");
}

function renderConflicts(conflicts) {
  conflictsList.innerHTML = "";
  if (!conflicts || conflicts.length === 0) {
    conflictsSection.classList.add("hidden");
    return;
  }

  // Heading text — singular/plural
  conflictsHeading.textContent = conflicts.length === 1
    ? "Source disagreement detected"
    : "Source disagreements detected";

  for (const conflict of conflicts) {
    const card = document.createElement("div");
    card.className = "conflict-card";

    // Topic heading
    const topicEl = document.createElement("h4");
    topicEl.className = "conflict-topic";
    topicEl.textContent = conflict.topic;
    card.appendChild(topicEl);

    // Positions
    if (Array.isArray(conflict.positions)) {
      for (const pos of conflict.positions) {
        const posEl = document.createElement("div");
        posEl.className = "conflict-position";
        const indices = Array.isArray(pos.indices) ? pos.indices : [];
        const indicesStr = indices.map(i => `[${i}]`).join(", ");
        const label = indices.length === 1 ? "Source" : "Sources";
        posEl.innerHTML = `<span class="conflict-position-label">${escapeHtml(label)} ${escapeHtml(indicesStr)}:</span> ${escapeHtml(pos.stance || "")}`;
        card.appendChild(posEl);
      }
    }

    // Resolution
    if (conflict.resolution) {
      const resEl = document.createElement("div");
      resEl.className = "conflict-resolution";
      resEl.innerHTML = `<strong>Resolution:</strong> ${escapeHtml(conflict.resolution)}`;
      card.appendChild(resEl);
    }

    conflictsList.appendChild(card);
  }

  // Ensure it is collapsed by default, then show
  conflictsSection.removeAttribute("open");
  conflictsSection.classList.remove("hidden");
}

function renderFollowups(followups) {
  followupsList.innerHTML = "";
  if (!followups || followups.length === 0) {
    followupsSection.classList.add("hidden");
    return;
  }
  for (const f of followups) {
    const btn = document.createElement("button");
    btn.className = "followup-btn";
    btn.type = "button";
    btn.textContent = f;
    btn.addEventListener("click", () => {
      // Reuse the input field — feels natural and lets the user edit before resubmitting
      queryInput.value = f;
      charCount.textContent = `${f.length} / 500`;
      window.scrollTo({ top: 0, behavior: "smooth" });
      // Slight delay so the scroll completes before the form re-renders
      setTimeout(() => form.requestSubmit(), 200);
    });
    followupsList.appendChild(btn);
  }
  followupsSection.classList.remove("hidden");
}

function renderReformulations(reformulations) {
  reformulationsList.innerHTML = "";
  if (!reformulations || reformulations.length === 0) {
    reformulationsSection.classList.add("hidden");
    return;
  }
  for (const r of reformulations) {
    const btn = document.createElement("button");
    btn.className = "reformulation-btn";
    btn.type = "button";
    btn.textContent = r;
    btn.addEventListener("click", () => {
      queryInput.value = r;
      charCount.textContent = `${r.length} / 500`;
      window.scrollTo({ top: 0, behavior: "smooth" });
      setTimeout(() => form.requestSubmit(), 200);
    });
    reformulationsList.appendChild(btn);
  }
  reformulationsSection.classList.remove("hidden");
}

function renderDiagnostics(data) {
  // Deduplicated source authorities from citations (in citation order)
  const authorities = [];
  const seen = new Set();
  if (Array.isArray(data.citations)) {
    for (const c of data.citations) {
      const auth = c.source_authority || "";
      if (auth && !seen.has(auth)) {
        seen.add(auth);
        authorities.push(auth);
      }
    }
  }
  const authoritiesStr = authorities.length > 0 ? authorities.join(", ") : "—";

  const rows = [
    ["Top retrieval score", data.top_retrieval_score?.toFixed(3) ?? "—"],
    ["Retrieval time", `${data.retrieval_latency_ms} ms`],
    ["Synthesis time", `${data.synthesis_latency_ms} ms`],
    ["Guardrail time", `${data.guardrail_latency_ms} ms`],
    ["Follow-ups time", `${data.followups_latency_ms ?? 0} ms`],
    ["Reformulations time", `${data.reformulations_latency_ms ?? 0} ms`],
    ["Total time", `${data.total_latency_ms} ms`],
    ["Model", data.model],
    ["Guardrail ran", data.guardrail_ran ? "yes" : "no"],
    ["Unsupported fraction", (data.unsupported_fraction ?? 0).toFixed(2)],
    ["Uncited claims flagged", String(data.uncited_claims_count ?? 0)],
    ["Source authorities", authoritiesStr],
  ];
  diagnosticsContent.innerHTML = rows
    .map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(String(v))}</dd>`)
    .join("");
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function truncate(s, n) { return s.length <= n ? s : s.slice(0, n - 1) + "…"; }

// ----- Main flow -----

async function runQuery(query) {
  // Step 1: clarify
  showOnly(loadingEl);
  loadingStatus.textContent = "Understanding the question…";

  let clarifyResult;
  try {
    clarifyResult = await fetchJSON(CLARIFY_URL, { query });
  } catch (err) {
    // If clarify fails, just proceed to answer — clarify is not critical
    console.warn("Clarify failed, proceeding to answer:", err);
    clarifyResult = { needs_clarification: false };
  }

  if (clarifyResult.needs_clarification) {
    showClarifyUI(query, clarifyResult.question, clarifyResult.options);
    return;
  }

  await runAnswer(query);
}

function showClarifyUI(originalQuery, question, options) {
  clarifyPrompt.textContent = question;
  clarifyOptions.innerHTML = "";

  for (const opt of options) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "clarify-option-btn";
    btn.textContent = opt;
    btn.addEventListener("click", () => {
      // Merge the clarification answer into the original query
      const mergedQuery = `${originalQuery} (${opt})`;
      runAnswer(mergedQuery);
    });
    clarifyOptions.appendChild(btn);
  }

  clarifySkip.onclick = () => runAnswer(originalQuery);
  showOnly(clarifyEl);
}

async function runAnswer(query) {
  showOnly(loadingEl);
  startLoadingAnimation();

  try {
    const data = await fetchJSON(ANSWER_URL, { query, top_k: TOP_K });

    if (data.abstained) {
      abstainBanner.classList.remove("hidden");
      abstainReason.textContent = data.abstain_reason || "";
      answerEl.innerHTML = "";
      citationsSection.classList.add("hidden");
      followupsSection.classList.add("hidden");
      sourceDiversityEl.classList.add("hidden");
      renderReformulations(data.suggested_reformulations);
      // Show conflicts even on abstention if present
      renderConflicts(data.conflicts);
    } else {
      abstainBanner.classList.add("hidden");
      renderSourceDiversity(data.citations);
      answerEl.innerHTML = renderAnswerWithCitations(data.answer, data.citations.length);
      if (data.citations.length > 0) {
        renderCitations(data.citations);
        citationsSection.classList.remove("hidden");
      } else {
        citationsSection.classList.add("hidden");
      }
      renderConflicts(data.conflicts);
      renderFollowups(data.suggested_followups);
      reformulationsSection.classList.add("hidden");
    }

    renderDiagnostics(data);
    showOnly(resultEl);
  } catch (err) {
    console.error(err);
    showError(err.message || "Something went wrong.");
  } finally {
    stopLoadingAnimation();
    submitBtn.disabled = false;
  }
}

// ----- Form handler -----
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const query = queryInput.value.trim();
  if (query.length < 3) return;
  submitBtn.disabled = true;
  await runQuery(query);
});

// Cmd/Ctrl+Enter to submit
queryInput.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
    e.preventDefault();
    form.requestSubmit();
  }
});
