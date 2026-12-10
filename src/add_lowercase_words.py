"""Add questionable lowercase and transliterated foreign words to the review queue."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from analyze_pronunciations import analyze_word_phonemes, build_g2p, make_sample_ref

ROOT_DIR = Path(__file__).resolve().parent.parent
PARSED_PATH = ROOT_DIR / "data" / "bsb_parsed.json"
AUDIT_PATH = ROOT_DIR / "data" / "pronunciation_audit.json"
PRONUNCIATIONS_PATH = ROOT_DIR / "config" / "pronunciations.json"

CANDIDATE_WORDS = [
    # Verb / pronunciation traps
    "prophesied",
    "prophesying",
    "prophesy",
    "prophecy",
    "foreknew",
    "overfed",
    "condemners",
    "evenif",
    "yokefellow",
    "simplehearted",
    "reexamine",
    "reexamines",
    "wearied",
    "muddied",
    "pitied",
    "copied",
    "conjury",
    "conjurers",
    "imposters",
    "theatre",
    # Foreign / Aramaic / Hebrew / Greek transliterations
    "lema",
    "sabachthani",
    "koum",
    "amen",
    "ephod",
    "ephods",
    "cherub",
    "cherubim",
    "seraphim",
    "sistrums",
    # Weights, measures, coins
    "seah",
    "seahs",
    "gerahs",
    "beka",
    "pim",
    "lethech",
    "homer",
    "homers",
    "ephah",
    "ephahs",
    "omer",
    "omers",
    "hin",
    "bath",
    "baths",
    "cab",
    "log",
    "mina",
    "minas",
    "darics",
    "shekel",
    "shekels",
    "drachmas",
    "denarius",
    "denarii",
    # Gems, spices, trees, rare biblical nouns
    "onycha",
    "bdellium",
    "almug",
    "algum",
    "calamus",
    "cassia",
    "galbanum",
    "hyssop",
    "myrrh",
    "nard",
    "frankincense",
    "terebinth",
    "chalcedony",
    "chrysolite",
    "chrysoprase",
    "jacinth",
    "sardonyx",
    "phylacteries",
    "synagogue",
    "synagogues",
    "centurion",
    "tetrarch",
]


def main() -> None:
    """Populate questionable lowercase words without touching existing entries."""
    dataset = json.loads(PARSED_PATH.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    prons = json.loads(PRONUNCIATIONS_PATH.read_text(encoding="utf-8"))
    g2p = build_g2p()

    targets = sorted(set(CANDIDATE_WORDS))
    patterns = {
        w: re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(w)}(?:[’'][sS])?(?![A-Za-z0-9_-])")
        for w in targets
    }

    counts: dict[str, int] = {w: 0 for w in targets}
    books_map: dict[str, list[str]] = {w: [] for w in targets}
    book_names_map: dict[str, list[str]] = {w: [] for w in targets}
    samples_map: dict[str, list[dict[str, Any]]] = {w: [] for w in targets}

    for book in dataset["books"]:
        b_code = book["book_code"]
        b_name = book["book_name"]
        for chap in book["chapters"]:
            c_num = chap["chapter"]
            for it in chap["items"]:
                if it["type"] == "chapter_intro":
                    continue
                txt = it["text"]
                for w, pat in patterns.items():
                    hits = pat.findall(txt)
                    if hits:
                        counts[w] += len(hits)
                        if b_code not in books_map[w]:
                            books_map[w].append(b_code)
                            book_names_map[w].append(b_name)
                        if len(samples_map[w]) < 3:
                            samples_map[w].append(make_sample_ref(book, c_num, it))

    fq_entries: list[dict[str, Any]] = []
    added = 0
    for w in sorted(targets, key=lambda x: (-counts[x], x)):
        if counts[w] == 0:
            continue
        ps, is_fb = analyze_word_phonemes(g2p, w)
        fq_entries.append(
            {
                "word": w,
                "count": counts[w],
                "books": books_map[w],
                "book_names": book_names_map[w],
                "espeak_fallback": is_fb,
                "phonemes": ps,
                "samples": samples_map[w],
            }
        )
        if w not in prons["entries"]:
            prons["entries"][w] = {
                "replacement": "even if" if w == "evenif" else "",
                "voice_overrides": {},
                "status": "pending",
                "category": "foreign_or_questionable",
                "count": counts[w],
                "espeak_fallback": is_fb,
                "default_phonemes": ps,
            }
            added += 1

    audit["foreign_or_questionable"] = fq_entries
    audit["summary"]["total_foreign_or_questionable"] = len(fq_entries)

    AUDIT_PATH.write_text(
        json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    PRONUNCIATIONS_PATH.write_text(
        json.dumps(prons, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"Updated audit & pronunciations: {len(fq_entries)} foreign/questionable words "
        f"({added} newly added as pending)."
    )


if __name__ == "__main__":
    main()
