"""Parse BSB USFM files into a canonical spoken-text JSON dataset."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from books import BOOKS_BY_CODE, CANONICAL_BOOKS, BookMeta

ROOT_DIR = Path(__file__).resolve().parent.parent
USFM_DIR = ROOT_DIR / "bsb_usfm"
OUTPUT_PATH = ROOT_DIR / "data" / "bsb_parsed.json"

SKIP_LINE_MARKERS = {
    "id",
    "usfm",
    "ide",
    "h",
    "toc1",
    "toc2",
    "toc3",
    "mt",
    "mt1",
    "mt2",
    "mt3",
    "s",
    "s1",
    "s2",
    "s3",
    "ms",
    "ms1",
    "ms2",
    "mr",
    "r",
    "qa",
    "rem",
}

PARAGRAPH_MARKERS = {"p", "m", "nb", "pmo", "lf", "pc", "pm", "pmc", "pmr", "pi", "pi1", "pi2"}
POETRY_MARKERS = {"q", "q1", "q2", "q3", "qr", "qc", "qm1", "qm2"}
LIST_MARKERS = {"li", "li1", "li2", "li3"}
CONTENT_BLOCK_MARKERS = PARAGRAPH_MARKERS | POETRY_MARKERS | LIST_MARKERS

INLINE_OPEN_TAG_RE = re.compile(
    r"\\(?:wj|nd|add|it|qt|qs|bk|k|tl|pn|ord|sc|fv|ref)\s+"
)
INLINE_CLOSE_TAG_RE = re.compile(
    r"\\(?:wj|nd|add|it|qt|qs|bk|k|tl|pn|ord|sc|fv|ref)\*"
)
FOOTNOTE_RE = re.compile(r"\\f\s.*?\\f\*")
CROSSREF_RE = re.compile(r"\\x\s.*?\\x\*")
VERSE_SPLIT_RE = re.compile(r"\\v\s+(\d+)\b\s*")
WHITESPACE_RE = re.compile(r"\s+")


def clean_inline_text(raw: str) -> str:
    """Remove footnotes, cross-references, and inline formatting markers."""
    text = FOOTNOTE_RE.sub("", raw)
    text = CROSSREF_RE.sub("", text)
    text = INLINE_CLOSE_TAG_RE.sub("", text)
    text = INLINE_OPEN_TAG_RE.sub("", text)
    # Strip editorial square brackets so Misaki doesn't parse them as IPA links
    text = text.replace("[", "").replace("]", "")
    # Fix rare source typos missing a space after punctuation before a word
    text = re.sub(r"([a-zA-Z][,:;.!?])([A-Za-z])", r"\1 \2", text)
    # Collapse spaces while preserving standard punctuation
    text = WHITESPACE_RE.sub(" ", text).strip()
    return text


def _join_lines(lines: list[dict[str, str]]) -> str:
    """Join spoken text segments from line dicts."""
    parts = [ln["text"] for ln in lines if ln.get("text")]
    joined = WHITESPACE_RE.sub(" ", " ".join(parts)).strip()
    joined = joined.replace("[", "").replace("]", "")
    return re.sub(r"([a-zA-Z][,:;.!?])([A-Za-z])", r"\1 \2", joined)


def parse_book(book: BookMeta, usfm_path: Path) -> dict[str, Any]:
    """Parse one USFM book file into canonical chapter/item structures."""
    raw_lines = usfm_path.read_text(encoding="utf-8").splitlines()

    chapters: list[dict[str, Any]] = []
    current_chapter: dict[str, Any] | None = None
    current_verse_item: dict[str, Any] | None = None
    pending_break: str | None = None
    after_ms = False
    just_emitted_superscription = False

    def finalize_chapter() -> None:
        nonlocal current_chapter, current_verse_item
        if current_chapter is None:
            return
        for item in current_chapter["items"]:
            while item["lines"] and item["lines"][-1]["marker"] == "b":
                item["lines"].pop()
            item["text"] = _join_lines(item["lines"])
        current_chapter["items"] = [
            it for it in current_chapter["items"] if it["text"]
        ]
        chapters.append(current_chapter)
        current_chapter = None
        current_verse_item = None

    def set_break(kind: str) -> None:
        nonlocal pending_break
        # Stanza break takes priority over paragraph/list break
        if pending_break == "stanza":
            return
        pending_break = kind

    for raw_line in raw_lines:
        line = raw_line.strip()
        if not line:
            continue

        # Identify leading marker on the line
        m_marker = re.match(r"^\\([a-zA-Z0-9_+-]+)(?:\s+(.*))?$", line)
        if m_marker:
            marker = m_marker.group(1)
            rest = (m_marker.group(2) or "").strip()
        else:
            marker = "p"
            rest = line

        # Chapter start
        if marker == "c":
            finalize_chapter()
            chap_num = int(rest.split()[0])
            intro_text = book.chapter_intro_text(chap_num)
            current_chapter = {
                "chapter": chap_num,
                "items": [
                    {
                        "type": "chapter_intro",
                        "verse": None,
                        "text": intro_text,
                        "break_before": None,
                        "lines": [{"marker": "intro", "text": intro_text}],
                    }
                ],
            }
            pending_break = None
            after_ms = False
            just_emitted_superscription = False
            continue

        if current_chapter is None:
            # Header lines before \c 1
            continue

        # Skip headings / cross-references / acrostic labels
        if marker in SKIP_LINE_MARKERS:
            if marker.startswith("ms"):
                after_ms = True
            else:
                after_ms = False
            continue

        # Blank / stanza line
        if marker == "b":
            if just_emitted_superscription:
                # \b immediately after Psalm \d superscription separates title from v1;
                # superscription itself already carries its own pause.
                continue
            set_break("stanza")
            if current_verse_item is not None and not rest:
                # Track intra-verse stanza break if another line follows in same verse
                current_verse_item["lines"].append({"marker": "b", "text": ""})
            continue

        # Descriptive title / Psalm superscription / postscript
        if marker == "d":
            if after_ms:
                # Book-division label like "\d Psalms 1–41" after "\ms BOOK I"
                after_ms = False
                continue
            after_ms = False

            if book.code == "PSA" and re.match(r"^\\v\s+1\b", rest):
                sup_raw = re.sub(r"^\\v\s+1\b\s*", "", rest)
                sup_text = clean_inline_text(sup_raw)
                if sup_text:
                    current_chapter["items"].append(
                        {
                            "type": "superscription",
                            "verse": 0,
                            "text": sup_text,
                            "break_before": None,
                            "lines": [{"marker": "d", "text": sup_text}],
                        }
                    )
                # Verse 1 poetic body follows on subsequent lines without \v 1
                current_verse_item = {
                    "type": "verse",
                    "verse": 1,
                    "text": "",
                    "break_before": None,
                    "lines": [],
                }
                current_chapter["items"].append(current_verse_item)
                pending_break = None
                just_emitted_superscription = True
                continue

            # Non-PSA \d \v 1 (e.g. ZEC 12:1) falls through to normal verse parsing,
            # while trailing \d without \v (e.g. HAB 3:19 musical postscript) is emitted as postscript.
            if not re.search(r"\\v\s+\d+\b", rest):
                post_text = clean_inline_text(rest)
                if post_text:
                    current_chapter["items"].append(
                        {
                            "type": "postscript",
                            "verse": None,
                            "text": post_text,
                            "break_before": pending_break or "stanza",
                            "lines": [{"marker": "d", "text": post_text}],
                        }
                    )
                pending_break = None
                current_verse_item = None
                just_emitted_superscription = False
                continue

        after_ms = False

        # Determine break_before type for block markers
        if marker in PARAGRAPH_MARKERS:
            set_break("paragraph")
        elif marker in LIST_MARKERS:
            set_break("list")
        elif marker in POETRY_MARKERS:
            # Poetry line break; only upgrade None -> "line" if not already stanza/paragraph
            if pending_break is None and current_verse_item is not None:
                pending_break = "line"

        # Remove footnotes & cross-references before splitting verses
        # (Footnotes can contain \fv N\fv* which must be stripped first!)
        no_notes = FOOTNOTE_RE.sub("", rest)
        no_notes = CROSSREF_RE.sub("", no_notes)

        # Handle lines like "\p \wj \v 17 ..." where \wj precedes \v
        # Strip closing tags without eating following spaces, and opening tags with trailing space.
        no_inline_tags = INLINE_CLOSE_TAG_RE.sub("", no_notes)
        no_inline_tags = INLINE_OPEN_TAG_RE.sub("", no_inline_tags).strip()

        if not no_inline_tags:
            continue

        parts = VERSE_SPLIT_RE.split(no_inline_tags)
        # parts = [prefix_before_first_v, v1_num, v1_text, v2_num, v2_text, ...]
        prefix = WHITESPACE_RE.sub(" ", parts[0]).strip()
        if prefix and current_verse_item is not None:
            current_verse_item["lines"].append({"marker": marker, "text": prefix})
            just_emitted_superscription = False
            pending_break = None

        for idx in range(1, len(parts), 2):
            v_num = int(parts[idx])
            v_text = WHITESPACE_RE.sub(" ", parts[idx + 1]).strip()

            # Check if we already created this verse (e.g. shouldn't happen, but safe)
            brk = pending_break if idx == 1 else None
            if just_emitted_superscription and brk == "stanza":
                brk = None
            if brk == "line":
                brk = None

            current_verse_item = {
                "type": "verse",
                "verse": v_num,
                "text": "",
                "break_before": brk,
                "lines": [{"marker": marker, "text": v_text}] if v_text else [],
            }
            current_chapter["items"].append(current_verse_item)
            pending_break = None
            just_emitted_superscription = False

    finalize_chapter()

    return {
        "book_num": book.number,
        "book_code": book.code,
        "book_name": book.name,
        "spoken_book_name": book.spoken_name,
        "folder_name": book.folder_name,
        "chapters": chapters,
    }


def parse_all_books() -> dict[str, Any]:
    """Parse all 66 canonical BSB USFM books."""
    books_data: list[dict[str, Any]] = []
    for book in CANONICAL_BOOKS:
        path = USFM_DIR / book.usfm_filename
        if not path.exists():
            raise FileNotFoundError(f"Missing USFM file: {path}")
        books_data.append(parse_book(book, path))
    return {
        "source": "Berean Standard Bible (BSB) USFM",
        "books": books_data,
    }


def run_sanity_checks(dataset: dict[str, Any]) -> None:
    """Verify book/chapter/verse counts and ensure zero leftover USFM tags."""
    books = dataset["books"]
    total_chapters = sum(len(b["chapters"]) for b in books)
    total_verses = sum(
        1
        for b in books
        for c in b["chapters"]
        for it in c["items"]
        if it["type"] == "verse"
    )
    total_superscriptions = sum(
        1
        for b in books
        for c in b["chapters"]
        for it in c["items"]
        if it["type"] == "superscription"
    )
    total_postscripts = sum(
        1
        for b in books
        for c in b["chapters"]
        for it in c["items"]
        if it["type"] == "postscript"
    )

    leftover_backslash: list[str] = []
    leftover_non_ascii_letters: list[str] = []
    verse_gaps: list[str] = []

    for b in books:
        for c in b["chapters"]:
            verses = [it["verse"] for it in c["items"] if it["type"] == "verse"]
            expected = list(range(1, len(verses) + 1))
            if verses != expected:
                # Some verses may be omitted in BSB (e.g. Acts 8:37, Matt 17:21)
                # Report only non-monotonic or duplicate verses as errors
                if verses != sorted(set(verses)):
                    verse_gaps.append(f"{b['book_code']} {c['chapter']}: {verses}")

            for it in c["items"]:
                txt = it["text"]
                if "\\" in txt or "|" in txt:
                    leftover_backslash.append(f"{b['book_code']} {c['chapter']}:{it['verse']}: {txt}")
                for ch in txt:
                    if ord(ch) > 127 and ch not in "–—‘’“”…":
                        leftover_non_ascii_letters.append(
                            f"{b['book_code']} {c['chapter']}:{it['verse']}: {ch!r} in {txt}"
                        )

    print("=== USFM Parser Sanity Checks ===")
    print(f"Books parsed:          {len(books)} (expected 66)")
    print(f"Chapters parsed:       {total_chapters} (expected 1189)")
    print(f"Verses parsed:         {total_verses}")
    print(f"Psalm superscriptions: {total_superscriptions}")
    print(f"Postscripts:           {total_postscripts}")
    print(f"Leftover '\\' or '|':  {len(leftover_backslash)}")
    print(f"Unexpected non-ASCII:  {len(leftover_non_ascii_letters)}")
    print(f"Non-monotonic verses:  {len(verse_gaps)}")

    if leftover_backslash:
        print("Sample leftover tags:", leftover_backslash[:5])
    if leftover_non_ascii_letters:
        print("Sample unexpected non-ASCII:", leftover_non_ascii_letters[:5])
    if verse_gaps:
        print("Sample non-monotonic verses:", verse_gaps[:5])

    assert len(books) == 66, f"Expected 66 books, got {len(books)}"
    assert total_chapters == 1189, f"Expected 1189 chapters, got {total_chapters}"
    assert not leftover_backslash, "Leftover USFM tags detected!"
    assert not leftover_non_ascii_letters, "Unexpected non-ASCII characters detected!"
    assert not verse_gaps, "Non-monotonic or duplicate verses detected!"


def print_sample_chapters(dataset: dict[str, Any]) -> None:
    """Print parsed JSON previews for Genesis 1, Psalm 3, Psalm 23, and Romans 8."""
    targets = [("GEN", 1), ("PSA", 3), ("PSA", 23), ("ROM", 8)]
    by_code = {b["book_code"]: b for b in dataset["books"]}

    for code, chap_num in targets:
        book = by_code[code]
        chap = next(c for c in book["chapters"] if c["chapter"] == chap_num)
        print(f"\n=== Sample: {book['book_name']} {chap_num} (items={len(chap['items'])}) ===")
        preview = chap["items"][:6]
        print(json.dumps(preview, indent=2, ensure_ascii=False))


def main() -> None:
    """Parse all BSB USFM files, verify output, and write data/bsb_parsed.json."""
    dataset = parse_all_books()
    run_sanity_checks(dataset)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(dataset, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nSaved canonical dataset to {OUTPUT_PATH}")
    print_sample_chapters(dataset)


if __name__ == "__main__":
    main()
