"""Readability metrics, tokenization, syllable counting, and lexical diversity.

Implements five standard readability formulas from scratch:
  1. Flesch Reading Ease (FRE)
  2. Flesch-Kincaid Grade Level (FKGL)
  3. Gunning Fog Index
  4. Coleman-Liau Index (CLI)
  5. SMOG Index
Plus Type-Token Ratio (TTR) and length-normalized Moving-Average TTR (MATTR).
"""

from __future__ import annotations

import math
import re
from typing import Any

# Common abbreviations that should not trigger sentence boundaries.
_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc",
    "fig", "no", "vol", "inc", "ltd", "corp", "gov", "sen", "rep",
    "gen", "col", "lt", "sgt", "jan", "feb", "mar", "apr", "jun",
    "jul", "aug", "sep", "sept", "oct", "nov", "dec", "u.s", "u.k",
    "e.g", "i.e", "a.m", "p.m",
}

# Known syllable count overrides where simple vowel-group rules frequently miscount.
_SYLLABLE_EXCEPTIONS: dict[str, int] = {
    "actually": 4,
    "area": 3,
    "areas": 3,
    "average": 3,
    "business": 2,
    "businesses": 3,
    "camera": 3,
    "create": 2,
    "created": 3,
    "creates": 2,
    "creating": 3,
    "different": 3,
    "economic": 4,
    "economics": 4,
    "economy": 4,
    "evening": 2,
    "every": 2,
    "everything": 3,
    "family": 3,
    "fire": 2,
    "hour": 2,
    "hours": 2,
    "idea": 3,
    "ideas": 3,
    "interesting": 4,
    "literally": 4,
    "media": 3,
    "national": 3,
    "people": 2,
    "policy": 3,
    "policies": 3,
    "power": 2,
    "quiet": 2,
    "real": 1,
    "reality": 4,
    "really": 2,
    "science": 2,
    "several": 3,
    "society": 4,
    "usually": 4,
    "video": 3,
}

_WORD_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?")
_ALPHA_RE = re.compile(r"[A-Za-z]")


def split_sentences_with_spans(text: str) -> list[dict[str, Any]]:
    """Split text into sentences while preserving exact character offsets."""
    if not text or not text.strip():
        return []

    sentences: list[dict[str, Any]] = []
    n = len(text)
    start = 0

    # Skip leading whitespace
    while start < n and text[start].isspace():
        start += 1

    i = start
    while i < n:
        ch = text[i]
        is_newline_break = ch == "\n" and i + 1 < n and text[i + 1] == "\n"
        is_terminal = ch in ".!?"

        if is_newline_break:
            segment = text[start:i].strip()
            if segment:
                seg_start = text.find(segment, start, i + 1)
                sentences.append({
                    "text": segment,
                    "start": seg_start,
                    "end": seg_start + len(segment),
                })
            while i < n and text[i].isspace():
                i += 1
            start = i
            continue

        if is_terminal:
            # Avoid splitting decimals like 3.5 or ellipsis ...
            if ch == "." and i > 0 and i + 1 < n and text[i - 1].isdigit() and text[i + 1].isdigit():
                i += 1
                continue

            # Consume repeated punctuation like ?! or ...
            end_punct = i
            while end_punct + 1 < n and text[end_punct + 1] in ".!?":
                end_punct += 1

            # Include closing quotes/brackets immediately attached to punctuation
            while end_punct + 1 < n and text[end_punct + 1] in "\"'”’)]":
                end_punct += 1

            # Check for abbreviation before a single period
            if ch == "." and end_punct == i:
                word_match = re.search(r"([A-Za-z.]+)$", text[start:i])
                if word_match:
                    token = word_match.group(1).lower().strip(".")
                    if token in _ABBREVIATIONS or (len(token) == 1 and token.isalpha()):
                        i += 1
                        continue

            # Ensure boundary is end of string or followed by whitespace
            next_idx = end_punct + 1
            if next_idx >= n or text[next_idx].isspace():
                segment = text[start:next_idx].strip()
                if segment:
                    seg_start = text.find(segment, start, next_idx + 1)
                    sentences.append({
                        "text": segment,
                        "start": seg_start,
                        "end": seg_start + len(segment),
                    })
                i = next_idx
                while i < n and text[i].isspace():
                    i += 1
                start = i
                continue

        i += 1

    if start < n:
        tail = text[start:].strip()
        if tail:
            seg_start = text.find(tail, start)
            sentences.append({
                "text": tail,
                "start": seg_start,
                "end": seg_start + len(tail),
            })

    return sentences


