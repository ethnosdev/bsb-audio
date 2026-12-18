"""Stage 6: Automated integrity QA validator for generated BSB audio chapters."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from books import BOOKS_BY_CODE  # noqa: E402

ROOT_DIR = SRC_DIR.parent
DEFAULT_SETTINGS_PATH = ROOT_DIR / "config" / "settings.json"
REQUIRED_TAGS = ("title", "album", "artist", "track", "comment")


def _probe_audio(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout)
    fmt = data.get("format") or {}
    stream0 = (data.get("streams") or [{}])[0]
    tags: dict[str, str] = {}
    for src in (fmt.get("tags") or {}, stream0.get("tags") or {}):
        for k, v in src.items():
            tags[str(k).lower()] = str(v)
    return {
        "duration": float(fmt.get("duration") or 0.0),
        "bit_rate": int(fmt.get("bit_rate") or 0),
        "channels": int(stream0.get("channels") or 0),
        "sample_rate": int(stream0.get("sample_rate") or 0),
        "codec_name": str(stream0.get("codec_name") or ""),
        "tags": tags,
    }


def verify_voice_build(
    voice: str,
    settings: dict[str, Any],
    dataset: dict[str, Any],
    min_wpm: float = 100.0,
    max_wpm: float = 220.0,
    workers: int = 8,
) -> dict[str, Any]:
    """Validate all 1,189 chapters for a voice edition and return structured QA report."""
    audio_cfg = settings.get("audio", {})
    out_fmt = str(audio_cfg.get("format", "opus")).lower().lstrip(".")
    target_lufs = float(audio_cfg.get("target_lufs", -16.0))
    out_root = ROOT_DIR / settings["paths"]["output_dir"] / voice

    chapter_specs: list[tuple[dict[str, Any], dict[str, Any], Path, Path, str]] = []
    errors: list[str] = []
    wpm_outliers: list[dict[str, Any]] = []
    lufs_outliers: list[dict[str, Any]] = []

    for book_data in dataset["books"]:
        code = book_data["book_code"]
        book_meta = BOOKS_BY_CODE[code]
        for chap_data in book_data["chapters"]:
            chap_num = int(chap_data["chapter"])
            stem = book_meta.chapter_filename_stem(chap_num)
            chap_dir = out_root / book_meta.folder_name
            audio_path = chap_dir / f"{stem}.{out_fmt}"
            timings_path = chap_dir / f"{stem}.timings.json"
            chapter_specs.append((book_data, chap_data, audio_path, timings_path, stem))

    # 1. Presence check before parallel ffprobe
    probe_targets: list[tuple[int, Path]] = []
    for idx, (_, _, audio_path, timings_path, stem) in enumerate(chapter_specs):
        if not audio_path.exists() or audio_path.stat().st_size == 0:
            errors.append(f"{stem}: missing or empty audio file ({audio_path})")
            continue
        if not timings_path.exists() or timings_path.stat().st_size == 0:
            errors.append(f"{stem}: missing or empty timings file ({timings_path})")
            continue
        probe_targets.append((idx, audio_path))

    probed_by_idx: dict[int, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [(idx, pool.submit(_probe_audio, ap)) for idx, ap in probe_targets]
        for idx, fut in futs:
            stem = chapter_specs[idx][4]
            try:
                probed_by_idx[idx] = fut.result()
            except Exception as exc:
                errors.append(f"{stem}: ffprobe failed ({exc})")

    # 2. Per-chapter structural, timing, WPM, LUFS, and metadata checks
    wpms: list[float] = []
    lufs_vals: list[float] = []
    total_bytes = 0
    total_duration = 0.0
    total_words = 0
    checked_ok = 0

    for idx, (book_data, chap_data, audio_path, timings_path, stem) in enumerate(chapter_specs):
        if idx not in probed_by_idx:
            continue
        probe = probed_by_idx[idx]
        total_bytes += audio_path.stat().st_size
        dur = probe["duration"]
        total_duration += dur

        try:
            timings = json.loads(timings_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{stem}: invalid timings JSON ({exc})")
            continue

        # Stream properties
        if probe["channels"] != 1:
            errors.append(f"{stem}: expected 1 channel, got {probe['channels']}")
        if dur <= 0:
            errors.append(f"{stem}: audio duration <= 0 ({dur})")

        # Metadata tags
        tags = probe["tags"]
        missing_tags = [k for k in REQUIRED_TAGS if not tags.get(k, "").strip()]
        if missing_tags:
            errors.append(f"{stem}: missing metadata tag(s): {', '.join(missing_tags)}")

        # Timings coverage & monotonicity
        expected_items = chap_data["items"]
        actual_items = timings.get("items") or []
        if len(actual_items) != len(expected_items):
            errors.append(
                f"{stem}: item count mismatch (expected {len(expected_items)}, got {len(actual_items)})"
            )
        else:
            prev_end = 0.0
            for exp_it, act_it in zip(expected_items, actual_items):
                if act_it.get("type") != exp_it.get("type") or act_it.get("verse") != exp_it.get("verse"):
                    errors.append(
                        f"{stem}: item mismatch expected ({exp_it.get('type')}, {exp_it.get('verse')}) "
                        f"got ({act_it.get('type')}, {act_it.get('verse')})"
                    )
                    break
                s = float(act_it.get("start", -1.0))
                e = float(act_it.get("end", -1.0))
                if s < 0 or e < s:
                    errors.append(f"{stem} v{act_it.get('verse')}: invalid interval [{s}, {e}]")
                    break
                if s + 0.001 < prev_end:
                    errors.append(
                        f"{stem} v{act_it.get('verse')}: non-monotonic start {s} < prev_end {prev_end}"
                    )
                    break
                if e > dur + 0.5:
                    errors.append(
                        f"{stem} v{act_it.get('verse')}: end {e:.3f}s exceeds audio duration {dur:.3f}s"
                    )
                    break
                if e - s <= 0.0 and act_it.get("text", "").strip():
                    errors.append(f"{stem} v{act_it.get('verse')}: zero-duration item")
                    break
                prev_end = e

        raw_dur = float(timings.get("duration") or 0.0)
        enc_dur = float(timings.get("audio_duration") or raw_dur)
        if abs(dur - enc_dur) > 0.25 or abs(dur - raw_dur) > 0.5:
            errors.append(
                f"{stem}: duration mismatch (probed={dur:.3f}s, timings.audio_duration={enc_dur:.3f}s, raw={raw_dur:.3f}s)"
            )

        # WPM outlier check
        words = sum(len(it["text"].split()) for it in expected_items)
        total_words += words
        wpm = (words / (dur / 60.0)) if dur > 0 else 0.0
        wpms.append(wpm)
        if wpm < min_wpm or wpm > max_wpm:
            wpm_outliers.append(
                {
                    "stem": stem,
                    "words": words,
                    "duration": round(dur, 2),
                    "wpm": round(wpm, 1),
                }
            )

        # Loudness check
        mastering = timings.get("mastering") or {}
        pred_lufs = mastering.get("predicted_output_lufs")
        if pred_lufs is not None:
            lv = float(pred_lufs)
            lufs_vals.append(lv)
            if abs(lv - target_lufs) > 2.0:
                lufs_outliers.append({"stem": stem, "lufs": lv})

        checked_ok += 1

    return {
        "voice": voice,
        "format": out_fmt,
        "expected_chapters": len(chapter_specs),
        "verified_files": checked_ok,
        "total_words": total_words,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "total_hours": round(total_duration / 3600.0, 2),
        "wpm_stats": {
            "min": round(min(wpms), 1) if wpms else 0.0,
            "median": round(statistics.median(wpms), 1) if wpms else 0.0,
            "max": round(max(wpms), 1) if wpms else 0.0,
            "outliers": wpm_outliers,
        },
        "lufs_stats": {
            "min": round(min(lufs_vals), 2) if lufs_vals else None,
            "median": round(statistics.median(lufs_vals), 2) if lufs_vals else None,
            "max": round(max(lufs_vals), 2) if lufs_vals else None,
            "outliers": lufs_outliers,
        },
        "errors": errors,
        "passed": len(errors) == 0 and checked_ok == len(chapter_specs) and len(wpm_outliers) == 0,
    }


def main() -> None:
    """CLI entrypoint for Stage 6 integrity verification."""
    parser = argparse.ArgumentParser(description="Validate generated BSB Bible audio build.")
    parser.add_argument("--voice", type=str, default=None, help="Voice ID (default: settings primary_voice).")
    parser.add_argument("--min-wpm", type=float, default=100.0, help="Lower WPM outlier threshold (default: 100).")
    parser.add_argument("--max-wpm", type=float, default=220.0, help="Upper WPM outlier threshold (default: 220).")
    parser.add_argument("--workers", type=int, default=8, help="Parallel ffprobe workers (default: 8).")
    parser.add_argument("--json-report", type=Path, default=None, help="Optional path to save full JSON QA report.")
    args = parser.parse_args()

    settings = json.loads(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8"))
    voice = args.voice or settings["primary_voice"]
    dataset = json.loads((ROOT_DIR / settings["paths"]["parsed_data"]).read_text(encoding="utf-8"))

    report = verify_voice_build(
        voice=voice,
        settings=settings,
        dataset=dataset,
        min_wpm=args.min_wpm,
        max_wpm=args.max_wpm,
        workers=args.workers,
    )

    if args.json_report:
        args.json_report.parent.mkdir(parents=True, exist_ok=True)
        args.json_report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    ws = report["wpm_stats"]
    ls = report["lufs_stats"]
    print(f"=== Stage 6 Build QA Report ({report['voice']}, {report['format']}) ===")
    print(f"  Chapters verified: {report['verified_files']} / {report['expected_chapters']}")
    print(f"  Total audio size:  {report['total_mb']} MB ({report['total_hours']} hours)")
    print(f"  Total words:       {report['total_words']:,}")
    print(f"  WPM range:         min={ws['min']} | median={ws['median']} | max={ws['max']}")
    print(f"  WPM outliers:      {len(ws['outliers'])} (threshold <{args.min_wpm} or >{args.max_wpm})")
    if ws["outliers"]:
        for o in ws["outliers"][:20]:
            print(f"    - {o['stem']}: {o['wpm']} WPM ({o['words']} words in {o['duration']}s)")
    print(f"  LUFS range:        min={ls['min']} | median={ls['median']} | max={ls['max']}")
    print(f"  LUFS outliers:     {len(ls['outliers'])}")
    print(f"  Hard errors:       {len(report['errors'])}")
    for err in report["errors"][:20]:
        print(f"    ERROR: {err}")

    if not report["passed"]:
        sys.exit(1)
    print("Build verification PASSED!")


if __name__ == "__main__":
    main()
