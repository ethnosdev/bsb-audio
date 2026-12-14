"""Stage 5: Resumable, selective-rebuild batch BSB audio generator."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from books import BOOKS_BY_CODE  # noqa: E402
from pronunciation_resolver import PronunciationResolver, resolve_entry_replacement  # noqa: E402

ROOT_DIR = SRC_DIR.parent
DEFAULT_SETTINGS_PATH = ROOT_DIR / "config" / "settings.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_duration(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h{m:02d}m{s:02d}s"
    if m > 0:
        return f"{m}m{s:02d}s"
    return f"{s}s"


def parse_chapter_spec(spec: str) -> set[int]:
    """Parse chapter filter like '1-5' or '1,3,8-10' into a set of chapter ints."""
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            lo, hi = int(lo_s.strip()), int(hi_s.strip())
            if hi < lo:
                raise ValueError(f"Invalid chapter range: {part!r}")
            out.update(range(lo, hi + 1))
        else:
            out.add(int(part))
    return out


def compute_chapter_hash(
    book_code: str,
    chapter_data: dict[str, Any],
    resolver: PronunciationResolver,
    settings: dict[str, Any],
    voice: str,
) -> str:
    """Compute SHA-256 hash covering spoken text, render settings, and chapter-relevant overrides."""
    chap_num = int(chapter_data["chapter"])
    items_payload = [
        {"type": it["type"], "verse": it["verse"], "text": it["text"]}
        for it in chapter_data["items"]
    ]

    active_global: dict[str, str] = {}
    active_verses: dict[str, dict[str, str]] = {}
    for it in chapter_data["items"]:
        used = resolver.active_global_for_text(it["text"], voice=voice)
        active_global.update(used)
        if it["type"] in ("verse", "superscription", "postscript") and it["verse"] is not None:
            ref = f"{book_code} {chap_num}:{it['verse']}"
            v_raw = resolver.verse_entries.get(ref)
            if v_raw:
                resolved_v = {
                    w: repl
                    for w, e in v_raw.items()
                    if (repl := resolve_entry_replacement(e, voice).strip())
                }
                if resolved_v:
                    active_verses[ref] = dict(sorted(resolved_v.items()))

    hash_obj = {
        "schema_version": 1,
        "model_id": settings["model_id"],
        "lang_code": settings["lang_code"],
        "voice": voice,
        "speed": float(settings["speed"]),
        "sample_rate": int(settings["sample_rate"]),
        "max_phonemes_per_chunk": int(settings.get("max_phonemes_per_chunk", 480)),
        "skip_acrostic_headings": bool(settings.get("skip_acrostic_headings", True)),
        "pauses": settings.get("pauses", {}),
        "audio": settings.get("audio", {}),
        "book_code": book_code,
        "chapter": chap_num,
        "items": items_payload,
        "active_global": dict(sorted(active_global.items())),
        "active_verses": dict(sorted(active_verses.items())),
    }
    encoded = json.dumps(hash_obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_manifest(manifest_path: Path, voice: str, model_id: str) -> dict[str, Any]:
    """Load existing voice manifest or return a fresh manifest dictionary."""
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("chapters"), dict):
            return data
    return {
        "voice": voice,
        "model_id": model_id,
        "updated_at": _utc_now_iso(),
        "chapters": {},
    }


def save_manifest_atomic(manifest_path: Path, manifest: dict[str, Any]) -> None:
    """Atomically write manifest JSON after each completed chapter."""
    manifest["updated_at"] = _utc_now_iso()
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = manifest_path.with_suffix(".tmp.json")
    tmp_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    tmp_path.replace(manifest_path)


def build_chapter_plan(
    dataset: dict[str, Any],
    resolver: PronunciationResolver,
    settings: dict[str, Any],
    manifest: dict[str, Any],
    voice: str,
    book_codes: set[str] | None = None,
    chapter_filter: set[int] | None = None,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Build ordered chapter execution plan with skip/rebuild reasons."""
    audio_cfg = settings.get("audio", {})
    out_fmt = str(audio_cfg.get("format", "opus")).lower().lstrip(".")
    out_root = ROOT_DIR / settings["paths"]["output_dir"] / voice
    recorded = manifest.get("chapters", {})

    plan: list[dict[str, Any]] = []
    for book_data in dataset["books"]:
        code = book_data["book_code"]
        if book_codes is not None and code not in book_codes:
            continue
        book_meta = BOOKS_BY_CODE[code]
        for chap_data in book_data["chapters"]:
            chap_num = int(chap_data["chapter"])
            if chapter_filter is not None and chap_num not in chapter_filter:
                continue

            stem = book_meta.chapter_filename_stem(chap_num)
            chap_dir = out_root / book_meta.folder_name
            audio_path = chap_dir / f"{stem}.{out_fmt}"
            timings_path = chap_dir / f"{stem}.timings.json"

            cur_hash = compute_chapter_hash(code, chap_data, resolver, settings, voice)
            prev = recorded.get(stem)
            words = sum(len(it["text"].split()) for it in chap_data["items"])

            if force:
                action, reason = "build", "forced"
            elif prev is None:
                action, reason = "build", "not_in_manifest"
            elif prev.get("hash") != cur_hash:
                action, reason = "build", "hash_changed"
            elif not audio_path.exists() or audio_path.stat().st_size == 0:
                action, reason = "build", "missing_audio"
            elif not timings_path.exists() or timings_path.stat().st_size == 0:
                action, reason = "build", "missing_timings"
            else:
                action, reason = "skip", "up_to_date"

            plan.append(
                {
                    "stem": stem,
                    "book_code": code,
                    "book_data": book_data,
                    "book_meta": book_meta,
                    "chapter": chap_num,
                    "chapter_data": chap_data,
                    "audio_path": audio_path,
                    "timings_path": timings_path,
                    "hash": cur_hash,
                    "words": words,
                    "action": action,
                    "reason": reason,
                }
            )
    return plan


