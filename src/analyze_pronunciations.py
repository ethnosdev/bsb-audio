"""Stage 2: Corpus-wide pronunciation audit and dictionary initialization."""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any

import spacy
from misaki import en, espeak

ROOT_DIR = Path(__file__).resolve().parent.parent
SETTINGS_PATH = ROOT_DIR / "config" / "settings.json"
PARSED_PATH = ROOT_DIR / "data" / "bsb_parsed.json"
AUDIT_PATH = ROOT_DIR / "data" / "pronunciation_audit.json"
PRONUNCIATIONS_PATH = ROOT_DIR / "config" / "pronunciations.json"
VERSE_OVERRIDES_PATH = ROOT_DIR / "config" / "verse_overrides.json"

ALL_CAPS_RE = re.compile(r"\b([A-Z]{2,}(?:[’'][sS])?)\b")
CAP_WORD_RE = re.compile(
    r"(?<![A-Za-z-])([A-Z][a-zA-Z]*(?:-[a-zA-Z]+)*(?:[’'][a-zA-Z]+)*)(?![A-Za-z-])"
)
LOWER_WORD_RE = re.compile(r"(?<![A-Za-z-])([a-z]+(?:-[a-z]+)*)(?![A-Za-z-])")
SENT_START_RE = re.compile(r"(?:^|[.!?]\s*|[“‘\"(]\s*|:\s+|—\s*)$")

HOMOGRAPHS = [
    "bow",
    "lead",
    "wind",
    "tear",
    "live",
    "read",
    "sow",
    "dove",
    "wound",
    "close",
    "desert",
    "minute",
    "row",
    "content",
]
HOMOGRAPH_SET = set(HOMOGRAPHS)
HOMOGRAPH_RE = re.compile(r"\b(" + "|".join(HOMOGRAPHS) + r")\b", re.IGNORECASE)

# Capitalized pronouns, sentence starters, and common capitalized nouns that are
# not biblical proper names.
COMMON_NON_NAMES = {
    "God", "Lord", "King", "Spirit", "Son", "Father", "Hosts", "Holy", "One",
    "Law", "Heaven", "Earth", "Sea", "Mount", "Valley", "Tent", "Meeting",
    "Man", "Book", "Name", "Gate", "Psalm", "High", "Daughter", "Place", "City",
    "Day", "Wilderness", "Feast", "Testimony", "Savior", "Almighty", "Most",
    "Word", "Scripture", "Scriptures", "Temple", "Altar", "Ark", "Covenant",
    "House", "Way", "Truth", "Life", "Light", "Angel", "Messenger",
    "Prince", "Master", "Teacher", "Rabbi", "Behold", "Therefore",
    "However", "Meanwhile", "Moreover", "Surely", "Blessed", "Actually",
    "Additionally", "Consequently", "Sometimes", "Alas", "O", "Oh", "Ah",
    "He", "Him", "His", "You", "Your", "Yours", "Me", "My", "I", "We", "Our",
    "Us", "They", "Them", "Their", "She", "Her", "It", "Its", "Who", "Whom",
    "Whose", "What", "Which", "Where", "When", "Why", "How", "If", "Then",
    "So", "But", "And", "For", "Nor", "Or", "Yet", "The", "A", "An", "In",
    "On", "At", "To", "From", "By", "With", "Of", "As", "Into", "Upon",
    "Now", "This", "That", "These", "Those", "There", "Here", "All", "Each",
    "Every", "Some", "No", "Not", "Do", "Does", "Did", "Is", "Are", "Was",
    "Were", "Be", "Been", "Have", "Has", "Had", "May", "Might", "Must",
    "Shall", "Should", "Will", "Would", "Can", "Could", "Let", "Come", "Go",
    "Great", "Mother", "Servant", "Creator", "Redeemer", "Shepherd", "Counselor",
    "Prince", "Helper", "Advocate", "Word", "Lamb", "Rock", "Shield",
    "Sun", "Moon", "East", "West", "North", "South", "Spring", "Winter",
}

# Known biblical proper names that happen to collide with common lowercase words.
KNOWN_COLLIDING_NAMES = {
    "Job", "Lot", "Dan", "Gad", "Mark", "Luke", "John", "Ruth", "Eve", "Ham",
    "Paul", "Put", "Ram", "Ai", "Ur", "Er", "On", "Og", "Hur", "Buz", "Uz",
    "Amen", "Hallelujah", "Hosanna", "Abba", "Sabbath", "Passover",
}