def tokenize_words(text: str) -> list[str]:
    """Return alphabetic word tokens (preserving internal apostrophes)."""
    return [m.group(0).replace("’", "'") for m in _WORD_RE.finditer(text)]


def count_syllables(word: str) -> int:
    """Estimate English syllable count using orthographic vowel-group heuristics."""
    cleaned = re.sub(r"[^a-z]", "", word.lower())
    if not cleaned:
        return 0
    if cleaned in _SYLLABLE_EXCEPTIONS:
        return _SYLLABLE_EXCEPTIONS[cleaned]
    if len(cleaned) <= 3:
        return 1

    # Remove common silent suffixes before vowel-group counting
    working = cleaned
    if working.endswith("es") and not working.endswith(("ses", "zes", "xes", "ches", "shes")):
        working = working[:-2]
    elif working.endswith("ed") and not working.endswith(("ted", "ded")):
        working = working[:-2]
    elif working.endswith("e") and not working.endswith("le"):
        working = working[:-1]
    elif working.endswith("le") and len(working) > 2 and working[-3] in "aeiouy":
        working = working[:-1]

    # Adjust for silent internal 'e' before common suffixes (-ly, -ment, -ness, -ful)
    working = re.sub(r"([bcdfghjklmnpqrstvwxz])e(ly|ment|ments|ness|ful)$", r"\1\2", working)

    vowel_groups = re.findall(r"[aeiouy]+", working)
    count = len(vowel_groups)

    # Adjust for vowel hiatuses that usually form two syllables (e.g., 'io' in 'radio', 'ia' in 'giant')
    if re.search(r"ia", working) and not re.search(r"(cia|tia)", working):
        count += 1
    if re.search(r"io", working) and not re.search(r"(tion|sion|cion)", working):
        count += 1
    for pattern in (r"eo", r"uo", r"iu"):
        if re.search(pattern, working):
            count += 1
    if re.search(r"(?<![qg])ua", working):
        count += 1

    return max(1, count)


def is_complex_word(word: str) -> bool:
    """Return True if word qualifies as 'complex' for Gunning Fog (>=3 syllables, non-inflected)."""
    lower = word.lower()
    if count_syllables(lower) < 3:
        return False
    # Exclude simple 3-syllable words made complex solely by -ed, -es, or -ing
    for suffix in ("ing", "ed", "es"):
        if lower.endswith(suffix) and len(lower) > len(suffix) + 2:
            stem = lower[: -len(suffix)]
            if count_syllables(stem) < 3:
                return False
    return True


def compute_mattr(words: list[str], window: int = 50) -> float:
    """Moving-Average Type-Token Ratio (length-independent lexical diversity)."""
    lowered = [w.lower() for w in words]
    n = len(lowered)
    if n == 0:
        return 0.0
    if n <= window:
        return len(set(lowered)) / n

    ttrs = []
    for i in range(n - window + 1):
        chunk = lowered[i : i + window]
        ttrs.append(len(set(chunk)) / window)
    return sum(ttrs) / len(ttrs)


def interpret_flesch_ease(score: float) -> dict[str, str]:
    """Map Flesch Reading Ease score to audience level and plain-English label."""
    if score >= 80:
        return {"level": "Very Easy", "audience": "Primary / General Tabloid"}
    if score >= 70:
        return {"level": "Fairly Easy", "audience": "Year 7–8 (Ages 11–13)"}
    if score >= 60:
        return {"level": "Standard", "audience": "Year 9–10 / Broad General Public"}
    if score >= 50:
        return {"level": "Fairly Difficult", "audience": "Year 11–13 / Quality Broadsheet"}
    if score >= 30:
        return {"level": "Difficult", "audience": "University / Policy & Financial Press"}
    return {"level": "Very Difficult", "audience": "Postgraduate / Academic Journal"}


