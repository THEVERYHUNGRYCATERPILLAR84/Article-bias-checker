/**
 * VerityLens Frontend Application Controller.
 */

import { renderPolarityMeter, renderRadialGauge, renderSentenceArc } from "./charts.js";
import { renderAnnotatedText, renderSpanInspector } from "./highlighter.js";

const state = {
  samples: [],
  currentReport: null,
  activeCategories: new Set(["loaded", "subjective", "absolutist", "hedge", "attribution"]),
  mode: "single",
};

const $ = (id) => document.getElementById(id);

function showError(message) {
  $("error-text").textContent = message;
  $("error-banner").classList.remove("hidden");
}

function clearError() {
  $("error-banner").classList.add("hidden");
}

function updateLiveCounts() {
  const text = $("article-text").value;
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  $("live-counts").textContent = `${words} word${words === 1 ? "" : "s"} · ${text.length} characters`;
}

function scoreColorVar(score, invert = false) {
  const v = invert ? 100 - score : score;
  if (v >= 72) return "--green";
  if (v >= 52) return "--teal";
  if (v >= 35) return "--amber";
  return "--red";
}

function barClassForScore(score) {
  if (score >= 75) return "bar-green";
  if (score >= 55) return "bar-teal";
  if (score >= 38) return "bar-amber";
  return "bar-red";
}

async function apiPost(endpoint, payload) {
  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

/* ==================== SAMPLE LOADING ==================== */
async function loadSamples() {
  try {
    const res = await fetch("/api/samples");
    const data = await res.json();
    state.samples = data.samples || [];
    const container = $("sample-pills");
    container.innerHTML = "";

    for (const sample of state.samples) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sample-pill";
      btn.textContent = sample.label;
      btn.addEventListener("click", () => {
        $("article-title").value = sample.title;
        $("article-text").value = sample.text;
        updateLiveCounts();
        runSingleAnalysis();
      });
      container.appendChild(btn);
    }
  } catch (err) {
    console.warn("Could not load sample articles:", err);
  }
}

/* ==================== SINGLE ARTICLE ANALYSIS ==================== */
async function runSingleAnalysis() {
  clearError();
  const text = $("article-text").value.trim();
  const title = $("article-title").value.trim();

  if (!text) {
    showError("Please paste article text or choose one of the sample articles first.");
    return;
  }

  const btn = $("btn-analyze");
  btn.disabled = true;
  $("analyze-status").textContent = "Analyzing linguistic signals...";

  try {
    const report = await apiPost("/api/analyze", { text, title });
    state.currentReport = report;
    renderSingleReport(report);
    $("analyze-status").textContent = `Analyzed ${report.readability.word_count} words across ${report.readability.sentence_count} sentences.`;
  } catch (err) {
    showError(err.message);
    $("analyze-status").textContent = "";
  } finally {
    btn.disabled = false;
  }
}

