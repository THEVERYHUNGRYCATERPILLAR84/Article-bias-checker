# VerityLens — News Bias, Framing & Readability Analyzer

**VerityLens** is a full-stack **Python + JavaScript** web application that analyzes news articles, editorials, and essays for linguistic bias, loaded framing, sentiment polarity, emotional intensity, source attribution, readability, and keyphrase salience — with **zero external dependencies**.

Every NLP algorithm (syllable counting, five readability indices, negation-aware sentiment scoring, framing span detection, and RAKE keyphrase extraction) is implemented transparently from scratch so that every metric can be inspected and verified directly against the source text.

---

## Key Features

- **Transparent Objectivity Index (0–100):** Weighted composite of 5 interpretable sub-scores (*Neutral Framing*, *Editorial Restraint*, *Emotional Moderation*, *Epistemic Balance*, and *Sourcing & Evidence*) — no opaque black-box scoring.
- **Interactive Annotated Text Reader:** Highlights exact spans for **Loaded Language**, **Subjective / Editorial Markers**, **Absolutist Claims**, **Epistemic Hedges**, and **Direct Quotes & Attributions**, with hover/click explanations. Quotes are separated from the author's own prose so quoted speech isn't misattributed to the journalist.
- **Negation & Intensifier-Aware Sentiment + Emotional Intensity:** Handles negation windows (*"not effective"*) and degree modifiers (*"extremely"* / *"slightly"*), and separates **net polarity** from **emotional intensity** (catching polarized articles whose positive and negative terms cancel out).
- **Headline vs. Body Clickbait Audit:** Compares headline framing intensity and sensationalism against the article body.
- **Sentence-by-Sentence Emotional Arc:** Interactive SVG timeline plotting sentiment polarity and subjectivity across every sentence.
- **5 Readability Indices + MATTR:** Flesch Reading Ease, Flesch-Kincaid Grade Level, Gunning Fog Index, Coleman-Liau Index, SMOG Index, and length-normalized Moving-Average Type-Token Ratio (MATTR).
- **RAKE Keyphrase Extraction:** Pure-Python implementation of Rapid Automatic Keyword Extraction using word co-occurrence degree/frequency ratios.
- **Side-by-Side Framing Comparison:** Compare two articles covering the same event (includes a built-in wire report vs. opinion editorial sample pair) with metric deltas, vocabulary overlap, and side-by-side annotated text.
- **Report Export & Input Flexibility:** Paste text, upload `.txt`/`.md` files, import public article URLs (with SSRF protection), and export full Markdown or JSON reports.

---

## Quick Start

Requires **Python 3.9+** (no `pip install` or `npm install` needed).

```bash
# 1. Run the web server
python3 server.py

# 2. Open in your browser
#    http://127.0.0.1:8000
```

You can also customize the host/port:

```bash
python3 server.py --host 127.0.0.1 --port 8080
```

### Running Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Deploying Live on Render

VerityLens includes a [`render.yaml`](render.yaml) Blueprint and automatically binds to `0.0.0.0:$PORT` in cloud environments.

