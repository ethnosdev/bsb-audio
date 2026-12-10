"""Unit tests for PronunciationResolver including Misaki possessive verification."""

from __future__ import annotations

from misaki import en, espeak

from pronunciation_resolver import PronunciationResolver


def run_tests() -> None:
    """Verify replacement precedence, word boundaries, voice overrides, and possessives."""
    prons = {
        "entries": {
            "LORD": {"replacement": "Lord", "voice_overrides": {}},
            "LORD’s": {"replacement": "Lord’s", "voice_overrides": {}},
            "Mahalalel": {
                "replacement": "[Mahalalel](/məhˈæləlɛl/)",
                "voice_overrides": {"af_bella": "[Mahalalel](/məhˈɑləlɛl/)"},
            },
            "Hezekiah": {"replacement": "[Hezekiah](/hˌɛzəkˈIə/)", "voice_overrides": {}},
            "Isaac": {"replacement": "[Isaac](/ˈIzək/)", "voice_overrides": {}},
            "Amos": {"replacement": "[Amos](/ˈAməs/)", "voice_overrides": {}},
            "Philemon": {"replacement": "Fye-lee-mun", "voice_overrides": {}},
            "Abel": {"replacement": "[Abel](/ˈAbəl/)", "voice_overrides": {}},
        }
    }
    verses = {
        "verses": {
            "GEN 27:29": {
                "bow": {"replacement": "[bow](/bˈW/)", "voice_overrides": {}},
            }
        }
    }
    resolver = PronunciationResolver(prons, verses)

    # 1. Shared vs per-voice override
    assert resolver.apply("Mahalalel lived", voice="am_fenrir") == "[Mahalalel](/məhˈæləlɛl/) lived"
    assert resolver.apply("Mahalalel lived", voice="af_bella") == "[Mahalalel](/məhˈɑləlɛl/) lived"

    # 2. Whole-word & hyphen boundaries (Abel must not match inside Abel-beth-maacah)
    assert resolver.apply("Abel and Abel-beth-maacah", voice="am_fenrir") == "[Abel](/ˈAbəl/) and Abel-beth-maacah"

    # 3. Per-verse homograph override + global deity replacement in same verse
    out = resolver.apply("May nations bow to you, says the LORD.", voice="am_fenrir", ref="GEN 27:29")
    assert out == "May nations [bow](/bˈW/) to you, says the Lord."
    # Outside GEN 27:29, bow is untouched
    assert resolver.apply("a bow in the clouds", voice="am_fenrir", ref="GEN 9:13") == "a bow in the clouds"

    # 4. Curly & straight possessives folded into IPA and plain-English respellings
    cases = [
        ("LORD’s house", "Lord’s house"),
        ("Mahalalel’s son", "[Mahalalel’s](/məhˈæləlɛlz/) son"),
        ("Mahalalel's son", "[Mahalalel's](/məhˈæləlɛlz/) son"),
        ("Hezekiah’s prayer", "[Hezekiah’s](/hˌɛzəkˈIəz/) prayer"),
        ("Isaac’s altar", "[Isaac’s](/ˈIzəks/) altar"),
        ("Amos’s words", "[Amos’s](/ˈAməsɪz/) words"),
        ("Philemon's letter", "Fye-lee-mun's letter"),
    ]
    for src, expected in cases:
        got = resolver.apply(src, voice="am_fenrir")
        assert got == expected, f"Expected {expected!r}, got {got!r}"

    # 5. End-to-end Misaki phoneme verification on possessive outputs
    g2p = en.G2P(trf=False, british=False, fallback=espeak.EspeakFallback(british=False), unk="")
    phoneme_checks = [
        ("Mahalalel’s son", "məhˈæləlɛlz sˈʌn"),
        ("Hezekiah’s prayer", "hˌɛzəkˈIəz pɹˈAəɹ"),
        ("Isaac’s altar", "ˈIzəks ˈɔltəɹ"),
        ("Amos’s words", "ˈAməsɪz wˈɜɹdz"),
        ("LORD’s house", "lˈɔɹdz hˈWs"),
        ("Philemon's letter", "fˈIlˈimˈʌnz lˈɛTəɹ"),
    ]
    print("=== Possessive Replacement + Misaki G2P Test Results ===")
    for src, expected_ps in phoneme_checks:
        transformed = resolver.apply(src, voice="am_fenrir")
        ps, _ = g2p(transformed)
        ps_clean = ps.replace("ɾ", "T").strip()
        print(f"  {src:20s} -> {transformed:35s} -> /{ps_clean}/")
        assert ps_clean == expected_ps, f"Expected /{expected_ps}/, got /{ps_clean}/"

    print("All PronunciationResolver unit tests PASSED!")


if __name__ == "__main__":
    run_tests()
