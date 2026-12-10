"""Full-sentence chunking for natural cross-verse Kokoro speech synthesis."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

# Terminal sentence punctuation, optionally followed by closing quotes/parens.
TERMINAL_END_RE = re.compile(r"[.!?][”’)\]]*$")
SELAH_END_RE = re.compile(r"(?:\bHiggaion\s+)?\bSelah\.?$")
SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])(?:[”’)\]]*)(?=\s+)")
CLAUSE_BOUNDARY_RE = re.compile(r"(?<=[;:—,])(?:[”’)\]]*)(?=\s+)")
INLINE_IPA_RE = re.compile(r"\[([^\]]+)\]\(/([^/]+)/\)")


def strip_inline_ipa(text: str) -> str:
    """Convert '[Word](/ipa/)' markers into display text 'Word'."""
    return INLINE_IPA_RE.sub(r"\1", text)


@dataclass(frozen=True)
class VerseSpan:
    """Character span of a single verse inside a SpeechChunk's text."""

    verse: int
    char_start: int
    char_end: int


@dataclass(frozen=True)
class SpeechChunk:
    """A single natural utterance sent to Kokoro, with verse mapping and trailing pause."""

    chunk_type: str  # "chapter_intro" | "superscription" | "body" | "postscript"
    text: str
    verse_spans: tuple[VerseSpan, ...]
    pause_after: str  # "chapter_intro" | "superscription" | "stanza" | "paragraph" | "sentence" | "clause" | "none"

    @property
    def display_text(self) -> str:
        """Return text with '[Word](/ipa/)' wrappers stripped to plain 'Word'."""
        return strip_inline_ipa(self.text)


def _is_sentence_complete(prev_text: str, next_item: dict[str, Any]) -> bool:
    """Return True if prev_text ends cleanly enough to allow a paragraph/stanza break."""
    stripped = prev_text.rstrip()
    if not stripped:
        return True
    if TERMINAL_END_RE.search(stripped) or SELAH_END_RE.search(stripped):
        return True
    # Allow stanza break after a colon introducing a new quote/list (e.g. "As it is written:")
    if (
        next_item.get("break_before") == "stanza"
        and stripped.endswith((":", ":”", ":'"))
    ):
        nxt = next_item["text"].lstrip()
        if nxt and (nxt[0].isupper() or nxt[0] in "“‘"):
            return True
    return False


def _split_long_sentence(
    text: str,
    rel_spans: list[tuple[int, int, int]],
    max_chars: int = 380,
    phoneme_len_fn: Callable[[str], int] | None = None,
    max_phonemes: int = 480,
) -> list[tuple[str, list[tuple[int, int, int]]]]:
    """Split a single overly long sentence only at natural clause boundaries."""

    def too_long(s: str) -> bool:
        if phoneme_len_fn is not None:
            return phoneme_len_fn(s) > max_phonemes
        return len(s) > max_chars

    if not too_long(text):
        return [(text, rel_spans)]

    # Find candidate clause split positions (start of whitespace following ; : — ,)
    cuts = [m.start() for m in CLAUSE_BOUNDARY_RE.finditer(text)]
    if not cuts:
        # Last resort: split at whitespace near middle
        cuts = [m.start() for m in re.finditer(r"\s+", text)]

    results: list[tuple[str, list[tuple[int, int, int]]]] = []
    start = 0
    while start < len(text):
        # Skip leading spaces
        while start < len(text) and text[start].isspace():
            start += 1
        if start >= len(text):
            break

        remaining = text[start:]
        if not too_long(remaining):
            seg_end = len(text)
            results.append(_slice_with_spans(text, rel_spans, start, seg_end))
            break

        # Choose the rightmost clause boundary within limit
        valid_cuts = [
            c for c in cuts if c > start and not too_long(text[start:c].rstrip())
        ]
        if valid_cuts:
            seg_end = valid_cuts[-1]
        else:
            # No clause boundary fits; pick earliest boundary after start or whitespace
            later_cuts = [c for c in cuts if c > start]
            if later_cuts:
                seg_end = later_cuts[0]
            else:
                ws_cuts = [m.start() for m in re.finditer(r"\s+", text[start:])]
                if ws_cuts:
                    mid = next((w for w in ws_cuts if w <= max_chars), ws_cuts[0])
                    seg_end = start + mid
                else:
                    seg_end = len(text)

        results.append(_slice_with_spans(text, rel_spans, start, seg_end))
        start = seg_end

    return results


def _slice_with_spans(
    text: str,
    spans: list[tuple[int, int, int]],
    seg_start: int,
    seg_end: int,
) -> tuple[str, list[tuple[int, int, int]]]:
    """Slice text[seg_start:seg_end] (trimmed) and project verse spans into local coords."""
    while seg_start < seg_end and text[seg_start].isspace():
        seg_start += 1
    while seg_end > seg_start and text[seg_end - 1].isspace():
        seg_end -= 1

    sub_text = text[seg_start:seg_end]
    sub_spans: list[tuple[int, int, int]] = []
    for verse, vs, ve in spans:
        ov_start = max(vs, seg_start)
        ov_end = min(ve, seg_end)
        if ov_start < ov_end:
            sub_spans.append((verse, ov_start - seg_start, ov_end - seg_start))
    return sub_text, sub_spans


