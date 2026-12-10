"""Case-sensitive whole-word and per-verse pronunciation replacement engine."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

INLINE_IPA_RE = re.compile(r"^\[([^\]]+)\]\(/([^/]+)/\)$")
SIBILANT_ENDINGS = ("s", "z", "ʃ", "ʒ", "ʧ", "ʤ")
VOICELESS_ENDINGS = ("p", "t", "T", "k", "f", "θ")


def normalize_inline_ipa(replacement: str) -> str:
    """Normalize common ASCII lookalikes (e.g. 'g' -> IPA 'ɡ') inside [Word](/ipa/)."""
    m = INLINE_IPA_RE.match(replacement.strip())
    if not m:
        return replacement
    label, ipa = m.group(1), m.group(2).replace("g", "ɡ")
    return f"[{label}](/{ipa}/)"


def resolve_entry_replacement(entry: Any, voice: str) -> str:
    """Return the effective replacement string for a given voice."""
    if isinstance(entry, str):
        return normalize_inline_ipa(entry)
    if not isinstance(entry, dict):
        return ""
    voice_overrides = entry.get("voice_overrides") or {}
    if voice in voice_overrides and voice_overrides[voice]:
        return normalize_inline_ipa(str(voice_overrides[voice]))
    return normalize_inline_ipa(str(entry.get("replacement") or ""))


def _possessive_ipa_suffix(ipa: str) -> str:
    """Choose the American English possessive suffix (/s/, /z/, or /ɪz/) for IPA."""
    cleaned = ipa.rstrip("ˈˌːˑ ")
    if not cleaned:
        return "z"
    last = cleaned[-1]
    if last in SIBILANT_ENDINGS:
        return "ɪz"
    if last in VOICELESS_ENDINGS:
        return "s"
    return "z"


def apply_possessive(replacement: str, suffix: str) -> str:
    """Fold a possessive suffix ('s / ’s) cleanly into a replacement string."""
    if not suffix:
        return replacement
    m = INLINE_IPA_RE.match(replacement.strip())
    if m:
        label, ipa = m.group(1), m.group(2)
        if label.endswith(("’s", "'s")):
            return replacement
        ending = _possessive_ipa_suffix(ipa)
        return f"[{label}{suffix}](/{ipa}{ending}/)"
    if replacement.endswith(("’s", "'s")):
        return replacement
    return f"{replacement}{suffix}"


def _build_word_pattern(keys: list[str]) -> re.Pattern[str] | None:
    """Build a single-pass regex matching whole words (with optional 's / ’s)."""
    if not keys:
        return None
    # Sort longest-first so explicit possessives (e.g. "LORD’s") win over "LORD"
    ordered = sorted(keys, key=len, reverse=True)
    escaped = "|".join(re.escape(k) for k in ordered)
    return re.compile(
        rf"(?<![A-Za-z0-9_-])({escaped})([’'][sS])?(?![A-Za-z0-9_-])"
    )


class PronunciationResolver:
    """Applies global and per-verse pronunciation overrides for a specific voice."""

    def __init__(
        self,
        pronunciations_data: dict[str, Any],
        verse_overrides_data: dict[str, Any],
    ) -> None:
        self.global_entries: dict[str, Any] = pronunciations_data.get("entries", {})
        self.verse_entries: dict[str, dict[str, Any]] = verse_overrides_data.get(
            "verses", {}
        )
        self._global_cache: dict[str, tuple[dict[str, str], re.Pattern[str] | None]] = {}

    @classmethod
    def from_files(
        cls,
        pronunciations_path: Path,
        verse_overrides_path: Path,
    ) -> "PronunciationResolver":
        """Load resolver from config JSON files."""
        prons = (
            json.loads(pronunciations_path.read_text(encoding="utf-8"))
            if pronunciations_path.exists()
            else {"entries": {}}
        )
        verses = (
            json.loads(verse_overrides_path.read_text(encoding="utf-8"))
            if verse_overrides_path.exists()
            else {"verses": {}}
        )
        return cls(prons, verses)

    def _get_global_map(
        self, voice: str
    ) -> tuple[dict[str, str], re.Pattern[str] | None]:
        if voice not in self._global_cache:
            active: dict[str, str] = {}
            for word, entry in self.global_entries.items():
                repl = resolve_entry_replacement(entry, voice).strip()
                if repl:
                    active[word] = repl
            self._global_cache[voice] = (active, _build_word_pattern(list(active.keys())))
        return self._global_cache[voice]

    def active_global_for_text(self, text: str, voice: str) -> dict[str, str]:
        """Return only the global overrides that actually appear in text (for hashing)."""
        global_map, pattern = self._get_global_map(voice)
        if pattern is None:
            return {}
        used: dict[str, str] = {}
        for m in pattern.finditer(text):
            key = m.group(1)
            used[key] = global_map[key]
        return used

    def apply(self, text: str, voice: str, ref: str | None = None) -> str:
        """Apply global + per-verse overrides to text for the given voice."""
        global_map, global_pattern = self._get_global_map(voice)
        verse_raw = self.verse_entries.get(ref, {}) if ref else {}

        verse_map: dict[str, str] = {}
        for word, entry in verse_raw.items():
            repl = resolve_entry_replacement(entry, voice).strip()
            if repl:
                verse_map[word] = repl

        if not verse_map:
            active_map = global_map
            pattern = global_pattern
        else:
            active_map = dict(global_map)
            active_map.update(verse_map)
            pattern = _build_word_pattern(list(active_map.keys()))

        if pattern is None:
            return text

        def _replace(match: re.Match[str]) -> str:
            base = match.group(1)
            poss = match.group(2) or ""
            repl = active_map[base]
            return apply_possessive(repl, poss) if poss else repl

        return pattern.sub(_replace, text)
