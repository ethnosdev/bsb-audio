"""Unit tests for Stage 5 build_all manifest hashing and selective rebuilds."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from build_all import build_chapter_plan, parse_chapter_spec  # noqa: E402
from pronunciation_resolver import PronunciationResolver  # noqa: E402

ROOT_DIR = SRC_DIR.parent


def run_tests() -> None:
    """Verify 1,189-chapter planning, chapter range parsing, and selective invalidation."""
    assert parse_chapter_spec("1-3,8") == {1, 2, 3, 8}

    settings = json.loads((ROOT_DIR / "config" / "settings.json").read_text(encoding="utf-8"))
    dataset = json.loads((ROOT_DIR / settings["paths"]["parsed_data"]).read_text(encoding="utf-8"))
    prons = json.loads((ROOT_DIR / settings["paths"]["pronunciations"]).read_text(encoding="utf-8"))
    verses = json.loads((ROOT_DIR / settings["paths"]["verse_overrides"]).read_text(encoding="utf-8"))

    voice = settings["primary_voice"]
    resolver1 = PronunciationResolver(prons, verses)
    plan1 = build_chapter_plan(dataset, resolver1, settings, {"chapters": {}}, voice=voice)
    assert len(plan1) == 1189, f"Expected 1189 chapters, got {len(plan1)}"

    # 1. Editing a single proper noun ("Mahalalel") must change hash ONLY for chapters containing it
    prons2 = copy.deepcopy(prons)
    prons2["entries"]["Mahalalel"]["replacement"] = "[Mahalalel](/məhˈɑləlɛl/)"
    resolver2 = PronunciationResolver(prons2, verses)
    plan2 = build_chapter_plan(dataset, resolver2, settings, {"chapters": {}}, voice=voice)

    changed_noun = [p2["stem"] for p1, p2 in zip(plan1, plan2) if p1["hash"] != p2["hash"]]
    assert changed_noun == ["01_GEN_005", "13_1CH_001", "16_NEH_011", "42_LUK_003"], (
        f"Unexpected changed chapters for Mahalalel: {changed_noun}"
    )

    # 2. Editing a single verse override ("GEN 27:29") must change hash ONLY for Genesis 27
    verses2 = copy.deepcopy(verses)
    verses2["verses"]["GEN 27:29"] = {
        "bow": {"replacement": "[bow](/bˈW/)", "voice_overrides": {}, "status": "approved"}
    }
    resolver3 = PronunciationResolver(prons, verses2)
    plan3 = build_chapter_plan(dataset, resolver3, settings, {"chapters": {}}, voice=voice)

    changed_verse = [p3["stem"] for p1, p3 in zip(plan1, plan3) if p1["hash"] != p3["hash"]]
    assert changed_verse == ["01_GEN_027"], f"Unexpected changed chapters for GEN 27:29: {changed_verse}"

    print("build_all tests PASSED!")
    print(f"  Total planned chapters: {len(plan1)}")
    print(f"  Selective rebuild test (Mahalalel edit): {len(changed_noun)}/1189 chapters ({changed_noun})")
    print(f"  Selective rebuild test (GEN 27:29 edit): {len(changed_verse)}/1189 chapters ({changed_verse})")


if __name__ == "__main__":
    run_tests()
