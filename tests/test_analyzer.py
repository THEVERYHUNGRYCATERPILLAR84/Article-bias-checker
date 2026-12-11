"""Comprehensive unit and HTTP integration tests for VerityLens."""

from __future__ import annotations

import io
import json
import os
import unittest
from email.message import Message
from unittest.mock import patch

from analyzer.bias_engine import analyze_bias
from analyzer.keywords import extract_keywords
from analyzer.pipeline import analyze_article, compare_articles
from analyzer.readability import (
    analyze_readability,
    compute_mattr,
    count_syllables,
    split_sentences_with_spans,
)
from analyzer.samples import SAMPLE_ARTICLES
from analyzer.scraper import _validate_public_url
from server import VerityLensHandler, resolve_bind_config


class TestReadabilityEngine(unittest.TestCase):
    def test_syllable_counter_accuracy(self) -> None:
        cases = {
            "cat": 1,
            "table": 2,
            "people": 2,
            "policy": 3,
            "economic": 4,
            "simple": 2,
            "jumped": 1,
            "created": 3,
        }
        for word, expected in cases.items():
            with self.subTest(word=word):
                self.assertEqual(count_syllables(word), expected)

    def test_sentence_splitter_handles_abbreviations_and_decimals(self) -> None:
        text = "Dr. Patel said inflation rose 3.5 percent in Jan. 2026. Critics responded immediately."
        sentences = split_sentences_with_spans(text)
        self.assertEqual(len(sentences), 2)
        self.assertTrue(sentences[0]["text"].startswith("Dr. Patel"))
        self.assertEqual(sentences[1]["text"], "Critics responded immediately.")
        for s in sentences:
            self.assertEqual(text[s["start"] : s["end"]], s["text"])

    def test_readability_distinguishes_simple_vs_academic_prose(self) -> None:
        simple = "The bus is fast. It runs every day. People like the short ride to work."
        academic = (
            "Longitudinal econometric evaluations of municipal transportation infrastructure "
            "demonstrate statistically heterogeneous distributional consequences across demographic cohorts."
        )
        r_simple = analyze_readability(simple)
        r_academic = analyze_readability(academic)

        self.assertGreater(r_simple["flesch_reading_ease"], r_academic["flesch_reading_ease"])
        self.assertLess(r_simple["consensus_grade"], r_academic["consensus_grade"])

    def test_mattr_handles_short_and_long_lists(self) -> None:
        self.assertAlmostEqual(compute_mattr(["a", "b", "a", "c"], window=50), 0.75)
        repeated = ["word"] * 80
        self.assertAlmostEqual(compute_mattr(repeated, window=20), 1 / 20)


class TestBiasEngine(unittest.TestCase):
    def test_negation_flips_sentiment_polarity(self) -> None:
        pos = analyze_bias("The policy achieved excellent and reliable progress.")
        neg = analyze_bias("The policy did not achieve excellent or reliable progress.")
        self.assertGreater(pos["sentiment_polarity"], 0.1)
        self.assertLess(neg["sentiment_polarity"], pos["sentiment_polarity"])

    def test_neutral_wire_scores_higher_objectivity_than_oped(self) -> None:
        wire = next(s for s in SAMPLE_ARTICLES if s["id"] == "wire_transit")
        oped = next(s for s in SAMPLE_ARTICLES if s["id"] == "oped_transit")

        r_wire = analyze_article(wire["text"], title=wire["title"])
        r_oped = analyze_article(oped["text"], title=oped["title"])

        self.assertGreater(
            r_wire["bias"]["objectivity_index"],
            r_oped["bias"]["objectivity_index"] + 25,
        )
        self.assertLess(
            r_wire["bias"]["subjectivity_score"],
            r_oped["bias"]["subjectivity_score"],
        )
        self.assertGreater(r_wire["bias"]["sourcing_score"], r_oped["bias"]["sourcing_score"])
        self.assertGreater(
            r_oped["bias"]["headline_analysis"]["risk_score"],
            r_wire["bias"]["headline_analysis"]["risk_score"],
        )

    def test_positive_hype_still_flagged_as_low_objectivity(self) -> None:
        hype = next(s for s in SAMPLE_ARTICLES if s["id"] == "hype_tech")
        res = analyze_article(hype["text"], title=hype["title"])
        self.assertGreater(res["bias"]["sentiment_polarity"], 0.2)
        self.assertLess(res["bias"]["objectivity_index"], 55.0)
        self.assertGreater(res["bias"]["counts"]["loaded"], 3)

    def test_span_offsets_match_exact_substrings(self) -> None:
        oped = next(s for s in SAMPLE_ARTICLES if s["id"] == "oped_transit")
        res = analyze_bias(oped["text"])
        self.assertGreater(len(res["spans"]), 5)
        for sp in res["spans"]:
            self.assertEqual(oped["text"][sp["start"] : sp["end"]], sp["text"])

    def test_quoted_loaded_words_attributed_not_blamed_on_author(self) -> None:
        text = 'The spokesperson said, "This reckless disaster is shameful." Officials reviewed the figures.'
        res = analyze_bias(text)
        self.assertEqual(res["counts"]["quotes"], 1)
        self.assertEqual(res["counts"]["loaded"], 0)


