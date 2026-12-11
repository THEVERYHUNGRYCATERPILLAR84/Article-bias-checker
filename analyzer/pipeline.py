"""High-level analysis pipeline and side-by-side article comparison engine."""

from __future__ import annotations

from typing import Any

from .bias_engine import analyze_bias
from .keywords import extract_keywords
from .readability import analyze_readability


def analyze_article(text: str, title: str = "") -> dict[str, Any]:
    """Run readability, bias/framing, and keyword extraction on a single article."""
    cleaned_text = text.strip()
    readability = analyze_readability(cleaned_text)
    bias = analyze_bias(cleaned_text, title=title)
    keywords = extract_keywords(cleaned_text, top_n=10)

    return {
        "title": title.strip(),
        "text": cleaned_text,
        "readability": readability,
        "bias": bias,
        "keywords": keywords,
    }


def compare_articles(
    text_a: str,
    text_b: str,
    title_a: str = "Article A",
    title_b: str = "Article B",
) -> dict[str, Any]:
    """Analyze two articles and compute structural, framing, and vocabulary deltas."""
    res_a = analyze_article(text_a, title=title_a)
    res_b = analyze_article(text_b, title=title_b)

    words_a = {item["word"] for item in res_a["keywords"]["top_words"]}
    words_b = {item["word"] for item in res_b["keywords"]["top_words"]}
    shared_terms = sorted(words_a & words_b)
    unique_a = sorted(words_a - words_b)
    unique_b = sorted(words_b - words_a)

    deltas = {
        "objectivity_diff": round(
            res_a["bias"]["objectivity_index"] - res_b["bias"]["objectivity_index"], 1
        ),
        "subjectivity_diff": round(
            res_a["bias"]["subjectivity_score"] - res_b["bias"]["subjectivity_score"], 1
        ),
        "polarity_diff": round(
            res_a["bias"]["sentiment_polarity"] - res_b["bias"]["sentiment_polarity"], 3
        ),
        "intensity_diff": round(
            res_a["bias"]["emotional_intensity"] - res_b["bias"]["emotional_intensity"], 1
        ),
        "grade_diff": round(
            res_a["readability"]["consensus_grade"] - res_b["readability"]["consensus_grade"], 1
        ),
        "sourcing_diff": round(
            res_a["bias"]["sourcing_score"] - res_b["bias"]["sourcing_score"], 1
        ),
    }

    # Build human-readable comparison insights
    insights: list[str] = []
    if abs(deltas["objectivity_diff"]) >= 8:
        more_obj = title_a if deltas["objectivity_diff"] > 0 else title_b
        insights.append(
            f"'{more_obj}' scores {abs(deltas['objectivity_diff']):.1f} points higher on the Objectivity Index."
        )
    else:
        insights.append("Both articles score within a similar objectivity band.")

    if abs(deltas["intensity_diff"]) >= 12:
        more_emo = title_a if deltas["intensity_diff"] > 0 else title_b
        insights.append(
            f"'{more_emo}' uses substantially stronger emotional framing (+{abs(deltas['intensity_diff']):.1f} intensity)."
        )

    if abs(deltas["grade_diff"]) >= 1.5:
        harder = title_a if deltas["grade_diff"] > 0 else title_b
        insights.append(
            f"'{harder}' is written at a higher reading level (+{abs(deltas['grade_diff']):.1f} grade levels)."
        )

    if abs(deltas["sourcing_diff"]) >= 15:
        better_src = title_a if deltas["sourcing_diff"] > 0 else title_b
        insights.append(
            f"'{better_src}' cites significantly more quotes, figures, or explicit attributions (+{abs(deltas['sourcing_diff']):.1f} sourcing score)."
        )

    return {
        "article_a": res_a,
        "article_b": res_b,
        "deltas": deltas,
        "vocabulary": {
            "shared_top_terms": shared_terms,
            "unique_to_a": unique_a,
            "unique_to_b": unique_b,
        },
        "insights": insights,
    }