function renderSingleReport(report) {
  const { bias, readability, keywords } = report;
  $("single-results").classList.remove("hidden");

  // 1. Verdict banner
  const badge = $("verdict-badge");
  badge.textContent = bias.objectivity_band.label;
  badge.className = `verdict-badge tone-${bias.objectivity_band.tone}`;

  $("result-title").textContent = report.title || "Article Analysis Report";
  $("verdict-summary").textContent = bias.objectivity_band.summary;

  const takeawaysEl = $("takeaways-list");
  takeawaysEl.innerHTML = "";
  for (const note of bias.key_takeaways) {
    const li = document.createElement("li");
    li.textContent = note;
    takeawaysEl.appendChild(li);
  }

  // 2. KPI Radial Gauges
  renderRadialGauge($("gauge-objectivity"), bias.objectivity_index, scoreColorVar(bias.objectivity_index));
  renderRadialGauge($("gauge-subjectivity"), bias.subjectivity_score, scoreColorVar(bias.subjectivity_score, true));
  renderRadialGauge($("gauge-readability"), readability.flesch_reading_ease, "--accent", readability.flesch_reading_ease.toFixed(0));
  $("kpi-readability-sub").textContent = `${readability.interpretation.level} · Grade ${readability.consensus_grade}`;
  renderRadialGauge($("gauge-sourcing"), bias.sourcing_score, scoreColorVar(bias.sourcing_score));

  // 3. Headline Audit Card
  const headlineCard = $("headline-audit-card");
  if (bias.headline_analysis) {
    const hl = bias.headline_analysis;
    headlineCard.classList.remove("hidden");
    $("headline-audit-title").textContent = `"${hl.title}"`;
    const pill = $("headline-verdict-pill");
    pill.textContent = `${hl.verdict} (${hl.risk_score}/100)`;
    pill.className = `pill ${hl.risk_score >= 55 ? "tone-low" : hl.risk_score >= 25 ? "tone-medium-low" : "tone-high"}`;

    const sigList = $("headline-signals");
    sigList.innerHTML = "";
    for (const s of hl.signals) {
      const li = document.createElement("li");
      li.textContent = s;
      sigList.appendChild(li);
    }
  } else {
    headlineCard.classList.add("hidden");
  }

  // 4. Filter Counts + Annotated Reader
  $("cnt-loaded").textContent = bias.counts.loaded;
  $("cnt-subjective").textContent = bias.counts.subjective;
  $("cnt-absolutist").textContent = bias.counts.absolutist;
  $("cnt-hedge").textContent = bias.counts.hedge;
  $("cnt-attribution").textContent = bias.counts.quotes + bias.counts.attribution_verbs;

  refreshAnnotatedReader();

  // 5. Sentiment & Emotional Intensity
  $("sentiment-label").textContent = bias.sentiment_label;
  $("sentiment-score").textContent = `${bias.sentiment_polarity >= 0 ? "+" : ""}${bias.sentiment_polarity.toFixed(2)}`;
  renderPolarityMeter($("polarity-meter"), bias.sentiment_polarity);

  $("intensity-val").textContent = `${bias.emotional_intensity} / 100`;
  const intensityBar = $("intensity-bar");
  intensityBar.style.width = `${bias.emotional_intensity}%`;
  intensityBar.className = `bar-fill ${bias.emotional_intensity >= 55 ? "bar-red" : bias.emotional_intensity >= 30 ? "bar-amber" : "bar-teal"}`;

  // 6. Transparent Objectivity Components
  const compContainer = $("components-breakdown");
  compContainer.innerHTML = "";
  for (const comp of bias.score_components) {
    const wrap = document.createElement("div");
    wrap.innerHTML = `
      <div class="comp-item-head">
        <span>${comp.name} <span class="muted">(${comp.weight}%)</span></span>
        <span class="mono-sm">${comp.score}</span>
      </div>
      <div class="bar-track">
        <div class="bar-fill ${barClassForScore(comp.score)}" style="width: ${comp.score}%"></div>
      </div>
      <div class="comp-detail"></div>
    `;
    wrap.querySelector(".comp-detail").textContent = comp.detail;
    compContainer.appendChild(wrap);
  }

  // 7. Loaded Language Breakdown
  const lbContainer = $("loaded-breakdown");
  lbContainer.innerHTML = "";
  const lbEntries = [
    { key: "sensationalism", label: "Sensationalism / Tabloid", cls: "bar-red" },
    { key: "partisan_or_moralizing", label: "Partisan / Moralizing", cls: "bar-purple" },
    { key: "fear_or_urgency", label: "Fear / Urgency Framing", cls: "bar-amber" },
  ];
  const maxLb = Math.max(1, ...lbEntries.map((e) => bias.loaded_breakdown[e.key] || 0));
  for (const entry of lbEntries) {
    const val = bias.loaded_breakdown[entry.key] || 0;
    const pct = val === 0 ? 0 : Math.max(8, (val / maxLb) * 100);
    const row = document.createElement("div");
    row.innerHTML = `
      <div class="comp-item-head">
        <span>${entry.label}</span>
        <span class="mono-sm">${val}</span>
      </div>
      <div class="bar-track">
        <div class="bar-fill ${entry.cls}" style="width: ${pct}%"></div>
      </div>
    `;
    lbContainer.appendChild(row);
  }

  // 8. Sentence-by-Sentence Emotional Arc
  const previewEl = $("sentence-preview");
  previewEl.innerHTML = `<span class="muted">Hover or click a sentence node in the chart above to inspect it.</span>`;
  renderSentenceArc($("sentence-arc-chart"), bias.sentence_arc, (s) => {
    previewEl.innerHTML = "";
    const meta = document.createElement("div");
    meta.className = "inspector-top";
    meta.innerHTML = `
      <span class="mono-pill">Sentence ${s.index}</span>
      <span class="mono-sm">Polarity: <strong>${s.polarity >= 0 ? "+" : ""}${s.polarity.toFixed(2)}</strong></span>
      <span class="mono-sm">Subjectivity: <strong>${(s.subjectivity * 100).toFixed(0)}%</strong></span>
      <span class="mono-sm">Loaded hits: <strong>${s.loaded_count}</strong></span>
    `;
    const body = document.createElement("p");
    body.style.margin = "8px 0 0";
    body.style.fontFamily = "var(--font-serif)";
    body.textContent = s.text;
    previewEl.appendChild(meta);
    previewEl.appendChild(body);
  });

  // 9. Readability Suite
  $("readability-audience").textContent = `Target audience: ${readability.interpretation.audience} · Est. reading time: ${readability.reading_time_minutes} min`;
  const metrics = [
    { label: "Flesch-Kincaid Grade", val: `Grade ${readability.flesch_kincaid_grade}` },
    { label: "Gunning Fog Index", val: readability.gunning_fog_index.toFixed(1) },
    { label: "Coleman-Liau Index", val: readability.coleman_liau_index.toFixed(1) },
    { label: "SMOG Index", val: readability.smog_index.toFixed(1) },
    { label: "Lexical Diversity (MATTR)", val: `${readability.lexical_diversity_mattr}%` },
    { label: "Complex Words (3+ syl)", val: `${readability.complex_word_ratio}%` },
    { label: "Words / Syllables", val: `${readability.word_count} / ${readability.syllable_count}` },
    { label: "Avg Word Length", val: `${readability.avg_word_length} chars` },
  ];
  const rTable = $("readability-table");
  rTable.innerHTML = "";
  for (const m of metrics) {
    const box = document.createElement("div");
    box.className = "metric-box";
    box.innerHTML = `<div class="metric-box-label">${m.label}</div><div class="metric-box-val">${m.val}</div>`;
    rTable.appendChild(box);
  }

  // Sentence length stacked bar
  const dist = readability.sentence_length_distribution;
  const totalS = Math.max(1, dist.short + dist.medium + dist.long);
  $("avg-sentence-len").textContent = `Avg ${readability.avg_words_per_sentence} words/sentence`;
  $("sent-dist-bar").innerHTML = `
    <div style="width:${(dist.short / totalS) * 100}%; background: var(--teal)" title="Short (<12 words): ${dist.short}"></div>
    <div style="width:${(dist.medium / totalS) * 100}%; background: var(--accent)" title="Medium (12-24 words): ${dist.medium}"></div>
    <div style="width:${(dist.long / totalS) * 100}%; background: var(--amber)" title="Long (25+ words): ${dist.long}"></div>
  `;
  $("sent-dist-legend").innerHTML = `
    <span><i class="legend-dot" style="background:var(--teal)"></i>Short (&lt;12w): ${dist.short}</span>
    <span><i class="legend-dot" style="background:var(--accent)"></i>Medium (12–24w): ${dist.medium}</span>
    <span><i class="legend-dot" style="background:var(--amber)"></i>Long (25+w): ${dist.long}</span>
  `;

  // 10. RAKE Keyphrases & Top Words
  const kpEl = $("keyphrase-chips");
  kpEl.innerHTML = "";
  for (const kp of keywords.keyphrases) {
    const chip = document.createElement("span");
    chip.className = "kp-chip";
    chip.textContent = kp.phrase;
    const sc = document.createElement("span");
    sc.className = "kp-score";
    sc.textContent = kp.score.toFixed(1);
    chip.appendChild(sc);
    kpEl.appendChild(chip);
  }

  const wordsEl = $("top-words-chart");
  wordsEl.innerHTML = "";
  const maxW = Math.max(1, ...(keywords.top_words.map((w) => w.count)));
  for (const item of keywords.top_words.slice(0, 8)) {
    const row = document.createElement("div");
    row.className = "word-bar-row";
    const lbl = document.createElement("span");
    lbl.className = "word-bar-label";
    lbl.textContent = item.word;
    const track = document.createElement("div");
    track.className = "bar-track";
    track.style.margin = "0";
    const fill = document.createElement("div");
    fill.className = "bar-fill bar-accent";
    fill.style.width = `${(item.count / maxW) * 100}%`;
    track.appendChild(fill);
    const cnt = document.createElement("span");
    cnt.className = "mono-sm";
    cnt.style.textAlign = "right";
    cnt.textContent = item.count;
    row.append(lbl, track, cnt);
    wordsEl.appendChild(row);
  }
}

