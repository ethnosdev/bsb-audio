"""Two-pass EBU R128 loudness normalization, MP3 encoding, and ID3 tagging."""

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


def probe_mp3(mp3_path: Path) -> dict[str, Any]:
    """Return ffprobe format + stream metadata for an MP3 file."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(mp3_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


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
    """Master a 24 kHz WAV into a loudness-normalized mono 128 kbps MP3 with ID3 tags."""
    stats = measure_loudness(
        wav_path, target_lufs=target_lufs, true_peak=true_peak, lra=lra
    )
    af2 = (
        f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:linear=true:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}"
    )

    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp3 = mp3_path.with_suffix(".tmp.mp3")

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(wav_path),
        "-af",
        af2,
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
        str(tmp_mp3),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    tmp_mp3.replace(mp3_path)

    probe = probe_mp3(mp3_path)
    return {
        "input_lufs": float(stats["input_i"]),
        "predicted_output_lufs": float(stats["output_i"]),
        "mp3_duration": float(probe["format"]["duration"]),
        "bit_rate": int(probe["format"]["bit_rate"]),
        "channels": int(probe["streams"][0]["channels"]),
        "sample_rate": int(probe["streams"][0]["sample_rate"]),
        "tags": probe["format"].get("tags", {}),
    }