# Safe automatic defaults for all-caps deity terms and all-caps inscriptions
# that Misaki would otherwise spell out letter-by-letter.
SAFE_ALL_CAPS_DEFAULTS: dict[str, tuple[str, str]] = {
    "LORD": ("Lord", "approved"),
    "GOD": ("God", "approved"),
    "LORD’s": ("Lord’s", "approved"),
    "LORD's": ("Lord's", "approved"),
    "LORDS": ("Lords", "approved"),
    "AM": ("am", "approved"),
    "AN": ("an", "approved"),
    "OF": ("of", "approved"),
    "IS": ("is", "approved"),
    "AND": ("and", "approved"),
    "WHO": ("who", "approved"),
    "THE": ("the", "approved"),
    "TO": ("to", "approved"),
    "THIS": ("this", "approved"),
    "THERE": ("there", "approved"),
    "UNKNOWN": ("unknown", "approved"),
    "PROSTITUTES": ("prostitutes", "approved"),
    "ABOMINATIONS": ("abominations", "approved"),
    "KING": ("King", "approved"),
    "KINGS": ("Kings", "approved"),
    "HOLY": ("Holy", "approved"),
    "JEWS": ("Jews", "approved"),
    "JESUS": ("Jesus", "approved"),
    "NAZARETH": ("Nazareth", "approved"),
    "BABYLON": ("Babylon", "approved"),
    "GREAT": ("Great", "approved"),
    "MOTHER": ("Mother", "approved"),
    "EARTH": ("Earth", "approved"),
    # Aramaic inscription words in Daniel 5 (keep pending for Stage 3 audition)
    "MENE": ("Meh-nay", "pending"),
    "TEKEL": ("Teh-kel", "pending"),
    "PARSIN": ("Par-sin", "pending"),
    "PERES": ("Peh-res", "pending"),
}


def build_g2p() -> en.G2P:
    """Create American English Misaki G2P with EspeakFallback."""
    fallback = espeak.EspeakFallback(british=False)
    return en.G2P(trf=False, british=False, fallback=fallback, unk="")


def analyze_word_phonemes(g2p: en.G2P, word: str) -> tuple[str, bool]:
    """Return (kokoro_phonemes, espeak_fallback) for a single word."""
    ps, toks = g2p(word)
    kokoro_ps = ps.replace("ɾ", "T").strip()
    is_espeak = any(t.rating == 2 for t in toks)
    return kokoro_ps, is_espeak


def make_sample_ref(book: dict[str, Any], chapter_num: int, item: dict[str, Any]) -> dict[str, Any]:
    """Build a sample verse reference record."""
    v = item["verse"]
    ref = f"{book['book_code']} {chapter_num}:{v}" if v is not None else f"{book['book_code']} {chapter_num}"
    return {
        "ref": ref,
        "book_code": book["book_code"],
        "book_name": book["book_name"],
        "chapter": chapter_num,
        "verse": v,
        "text": item["text"],
    }