function refreshAnnotatedReader() {
  if (!state.currentReport) return;
  const inspector = $("span-inspector");
  inspector.innerHTML = `<span class="muted">Select any highlighted phrase above to view its linguistic rationale.</span>`;
  renderAnnotatedText(
    $("annotated-text"),
    state.currentReport.text,
    state.currentReport.bias.spans,
    state.activeCategories,
    (span, meta) => renderSpanInspector(inspector, span, meta)
  );
}

/* ==================== COMPARE TWO ARTICLES ==================== */
function loadPairedSamples() {
  const wire = state.samples.find((s) => s.id === "wire_transit");
  const oped = state.samples.find((s) => s.id === "oped_transit");
  if (!wire || !oped) return;

  $("cmp-title-a").value = wire.title;
  $("cmp-text-a").value = wire.text;
  $("cmp-title-b").value = oped.title;
  $("cmp-text-b").value = oped.text;
  runComparison();
}

async function runComparison() {
  clearError();
  const text_a = $("cmp-text-a").value.trim();
  const text_b = $("cmp-text-b").value.trim();
  const title_a = $("cmp-title-a").value.trim() || "Article A";
  const title_b = $("cmp-title-b").value.trim() || "Article B";

  if (!text_a || !text_b) {
    showError("Please provide text for both Article A and Article B to compare.");
    return;
  }

  const btn = $("btn-compare");
  btn.disabled = true;
  try {
    const data = await apiPost("/api/compare", { text_a, text_b, title_a, title_b });
    renderComparisonReport(data);
  } catch (err) {
    showError(err.message);
  } finally {
    btn.disabled = false;
  }
}