def analyze_readability(text: str) -> dict[str, Any]:
    """Compute comprehensive readability, complexity, and lexical diversity statistics."""
    sentences = split_sentences_with_spans(text)
    words = tokenize_words(text)

    word_count = len(words)
    sentence_count = max(1, len(sentences))

    if word_count == 0:
        return {
            "word_count": 0,
            "sentence_count": 0,
            "paragraph_count": 0,
            "syllable_count": 0,
            "character_count": len(text),
            "avg_words_per_sentence": 0.0,
            "avg_syllables_per_word": 0.0,
            "avg_word_length": 0.0,
            "reading_time_minutes": 0.0,
            "flesch_reading_ease": 0.0,
            "flesch_kincaid_grade": 0.0,
            "gunning_fog_index": 0.0,
            "coleman_liau_index": 0.0,
            "smog_index": 0.0,
            "consensus_grade": 0.0,
            "interpretation": {"level": "N/A", "audience": "No text provided"},
            "lexical_diversity_ttr": 0.0,
            "lexical_diversity_mattr": 0.0,
            "complex_word_ratio": 0.0,
            "sentence_length_distribution": {"short": 0, "medium": 0, "long": 0},
        }

    syllables_per_word = [count_syllables(w) for w in words]
    syllable_count = sum(syllables_per_word)
    letter_count = sum(len(_ALPHA_RE.findall(w)) for w in words)

    complex_words = sum(1 for w in words if is_complex_word(w))
    polysyllables = sum(1 for s in syllables_per_word if s >= 3)

    avg_wps = word_count / sentence_count
    avg_spw = syllable_count / word_count
    avg_word_len = letter_count / word_count

    # 1. Flesch Reading Ease
    flesch_ease = 206.835 - (1.015 * avg_wps) - (84.6 * avg_spw)
    flesch_ease = max(0.0, min(100.0, flesch_ease))

    # 2. Flesch-Kincaid Grade Level
    fk_grade = max(1.0, (0.39 * avg_wps) + (11.8 * avg_spw) - 15.59)

    # 3. Gunning Fog Index
    gunning_fog = max(1.0, 0.4 * (avg_wps + 100.0 * (complex_words / word_count)))

    # 4. Coleman-Liau Index
    l_per_100 = (letter_count / word_count) * 100.0
    s_per_100 = (sentence_count / word_count) * 100.0
    coleman_liau = max(1.0, (0.0588 * l_per_100) - (0.296 * s_per_100) - 15.8)

    # 5. SMOG Index
    smog = max(1.0, 1.0430 * math.sqrt(polysyllables * (30.0 / sentence_count)) + 3.1291)

    # Consensus US grade level (average of the 4 grade-level indices)
    consensus_grade = round((fk_grade + gunning_fog + coleman_liau + smog) / 4.0, 1)

    # Sentence length distribution
    short_s = medium_s = long_s = 0
    for s in sentences:
        sw = len(tokenize_words(s["text"]))
        if sw < 12:
            short_s += 1
        elif sw <= 24:
            medium_s += 1
        else:
            long_s += 1

    paragraphs = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    ttr = len({w.lower() for w in words}) / word_count
    mattr = compute_mattr(words, window=50)

    return {
        "word_count": word_count,
        "sentence_count": len(sentences),
        "paragraph_count": len(paragraphs),
        "syllable_count": syllable_count,
        "character_count": len(text),
        "avg_words_per_sentence": round(avg_wps, 1),
        "avg_syllables_per_word": round(avg_spw, 2),
        "avg_word_length": round(avg_word_len, 2),
        "reading_time_minutes": round(word_count / 225.0, 1),
        "flesch_reading_ease": round(flesch_ease, 1),
        "flesch_kincaid_grade": round(fk_grade, 1),
        "gunning_fog_index": round(gunning_fog, 1),
        "coleman_liau_index": round(coleman_liau, 1),
        "smog_index": round(smog, 1),
        "consensus_grade": consensus_grade,
        "interpretation": interpret_flesch_ease(flesch_ease),
        "lexical_diversity_ttr": round(ttr * 100.0, 1),
        "lexical_diversity_mattr": round(mattr * 100.0, 1),
        "complex_word_ratio": round((complex_words / word_count) * 100.0, 1),
        "sentence_length_distribution": {
            "short": short_s,
            "medium": medium_s,
            "long": long_s,
        },
    }
