"""Local FastAPI pronunciation QA server for BSB Audio (Stage 3)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import asyncio
import io
import json
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any

import mlx.core as mx
import numpy as np
import soundfile as sf
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from misaki import en as misaki_en, espeak as misaki_espeak
from mlx_audio.tts.utils import load_model
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from books import CANONICAL_BOOKS  # noqa: E402
from pronunciation_resolver import PronunciationResolver  # noqa: E402

SETTINGS_PATH = ROOT_DIR / "config" / "settings.json"
PARSED_PATH = ROOT_DIR / "data" / "bsb_parsed.json"
AUDIT_PATH = ROOT_DIR / "data" / "pronunciation_audit.json"
PRONUNCIATIONS_PATH = ROOT_DIR / "config" / "pronunciations.json"
VERSE_OVERRIDES_PATH = ROOT_DIR / "config" / "verse_overrides.json"
STATIC_DIR = Path(__file__).resolve().parent / "static"

HOMOGRAPH_PRESETS: dict[str, list[dict[str, str]]] = {
    "bow": [
        {"label": "bow: bend down", "ipa": "bˈW", "replacement": "[bow](/bˈW/)"},
        {"label": "bow: weapon / arc", "ipa": "bˈO", "replacement": "[bow](/bˈO/)"},
    ],
    "lead": [
        {"label": "lead: guide", "ipa": "lˈid", "replacement": "[lead](/lˈid/)"},
        {"label": "lead: metal", "ipa": "lˈɛd", "replacement": "[lead](/lˈɛd/)"},
    ],
    "wind": [
        {"label": "wind: moving air", "ipa": "wˈɪnd", "replacement": "[wind](/wˈɪnd/)"},
        {"label": "wind: turn / twist", "ipa": "wˈInd", "replacement": "[wind](/wˈInd/)"},
    ],
    "tear": [
        {"label": "tear: rip", "ipa": "tˈɛɹ", "replacement": "[tear](/tˈɛɹ/)"},
        {"label": "tear: crying drop", "ipa": "tˈɪɹ", "replacement": "[tear](/tˈɪɹ/)"},
    ],
    "live": [
        {"label": "live: dwell / exist (verb)", "ipa": "lˈɪv", "replacement": "[live](/lˈɪv/)"},
        {"label": "live: alive (adj)", "ipa": "lˈIv", "replacement": "[live](/lˈIv/)"},
    ],
    "read": [
        {"label": "read: present", "ipa": "ɹˈid", "replacement": "[read](/ɹˈid/)"},
        {"label": "read: past", "ipa": "ɹˈɛd", "replacement": "[read](/ɹˈɛd/)"},
    ],
    "sow": [
        {"label": "sow: plant seed", "ipa": "sˈO", "replacement": "[sow](/sˈO/)"},
        {"label": "sow: female pig", "ipa": "sˈW", "replacement": "[sow](/sˈW/)"},
    ],
    "dove": [
        {"label": "dove: bird", "ipa": "dˈʌv", "replacement": "[dove](/dˈʌv/)"},
        {"label": "dove: plunged", "ipa": "dˈOv", "replacement": "[dove](/dˈOv/)"},
    ],
    "wound": [
        {"label": "wound: injury", "ipa": "wˈund", "replacement": "[wound](/wˈund/)"},
        {"label": "wound: wrapped", "ipa": "wˈWnd", "replacement": "[wound](/wˈWnd/)"},
    ],
    "close": [
        {"label": "close: near", "ipa": "klˈOs", "replacement": "[close](/klˈOs/)"},
        {"label": "close: shut", "ipa": "klˈOz", "replacement": "[close](/klˈOz/)"},
    ],
    "desert": [
        {"label": "desert: wilderness", "ipa": "dˈɛzəɹt", "replacement": "[desert](/dˈɛzəɹt/)"},
        {"label": "desert: abandon", "ipa": "dəzˈɜɹt", "replacement": "[desert](/dəzˈɜɹt/)"},
    ],
    "minute": [
        {"label": "minute: 60 seconds", "ipa": "mˈɪnət", "replacement": "[minute](/mˈɪnət/)"},
        {"label": "minute: tiny", "ipa": "mInˈut", "replacement": "[minute](/mInˈut/)"},
    ],
    "row": [
        {"label": "row: line / oar", "ipa": "ɹˈO", "replacement": "[row](/ɹˈO/)"},
        {"label": "row: quarrel", "ipa": "ɹˈW", "replacement": "[row](/ɹˈW/)"},
    ],
    "content": [
        {"label": "content: satisfied", "ipa": "kəntˈɛnt", "replacement": "[content](/kəntˈɛnt/)"},
        {"label": "content: substance", "ipa": "kˈɑntɛnt", "replacement": "[content](/kˈɑntɛnt/)"},
    ],
}


class AppState:
    """Holds in-memory Kokoro pipeline and cached JSON datasets."""

    def __init__(self) -> None:
        self.settings: dict[str, Any] = json.loads(
            SETTINGS_PATH.read_text(encoding="utf-8")
        )
        self.audit: dict[str, Any] = json.loads(
            AUDIT_PATH.read_text(encoding="utf-8")
        )
        self.pronunciations: dict[str, Any] = json.loads(
            PRONUNCIATIONS_PATH.read_text(encoding="utf-8")
        )
        self.verse_overrides: dict[str, Any] = json.loads(
            VERSE_OVERRIDES_PATH.read_text(encoding="utf-8")
        )
        self.model = None
        self.pipeline = None
        self._parsed: dict[str, Any] | None = None
        self._g2p = None

        # Index audit records by word for fast lookup
        self.audit_by_word: dict[str, dict[str, Any]] = {}
        for item in self.audit["deity_terms"]:
            self.audit_by_word[item["word"]] = {**item, "category": "deity_or_allcaps"}
        for item in self.audit["proper_nouns"]:
            self.audit_by_word.setdefault(
                item["word"], {**item, "category": "proper_noun"}
            )
        for item in self.audit.get("foreign_or_questionable", []):
            self.audit_by_word.setdefault(
                item["word"], {**item, "category": "foreign_or_questionable"}
            )

    def get_parsed(self) -> dict[str, Any]:
        if self._parsed is None:
            self._parsed = json.loads(PARSED_PATH.read_text(encoding="utf-8"))
        return self._parsed

    def analyze_custom_word(self, word: str) -> dict[str, Any]:
        """Compute count, books, samples, default_phonemes, and espeak_fallback for any word."""
        if self._g2p is None:
            fb = misaki_espeak.EspeakFallback(british=False)
            self._g2p = misaki_en.G2P(trf=False, british=False, fallback=fb, unk="")
        ps, toks = self._g2p(word)
        default_ps = ps.replace("ɾ", "T").strip()
        is_fb = any(t.rating == 2 for t in toks)

        pat = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(word)}(?:[’'][sS])?(?![A-Za-z0-9_-])")
        count = 0
        books: list[str] = []
        samples: list[dict[str, Any]] = []
        for b in self.get_parsed()["books"]:
            b_code = b["book_code"]
            for c in b["chapters"]:
                c_num = c["chapter"]
                for it in c["items"]:
                    if it["type"] == "chapter_intro":
                        continue
                    hits = pat.findall(it["text"])
                    if hits:
                        count += len(hits)
                        if b_code not in books:
                            books.append(b_code)
                        if len(samples) < 3:
                            v = it["verse"]
                            ref = f"{b_code} {c_num}:{v}" if v is not None else f"{b_code} {c_num}"
                            samples.append(
                                {
                                    "ref": ref,
                                    "book_code": b_code,
                                    "book_name": b["book_name"],
                                    "chapter": c_num,
                                    "verse": v,
                                    "text": it["text"],
                                }
                            )
        return {
            "word": word,
            "count": count,
            "books": books,
            "samples": samples,
            "espeak_fallback": is_fb,
            "phonemes": default_ps,
            "category": "custom",
        }

    def ensure_model(self) -> Any:
        """Lazily load Kokoro into Metal memory once and reuse it."""
        if self.pipeline is None:
            print(f"Loading Kokoro model {self.settings['model_id']}...")
            self.model = load_model(self.settings["model_id"])
            self.pipeline = self.model._get_pipeline(self.settings["lang_code"])
            # Pre-warm configured voices
            for v in self.settings["voices"]:
                self.pipeline.load_voice(v)
        return self.pipeline

    def available_male_voices(self) -> list[str]:
        """Return available American male voice IDs (am_*)."""
        preferred = [
            "am_fenrir",
            "am_michael",
            "am_adam",
            "am_onyx",
            "am_eric",
            "am_liam",
            "am_echo",
            "am_puck",
            "am_santa",
        ]
        if self.pipeline is not None and self.pipeline.model_path is not None:
            voices_dir = Path(self.pipeline.model_path) / "voices"
            if voices_dir.is_dir():
                found = {p.stem for p in voices_dir.glob("am_*.safetensors")}
                if found:
                    ordered = [v for v in preferred if v in found]
                    ordered.extend(sorted(found - set(ordered)))
                    return ordered
        return preferred

    def is_supported_voice(self, voice: str) -> bool:
        """Return True if voice is an American English Kokoro voice."""
        return voice in set(self.settings["voices"]) or voice.startswith(("am_", "af_"))

    def save_pronunciations(self, updated_words: list[str] | None = None) -> None:
        """Persist pronunciations cleanly without clobbering externally added keys."""
        if updated_words and PRONUNCIATIONS_PATH.exists():
            on_disk = json.loads(PRONUNCIATIONS_PATH.read_text(encoding="utf-8"))
            disk_entries = on_disk.setdefault("entries", {})
            for w in updated_words:
                if w in self.pronunciations["entries"]:
                    disk_entries[w] = self.pronunciations["entries"][w]
            for w, val in disk_entries.items():
                if w not in self.pronunciations["entries"]:
                    self.pronunciations["entries"][w] = val
            payload = on_disk
        else:
            payload = self.pronunciations
        PRONUNCIATIONS_PATH.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def save_verse_overrides(self) -> None:
        VERSE_OVERRIDES_PATH.write_text(
            json.dumps(self.verse_overrides, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


STATE = AppState()
# MLX requires model load and inference calls to run on the same thread.
TTS_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kokoro-mlx")
OUTPUT_DIR = ROOT_DIR / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="BSB Pronunciation Review Studio")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")


class SavePronunciationReq(BaseModel):
    word: str
    replacement: str = ""
    target_voice: str = "both"  # "both" | "am_fenrir" | "af_bella"
    status: str = "edited"  # "pending" | "approved" | "edited"


class ResetPronunciationReq(BaseModel):
    word: str
    target_voice: str = "both"


class AddWordReq(BaseModel):
    word: str


class SaveVerseOverrideReq(BaseModel):
    ref: str
    word: str
    replacement: str = ""
    target_voice: str = "both"
    status: str = "approved"
    note: str = ""


class PreviewTTSReq(BaseModel):
    text: str
    voice: str
    speed: float | None = None
    word: str | None = None
    override_text: str | None = None
    ref: str | None = None
    apply_dictionaries: bool = True


@app.on_event("startup")
async def _startup() -> None:
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(TTS_EXECUTOR, STATE.ensure_model)


@app.on_event("shutdown")
def _shutdown() -> None:
    TTS_EXECUTOR.shutdown(wait=False)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/sync")
def sync_tester() -> FileResponse:
    return FileResponse(STATIC_DIR / "sync_tester.html")


@app.get("/api/rendered_chapters")
def list_rendered_chapters() -> dict[str, Any]:
    rows: list[tuple[tuple[str, int, int, int], dict[str, Any]]] = []
    for tim_path in sorted(OUTPUT_DIR.rglob("*.timings.json")):
        rel_tim = tim_path.relative_to(OUTPUT_DIR)
        stem = tim_path.name[: -len(".timings.json")]
        audio_path = next(
            (
                cand
                for ext in (".opus", ".mp3", ".m4a", ".wav")
                if (cand := tim_path.with_name(f"{stem}{ext}")).exists()
            ),
            None,
        )
        if audio_path is None:
            continue
        rel_aud = audio_path.relative_to(OUTPUT_DIR)
        try:
            meta = json.loads(tim_path.read_text(encoding="utf-8"))
            voice = str(meta.get("voice", ""))
            book_num = int(meta.get("book_num", 999))
            chapter = int(meta.get("chapter", 999))
            mastering = meta.get("mastering") or {}
            bit_rate = int(mastering.get("bit_rate") or 0)
            target_br = mastering.get("target_bitrate")
            if not target_br and bit_rate:
                if 14000 <= bit_rate <= 19000:
                    target_br = "16k"
                elif 21000 <= bit_rate <= 27000:
                    target_br = "24k"
                else:
                    target_br = f"{round(bit_rate / 1000)}k"
            ext = audio_path.suffix.lstrip(".")
            fmt_tag = f"{ext} {target_br}".strip() if target_br else ext
            label = f"{voice} · {meta.get('book_name', stem)} {chapter} ({fmt_tag})"
        except Exception:
            voice, book_num, chapter, bit_rate = "", 999, 999, 0
            label = str(rel_aud)
        rows.append(
            (
                (voice, book_num, chapter, bit_rate),
                {
                    "label": label,
                    "audio_url": f"/output/{rel_aud.as_posix()}",
                    "timings_url": f"/output/{rel_tim.as_posix()}",
                },
            )
        )
    rows.sort(key=lambda r: r[0])
    return {"chapters": [r[1] for r in rows]}


@app.get("/api/meta")
def get_meta() -> dict[str, Any]:
    books = [{"code": b.code, "name": b.name} for b in CANONICAL_BOOKS]
    return {
        "voices": STATE.settings["voices"],
        "primary_voice": STATE.settings["primary_voice"],
        "female_voice": "af_bella",
        "male_voices": STATE.available_male_voices(),
        "speed": STATE.settings["speed"],
        "books": books,
        "homograph_presets": HOMOGRAPH_PRESETS,
    }


@app.get("/api/words")
def list_words() -> dict[str, Any]:
    entries = STATE.pronunciations["entries"]
    items: list[dict[str, Any]] = []
    for word, cfg in entries.items():
        audit_info = STATE.audit_by_word.get(word)
        if audit_info is None:
            audit_info = STATE.analyze_custom_word(word)
            STATE.audit_by_word[word] = audit_info
        items.append(
            {
                "word": word,
                "count": cfg.get("count", audit_info.get("count", 0)),
                "category": cfg.get("category", audit_info.get("category", "proper_noun")),
                "espeak_fallback": cfg.get(
                    "espeak_fallback", audit_info.get("espeak_fallback", False)
                ),
                "default_phonemes": cfg.get(
                    "default_phonemes", audit_info.get("phonemes", "")
                ),
                "replacement": cfg.get("replacement", ""),
                "voice_overrides": cfg.get("voice_overrides", {}),
                "status": cfg.get("status", "pending"),
                "books": audit_info.get("books", []),
                "samples": audit_info.get("samples", []),
            }
        )
    return {"words": items}


@app.post("/api/words/add")
def add_word(req: AddWordReq) -> dict[str, Any]:
    word = req.word.strip()
    if not word:
        raise HTTPException(status_code=400, detail="Word cannot be empty")
    entries = STATE.pronunciations["entries"]
    if word not in entries:
        info = STATE.analyze_custom_word(word)
        STATE.audit_by_word[word] = info
        entries[word] = {
            "replacement": "",
            "voice_overrides": {},
            "status": "pending",
            "category": "custom",
            "count": info["count"],
            "espeak_fallback": info["espeak_fallback"],
            "default_phonemes": info["phonemes"],
        }
        STATE.save_pronunciations([word])
    else:
        info = STATE.audit_by_word.get(word) or STATE.analyze_custom_word(word)
        STATE.audit_by_word[word] = info

    cfg = entries[word]
    return {
        "ok": True,
        "item": {
            "word": word,
            "count": cfg.get("count", info.get("count", 0)),
            "category": cfg.get("category", "custom"),
            "espeak_fallback": cfg.get("espeak_fallback", info.get("espeak_fallback", False)),
            "default_phonemes": cfg.get("default_phonemes", info.get("phonemes", "")),
            "replacement": cfg.get("replacement", ""),
            "voice_overrides": cfg.get("voice_overrides", {}),
            "status": cfg.get("status", "pending"),
            "books": info.get("books", []),
            "samples": info.get("samples", []),
        },
    }


@app.post("/api/words/save")
def save_word(req: SavePronunciationReq) -> dict[str, Any]:
    entries = STATE.pronunciations["entries"]
    if req.word not in entries:
        raise HTTPException(status_code=404, detail=f"Unknown word: {req.word}")
    entry = entries[req.word]
    if req.target_voice == "both":
        entry["replacement"] = req.replacement.strip()
    elif STATE.is_supported_voice(req.target_voice):
        vo = entry.setdefault("voice_overrides", {})
        val = req.replacement.strip()
        if val:
            vo[req.target_voice] = val
        else:
            vo.pop(req.target_voice, None)
    else:
        raise HTTPException(status_code=400, detail=f"Invalid voice: {req.target_voice}")

    entry["status"] = req.status
    STATE.save_pronunciations([req.word])
    return {"ok": True, "entry": entry}


@app.post("/api/words/reset")
def reset_word(req: ResetPronunciationReq) -> dict[str, Any]:
    entries = STATE.pronunciations["entries"]
    if req.word not in entries:
        raise HTTPException(status_code=404, detail=f"Unknown word: {req.word}")
    entry = entries[req.word]
    if req.target_voice == "both":
        entry["replacement"] = ""
        entry["voice_overrides"] = {}
        entry["status"] = "pending"
    elif STATE.is_supported_voice(req.target_voice):
        entry.setdefault("voice_overrides", {}).pop(req.target_voice, None)
        if not entry.get("replacement") and not entry.get("voice_overrides"):
            entry["status"] = "pending"
    STATE.save_pronunciations([req.word])
    return {"ok": True, "entry": entry}


@app.get("/api/homographs")
def list_homographs() -> dict[str, Any]:
    verses = STATE.verse_overrides.get("verses", {})
    rows: list[dict[str, Any]] = []
    for h in STATE.audit["homographs"]:
        ref = h["ref"]
        word = h["matched_word"]
        v_map = verses.get(ref, {})
        override = v_map.get(word) or v_map.get(h["lemma"]) or {}
        rows.append(
            {
                **h,
                "override": override,
                "status": override.get("status", "pending") if override else "pending",
            }
        )
    return {"homographs": rows}


@app.post("/api/homographs/save")
def save_homograph(req: SaveVerseOverrideReq) -> dict[str, Any]:
    verses = STATE.verse_overrides.setdefault("verses", {})
    v_entry = verses.setdefault(req.ref, {})
    cur = v_entry.setdefault(
        req.word,
        {"replacement": "", "voice_overrides": {}, "status": "pending", "note": ""},
    )

    val = req.replacement.strip()
    if req.target_voice == "both":
        cur["replacement"] = val
    elif STATE.is_supported_voice(req.target_voice):
        vo = cur.setdefault("voice_overrides", {})
        if val:
            vo[req.target_voice] = val
        else:
            vo.pop(req.target_voice, None)
    else:
        raise HTTPException(status_code=400, detail=f"Invalid voice: {req.target_voice}")

    if req.note:
        cur["note"] = req.note
    cur["status"] = req.status

    # Remove empty override records cleanly
    if not cur.get("replacement") and not cur.get("voice_overrides"):
        v_entry.pop(req.word, None)
        if not v_entry:
            verses.pop(req.ref, None)

    STATE.save_verse_overrides()
    return {"ok": True, "override": v_entry.get(req.word)}


def _synthesize_sync(req: PreviewTTSReq) -> tuple[bytes, dict[str, str]]:
    pipeline = STATE.ensure_model()
    speed = float(req.speed or STATE.settings["speed"])

    # Build temporary resolver reflecting any unsaved preview override from UI
    prons_copy = json.loads(json.dumps(STATE.pronunciations))
    verses_copy = json.loads(json.dumps(STATE.verse_overrides))

    if req.word and req.override_text is not None:
        ov = req.override_text.strip()
        if req.ref:
            verses_copy.setdefault("verses", {}).setdefault(req.ref, {})[req.word] = {
                "replacement": ov,
                "voice_overrides": {},
            }
        else:
            prons_copy.setdefault("entries", {}).setdefault(req.word, {})[
                "replacement"
            ] = ov
            prons_copy["entries"][req.word]["voice_overrides"] = {}

    text = req.text
    if req.apply_dictionaries:
        resolver = PronunciationResolver(prons_copy, verses_copy)
        text = resolver.apply(text, voice=req.voice, ref=req.ref)

    audio_parts: list[np.ndarray] = []
    actual_phonemes: list[str] = []
    for res in pipeline(text, voice=req.voice, speed=speed):
        if res.phonemes:
            actual_phonemes.append(res.phonemes)
        if res.audio is not None:
            audio_parts.append(np.array(res.audio[0], dtype=np.float32))
    mx.clear_cache()

    wav = (
        np.concatenate(audio_parts)
        if audio_parts
        else np.zeros(int(24000 * 0.2), dtype=np.float32)
    )
    buf = io.BytesIO()
    sf.write(buf, wav, int(STATE.settings["sample_rate"]), format="WAV")
    headers = {
        "X-Resolved-Text": urllib.parse.quote(text[:300]),
        "X-Phonemes": urllib.parse.quote(" ".join(actual_phonemes)[:300]),
    }
    return buf.getvalue(), headers


@app.post("/api/tts")
async def synthesize_preview(req: PreviewTTSReq) -> Response:
    if not STATE.is_supported_voice(req.voice):
        raise HTTPException(status_code=400, detail=f"Unsupported voice: {req.voice}")
    loop = asyncio.get_running_loop()
    wav_bytes, headers = await loop.run_in_executor(TTS_EXECUTOR, _synthesize_sync, req)
    return Response(content=wav_bytes, media_type="audio/wav", headers=headers)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