function renderComparisonReport(data) {
  $("compare-results").classList.remove("hidden");
  const { article_a: a, article_b: b, vocabulary, insights } = data;

  const insightsEl = $("compare-insights");
  insightsEl.innerHTML = "";
  for (const item of insights) {
    const li = document.createElement("li");
    li.textContent = item;
    insightsEl.appendChild(li);
  }

  const rows = [
    { label: "Objectivity Index", valA: a.bias.objectivity_index, valB: b.bias.objectivity_index, max: 100, unit: "" },
    { label: "Subjectivity Score", valA: a.bias.subjectivity_score, valB: b.bias.subjectivity_score, max: 100, unit: "" },
    { label: "Emotional Intensity", valA: a.bias.emotional_intensity, valB: b.bias.emotional_intensity, max: 100, unit: "" },
    { label: "Sourcing & Evidence", valA: a.bias.sourcing_score, valB: b.bias.sourcing_score, max: 100, unit: "" },
    { label: "Consensus Reading Grade", valA: a.readability.consensus_grade, valB: b.readability.consensus_grade, max: 18, unit: "" },
  ];

  const barsEl = $("compare-bars");
  barsEl.innerHTML = "";
  for (const r of rows) {
    const diff = r.valA - r.valB;
    const diffStr = `${diff >= 0 ? "+" : ""}${diff.toFixed(1)}`;
    const div = document.createElement("div");
    div.className = "cmp-metric-row";
    div.innerHTML = `
      <div class="cmp-metric-head">
        <span>${r.label}</span>
        <span class="mono-sm muted">Delta (A − B): ${diffStr}</span>
      </div>
      <div class="cmp-pair-bars">
        <div class="cmp-bar-line">
          <span>Article A</span>
          <div class="bar-track" style="margin:0"><div class="bar-fill bar-accent" style="width:${Math.min(100, (r.valA / r.max) * 100)}%"></div></div>
          <span class="mono-sm" style="text-align:right">${r.valA}</span>
        </div>
        <div class="cmp-bar-line">
          <span>Article B</span>
          <div class="bar-track" style="margin:0"><div class="bar-fill bar-amber" style="width:${Math.min(100, (r.valB / r.max) * 100)}%"></div></div>
          <span class="mono-sm" style="text-align:right">${r.valB}</span>
        </div>
      </div>
    `;
    barsEl.appendChild(div);
  }

  // Vocabulary overlap
  const vocabEl = $("vocab-overlap");
  vocabEl.innerHTML = "";
  const groups = [
    { title: "Shared Core Terms", items: vocabulary.shared_top_terms, cls: "shared" },
    { title: "Distinctive to Article A", items: vocabulary.unique_to_a, cls: "" },
    { title: "Distinctive to Article B", items: vocabulary.unique_to_b, cls: "" },
  ];
  for (const g of groups) {
    const sec = document.createElement("div");
    sec.className = "vocab-group";
    const h4 = document.createElement("h4");
    h4.textContent = g.title;
    const tags = document.createElement("div");
    tags.className = "vocab-tags";
    if (!g.items.length) {
      const empty = document.createElement("span");
      empty.className = "muted";
      empty.textContent = "None";
      tags.appendChild(empty);
    } else {
      for (const word of g.items) {
        const tag = document.createElement("span");
        tag.className = `vocab-tag ${g.cls}`;
        tag.textContent = word;
        tags.appendChild(tag);
      }
    }
    sec.append(h4, tags);
    vocabEl.appendChild(sec);
  }

  // Side-by-side annotated text
  const allCats = new Set(["loaded", "subjective", "absolutist", "hedge", "attribution"]);
  $("cmp-reader-title-a").textContent = a.title || "Article A";
  $("cmp-badge-a").textContent = `Objectivity ${a.bias.objectivity_index}/100`;
  renderAnnotatedText($("cmp-annotated-a"), a.text, a.bias.spans, allCats);

  $("cmp-reader-title-b").textContent = b.title || "Article B";
  $("cmp-badge-b").textContent = `Objectivity ${b.bias.objectivity_index}/100`;
  renderAnnotatedText($("cmp-annotated-b"), b.text, b.bias.spans, allCats);
}

