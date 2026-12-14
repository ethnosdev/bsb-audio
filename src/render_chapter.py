"""Render BSB chapters to 24 kHz WAV with exact per-verse JSON timestamps."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import mlx.core as mx
import numpy as np
import soundfile as sf
from mlx_audio.tts.utils import load_model

# Ensure src/ modules resolve when invoked from repo root
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from books import BOOKS_BY_CODE  # noqa: E402
from chunking import SpeechChunk, build_chapter_chunks  # noqa: E402
from master_audio import master_wav_to_audio  # noqa: E402
from pronunciation_resolver import PronunciationResolver  # noqa: E402

ROOT_DIR = SRC_DIR.parent
DEFAULT_SETTINGS_PATH = ROOT_DIR / "config" / "settings.json"

GOLDEN_CHAPTERS = [
    ("GEN", 1),
    ("1CH", 1),
    ("PSA", 3),
    ("PSA", 23),
    ("ROM", 8),
]

PILOT_BOOKS = ["RUT", "PHM"]


def _map_tokens_to_verses(
    chunk: SpeechChunk,
    tokens: list[Any],
    chunk_offset_sec: float,
    chunk_dur_sec: float,
    verse_bounds: dict[int, list[float]],
) -> None:
    """Attribute each MToken's [start_ts, end_ts] to its owning verse in chunk."""
    if not chunk.verse_spans:
        return

    disp = chunk.display_text
    cursor = 0
    last_ts = 0.0

    for tok in tokens:
        t_text = tok.text or ""
        t_ws = tok.whitespace or ""

        # Locate tok.text in disp starting near cursor
        idx = disp.find(t_text, cursor) if t_text else cursor
        if idx == -1:
            idx = cursor
        tok_mid = idx + len(t_text) * 0.5
        cursor = idx + len(t_text) + len(t_ws)

        # Find owning VerseSpan
        owner_verse = chunk.verse_spans[-1].verse
        for sp in chunk.verse_spans:
            if sp.char_start <= tok_mid <= sp.char_end:
                owner_verse = sp.verse
                break
            if tok_mid < sp.char_start:
                owner_verse = sp.verse
                break

        s_ts = tok.start_ts
        e_ts = tok.end_ts
        if s_ts is None:
            s_ts = last_ts
        if e_ts is None:
            e_ts = s_ts
        s_ts = max(0.0, min(float(s_ts), chunk_dur_sec))
        e_ts = max(s_ts, min(float(e_ts), chunk_dur_sec))
        last_ts = e_ts

        abs_s = chunk_offset_sec + s_ts
        abs_e = chunk_offset_sec + e_ts
        if owner_verse not in verse_bounds:
            verse_bounds[owner_verse] = [abs_s, abs_e]
        else:
            verse_bounds[owner_verse][0] = min(verse_bounds[owner_verse][0], abs_s)
            verse_bounds[owner_verse][1] = max(verse_bounds[owner_verse][1], abs_e)


