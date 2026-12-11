"""Bias, subjectivity, framing, sentiment, and sourcing analysis engine.

Produces explainable document-level and sentence-level diagnostics along with
character-offset highlight spans so every score can be inspected directly in text.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from .lexicons import (
    ABSOLUTIST_MARKERS,
    ATTRIBUTION_VERBS,
    DOWNTONERS,
    HEDGING_MARKERS,
    INTENSIFIERS,
    LOADED_PHRASES,
    NEGATIVE_WORDS,
    NEGATORS,
    POSITIVE_WORDS,
    SUBJECTIVE_MARKERS,
)
from .readability import split_sentences_with_spans, tokenize_words

_QUOTE_RE = re.compile(r'["“][^"”]{8,400}["”]')
_NUMBER_STAT_RE = re.compile(
    r"(?:[$£€]\s?\d+(?:[.,]\d+)?(?:\s?(?:million|billion|trillion|m|bn))?|"
    r"\b\d+(?:\.\d+)?\s?(?:%|percent|percentage points?|million|billion|thousand)\b|"
    r"\b(?:19|20)\d{2}\b)",
    re.IGNORECASE,
)
_FIRST_PERSON_RE = re.compile(r"\b(?:I|my|mine|me|we|our|ours|us)\b")
_MODAL_PRESCRIPTIVE_RE = re.compile(r"\b(?:must|ought to|should|have to|need to)\b", re.IGNORECASE)
_ALL_CAPS_RE = re.compile(r"\b[A-Z]{4,}\b")


def _compile_phrase_pattern(phrase: str) -> re.Pattern[str]:
    escaped = re.escape(phrase)
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


# Precompile multi-word and single-word lexicon regexes once at module load.
_LOADED_PATTERNS: list[tuple[str, str, str, re.Pattern[str]]] = []
for _group, _mapping in LOADED_PHRASES.items():
    for _phrase, _reason in _mapping.items():
        _LOADED_PATTERNS.append((_group, _phrase, _reason, _compile_phrase_pattern(_phrase)))

_SUBJECTIVE_PATTERNS = [
    (phrase, reason, _compile_phrase_pattern(phrase))
    for phrase, reason in SUBJECTIVE_MARKERS.items()
]
_HEDGE_PATTERNS = [
    (phrase, reason, _compile_phrase_pattern(phrase))
    for phrase, reason in HEDGING_MARKERS.items()
]
_ABSOLUTIST_PATTERNS = [
    (phrase, reason, _compile_phrase_pattern(phrase))
    for phrase, reason in ABSOLUTIST_MARKERS.items()
]
_ATTRIBUTION_RE = re.compile(
    r"\b(?:" + "|".join(sorted(ATTRIBUTION_VERBS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def _score_sentence_sentiment(sentence: str) -> dict[str, Any]:
    """Compute negation- and intensifier-aware sentiment polarity and emotional energy."""
    tokens = [w.lower() for w in tokenize_words(sentence)]
    if not tokens:
        return {"polarity": 0.0, "intensity": 0.0, "positive_hits": 0, "negative_hits": 0}

    net_score = 0.0
    abs_energy = 0.0
    pos_hits = 0
    neg_hits = 0
    negation_window = 0

    for idx, token in enumerate(tokens):
        if token in NEGATORS:
            negation_window = 3
            continue

        base = 0.0
        if token in POSITIVE_WORDS:
            base = POSITIVE_WORDS[token]
        elif token in NEGATIVE_WORDS:
            base = -NEGATIVE_WORDS[token]

        if base != 0.0:
            multiplier = 1.0
            if idx > 0:
                prev = tokens[idx - 1]
                if prev in INTENSIFIERS:
                    multiplier = INTENSIFIERS[prev]
                elif prev in DOWNTONERS:
                    multiplier = DOWNTONERS[prev]
            if idx > 1 and multiplier == 1.0:
                prev2 = tokens[idx - 2]
                if prev2 in INTENSIFIERS:
                    multiplier = 1.0 + (INTENSIFIERS[prev2] - 1.0) * 0.6

            adjusted = base * multiplier
            if negation_window > 0:
                # Negating a strong word flips polarity with slight dampening (e.g. "not great" != "terrible")
                adjusted = -adjusted * 0.75

            net_score += adjusted
            abs_energy += abs(adjusted)
            if adjusted > 0:
                pos_hits += 1
            else:
                neg_hits += 1

        if negation_window > 0:
            negation_window -= 1

    # Normalize smoothly into [-1, 1] using tanh so longer sentences don't saturate prematurely
    polarity = math.tanh(net_score / max(2.2, math.sqrt(len(tokens))))
    intensity = min(1.0, abs_energy / max(2.5, len(tokens) * 0.28))

    return {
        "polarity": round(polarity, 3),
        "intensity": round(intensity, 3),
        "positive_hits": pos_hits,
        "negative_hits": neg_hits,
    }


def _deduplicate_spans(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Resolve overlapping spans by preferring higher-priority categories and longer matches."""
    priority = {
        "loaded": 5,
        "subjective": 4,
        "absolutist": 3,
        "hedge": 2,
        "attribution": 1,
    }
    ordered = sorted(
        spans,
        key=lambda s: (s["start"], -(s["end"] - s["start"]), -priority.get(s["category"], 0)),
    )
    accepted: list[dict[str, Any]] = []
    for span in ordered:
        if any(not (span["end"] <= existing["start"] or span["start"] >= existing["end"]) for existing in accepted):
            continue
        accepted.append(span)
    return sorted(accepted, key=lambda s: s["start"])