def main() -> None:
    """CLI entrypoint for resumable, selective-rebuild BSB audio build."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    parser = argparse.ArgumentParser(
        description="Build complete BSB audio edition with resumable per-chapter manifest."
    )
    parser.add_argument(
        "--voice",
        type=str,
        default=None,
        help="Kokoro voice ID (defaults to settings primary_voice).",
    )
    parser.add_argument(
        "--book",
        type=str,
        default=None,
        help="Optional book code or comma-separated codes, e.g. GEN or RUT,PHM.",
    )
    parser.add_argument(
        "--chapters",
        type=str,
        default=None,
        help="Optional chapter numbers/ranges, e.g. 1-5 or 1,3,23.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect build/skip plan without loading model or synthesizing audio.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-render matched chapters even if manifest hash matches.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional max number of dirty chapters to render in this run.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print per-chapter details during --dry-run.",
    )
    args = parser.parse_args()

    settings = json.loads(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8"))
    voice = args.voice or settings["primary_voice"]
    audio_cfg = settings.get("audio", {})
    out_fmt = str(audio_cfg.get("format", "opus"))
    bitrate = str(audio_cfg.get("bitrate", "16k"))

    dataset = json.loads((ROOT_DIR / settings["paths"]["parsed_data"]).read_text(encoding="utf-8"))
    resolver = PronunciationResolver.from_files(
        ROOT_DIR / settings["paths"]["pronunciations"],
        ROOT_DIR / settings["paths"]["verse_overrides"],
    )

    book_codes: set[str] | None = None
    if args.book:
        book_codes = {c.strip().upper() for c in args.book.split(",") if c.strip()}
        unknown = sorted(book_codes - set(BOOKS_BY_CODE))
        if unknown:
            parser.error(f"Unknown book code(s): {', '.join(unknown)}")

    chapter_filter = parse_chapter_spec(args.chapters) if args.chapters else None

    manifest_rel = settings["paths"]["manifest_template"].format(voice=voice)
    manifest_path = ROOT_DIR / manifest_rel
    manifest = load_manifest(manifest_path, voice=voice, model_id=settings["model_id"])

    plan = build_chapter_plan(
        dataset=dataset,
        resolver=resolver,
        settings=settings,
        manifest=manifest,
        voice=voice,
        book_codes=book_codes,
        chapter_filter=chapter_filter,
        force=args.force,
    )

    to_build = [p for p in plan if p["action"] == "build"]
    to_skip = [p for p in plan if p["action"] == "skip"]
    if args.limit is not None:
        to_build = to_build[: max(0, args.limit)]

    reason_counts: dict[str, int] = {}
    for p in plan:
        reason_counts[p["reason"]] = reason_counts.get(p["reason"], 0) + 1

    total_words_to_build = sum(p["words"] for p in to_build)
    print(
        f"BSB Batch Plan | voice={voice} | format={out_fmt} {bitrate} | "
        f"matched={len(plan)} | to_build={len(to_build)} ({total_words_to_build:,} words) | "
        f"skip={len(to_skip)}",
        flush=True,
    )
    print(f"Manifest: {manifest_rel}", flush=True)
    print(f"Breakdown: {reason_counts}", flush=True)

    if args.dry_run:
        if args.verbose:
            for p in to_build[:100]:
                print(f"  [BUILD:{p['reason']}] {p['stem']} ({p['words']} words)", flush=True)
            if len(to_build) > 100:
                print(f"  ... ({len(to_build) - 100} more to build)", flush=True)
        return

    if not to_build:
        print("All matched chapters are up to date. Nothing to build.", flush=True)
        return

    from mlx_audio.tts.utils import load_model  # noqa: E402
    from render_chapter import render_chapter_mastered  # noqa: E402

    print(f"Loading model {settings['model_id']}...", flush=True)
    t_load0 = time.monotonic()
    model = load_model(settings["model_id"])
    pipeline = model._get_pipeline(settings["lang_code"])
    print(f"Model loaded in {_fmt_duration(time.monotonic() - t_load0)}.", flush=True)

    run_start = time.monotonic()
    words_done = 0
    render_time_acc = 0.0
    built_now = 0

    try:
        for idx, item in enumerate(to_build, start=1):
            t0 = time.monotonic()
            payload = render_chapter_mastered(
                pipeline=pipeline,
                book_data=item["book_data"],
                chapter_data=item["chapter_data"],
                resolver=resolver,
                settings=settings,
                voice=voice,
                out_audio_path=item["audio_path"],
                out_timings_path=item["timings_path"],
                keep_wav=False,
            )
            dt = time.monotonic() - t0
            built_now += 1
            words_done += item["words"]
            render_time_acc += dt

            audio_bytes = item["audio_path"].stat().st_size
            rel_audio = item["audio_path"].relative_to(ROOT_DIR).as_posix()
            rel_timings = item["timings_path"].relative_to(ROOT_DIR).as_posix()
            manifest["chapters"][item["stem"]] = {
                "hash": item["hash"],
                "book_code": item["book_code"],
                "chapter": item["chapter"],
                "audio_path": rel_audio,
                "timings_path": rel_timings,
                "audio_duration": payload["audio_duration"],
                "bytes": audio_bytes,
                "rendered_at": _utc_now_iso(),
            }
            save_manifest_atomic(manifest_path, manifest)

            words_remaining = max(0, total_words_to_build - words_done)
            wps = words_done / render_time_acc if render_time_acc > 0 else 0.0
            eta_sec = words_remaining / wps if wps > 0 else 0.0
            elapsed_sec = time.monotonic() - run_start
            pct = (idx / len(to_build)) * 100.0
            pred_lufs = payload["mastering"]["predicted_output_lufs"]

            print(
                f"[{idx:4d}/{len(to_build)} | {pct:5.1f}%] "
                f"{item['book_code']} {item['chapter']:<3d} -> {item['audio_path'].name} "
                f"({audio_bytes / 1024:.1f} KB, dur={payload['audio_duration']:.1f}s, "
                f"{pred_lufs} LUFS, {dt:.1f}s) | "
                f"elapsed {_fmt_duration(elapsed_sec)} | ETA {_fmt_duration(eta_sec)}",
                flush=True,
            )
    except KeyboardInterrupt:
        elapsed_sec = time.monotonic() - run_start
        print(
            f"\nInterrupted after {built_now}/{len(to_build)} chapters "
            f"(elapsed {_fmt_duration(elapsed_sec)}). Manifest saved at {manifest_rel}; "
            "re-run the same command to resume.",
            flush=True,
        )
        sys.exit(130)

    total_elapsed = time.monotonic() - run_start
    print(
        f"Done! Built {built_now} chapters in {_fmt_duration(total_elapsed)} "
        f"(skipped {len(to_skip)}). Manifest: {manifest_rel}",
        flush=True,
    )


if __name__ == "__main__":
    main()