def render_chapter(
    pipeline: Any,
    book_data: dict[str, Any],
    chapter_data: dict[str, Any],
    resolver: PronunciationResolver,
    settings: dict[str, Any],
    voice: str,
    out_wav_path: Path,
    out_timings_path: Path,
) -> dict[str, Any]:
    """Render a single chapter to 24 kHz WAV and write its .timings.json file."""
    sample_rate = int(settings.get("sample_rate", 24000))
    speed = float(settings.get("speed", 0.95))
    max_phonemes = int(settings.get("max_phonemes_per_chunk", 480))
    pauses = settings.get("pauses", {})

    b_code = book_data["book_code"]
    chap_num = int(chapter_data["chapter"])

    # 1. Transform each item's text with global + per-verse pronunciation rules
    transformed_items: list[dict[str, Any]] = []
    for it in chapter_data["items"]:
        copy = dict(it)
        if it["type"] in ("verse", "superscription", "postscript") and it["verse"] is not None:
            ref = f"{b_code} {chap_num}:{it['verse']}"
        else:
            ref = None
        copy["text"] = resolver.apply(it["text"], voice=voice, ref=ref)
        transformed_items.append(copy)

    def phoneme_len(s: str) -> int:
        ps, _ = pipeline.g2p(s)
        return len(ps)

    # 2. Merge consecutive mid-sentence verses into natural full-sentence chunks
    chunks = build_chapter_chunks(transformed_items, phoneme_len_fn=phoneme_len)
    # Re-ensure max_phonemes respected (build_chapter_chunks uses 480 by default)
    _ = max_phonemes

    audio_segments: list[np.ndarray] = []
    total_samples = 0

    intro_bounds: list[float] | None = None
    postscript_bounds: list[float] | None = None
    verse_bounds: dict[int, list[float]] = {}

    for chunk in chunks:
        chunk_results = list(pipeline(chunk.text, voice=voice, speed=speed))
        if not chunk_results:
            continue

        for res in chunk_results:
            if res.audio is None:
                continue
            wav = np.array(res.audio[0], dtype=np.float32)
            res_samples = len(wav)
            if res_samples == 0:
                continue

            res_offset_sec = total_samples / sample_rate
            res_dur_sec = res_samples / sample_rate

            if chunk.chunk_type == "chapter_intro":
                if res.tokens:
                    s_ts = next((t.start_ts for t in res.tokens if t.start_ts is not None), 0.0)
                    e_ts = next(
                        (t.end_ts for t in reversed(res.tokens) if t.end_ts is not None),
                        res_dur_sec,
                    )
                else:
                    s_ts, e_ts = 0.0, res_dur_sec
                bounds = [res_offset_sec + float(s_ts), res_offset_sec + float(e_ts)]
                if intro_bounds is None:
                    intro_bounds = bounds
                else:
                    intro_bounds[1] = max(intro_bounds[1], bounds[1])
            elif chunk.chunk_type == "postscript":
                bounds = [res_offset_sec, res_offset_sec + res_dur_sec]
                if postscript_bounds is None:
                    postscript_bounds = bounds
                else:
                    postscript_bounds[1] = max(postscript_bounds[1], bounds[1])
            elif res.tokens:
                _map_tokens_to_verses(
                    chunk, res.tokens, res_offset_sec, res_dur_sec, verse_bounds
                )
            elif chunk.verse_spans:
                v = chunk.verse_spans[0].verse
                verse_bounds.setdefault(v, [res_offset_sec, res_offset_sec + res_dur_sec])

            audio_segments.append(wav)
            total_samples += res_samples

        pause_sec = float(pauses.get(chunk.pause_after, 0.0))
        if pause_sec > 0:
            silence_samples = int(round(sample_rate * pause_sec))
            if silence_samples > 0:
                audio_segments.append(np.zeros(silence_samples, dtype=np.float32))
                total_samples += silence_samples

        mx.clear_cache()

    full_audio = (
        np.concatenate(audio_segments)
        if audio_segments
        else np.zeros(0, dtype=np.float32)
    )
    total_duration = round(len(full_audio) / sample_rate, 3)

    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav_path, full_audio, sample_rate)

    # 3. Assemble clean, monotonically non-decreasing timings JSON
    timings_items: list[dict[str, Any]] = []
    prev_end = 0.0
    for it in chapter_data["items"]:
        itype = it["type"]
        v = it["verse"]
        if itype == "chapter_intro":
            raw_b = intro_bounds or [0.0, 0.0]
        elif itype == "postscript":
            raw_b = postscript_bounds or [prev_end, total_duration]
        elif v is not None and v in verse_bounds:
            raw_b = verse_bounds[v]
        else:
            raw_b = [prev_end, prev_end]

        s = round(max(prev_end, raw_b[0]), 3)
        e = round(max(s, min(raw_b[1], total_duration)), 3)
        prev_end = e
        timings_items.append(
            {
                "type": itype,
                "verse": v,
                "start": s,
                "end": e,
                "text": it["text"],
            }
        )

    timings_payload = {
        "book_num": book_data["book_num"],
        "book_code": b_code,
        "book_name": book_data["book_name"],
        "chapter": chap_num,
        "voice": voice,
        "speed": speed,
        "sample_rate": sample_rate,
        "duration": total_duration,
        "items": timings_items,
    }
    out_timings_path.parent.mkdir(parents=True, exist_ok=True)
    out_timings_path.write_text(
        json.dumps(timings_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return timings_payload


def render_chapter_mastered(
    pipeline: Any,
    book_data: dict[str, Any],
    chapter_data: dict[str, Any],
    resolver: PronunciationResolver,
    settings: dict[str, Any],
    voice: str,
    out_audio_path: Path,
    out_timings_path: Path,
    keep_wav: bool = False,
) -> dict[str, Any]:
    """Render chapter to WAV, normalize & encode to mono Opus/MP3 with metadata tags."""
    wav_path = (
        out_audio_path.with_suffix(".tmp.wav")
        if not keep_wav
        else out_audio_path.with_suffix(".wav")
    )
    timings = render_chapter(
        pipeline=pipeline,
        book_data=book_data,
        chapter_data=chapter_data,
        resolver=resolver,
        settings=settings,
        voice=voice,
        out_wav_path=wav_path,
        out_timings_path=out_timings_path,
    )
    audio_cfg = settings.get("audio", {})
    fmt = out_audio_path.suffix.lstrip(".").lower() or str(audio_cfg.get("format", "opus"))
    master_info = master_wav_to_audio(
        wav_path=wav_path,
        out_path=out_audio_path,
        book_name=book_data["book_name"],
        chapter=int(chapter_data["chapter"]),
        voice=voice,
        audio_format=fmt,
        sample_rate=int(settings.get("sample_rate", 24000)),
        bitrate=str(audio_cfg.get("bitrate", "16k")),
        target_lufs=float(audio_cfg.get("target_lufs", -16.0)),
    )
    if not keep_wav and wav_path.exists():
        wav_path.unlink()

    timings["audio_file"] = out_audio_path.name
    timings["audio_format"] = fmt
    timings["audio_duration"] = round(master_info["audio_duration"], 3)
    if fmt == "mp3":
        timings["mp3_duration"] = timings["audio_duration"]
    timings["mastering"] = {
        "format": fmt,
        "target_bitrate": str(audio_cfg.get("bitrate", "16k")),
        "target_lufs": float(audio_cfg.get("target_lufs", -16.0)),
        "input_lufs": master_info["input_lufs"],
        "predicted_output_lufs": master_info["predicted_output_lufs"],
        "bit_rate": master_info["bit_rate"],
        "channels": master_info["channels"],
        "sample_rate": master_info["sample_rate"],
    }
    out_timings_path.write_text(
        json.dumps(timings, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return timings


def main() -> None:
    """CLI entrypoint to render golden chapters, pilot books, or specific chapters."""
    parser = argparse.ArgumentParser(description="Render BSB chapters with Kokoro-82M.")
    parser.add_argument("--golden", action="store_true", help="Render the 5 golden test chapters.")
    parser.add_argument("--pilot", action="store_true", help="Render Stage 4 pilot (Ruth & Philemon).")
    parser.add_argument("--targets", type=str, help="Comma-separated BOOK:CH list, e.g. GEN:1,1CH:1,PSA:23,ROM:8.")
    parser.add_argument("--book", type=str, help="Book code, e.g. GEN, PSA, RUT, PHM.")
    parser.add_argument("--chapter", type=int, help="Optional chapter number (omit for full book).")
    parser.add_argument("--voice", type=str, help="Kokoro voice ID (defaults to settings primary_voice).")
    parser.add_argument("--out-dir", type=str, help="Optional output base directory.")
    parser.add_argument("--format", choices=["opus", "mp3", "wav"], default=None, help="Output format (default: settings audio.format).")
    parser.add_argument("--bitrate", type=str, default=None, help="Override settings audio.bitrate, e.g. 24k.")
    parser.add_argument("--keep-wav", action="store_true", help="Keep intermediate WAV alongside encoded file.")
    args = parser.parse_args()

    settings = json.loads(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8"))
    if args.bitrate:
        settings.setdefault("audio", {})["bitrate"] = args.bitrate
    voice = args.voice or settings["primary_voice"]
    dataset = json.loads((ROOT_DIR / settings["paths"]["parsed_data"]).read_text(encoding="utf-8"))
    resolver = PronunciationResolver.from_files(
        ROOT_DIR / settings["paths"]["pronunciations"],
        ROOT_DIR / settings["paths"]["verse_overrides"],
    )

    by_code = {b["book_code"]: b for b in dataset["books"]}

    targets: list[tuple[str, int]] = []
    if args.targets:
        for tok in args.targets.split(","):
            tok = tok.strip()
            if not tok:
                continue
            code_s, ch_s = tok.split(":")
            targets.append((code_s.strip().upper(), int(ch_s.strip())))
    elif args.golden:
        targets = list(GOLDEN_CHAPTERS)
    elif args.pilot:
        for code in PILOT_BOOKS:
            for c in by_code[code]["chapters"]:
                targets.append((code, int(c["chapter"])))
    elif args.book:
        code = args.book.upper()
        if args.chapter:
            targets = [(code, args.chapter)]
        else:
            targets = [(code, int(c["chapter"])) for c in by_code[code]["chapters"]]
    else:
        parser.error("Specify --targets, --golden, --pilot, or --book.")

    default_fmt = str(settings.get("audio", {}).get("format", "opus"))
    out_fmt = args.format or default_fmt

    print(f"Loading model {settings['model_id']} for voice={voice} ({len(targets)} chapters, format={out_fmt})...")
    model = load_model(settings["model_id"])
    pipeline = model._get_pipeline(settings["lang_code"])

    if args.out_dir:
        out_base = Path(args.out_dir)
    elif args.golden and not args.targets:
        out_base = ROOT_DIR / settings["paths"]["output_dir"] / "golden" / voice
    else:
        out_base = ROOT_DIR / settings["paths"]["output_dir"] / voice

    for code, chap_num in targets:
        book_data = by_code[code]
        book_meta = BOOKS_BY_CODE[code]
        chap_data = next(c for c in book_data["chapters"] if c["chapter"] == chap_num)
        stem = book_meta.chapter_filename_stem(chap_num)

        chapter_dir = out_base if (args.golden and not args.targets) else (out_base / book_meta.folder_name)
        timings_path = chapter_dir / f"{stem}.timings.json"

        if out_fmt == "wav":
            wav_path = chapter_dir / f"{stem}.wav"
            payload = render_chapter(
                pipeline=pipeline,
                book_data=book_data,
                chapter_data=chap_data,
                resolver=resolver,
                settings=settings,
                voice=voice,
                out_wav_path=wav_path,
                out_timings_path=timings_path,
            )
            print(
                f"Rendered {code} {chap_num}: {wav_path.name} "
                f"({payload['duration']:.2f}s, {len(payload['items'])} timed items)"
            )
        else:
            audio_path = chapter_dir / f"{stem}.{out_fmt}"
            payload = render_chapter_mastered(
                pipeline=pipeline,
                book_data=book_data,
                chapter_data=chap_data,
                resolver=resolver,
                settings=settings,
                voice=voice,
                out_audio_path=audio_path,
                out_timings_path=timings_path,
                keep_wav=args.keep_wav,
            )
            print(
                f"Mastered {code} {chap_num}: {audio_path.name} "
                f"(dur={payload['audio_duration']:.2f}s, pred_lufs={payload['mastering']['predicted_output_lufs']}, "
                f"{len(payload['items'])} timed items)"
            )


if __name__ == "__main__":
    main()