### Option A — 1-Click Blueprint (Recommended)
1. Push this repository to **GitHub**.
2. Sign in to [Render](https://render.com) and click **New + → Blueprint**.
3. Connect your GitHub repository — Render will automatically read `render.yaml`, run the unit test suite during the build, and deploy on the **Free** plan with health checks at `/api/health`.

### Option B — Manual Web Service Setup
1. In Render, click **New + → Web Service** and connect your GitHub repo.
2. Configure:
   - **Runtime:** Python 3
   - **Build Command:** `python -m unittest discover -s tests -v`
   - **Start Command:** `python server.py --host 0.0.0.0`
   - **Health Check Path:** `/api/health`
3. Click **Create Web Service**.

---

## Project Architecture

```text
news-bias-analyzer/
├── server.py                  # Multi-threaded Python HTTP server (REST API + static files)
├── analyzer/
│   ├── lexicons.py            # Transparent weighted sentiment, framing, hedging & stop-word lexicons
│   ├── readability.py         # Tokenizer, syllable heuristic, 5 readability indices & MATTR
│   ├── bias_engine.py         # Sentiment, subjectivity, span detection, headline audit & Objectivity Index
│   ├── keywords.py            # Pure-Python RAKE keyphrase extraction & term frequencies
│   ├── scraper.py             # Safe stdlib HTML article extractor with private-IP SSRF guards
│   ├── pipeline.py            # Single-article orchestrator & side-by-side comparison diffing
│   └── samples.py             # 4 built-in sample articles (including paired transit policy coverage)
├── static/
│   ├── index.html             # Single-page editorial dashboard UI
│   ├── css/styles.css         # Responsive light/dark theme editorial styling
│   └── js/
│       ├── app.js             # Frontend controller, state, API client & Markdown/JSON exports
│       ├── charts.js          # Custom SVG radial gauges, polarity meter & sentence arc chart
│       └── highlighter.js     # XSS-safe DOM text annotator & span explanation inspector
└── tests/
    └── test_analyzer.py       # Unit tests + live HTTP server integration tests
```

---

## Mathematical & Algorithmic Foundations

1. **Readability Formulas** (`analyzer/readability.py`):
   - **Flesch Reading Ease:** `206.835 - 1.015 * (words / sentences) - 84.6 * (syllables / words)`
   - **Flesch-Kincaid Grade:** `0.39 * (words / sentences) + 11.8 * (syllables / words) - 15.59`
   - **Gunning Fog:** `0.4 * ((words / sentences) + 100 * (complex_words / words))`
   - **Coleman-Liau:** `0.0588 * L - 0.296 * S - 15.8` (character-based, insensitive to syllable errors)
   - **SMOG:** `1.0430 * sqrt(polysyllables * (30 / sentences)) + 3.1291`
   - **MATTR (window = 50):** Computes mean Type-Token Ratio across sliding 50-word windows so longer articles aren't artificially penalized for repeating common nouns.

2. **Negation-Aware Sentiment** (`analyzer/bias_engine.py`):
   - Each sentence token is scored against weighted lexicons (`0.5`–`2.0`), scaled by adjacent intensifiers/downtoners, and inverted (with `0.75x` dampening) inside a 3-token negation window.
   - Normalized via `tanh(net_score / max(2.2, sqrt(tokens)))` into `[-1, +1]`.

3. **RAKE Keyphrase Extraction** (`analyzer/keywords.py`):
   - Splits text into candidate phrases on punctuation and stop words, computes word co-occurrence degree `deg(w)` and frequency `freq(w)`, scores each word as `(deg(w) + freq(w)) / freq(w)`, and ranks phrases by summed word score.

---

## Limitations & Responsible Use

- **Linguistic framing != factual accuracy:** A completely fabricated article written in calm, neutral prose will still score high on linguistic objectivity. VerityLens measures *how* a text is framed, not *whether* its claims are true.
- **Sarcasm & subtle omission bias:** Lexicon-based NLP cannot reliably detect dry irony or bias caused by omitting key counter-arguments ("selection bias").
- **English-only heuristics:** The syllable counter and lexicons are designed for English news prose.

---

## REST API Reference

| Endpoint | Method | Description |
| --- | --- | --- |
| `/api/health` | `GET` | Health check |
| `/api/samples` | `GET` | Returns built-in sample articles |
| `/api/analyze` | `POST` | Analyzes `{ "title": "...", "text": "..." }` |
| `/api/compare` | `POST` | Compares `{ "title_a", "text_a", "title_b", "text_b" }` |
| `/api/fetch-url` | `POST` | Extracts title and paragraphs from `{ "url": "https://..." }` |

---

## License

MIT License — see [LICENSE](LICENSE).