def main() -> None:
    """Run corpus-wide analysis and initialize Stage 2 audit and config files."""
    dataset = json.loads(PARSED_PATH.read_text(encoding="utf-8"))
    g2p = build_g2p()
    nlp = spacy.load("en_core_web_sm", disable=["ner", "lemmatizer"])

    all_caps_counts: collections.Counter[str] = collections.Counter()
    all_caps_samples: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    all_caps_books: dict[str, list[str]] = collections.defaultdict(list)

    all_lower_words: set[str] = set()
    cap_counts: collections.Counter[str] = collections.Counter()
    mid_sent_counts: collections.Counter[str] = collections.Counter()
    cap_samples: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    cap_books: dict[str, list[str]] = collections.defaultdict(list)

    homograph_occurrences: list[dict[str, Any]] = []
    homograph_counts: collections.Counter[str] = collections.Counter()

    # Single corpus pass
    for book in dataset["books"]:
        b_code = book["book_code"]
        b_name = book["book_name"]
        for chap in book["chapters"]:
            c_num = chap["chapter"]
            for it in chap["items"]:
                if it["type"] == "chapter_intro":
                    continue
                txt = it["text"]

                # Collect lowercase words to distinguish common English sentence-starters
                for lm in LOWER_WORD_RE.finditer(txt):
                    all_lower_words.add(lm.group(1))

                # 1. All-caps terms
                for am in ALL_CAPS_RE.finditer(txt):
                    term = am.group(1)
                    all_caps_counts[term] += 1
                    if b_code not in all_caps_books[term]:
                        all_caps_books[term].append(b_code)
                    if len(all_caps_samples[term]) < 3:
                        all_caps_samples[term].append(make_sample_ref(book, c_num, it))

                # 2. Capitalized candidate proper nouns
                for cm in CAP_WORD_RE.finditer(txt):
                    raw = cm.group(1)
                    base = re.sub(r"[’']s$", "", raw)
                    if (base.isupper() and len(base) > 1) or "'" in base or "’" in base:
                        continue
                    cap_counts[base] += 1
                    if b_code not in cap_books[base]:
                        cap_books[base].append(b_code)
                    if len(cap_samples[base]) < 3:
                        cap_samples[base].append(make_sample_ref(book, c_num, it))
                    prefix = txt[: cm.start()]
                    if prefix and not SENT_START_RE.search(prefix):
                        mid_sent_counts[base] += 1

                # 3. Homographs
                seen_in_item: set[str] = set()
                for hm in HOMOGRAPH_RE.finditer(txt):
                    matched = hm.group(1)
                    lemma = matched.lower()
                    homograph_counts[lemma] += 1
                    # Record one entry per (item, lemma) with exact verse context
                    if lemma not in seen_in_item:
                        seen_in_item.add(lemma)
                        v = it["verse"]
                        ref = f"{b_code} {c_num}:{v}" if v is not None else f"{b_code} {c_num}"
                        homograph_occurrences.append(
                            {
                                "ref": ref,
                                "book_code": b_code,
                                "book_name": b_name,
                                "chapter": c_num,
                                "verse": v,
                                "lemma": lemma,
                                "matched_word": matched,
                                "text": txt,
                            }
                        )

    book_name_by_code = {b["book_code"]: b["book_name"] for b in dataset["books"]}

    # Filter capitalized candidates to true proper nouns / biblical names
    proper_noun_words: list[str] = []
    for w in cap_counts:
        if w in COMMON_NON_NAMES:
            continue
        in_lower_lex = (
            w.lower() in g2p.lexicon.golds or w.lower() in g2p.lexicon.silvers
        )
        if w.lower() not in all_lower_words and not in_lower_lex:
            proper_noun_words.append(w)
        elif w in mid_sent_counts:
            is_propn = False
            for samp in cap_samples[w]:
                doc = nlp(samp["text"])
                if any(tok.text == w and tok.pos_ == "PROPN" for tok in doc):
                    is_propn = True
                    break
            if is_propn and (w.lower() not in all_lower_words or w in KNOWN_COLLIDING_NAMES):
                proper_noun_words.append(w)

    proper_noun_words.sort(key=lambda w: (-cap_counts[w], w))

    # Build audit structures with exact Misaki phonemes + espeak fallback flags
    deity_entries: list[dict[str, Any]] = []
    for term, cnt in all_caps_counts.most_common():
        ps, is_fb = analyze_word_phonemes(g2p, term)
        deity_entries.append(
            {
                "word": term,
                "count": cnt,
                "books": all_caps_books[term],
                "book_names": [book_name_by_code[c] for c in all_caps_books[term]],
                "espeak_fallback": is_fb,
                "phonemes": ps,
                "samples": all_caps_samples[term],
            }
        )

    proper_noun_entries: list[dict[str, Any]] = []
    espeak_fallback_count = 0
    for w in proper_noun_words:
        ps, is_fb = analyze_word_phonemes(g2p, w)
        if is_fb:
            espeak_fallback_count += 1
        proper_noun_entries.append(
            {
                "word": w,
                "count": cap_counts[w],
                "books": cap_books[w],
                "book_names": [book_name_by_code[c] for c in cap_books[w]],
                "espeak_fallback": is_fb,
                "phonemes": ps,
                "samples": cap_samples[w],
            }
        )

    # Pre-compute Misaki's context-predicted phonemes for each homograph occurrence
    for h_occ in homograph_occurrences:
        _, toks = g2p(h_occ["text"])
        lemma = h_occ["lemma"]
        matched_ps = ""
        for tok in toks:
            base_tok = re.sub(r"[’']s$", "", tok.text.lower())
            if base_tok == lemma and tok.phonemes:
                matched_ps = tok.phonemes.replace("ɾ", "T").strip()
                break
        h_occ["predicted_phonemes"] = matched_ps

    audit_data = {
        "summary": {
            "total_all_caps_terms": len(deity_entries),
            "total_proper_nouns": len(proper_noun_entries),
            "espeak_fallback_proper_nouns": espeak_fallback_count,
            "total_homograph_occurrences": sum(homograph_counts.values()),
            "homograph_counts": {k: homograph_counts[k] for k in HOMOGRAPHS},
        },
        "deity_terms": deity_entries,
        "proper_nouns": proper_noun_entries,
        "homographs": homograph_occurrences,
    }

    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_PATH.write_text(
        json.dumps(audit_data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # Build config/pronunciations.json with shared default + optional voice_overrides schema
    pron_entries: dict[str, Any] = {}
    for entry in deity_entries:
        w = entry["word"]
        default_repl, default_status = SAFE_ALL_CAPS_DEFAULTS.get(w, ("", "pending"))
        pron_entries[w] = {
            "replacement": default_repl,
            "voice_overrides": {},
            "status": default_status,
            "category": "deity_or_allcaps",
            "count": entry["count"],
            "espeak_fallback": entry["espeak_fallback"],
            "default_phonemes": entry["phonemes"],
        }

    # Ensure straight-apostrophe LORD's is also covered alongside curly LORD’s
    if "LORD's" not in pron_entries:
        ps, is_fb = analyze_word_phonemes(g2p, "LORD's")
        pron_entries["LORD's"] = {
            "replacement": "Lord's",
            "voice_overrides": {},
            "status": "approved",
            "category": "deity_or_allcaps",
            "count": 0,
            "espeak_fallback": is_fb,
            "default_phonemes": ps,
        }

    for entry in proper_noun_entries:
        w = entry["word"]
        if w in pron_entries:
            continue
        pron_entries[w] = {
            "replacement": "",
            "voice_overrides": {},
            "status": "pending",
            "category": "proper_noun",
            "count": entry["count"],
            "espeak_fallback": entry["espeak_fallback"],
            "default_phonemes": entry["phonemes"],
        }

    pronunciations_doc = {
        "_schema": {
            "description": (
                "Global whole-word, case-sensitive pronunciation overrides. "
                "Replacement supports plain-English respellings (e.g. 'Lord') "
                "or Misaki inline IPA (e.g. '[Mahalalel](/məhˈæləlɛl/)')."
            ),
            "status_values": ["pending", "approved", "edited"],
            "voice_overrides": (
                "Optional map of voice_id -> replacement string overriding the "
                "shared 'replacement' for that specific voice only."
            ),
        },
        "entries": pron_entries,
    }
    PRONUNCIATIONS_PATH.write_text(
        json.dumps(pronunciations_doc, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    verse_overrides_doc = {
        "_schema": {
            "description": (
                "Per-verse word/phrase overrides for context-dependent homographs. "
                "Keyed by '<BOOK> <CH>:<V>'. Each word maps to {replacement, "
                "voice_overrides, status, note}."
            ),
            "example": {
                "GEN 27:29": {
                    "bow": {
                        "replacement": "[bow](/bˈW/)",
                        "voice_overrides": {},
                        "status": "approved",
                        "note": "bend down",
                    }
                }
            },
        },
        "verses": {},
    }
    VERSE_OVERRIDES_PATH.write_text(
        json.dumps(verse_overrides_doc, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("=== Stage 2 Pronunciation Audit Complete ===")
    print(json.dumps(audit_data["summary"], indent=2))
    print(f"\nSaved audit to:          {AUDIT_PATH}")
    print(f"Saved pronunciations to: {PRONUNCIATIONS_PATH} ({len(pron_entries)} entries)")
    print(f"Saved verse_overrides:   {VERSE_OVERRIDES_PATH}")


if __name__ == "__main__":
    main()
