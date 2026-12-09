"""Safe parsing of untrusted text: HTML stripping, hidden-content extraction, Unicode normalisation.

Nothing here executes, renders or fetches embedded content. Hidden segments (display:none,
zero-size / invisible text, HTML comments, script/style bodies) are removed from the clean
text and returned separately so the Signal Firewall can inspect them.
"""
from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser

ZERO_WIDTH = re.compile("[​‌‍⁠﻿­‪-‮⁦-⁩]")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HTML_HINT = re.compile(r"<\s*(/?[a-zA-Z][a-zA-Z0-9]*)(\s[^<>]*)?/?>|<!--", re.S)
HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(px|pt|em|rem)?\b|opacity\s*:\s*0(\.0+)?\b|"
    r"color\s*:\s*(#fff(fff)?|white|transparent)\b|height\s*:\s*0(px)?\b|left\s*:\s*-\d{3,}px", re.I)
VOID = {"br", "img", "hr", "meta", "link", "input", "area", "base", "col", "embed", "source", "track", "wbr"}
BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol", "blockquote"}
DROP_CONTENT = {"script", "style", "noscript", "template", "iframe", "object"}


@dataclass
class SanitizedText:
    clean: str
    hidden_segments: list[dict] = field(default_factory=list)
    had_html: bool = False
    zero_width_count: int = 0
    control_char_count: int = 0
    truncated: bool = False
    original_length: int = 0
    normalization_changed: bool = False


class _Extractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.visible: list[str] = []
        self.hidden: list[dict] = []
        self._stack: list[tuple[str, bool, str]] = []  # (tag, hidden, reason)
        self._hidden_buf: list[str] = []

    def _is_hidden(self) -> tuple[bool, str]:
        for _tag, hid, reason in self._stack:
            if hid:
                return True, reason
        return False, ""

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = {k.lower(): (v or "") for k, v in attrs}
        reason = ""
        if tag in DROP_CONTENT:
            reason = f"<{tag}> element"
        elif "hidden" in a or a.get("aria-hidden") == "true":
            reason = "hidden attribute"
        elif HIDDEN_STYLE.search(a.get("style", "")):
            reason = f"invisible style ({HIDDEN_STYLE.search(a.get('style', '')).group(0)})"
        if tag in BLOCK:
            self.visible.append("\n")
        if tag not in VOID:
            self._stack.append((tag, bool(reason), reason))

    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                was_hidden, _ = self._is_hidden()
                del self._stack[i:]
                still_hidden, _ = self._is_hidden()
                if was_hidden and not still_hidden and self._hidden_buf:
                    self._flush_hidden()
                break
        if tag in BLOCK:
            self.visible.append("\n")

    def _flush_hidden(self, reason: str | None = None):
        txt = " ".join(" ".join(self._hidden_buf).split())
        if txt:
            self.hidden.append({"kind": "hidden_html", "reason": reason or self._last_reason, "text": txt})
        self._hidden_buf = []

    def handle_data(self, data):
        hid, reason = self._is_hidden()
        if hid:
            self._last_reason = reason
            self._hidden_buf.append(data)
        else:
            self.visible.append(data)

    def handle_comment(self, data):
        txt = " ".join(data.split())
        if txt:
            self.hidden.append({"kind": "html_comment", "reason": "HTML comment", "text": txt})

    _last_reason = ""

    def close(self):
        super().close()
        if self._hidden_buf:
            self._flush_hidden()


def looks_like_html(text: str) -> bool:
    return bool(HTML_HINT.search(text))


def sanitize(text: str, max_chars: int | None = None) -> SanitizedText:
    """Return visible, normalised text plus hidden segments for firewall inspection."""
    original_length = len(text or "")
    raw = text or ""
    truncated = False
    if max_chars is not None and len(raw) > max_chars:
        raw, truncated = raw[:max_chars], True
    zw = len(ZERO_WIDTH.findall(raw))
    cc = len(CONTROL.findall(raw))
    had_html = looks_like_html(raw)
    hidden: list[dict] = []
    if had_html:
        p = _Extractor()
        try:
            p.feed(raw)
            p.close()
            visible = "".join(p.visible)
            hidden = p.hidden
        except Exception:  # malformed markup: fall back to escaping-free tag strip
            visible = re.sub(r"<[^>]*>", " ", raw)
    else:
        visible = raw
    visible = html.unescape(visible) if had_html else visible
    normalized = unicodedata.normalize("NFKC", visible)
    changed = normalized != visible
    normalized = ZERO_WIDTH.sub("", normalized)
    normalized = CONTROL.sub("", normalized)
    # collapse whitespace but keep paragraph breaks
    lines = [" ".join(line.split()) for line in normalized.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out, blank = [], 0
    for line in lines:
        if line:
            if blank and out:
                out.append("")
            out.append(line)
            blank = 0
        else:
            blank += 1
    clean = "\n".join(out).strip()
    for h in hidden:
        h["text"] = unicodedata.normalize("NFKC", ZERO_WIDTH.sub("", h["text"]))
    return SanitizedText(clean=clean, hidden_segments=hidden, had_html=had_html, zero_width_count=zw, control_char_count=cc,
                         truncated=truncated, original_length=original_length, normalization_changed=changed)


def segment_passages(clean: str, max_len: int = 900) -> list[tuple[int, int]]:
    """Split clean text into passage spans (char offsets). Paragraphs first, then sentence groups."""
    spans: list[tuple[int, int]] = []
    pos = 0
    for para in clean.split("\n\n"):
        start = clean.find(para, pos)
        if start < 0:
            continue
        end = start + len(para)
        pos = end
        if not para.strip():
            continue
        if len(para) <= max_len:
            spans.append((start, end))
            continue
        # sentence grouping for long paragraphs
        cur = start
        for m in re.finditer(r"(?<=[.!?])\s+", para):
            cut = start + m.end()
            if cut - cur >= max_len * 0.6:
                spans.append((cur, start + m.start() + 1))
                cur = cut
        if cur < end:
            spans.append((cur, end))
    return spans