class TestKeywordsAndComparison(unittest.TestCase):
    def test_rake_extracts_relevant_keyphrases(self) -> None:
        wire = next(s for s in SAMPLE_ARTICLES if s["id"] == "wire_transit")
        kw = extract_keywords(wire["text"], top_n=8)
        self.assertGreater(len(kw["keyphrases"]), 3)
        self.assertGreater(len(kw["top_words"]), 5)
        joined = " ".join(k["phrase"] for k in kw["keyphrases"])
        self.assertTrue("congestion" in joined or "bus" in joined or "traffic" in joined)

    def test_compare_articles_computes_deltas_and_vocab_overlap(self) -> None:
        wire = next(s for s in SAMPLE_ARTICLES if s["id"] == "wire_transit")
        oped = next(s for s in SAMPLE_ARTICLES if s["id"] == "oped_transit")
        cmp_res = compare_articles(wire["text"], oped["text"], wire["title"], oped["title"])
        self.assertGreater(cmp_res["deltas"]["objectivity_diff"], 20)
        self.assertGreater(len(cmp_res["insights"]), 1)
        self.assertIn("shared_top_terms", cmp_res["vocabulary"])


class TestScraperSecurity(unittest.TestCase):
    def test_rejects_local_and_invalid_schemes(self) -> None:
        for bad in ("file:///etc/passwd", "http://127.0.0.1:8000/", "http://localhost/admin", "ftp://example.com"):
            with self.subTest(url=bad):
                with self.assertRaises(ValueError):
                    _validate_public_url(bad)


class TestHTTPServerIntegration(unittest.TestCase):
    """Exercise VerityLensHandler GET/POST routes cleanly in memory (no socket required)."""

    def _dispatch(self, method: str, path: str, body: dict | None = None) -> tuple[int, str, bytes]:
        handler = VerityLensHandler.__new__(VerityLensHandler)
        handler.path = path
        handler.command = method
        handler.request_version = "HTTP/1.1"
        handler.wfile = io.BytesIO()
        handler.headers = Message()
        handler.log_message = lambda *args, **kwargs: None  # silence stderr during tests

        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            handler.rfile = io.BytesIO(raw)
            handler.headers["Content-Length"] = str(len(raw))
            handler.headers["Content-Type"] = "application/json"
        else:
            handler.rfile = io.BytesIO(b"")
            handler.headers["Content-Length"] = "0"

        captured_status = {"code": 0}
        captured_headers: dict[str, str] = {}

        def fake_send_response(code: int, message: str | None = None) -> None:
            captured_status["code"] = int(code)

        def fake_send_header(key: str, val: str) -> None:
            captured_headers[key.lower()] = val

        handler.send_response = fake_send_response
        handler.send_header = fake_send_header
        handler.end_headers = lambda: None
        handler.send_error = lambda code, msg="": captured_status.__setitem__("code", int(code))

        if method == "GET":
            handler.do_GET()
        elif method == "HEAD":
            handler.do_HEAD()
        else:
            handler.do_POST()

        return captured_status["code"], captured_headers, handler.wfile.getvalue()

    def test_health_and_samples_endpoints(self) -> None:
        status, headers, raw = self._dispatch("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("content-type", ""))
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(json.loads(raw.decode("utf-8"))["status"], "ok")

        # HEAD health check used by cloud uptime monitors (e.g. Render)
        status, headers, raw = self._dispatch("HEAD", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"")
        self.assertGreater(int(headers.get("content-length", "0")), 0)

        status, _, raw = self._dispatch("GET", "/api/samples")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(json.loads(raw.decode("utf-8"))["samples"]), 4)

    def test_static_frontend_served_and_traversal_blocked(self) -> None:
        status, headers, raw = self._dispatch("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("content-type", ""))
        self.assertEqual(headers.get("x-frame-options"), "SAMEORIGIN")
        self.assertIn("VerityLens", raw.decode("utf-8"))

        status, _, raw = self._dispatch("HEAD", "/")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"")

        status, _, _ = self._dispatch("GET", "/../server.py")
        self.assertEqual(status, 403)

    def test_render_env_bind_config(self) -> None:
        with patch.dict(os.environ, {"PORT": "10000", "RENDER": "true"}, clear=True):
            self.assertEqual(resolve_bind_config(), ("0.0.0.0", 10000))
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_bind_config(), ("127.0.0.1", 8000))

    def test_analyze_and_compare_post_endpoints(self) -> None:
        status, _, raw = self._dispatch(
            "POST",
            "/api/analyze",
            {
                "title": "Test Headline",
                "text": "According to city officials, bus ridership increased 12 percent in 2026.",
            },
        )
        self.assertEqual(status, 200)
        data = json.loads(raw.decode("utf-8"))
        self.assertIn("objectivity_index", data["bias"])
        self.assertIn("flesch_reading_ease", data["readability"])

        status, _, raw = self._dispatch(
            "POST",
            "/api/compare",
            {
                "title_a": "Wire",
                "text_a": "Officials reported a 5 percent increase in bus ridership this quarter.",
                "title_b": "Op-Ed",
                "text_b": "Clearly this outrageous scheme is a disastrous failure!",
            },
        )
        self.assertEqual(status, 200)
        cmp_data = json.loads(raw.decode("utf-8"))
        self.assertGreater(cmp_data["deltas"]["objectivity_diff"], 20)

    def test_empty_analyze_returns_400(self) -> None:
        status, _, raw = self._dispatch("POST", "/api/analyze", {"text": "   "})
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(raw.decode("utf-8")))


if __name__ == "__main__":
    unittest.main()