def _split_block_sentences(
    block_text: str,
    block_spans: list[tuple[int, int, int]],
    phoneme_len_fn: Callable[[str], int] | None = None,
) -> list[tuple[str, list[tuple[int, int, int]], bool]]:
    """Split a merged paragraph/stanza block into complete sentences.

    Returns list of (text, spans, is_clause_continuation).
    """
    cut_positions: list[int] = [
        m.start() for m in SENTENCE_BOUNDARY_RE.finditer(block_text)
    ]

    # Separate Selah / Higgaion Selah cleanly anywhere in the block
    for selah_m in re.finditer(r"(?:\bHiggaion\s+)?\bSelah\.?(?=\s|$)", block_text):
        before = block_text[: selah_m.start()].rstrip()
        if before and TERMINAL_END_RE.search(before):
            cut_positions.append(selah_m.start())
        if selah_m.end() < len(block_text):
            cut_positions.append(selah_m.end())

    cut_positions = sorted(set(cut_positions))

    boundaries = [0] + cut_positions + [len(block_text)]
    sentences: list[tuple[str, list[tuple[int, int, int]], bool]] = []
    for b_start, b_end in zip(boundaries, boundaries[1:]):
        seg_text, seg_spans = _slice_with_spans(block_text, block_spans, b_start, b_end)
        if not seg_text:
            continue
        sub_parts = _split_long_sentence(
            seg_text,
            seg_spans,
            phoneme_len_fn=phoneme_len_fn,
        )
        for p_idx, (p_text, p_spans) in enumerate(sub_parts):
            is_clause = p_idx < len(sub_parts) - 1
            sentences.append((p_text, p_spans, is_clause))
    return sentences


def build_chapter_chunks(
    items: list[dict[str, Any]],
    text_transform: Callable[[str], str] | None = None,
    phoneme_len_fn: Callable[[str], int] | None = None,
) -> list[SpeechChunk]:
    """Convert chapter items into natural full-sentence SpeechChunks.

    Consecutive verses in the same paragraph/stanza are merged into complete
    sentences before synthesis, splitting only at paragraph/stanza breaks
    (when the preceding sentence is complete), terminal sentence punctuation
    (., !, ?), or clause boundaries when exceeding Kokoro's phoneme limit.
    """
    transformed: list[dict[str, Any]] = []
    for it in items:
        copy = dict(it)
        if text_transform is not None:
            copy["text"] = text_transform(copy["text"])
        transformed.append(copy)

    # First group consecutive verse items into paragraph/stanza flow blocks.
    grouped: list[tuple[str, list[dict[str, Any]], str]] = []
    current_verses: list[dict[str, Any]] = []

    def flush_verses(pause_after: str) -> None:
        nonlocal current_verses
        if current_verses:
            grouped.append(("body", current_verses, pause_after))
            current_verses = []

    for it in transformed:
        itype = it["type"]
        if itype in ("chapter_intro", "superscription", "postscript"):
            flush_verses("stanza" if itype == "postscript" else "paragraph")
            grouped.append((itype, [it], itype))
            continue

        # Verse item
        brk = it.get("break_before")
        if current_verses and brk in ("stanza", "paragraph"):
            prev_text = current_verses[-1]["text"]
            if _is_sentence_complete(prev_text, it):
                flush_verses(brk)
        current_verses.append(it)

    flush_verses("none")

    chunks: list[SpeechChunk] = []
    for g_idx, (g_type, g_items, group_pause_after) in enumerate(grouped):
        is_last_group = g_idx == len(grouped) - 1
        effective_group_pause = "none" if is_last_group else group_pause_after

        if g_type != "body":
            it = g_items[0]
            txt = it["text"]
            disp_len = len(strip_inline_ipa(txt))
            spans = (
                (VerseSpan(verse=it["verse"], char_start=0, char_end=disp_len),)
                if it["verse"] is not None
                else ()
            )
            chunks.append(
                SpeechChunk(
                    chunk_type=g_type,
                    text=txt,
                    verse_spans=spans,
                    pause_after=effective_group_pause,
                )
            )
            continue

        # Merge all verses in this flow block into one string + character spans
        parts: list[str] = []
        block_spans: list[tuple[int, int, int]] = []
        cursor = 0
        for v_it in g_items:
            v_txt = v_it["text"].strip()
            if not v_txt:
                continue
            if parts:
                parts.append(" ")
                cursor += 1
            parts.append(v_txt)
            v_end = cursor + len(v_txt)
            block_spans.append((v_it["verse"], cursor, v_end))
            cursor = v_end

        block_text = "".join(parts)
        sentences = _split_block_sentences(
            block_text, block_spans, phoneme_len_fn=phoneme_len_fn
        )
        for s_idx, (s_text, s_spans, is_clause) in enumerate(sentences):
            is_last_in_group = s_idx == len(sentences) - 1
            if is_clause:
                pause = "clause"
            elif is_last_in_group:
                pause = effective_group_pause
            elif SELAH_END_RE.match(s_text):
                pause = "stanza"
            else:
                pause = "sentence"
            disp_spans = tuple(
                VerseSpan(
                    verse=v,
                    char_start=len(strip_inline_ipa(s_text[:cs])),
                    char_end=len(strip_inline_ipa(s_text[:ce])),
                )
                for v, cs, ce in s_spans
            )
            chunks.append(
                SpeechChunk(
                    chunk_type="body",
                    text=s_text,
                    verse_spans=disp_spans,
                    pause_after=pause,
                )
            )

    return chunks