/* ==================== EXPORT UTILITIES ==================== */
function downloadFile(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function exportMarkdown() {
  if (!state.currentReport) return;
  const r = state.currentReport;
  const { bias, readability, keywords } = r;

  const lines = [
    `# VerityLens Analysis Report: ${r.title || "Untitled Article"}`,
    "",
    `> **Verdict:** ${bias.objectivity_band.label} (${bias.objectivity_index}/100) — ${bias.objectivity_band.summary}`,
    "",
    "## Key Metrics",
    "| Metric | Score |",
    "| --- | --- |",
    `| Objectivity Index | ${bias.objectivity_index} / 100 |`,
    `| Subjectivity Score | ${bias.subjectivity_score} / 100 |`,
    `| Sentiment Polarity | ${bias.sentiment_polarity >= 0 ? "+" : ""}${bias.sentiment_polarity} (${bias.sentiment_label}) |`,
    `| Emotional Intensity | ${bias.emotional_intensity} / 100 |`,
    `| Sourcing & Evidence | ${bias.sourcing_score} / 100 |`,
    `| Flesch Reading Ease | ${readability.flesch_reading_ease} (${readability.interpretation.level}) |`,
    `| Consensus Reading Grade | Grade ${readability.consensus_grade} |`,
    `| Lexical Diversity (MATTR) | ${readability.lexical_diversity_mattr}% |`,
    "",
    "## Key Takeaways",
    ...bias.key_takeaways.map((t) => `- ${t}`),
    "",
    "## Top RAKE Keyphrases",
    ...keywords.keyphrases.map((kp) => `- **${kp.phrase}** (score: ${kp.score})`),
    "",
    "## Flagged Loaded / Subjective Phrases",
    ...bias.spans
      .filter((s) => s.category === "loaded" || s.category === "subjective" || s.category === "absolutist")
      .map((s) => `- \`${s.text}\` (*${s.category}*): ${s.reason}`),
  ];

  downloadFile("veritylens-report.md", lines.join("\n"), "text/markdown;charset=utf-8");
}

function exportJson() {
  if (!state.currentReport) return;
  downloadFile(
    "veritylens-report.json",
    JSON.stringify(state.currentReport, null, 2),
    "application/json;charset=utf-8"
  );
}

/* ==================== EVENT WIRING ==================== */
function init() {
  loadSamples();
  updateLiveCounts();

  $("article-text").addEventListener("input", updateLiveCounts);
  $("btn-analyze").addEventListener("click", runSingleAnalysis);
  $("btn-clear").addEventListener("click", () => {
    $("article-title").value = "";
    $("article-text").value = "";
    $("single-results").classList.add("hidden");
    $("analyze-status").textContent = "";
    state.currentReport = null;
    updateLiveCounts();
    clearError();
  });

  $("error-close").addEventListener("click", clearError);

  // Mode switching
  document.querySelectorAll(".mode-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const mode = tab.dataset.mode;
      state.mode = mode;
      document.querySelectorAll(".mode-tab").forEach((t) => {
        const active = t.dataset.mode === mode;
        t.classList.toggle("active", active);
        t.setAttribute("aria-selected", String(active));
      });
      $("view-single").classList.toggle("hidden", mode !== "single");
      $("view-compare").classList.toggle("hidden", mode !== "compare");
      clearError();
    });
  });

  // Highlight layer filter chips
  document.querySelectorAll("#highlight-filters .filter-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const cat = chip.dataset.cat;
      if (state.activeCategories.has(cat)) {
        state.activeCategories.delete(cat);
        chip.classList.remove("active");
      } else {
        state.activeCategories.add(cat);
        chip.classList.add("active");
      }
      refreshAnnotatedReader();
    });
  });

  // File upload (.txt / .md)
  $("file-upload").addEventListener("change", async (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const content = await file.text();
    $("article-title").value = file.name.replace(/\.(txt|md)$/i, "");
    $("article-text").value = content;
    updateLiveCounts();
    ev.target.value = "";
  });

  // URL import drawer
  $("btn-toggle-url").addEventListener("click", () => {
    $("url-panel").classList.toggle("hidden");
    if (!$("url-panel").classList.contains("hidden")) {
      $("url-input").focus();
    }
  });

  $("btn-fetch-url").addEventListener("click", async () => {
    clearError();
    const url = $("url-input").value.trim();
    if (!url) {
      showError("Please enter a valid http:// or https:// article URL.");
      return;
    }
    const btn = $("btn-fetch-url");
    btn.disabled = true;
    btn.textContent = "Fetching...";
    try {
      const extracted = await apiPost("/api/fetch-url", { url });
      $("article-title").value = extracted.title || "";
      $("article-text").value = extracted.text || "";
      updateLiveCounts();
      $("url-panel").classList.add("hidden");
      runSingleAnalysis();
    } catch (err) {
      showError(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Fetch Article";
    }
  });

  // Compare view buttons
  $("btn-load-pair").addEventListener("click", loadPairedSamples);
  $("btn-compare").addEventListener("click", runComparison);
  $("btn-compare-clear").addEventListener("click", () => {
    $("cmp-title-a").value = "";
    $("cmp-text-a").value = "";
    $("cmp-title-b").value = "";
    $("cmp-text-b").value = "";
    $("compare-results").classList.add("hidden");
    clearError();
  });

  // Exports
  $("btn-export-md").addEventListener("click", exportMarkdown);
  $("btn-export-json").addEventListener("click", exportJson);

  // Methodology modal
  $("btn-methodology").addEventListener("click", () => $("methodology-modal").classList.remove("hidden"));
  $("btn-close-modal").addEventListener("click", () => $("methodology-modal").classList.add("hidden"));
  $("methodology-modal").addEventListener("click", (ev) => {
    if (ev.target === $("methodology-modal")) $("methodology-modal").classList.add("hidden");
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") $("methodology-modal").classList.add("hidden");
  });

  // Theme toggle
  const savedTheme = localStorage.getItem("veritylens-theme") || "light";
  document.documentElement.dataset.theme = savedTheme;
  $("theme-label").textContent = savedTheme === "dark" ? "Light Mode" : "Dark Mode";

  $("btn-theme").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("veritylens-theme", next);
    $("theme-label").textContent = next === "dark" ? "Light Mode" : "Dark Mode";
  });
}

init();