def _find_text_spans(text: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Scan full text for framing, subjectivity, hedging, absolutism, and attribution spans."""
    raw_spans: list[dict[str, Any]] = []
    loaded_subtypes: Counter[str] = Counter()

    # Track quoted regions so we distinguish author's own voice vs. quoted speech
    quote_ranges: list[tuple[int, int]] = []
    for qm in _QUOTE_RE.finditer(text):
        quote_ranges.append((qm.start(), qm.end()))
        raw_spans.append({
            "start": qm.start(),
            "end": qm.end(),
            "text": qm.group(0),
            "category": "attribution",
            "subtype": "direct_quote",
            "reason": "Direct quotation attributing language directly to a source",
        })

    def in_quote(pos: int) -> bool:
        return any(qs < pos < qe for qs, qe in quote_ranges)

    # 1. Loaded / emotional framing
    for group, _phrase, reason, pattern in _LOADED_PATTERNS:
        for m in pattern.finditer(text):
            if in_quote(m.start()):
                continue
            loaded_subtypes[group] += 1
            raw_spans.append({
                "start": m.start(),
                "end": m.end(),
                "text": m.group(0),
                "category": "loaded",
                "subtype": group,
                "reason": reason,
            })

    # 2. Subjective / editorializing markers
    for _phrase, reason, pattern in _SUBJECTIVE_PATTERNS:
        for m in pattern.finditer(text):
            if in_quote(m.start()):
                continue
            raw_spans.append({
                "start": m.start(),
                "end": m.end(),
                "text": m.group(0),
                "category": "subjective",
                "subtype": "editorial_marker",
                "reason": reason,
            })

    # 3. Absolutist claims
    for _phrase, reason, pattern in _ABSOLUTIST_PATTERNS:
        for m in pattern.finditer(text):
            if in_quote(m.start()):
                continue
            raw_spans.append({
                "start": m.start(),
                "end": m.end(),
                "text": m.group(0),
                "category": "absolutist",
                "subtype": "absolutist_claim",
                "reason": reason,
            })

    # 4. Hedging / epistemic caution
    for _phrase, reason, pattern in _HEDGE_PATTERNS:
        for m in pattern.finditer(text):
            if in_quote(m.start()):
                continue
            raw_spans.append({
                "start": m.start(),
                "end": m.end(),
                "text": m.group(0),
                "category": "hedge",
                "subtype": "epistemic_hedge",
                "reason": reason,
            })

    # 5. Attribution verbs outside quotes
    for m in _ATTRIBUTION_RE.finditer(text):
        if in_quote(m.start()):
            continue
        raw_spans.append({
            "start": m.start(),
            "end": m.end(),
            "text": m.group(0),
            "category": "attribution",
            "subtype": "attribution_verb",
            "reason": "Journalistic attribution verb linking claim to a source",
        })

    spans = _deduplicate_spans(raw_spans)
    subtype_summary = {
        "sensationalism": loaded_subtypes.get("sensationalism", 0),
        "partisan_or_moralizing": loaded_subtypes.get("partisan_or_moralizing", 0),
        "fear_or_urgency": loaded_subtypes.get("fear_or_urgency", 0),
    }
    return spans, subtype_summary


def _sentiment_label(polarity: float, emotional_intensity: float) -> str:
    if abs(polarity) < 0.10:
        if emotional_intensity >= 38:
            return "Mixed / Polarized"
        return "Balanced / Neutral"
    if polarity >= 0.35:
        return "Strongly Positive"
    if polarity >= 0.10:
        return "Moderately Positive"
    if polarity <= -0.35:
        return "Strongly Negative"
    return "Moderately Negative"


def _objectivity_band(score: float) -> dict[str, str]:
    if score >= 80:
        return {
            "label": "High Journalistic Neutrality",
            "summary": "Measured tone with minimal emotional framing and strong evidence/attribution cues.",
            "tone": "high",
        }
    if score >= 62:
        return {
            "label": "Mostly Balanced",
            "summary": "Largely informative with occasional framing choices or mild editorial emphasis.",
            "tone": "medium-high",
        }
    if score >= 42:
        return {
            "label": "Noticeably Framed / Opinionated",
            "summary": "Contains substantial subjective language, loaded framing, or assertive rhetoric.",
            "tone": "medium-low",
        }
    return {
        "label": "Heavily Loaded / Editorial",
        "summary": "Driven primarily by persuasive, emotional, or partisan rhetoric rather than neutral reporting.",
        "tone": "low",
    }


def _analyze_headline(title: str, body_loaded_density: float, body_intensity: float) -> dict[str, Any] | None:
    """Evaluate headline framing and check for sensationalism gap vs. article body."""
    cleaned = title.strip()
    if not cleaned:
        return None

    words = tokenize_words(cleaned)
    word_count = max(1, len(words))
    spans, _ = _find_text_spans(cleaned)
    loaded_hits = [s for s in spans if s["category"] == "loaded"]
    sent = _score_sentence_sentiment(cleaned)

    has_exclamation = "!" in cleaned
    has_question_hook = cleaned.endswith("?")
    all_caps_words = [w for w in _ALL_CAPS_RE.findall(cleaned) if w not in {"NASA", "NATO", "OPEC", "UK", "US", "EU", "UN", "GDP", "AI", "NHS", "BBC"}]

    headline_loaded_density = (len(loaded_hits) / word_count) * 100.0
    headline_intensity = round(sent["intensity"] * 100.0, 1)

    clickbait_signals: list[str] = []
    risk_score = 0.0
    if loaded_hits:
        risk_score += min(45.0, len(loaded_hits) * 24.0)
        clickbait_signals.append(f"Loaded headline terms: {', '.join(h['text'] for h in loaded_hits)}")
    if has_exclamation:
        risk_score += 20.0
        clickbait_signals.append("Exclamation mark amplifies urgency")
    if has_question_hook:
        risk_score += 12.0
        clickbait_signals.append("Question-hook headline framing")
    if all_caps_words:
        risk_score += 20.0
        clickbait_signals.append(f"All-caps emphasis ({', '.join(all_caps_words)})")
    if headline_loaded_density > body_loaded_density * 2.0 and loaded_hits:
        risk_score += 15.0
        clickbait_signals.append("Headline is substantially more sensationalized than the article body")
    elif headline_intensity > body_intensity + 25:
        risk_score += 10.0
        clickbait_signals.append("Headline carries sharper emotional charge than the body text")

    risk_score = round(min(100.0, risk_score), 1)
    if risk_score >= 55:
        verdict = "High Sensationalism / Clickbait Risk"
    elif risk_score >= 25:
        verdict = "Moderately Emphatic Headline"
    else:
        verdict = "Straightforward / Descriptive Headline"

    return {
        "title": cleaned,
        "risk_score": risk_score,
        "verdict": verdict,
        "sentiment_polarity": sent["polarity"],
        "emotional_intensity": headline_intensity,
        "signals": clickbait_signals or ["No sensationalist or clickbait cues detected in headline."],
    }


def analyze_bias(text: str, title: str = "") -> dict[str, Any]:
    """Run full bias, framing, sentiment, subjectivity, and sourcing analysis."""
    sentences = split_sentences_with_spans(text)
    words = tokenize_words(text)
    word_count = len(words)

    if word_count == 0:
        return {
            "objectivity_index": 0.0,
            "objectivity_band": _objectivity_band(0.0),
            "subjectivity_score": 0.0,
            "sentiment_polarity": 0.0,
            "sentiment_label": "N/A",
            "emotional_intensity": 0.0,
            "sourcing_score": 0.0,
            "loaded_language_density": 0.0,
            "counts": {
                "loaded": 0,
                "subjective": 0,
                "absolutist": 0,
                "hedge": 0,
                "quotes": 0,
                "attribution_verbs": 0,
                "numeric_citations": 0,
                "exclamations": 0,
                "first_person_pronouns": 0,
            },
            "loaded_breakdown": {
                "sensationalism": 0,
                "partisan_or_moralizing": 0,
                "fear_or_urgency": 0,
            },
            "score_components": [],
            "spans": [],
            "sentence_arc": [],
            "headline_analysis": None,
            "key_takeaways": [],
        }

    spans, loaded_breakdown = _find_text_spans(text)

    loaded_spans = [s for s in spans if s["category"] == "loaded"]
    subjective_spans = [s for s in spans if s["category"] == "subjective"]
    absolutist_spans = [s for s in spans if s["category"] == "absolutist"]
    hedge_spans = [s for s in spans if s["category"] == "hedge"]
    quote_spans = [s for s in spans if s["category"] == "attribution" and s["subtype"] == "direct_quote"]
    attr_verb_spans = [s for s in spans if s["category"] == "attribution" and s["subtype"] == "attribution_verb"]

    # Strip quoted text when counting author's first-person voice & exclamations
    unquoted_text = _QUOTE_RE.sub(" ", text)
    first_person_count = len(_FIRST_PERSON_RE.findall(unquoted_text))
    prescriptive_modal_count = len(_MODAL_PRESCRIPTIVE_RE.findall(unquoted_text))
    exclamation_count = unquoted_text.count("!")
    numeric_citations = len(_NUMBER_STAT_RE.findall(text))

    # Sentence-by-sentence emotional & subjectivity timeline
    sentence_arc: list[dict[str, Any]] = []
    weighted_polarity_sum = 0.0
    weighted_intensity_sum = 0.0
    total_sentence_words = 0

    for idx, sent_obj in enumerate(sentences):
        s_text = sent_obj["text"]
        s_start = sent_obj["start"]
        s_end = sent_obj["end"]
        s_words = max(1, len(tokenize_words(s_text)))

        s_sent = _score_sentence_sentiment(s_text)
        s_spans = [sp for sp in spans if sp["start"] >= s_start and sp["end"] <= s_end]
        s_loaded = sum(1 for sp in s_spans if sp["category"] == "loaded")
        s_subj = sum(1 for sp in s_spans if sp["category"] == "subjective")
        s_abs = sum(1 for sp in s_spans if sp["category"] == "absolutist")
        s_hedge = sum(1 for sp in s_spans if sp["category"] == "hedge")
        s_attr = sum(1 for sp in s_spans if sp["category"] == "attribution")

        s_unquoted = _QUOTE_RE.sub(" ", s_text)
        s_excl = s_unquoted.count("!")
        s_first = len(_FIRST_PERSON_RE.findall(s_unquoted))

        raw_sent_subj = (
            s_loaded * 0.28
            + s_subj * 0.26
            + s_abs * 0.18
            + s_excl * 0.20
            + min(2, s_first) * 0.12
            + s_sent["intensity"] * 0.30
            - min(2, s_hedge) * 0.06
            - min(2, s_attr) * 0.06
        )
        sent_subjectivity = round(max(0.0, min(1.0, raw_sent_subj)), 2)

        sentence_arc.append({
            "index": idx + 1,
            "text": s_text,
            "start": s_start,
            "end": s_end,
            "word_count": s_words,
            "polarity": s_sent["polarity"],
            "intensity": s_sent["intensity"],
            "subjectivity": sent_subjectivity,
            "loaded_count": s_loaded,
            "hedge_count": s_hedge,
            "attribution_count": s_attr,
        })

        weighted_polarity_sum += s_sent["polarity"] * s_words
        weighted_intensity_sum += s_sent["intensity"] * s_words
        total_sentence_words += s_words

    doc_polarity = round(weighted_polarity_sum / max(1, total_sentence_words), 3)
    emotional_intensity = round((weighted_intensity_sum / max(1, total_sentence_words)) * 100.0, 1)

    # Normalized rates per 100 words
    loaded_per_100 = (len(loaded_spans) / word_count) * 100.0
    subjective_per_100 = (len(subjective_spans) / word_count) * 100.0
    absolutist_per_100 = (len(absolutist_spans) / word_count) * 100.0
    hedge_per_100 = (len(hedge_spans) / word_count) * 100.0
    first_person_per_100 = (first_person_count / word_count) * 100.0
    prescriptive_per_100 = (prescriptive_modal_count / word_count) * 100.0

    # Subjectivity score (0-100)
    subjectivity_raw = (
        loaded_per_100 * 9.5
        + subjective_per_100 * 11.0
        + absolutist_per_100 * 7.5
        + first_person_per_100 * 5.0
        + prescriptive_per_100 * 6.0
        + (exclamation_count / max(1, len(sentences))) * 22.0
        + emotional_intensity * 0.25
        - min(12.0, hedge_per_100 * 2.5)
    )
    subjectivity_score = round(max(0.0, min(100.0, subjectivity_raw)), 1)

    # Sourcing & evidence score (0-100)
    sent_count = max(1, len(sentences))
    sourcing_raw = (
        min(40.0, (len(quote_spans) / sent_count) * 120.0)
        + min(35.0, (len(attr_verb_spans) / sent_count) * 85.0)
        + min(25.0, (numeric_citations / sent_count) * 55.0)
        + min(15.0, (len(hedge_spans) / sent_count) * 35.0)
    )
    sourcing_score = round(max(0.0, min(100.0, sourcing_raw)), 1)

    # Transparent Objectivity Index (0-100): weighted blend of 5 interpretable dimensions
    # 1. Neutral Framing (low loaded language) - 30%
    neutral_framing_score = max(0.0, min(100.0, 100.0 - loaded_per_100 * 22.0))
    # 2. Low Editorializing (low subjectivity markers, first-person advocacy, exclamations) - 25%
    low_editorial_score = max(
        0.0,
        min(
            100.0,
            100.0
            - subjective_per_100 * 24.0
            - first_person_per_100 * 10.0
            - prescriptive_per_100 * 12.0
            - (exclamation_count / sent_count) * 40.0,
        ),
    )
    # 3. Emotional Restraint (low intensity & extreme polarity) - 20%
    emotional_restraint_score = max(
        0.0,
        min(100.0, 100.0 - emotional_intensity * 0.95 - abs(doc_polarity) * 35.0),
    )
    # 4. Epistemic Balance (hedging vs. absolutist claims) - 10%
    epistemic_balance_score = max(
        0.0,
        min(100.0, 82.0 + min(18.0, hedge_per_100 * 9.0) - absolutist_per_100 * 22.0),
    )
    # 5. Evidence & Attribution (quotes, attribution verbs, numbers) - 15%
    evidence_score = sourcing_score

    objectivity_index = round(
        0.30 * neutral_framing_score
        + 0.25 * low_editorial_score
        + 0.20 * emotional_restraint_score
        + 0.10 * epistemic_balance_score
        + 0.15 * evidence_score,
        1,
    )

    score_components = [
        {
            "name": "Neutral Framing",
            "weight": 30,
            "score": round(neutral_framing_score, 1),
            "detail": f"{len(loaded_spans)} loaded phrase(s) ({round(loaded_per_100, 2)} per 100 words)",
        },
        {
            "name": "Editorial Restraint",
            "weight": 25,
            "score": round(low_editorial_score, 1),
            "detail": f"{len(subjective_spans)} opinion marker(s), {first_person_count} first-person pronoun(s)",
        },
        {
            "name": "Emotional Moderation",
            "weight": 20,
            "score": round(emotional_restraint_score, 1),
            "detail": f"Intensity {emotional_intensity}/100, polarity {doc_polarity:+.2f}",
        },
        {
            "name": "Epistemic Balance",
            "weight": 10,
            "score": round(epistemic_balance_score, 1),
            "detail": f"{len(hedge_spans)} cautious hedge(s) vs. {len(absolutist_spans)} absolutist claim(s)",
        },
        {
            "name": "Sourcing & Evidence",
            "weight": 15,
            "score": round(evidence_score, 1),
            "detail": f"{len(quote_spans)} quote(s), {len(attr_verb_spans)} attribution verb(s), {numeric_citations} figure(s)",
        },
    ]

    # Actionable plain-English takeaways
    takeaways: list[str] = []
    if len(loaded_spans) >= 4:
        top_group = max(loaded_breakdown, key=lambda k: loaded_breakdown[k])
        readable_group = top_group.replace("_", " ")
        takeaways.append(
            f"Frequent loaded language ({len(loaded_spans)} instances), led by {readable_group} framing."
        )
    elif len(loaded_spans) == 0:
        takeaways.append("No sensationalist or overtly loaded framing terms detected in the author's prose.")

    if len(quote_spans) == 0 and len(attr_verb_spans) <= 1:
        takeaways.append("Very few explicit source attributions or direct quotations; claims are largely unattributed.")
    elif sourcing_score >= 65:
        takeaways.append(
            f"Well-attributed reporting with {len(quote_spans)} direct quote(s), {len(attr_verb_spans)} attribution verb(s), and {numeric_citations} quantitative reference(s)."
        )

    if len(absolutist_spans) > len(hedge_spans) and len(absolutist_spans) >= 2:
        takeaways.append(
            f"Relies more on sweeping certainty ({len(absolutist_spans)} absolutist terms) than qualified language ({len(hedge_spans)} hedges)."
        )
    elif len(hedge_spans) >= 3 and len(absolutist_spans) == 0:
        takeaways.append("Uses disciplined epistemic hedging ('suggests', 'estimated', 'according to') rather than absolute claims.")

    if abs(doc_polarity) < 0.12 and emotional_intensity >= 38:
        takeaways.append("Net sentiment looks neutral only because strong positive and negative expressions cancel out (high emotional intensity).")
    elif abs(doc_polarity) >= 0.25:
        direction = "positive" if doc_polarity > 0 else "negative"
        takeaways.append(f"Overall tone leans noticeably {direction} (polarity {doc_polarity:+.2f}).")

    if not takeaways:
        takeaways.append("Balanced tone with moderate sourcing and limited rhetorical framing.")

    headline_analysis = _analyze_headline(title, loaded_per_100, emotional_intensity)

    return {
        "objectivity_index": objectivity_index,
        "objectivity_band": _objectivity_band(objectivity_index),
        "subjectivity_score": subjectivity_score,
        "sentiment_polarity": doc_polarity,
        "sentiment_label": _sentiment_label(doc_polarity, emotional_intensity),
        "emotional_intensity": emotional_intensity,
        "sourcing_score": sourcing_score,
        "loaded_language_density": round(loaded_per_100, 2),
        "counts": {
            "loaded": len(loaded_spans),
            "subjective": len(subjective_spans),
            "absolutist": len(absolutist_spans),
            "hedge": len(hedge_spans),
            "quotes": len(quote_spans),
            "attribution_verbs": len(attr_verb_spans),
            "numeric_citations": numeric_citations,
            "exclamations": exclamation_count,
            "first_person_pronouns": first_person_count,
        },
        "loaded_breakdown": loaded_breakdown,
        "score_components": score_components,
        "spans": spans,
        "sentence_arc": sentence_arc,
        "headline_analysis": headline_analysis,
        "key_takeaways": takeaways,
    }
