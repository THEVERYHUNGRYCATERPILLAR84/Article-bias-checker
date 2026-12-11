"""Pure-Python RAKE (Rapid Automatic Keyword Extraction) and term-salience analyzer.

Reference algorithm: Rose et al. (2010), "Automatic Keyword Extraction from
Individual Documents". Splits text into candidate keyphrases around stop words
and punctuation, computes word degree/frequency ratios from co-occurrence, and
ranks multi-word and single-word phrases by cumulative score.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from .lexicons import STOP_WORDS
from .readability import tokenize_words

_PHRASE_DELIM_RE = re.compile(r"[.!?,;:\n\r()\[\]{}\"'“”‘’—–/\\|]+")


def extract_keywords(text: str, top_n: int = 10) -> dict[str, Any]:
    """Extract top RAKE keyphrases and top content-word frequencies."""
    if not text or not text.strip():
        return {"keyphrases": [], "top_words": []}

    # Build candidate phrases split by punctuation and stop words
    chunks = _PHRASE_DELIM_RE.split(text)
    candidates: list[list[str]] = []

    for chunk in chunks:
        tokens = [w.lower() for w in tokenize_words(chunk)]
        current: list[str] = []
        for token in tokens:
            if token in STOP_WORDS or len(token) < 3:
                if current:
                    candidates.append(current)
                    current = []
            else:
                current.append(token)
        if current:
            candidates.append(current)

    # Compute word frequency and co-occurrence degree
    word_freq: Counter[str] = Counter()
    word_degree: defaultdict[str, int] = defaultdict(int)

    for phrase_tokens in candidates:
        # Cap phrase length at 4 words to avoid noisy long clauses
        if len(phrase_tokens) > 4:
            continue
        degree = len(phrase_tokens) - 1
        for token in phrase_tokens:
            word_freq[token] += 1
            word_degree[token] += degree

    # Total degree includes self-occurrence (deg(w) + freq(w))
    word_scores = {
        word: (word_degree[word] + freq) / freq
        for word, freq in word_freq.items()
    }

    phrase_scores: dict[str, float] = {}
    phrase_counts: Counter[str] = Counter()
    for phrase_tokens in candidates:
        if not (1 <= len(phrase_tokens) <= 4):
            continue
        phrase_str = " ".join(phrase_tokens)
        phrase_counts[phrase_str] += 1
        score = sum(word_scores[w] for w in phrase_tokens)
        # Mild frequency boost so recurring topic phrases surface reliably
        phrase_scores[phrase_str] = round(score * (1.0 + 0.15 * (phrase_counts[phrase_str] - 1)), 2)

    ranked_phrases = sorted(
        phrase_scores.items(),
        key=lambda item: (-item[1], -phrase_counts[item[0]], item[0]),
    )[:top_n]

    # Top individual content words across the whole article
    all_words = [
        w.lower()
        for w in tokenize_words(text)
        if len(w) >= 3 and w.lower() not in STOP_WORDS
    ]
    top_words = [
        {"word": word, "count": count}
        for word, count in Counter(all_words).most_common(12)
    ]

    return {
        "keyphrases": [
            {"phrase": phrase, "score": score, "count": phrase_counts[phrase]}
            for phrase, score in ranked_phrases
        ],
        "top_words": top_words,
    }
