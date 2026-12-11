"""Lightweight, zero-dependency HTML article extractor using Python's stdlib."""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any

_IGNORED_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form"}
_BLOCK_TAGS = {"p", "article", "section", "h1", "h2", "h3", "li", "blockquote"}


class _ArticleHTMLParser(HTMLParser):
    """Extract page title and substantive paragraph blocks from raw HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignore_depth = 0
        self._in_title = False
        self._in_h1 = False
        self._in_paragraph = False
        self.title_parts: list[str] = []
        self.h1_parts: list[str] = []
        self.paragraphs: list[str] = []
        self._current_p: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _IGNORED_TAGS:
            self._ignore_depth += 1
            return
        if self._ignore_depth > 0:
            return
        if tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True
        elif tag in {"p", "blockquote"}:
            self._in_paragraph = True
            self._current_p = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _IGNORED_TAGS and self._ignore_depth > 0:
            self._ignore_depth -= 1
            return
        if self._ignore_depth > 0:
            return
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False
        elif tag in {"p", "blockquote"} and self._in_paragraph:
            text = re.sub(r"\s+", " ", "".join(self._current_p)).strip()
            # Keep paragraphs that look like real article prose
            if len(text) >= 45 and len(text.split()) >= 7:
                self.paragraphs.append(text)
            self._in_paragraph = False
            self._current_p = []

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h1 and not self.h1_parts:
            self.h1_parts.append(data)
        if self._in_paragraph:
            self._current_p.append(data)


def _validate_public_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http:// and https:// URLs are supported.")
    if not parsed.hostname:
        raise ValueError("URL must include a valid hostname.")

    # Guard against SSRF to loopback/private network addresses
    host = parsed.hostname
    if host.lower() in {"localhost", "localhost.localdomain"}:
        raise ValueError("Fetching local or private network URLs is not allowed.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("Fetching private or loopback IP addresses is not allowed.")
    except ValueError as exc:
        if "not allowed" in str(exc):
            raise
        # Hostname rather than literal IP — resolve and verify
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                resolved_ip = ipaddress.ip_address(info[4][0])
                if resolved_ip.is_private or resolved_ip.is_loopback or resolved_ip.is_link_local:
                    raise ValueError("Target host resolves to a private network address.")
        except socket.gaierror as dns_err:
            raise ValueError(f"Could not resolve hostname '{host}': {dns_err}") from dns_err

    return parsed.geturl()


def fetch_article_from_url(url: str, timeout: float = 8.0) -> dict[str, Any]:
    """Fetch a public web article and extract its headline and body text."""
    safe_url = _validate_public_url(url)
    req = urllib.request.Request(
        safe_url,
        headers={
            "User-Agent": "VerityLens-Educational-Analyzer/1.0",
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content_type = resp.headers.get("Content-Type", "")
            if "html" not in content_type.lower() and "text/plain" not in content_type.lower():
                raise ValueError(f"Unsupported content type: {content_type}")
            raw_bytes = resp.read(1_500_000)  # 1.5 MB cap
            charset = resp.headers.get_content_charset() or "utf-8"
            html_text = raw_bytes.decode(charset, errors="replace")
    except urllib.error.HTTPError as err:
        raise ValueError(f"Remote server returned HTTP {err.code}.") from err
    except urllib.error.URLError as err:
        raise ValueError(f"Could not reach URL ({err.reason}). Paste the article text directly instead.") from err

    parser = _ArticleHTMLParser()
    parser.feed(html_text)

    title = re.sub(r"\s+", " ", "".join(parser.h1_parts or parser.title_parts)).strip()
    body = "\n\n".join(parser.paragraphs)
    if len(body.split()) < 25:
        raise ValueError(
            "Could not extract enough article text (the site may require JavaScript or a paywall). "
            "Please copy and paste the article text directly."
        )

    return {
        "url": safe_url,
        "title": title,
        "text": body,
        "paragraph_count": len(parser.paragraphs),
    }
