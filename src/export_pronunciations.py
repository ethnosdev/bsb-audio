"""Export reviewed Bible word pronunciations as standalone JSON and TSV datasets."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRONUNCIATIONS_PATH = ROOT_DIR / "config" / "pronunciations.json"
DEFAULT_OUT_DIR = ROOT_DIR / "lexicon"

INLINE_IPA_RE = re.compile(r"^\[([^\]]+)\]\(/([^/]+)/\)$")

# Misaki American English token -> broad standard IPA token mapping
MISAKI_TO_STANDARD_IPA: dict[str, str] = {
    "A": "eɪ",
    "I": "aɪ",
    "O": "oʊ",
    "W": "aʊ",
    "Y": "ɔɪ",
    "T": "ɾ",
    "ʧ": "tʃ",
    "ʤ": "dʒ",
    "ᵻ": "ɪ",
    "ᵊ": "ə",
}


def misaki_to_standard_ipa(misaki_ipa: str) -> str:
    """Convert Misaki American shorthand tokens into standard IPA characters."""
    return "".join(MISAKI_TO_STANDARD_IPA.get(ch, ch) for ch in misaki_ipa)


def build_export_rows(
    pronunciations_data: dict[str, Any],
    include_allcaps: bool = False,
) -> list[dict[str, Any]]:
    """Extract clean standalone pronunciation entries from config/pronunciations.json."""
    entries = pronunciations_data.get("entries", {})
    rows: list[dict[str, Any]] = []

    for word, entry in entries.items():
        category = str(entry.get("category") or "proper_noun")
        if category == "deity_or_allcaps" and not include_allcaps:
            continue

        repl = str(entry.get("replacement") or "").strip()
        default_ps = str(entry.get("default_phonemes") or "").strip()

        # Skip plain-text typo/spacing fixes like "evenif" -> "even if"
        m = INLINE_IPA_RE.match(repl)
        if repl and not m:
            continue

        if m:
            misaki_ipa = m.group(2)
            source = "manual_override"
        else:
            if not default_ps:
                continue
            misaki_ipa = default_ps
            source = "misaki_default"

        rows.append(
            {
                "word": word,
                "ipa": misaki_to_standard_ipa(misaki_ipa),
                "misaki_ipa": misaki_ipa,
                "kokoro_inline": f"[{word}](/{misaki_ipa}/)",
                "category": category,
                "source": source,
                "bsb_count": int(entry.get("count") or 0),
            }
        )

    rows.sort(key=lambda r: (-r["bsb_count"], r["word"].lower(), r["word"]))
    return rows


def export_lexicon(
    pronunciations_path: Path = DEFAULT_PRONUNCIATIONS_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
    include_allcaps: bool = False,
) -> tuple[Path, Path, list[dict[str, Any]]]:
    """Generate standalone JSON and TSV Bible pronunciation files."""
    data = json.loads(pronunciations_path.read_text(encoding="utf-8"))
    rows = build_export_rows(data, include_allcaps=include_allcaps)

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "bible_pronunciations.json"
    tsv_path = out_dir / "bible_pronunciations.tsv"

    override_count = sum(1 for r in rows if r["source"] == "manual_override")
    payload = {
        "metadata": {
            "title": "Berean Standard Bible (BSB) Reviewed Pronunciation Lexicon",
            "license": "CC0-1.0",
            "accent": "American English (General American)",
            "total_entries": len(rows),
            "manual_overrides": override_count,
            "misaki_defaults": len(rows) - override_count,
            "notes": {
                "ipa": "Standard IPA converted from Misaki tokens (A->eɪ, I->aɪ, O->oʊ, W->aʊ, Y->ɔɪ, T->ɾ, ʧ->tʃ, ʤ->dʒ, ᵻ->ɪ, ᵊ->ə). Note: primary (ˈ) and secondary (ˌ) stress marks follow Misaki placement directly before the stressed vowel.",
                "misaki_ipa": "Native Misaki/Kokoro-82M American English phoneme string.",
                "kokoro_inline": "Ready-to-use inline override syntax for Kokoro-82M / Misaki.",
            },
        },
        "entries": rows,
    }
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    fieldnames = [
        "word",
        "ipa",
        "misaki_ipa",
        "kokoro_inline",
        "category",
        "source",
        "bsb_count",
    ]
    with tsv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    return json_path, tsv_path, rows


def main() -> None:
    """CLI entrypoint to export standalone Bible pronunciation files."""
    parser = argparse.ArgumentParser(
        description="Export reviewed Bible word pronunciations to JSON and TSV."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_PRONUNCIATIONS_PATH,
        help="Path to pronunciations.json.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Directory for exported lexicon files (default: lexicon/).",
    )
    parser.add_argument(
        "--include-allcaps",
        action="store_true",
        help="Include BSB all-caps typography entries.",
    )
    args = parser.parse_args()

    json_path, tsv_path, rows = export_lexicon(
        pronunciations_path=args.input,
        out_dir=args.out_dir,
        include_allcaps=args.include_allcaps,
    )
    override_count = sum(1 for r in rows if r["source"] == "manual_override")
    print(
        f"Exported {len(rows)} entries ({override_count} manual overrides, "
        f"{len(rows) - override_count} approved Misaki defaults):"
    )
    print(f"  JSON: {json_path}")
    print(f"  TSV:  {tsv_path}")


if __name__ == "__main__":
    main()
