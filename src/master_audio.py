"""Two-pass EBU R128 loudness normalization, audio encoding (Opus/MP3), and metadata tagging."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


def measure_loudness(
    audio_path: Path,
    target_lufs: float = -16.0,
    true_peak: float = -1.0,
    lra: float = 11.0,
) -> dict[str, str]:
    """Run ffmpeg pass-1 loudnorm analysis and return measured loudness stats."""
    af = f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:print_format=json"
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(audio_path), "-af", af, "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    match = LOUDNORM_JSON_RE.search(proc.stderr)
    if not match:
        raise RuntimeError(f"Failed to parse loudnorm stats from ffmpeg for {audio_path}")
    return json.loads(match.group(0))


def probe_audio(audio_path: Path) -> dict[str, Any]:
    """Return ffprobe format + stream metadata for an audio file."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def probe_mp3(mp3_path: Path) -> dict[str, Any]:
    """Backward-compatible alias for probe_audio."""
    return probe_audio(mp3_path)


def master_wav_to_audio(
    wav_path: Path,
    out_path: Path,
    book_name: str,
    chapter: int,
    voice: str,
    audio_format: str = "opus",
    sample_rate: int = 24000,
    bitrate: str = "16k",
    target_lufs: float = -16.0,
    true_peak: float = -1.0,
    lra: float = 11.0,
) -> dict[str, Any]:
    """Master a 24 kHz WAV into loudness-normalized mono Opus or MP3 with metadata tags."""
    fmt = audio_format.lower().lstrip(".")
    stats = measure_loudness(
        wav_path, target_lufs=target_lufs, true_peak=true_peak, lra=lra
    )
    af2 = (
        f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:linear=true:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(f"{out_path.stem}.tmp.{fmt}")

    if fmt == "opus":
        codec_args = [
            "-ar",
            "48000",
            "-ac",
            "1",
            "-c:a",
            "libopus",
            "-b:a",
            bitrate,
            "-application",
            "voip",
        ]
    elif fmt == "mp3":
        codec_args = [
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-c:a",
            "libmp3lame",
            "-b:a",
            bitrate,
            "-id3v2_version",
            "3",
        ]
    else:
        raise ValueError(f"Unsupported audio_format: {audio_format}")

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(wav_path),
        "-af",
        af2,
        *codec_args,
        "-metadata",
        f"title={book_name} {chapter}",
        "-metadata",
        "album=Berean Standard Bible (BSB)",
        "-metadata",
        f"artist=Kokoro-82M ({voice})",
        "-metadata",
        "album_artist=Berean Standard Bible",
        "-metadata",
        f"track={chapter}",
        "-metadata",
        "genre=Audiobook",
        "-metadata",
        "comment=CC0 1.0 Universal (Public Domain) - Berean Standard Bible; AI-generated narration via Kokoro-82M.",
        str(tmp_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    tmp_path.replace(out_path)

    probe = probe_audio(out_path)
    fmt_info = probe["format"]
    stream0 = probe["streams"][0]
    tags: dict[str, Any] = {}
    tags.update(fmt_info.get("tags") or {})
    tags.update(stream0.get("tags") or {})
    dur = float(fmt_info["duration"])
    return {
        "audio_format": fmt,
        "input_lufs": float(stats["input_i"]),
        "predicted_output_lufs": float(stats["output_i"]),
        "audio_duration": dur,
        "mp3_duration": dur,
        "bit_rate": int(fmt_info["bit_rate"]),
        "channels": int(stream0["channels"]),
        "sample_rate": int(stream0["sample_rate"]),
        "tags": tags,
    }


def master_wav_to_mp3(
    wav_path: Path,
    mp3_path: Path,
    book_name: str,
    chapter: int,
    voice: str,
    sample_rate: int = 24000,
    bitrate: str = "128k",
    target_lufs: float = -16.0,
    true_peak: float = -1.0,
    lra: float = 11.0,
) -> dict[str, Any]:
    """Backward-compatible wrapper for MP3 mastering."""
    return master_wav_to_audio(
        wav_path=wav_path,
        out_path=mp3_path,
        book_name=book_name,
        chapter=chapter,
        voice=voice,
        audio_format="mp3",
        sample_rate=sample_rate,
        bitrate=bitrate,
        target_lufs=target_lufs,
        true_peak=true_peak,
        lra=lra,
    )
