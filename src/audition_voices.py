"""Re-run Stage 1 voice audition using full-sentence chunking for am_fenrir and af_bella."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from mlx_audio.tts.utils import load_model

from chunking import SpeechChunk, build_chapter_chunks

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT_DIR / "data" / "bsb_parsed.json"
AUDITION_DIR = ROOT_DIR / "output" / "audition"
MODEL_ID = "mlx-community/Kokoro-82M-bf16"
SAMPLE_RATE = 24000

AUDITION_CONFIGS = [
    ("am_fenrir", 0.95),
    ("am_fenrir", 0.90),
    ("af_bella", 0.95),
    ("af_bella", 0.90),
]

PAUSE_SECONDS = {
    "chapter_intro": 0.75,
    "superscription": 0.55,
    "stanza": 0.45,
    "paragraph": 0.45,
    "sentence": 0.22,
    "clause": 0.05,
    "none": 0.0,
}


def load_passages(dataset: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Extract Psalm 23, Romans 8:1-5, and 1 Chronicles 1:1-8 from parsed BSB."""
    by_code = {b["book_code"]: b for b in dataset["books"]}

    def get_chapter(code: str, chap_num: int) -> dict[str, Any]:
        return next(c for c in by_code[code]["chapters"] if c["chapter"] == chap_num)

    psa23 = get_chapter("PSA", 23)["items"]
    rom8_items = [
        it
        for it in get_chapter("ROM", 8)["items"]
        if it["type"] == "chapter_intro" or (it["verse"] is not None and 1 <= it["verse"] <= 5)
    ]
    ch1_items = [
        it
        for it in get_chapter("1CH", 1)["items"]
        if it["type"] == "chapter_intro" or (it["verse"] is not None and 1 <= it["verse"] <= 8)
    ]

    return {
        "psalm_23": {
            "title": "Psalm 23",
            "items": psa23,
        },
        "romans_8_1-5": {
            "title": "Romans 8:1–5 (Full-Sentence Cross-Verse Merging: vv. 3–4)",
            "items": rom8_items,
        },
        "1_chronicles_1_1-8": {
            "title": "1 Chronicles 1:1–8 (Full-Sentence Genealogy Merging: vv. 1–3)",
            "items": ch1_items,
        },
    }


def render_chunks(
    pipeline: Any,
    chunks: list[SpeechChunk],
    voice: str,
    speed: float,
) -> np.ndarray:
    """Synthesize SpeechChunks via KokoroPipeline into a 24 kHz float32 waveform."""
    audio_parts: list[np.ndarray] = []
    for chunk in chunks:
        for res in pipeline(chunk.text, voice=voice, speed=speed):
            if res.audio is not None:
                audio_parts.append(np.array(res.audio[0], dtype=np.float32))
        pause = PAUSE_SECONDS.get(chunk.pause_after, 0.0)
        if pause > 0:
            audio_parts.append(np.zeros(int(SAMPLE_RATE * pause), dtype=np.float32))
    return np.concatenate(audio_parts) if audio_parts else np.zeros(0, dtype=np.float32)


def main() -> None:
    """Generate updated audition WAV files and side-by-side HTML comparison page."""
    dataset = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    passages = load_passages(dataset)

    AUDITION_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Loading model {MODEL_ID}...")
    model = load_model(MODEL_ID)
    pipeline = model._get_pipeline("a")

    def phoneme_len(s: str) -> int:
        ps, _ = pipeline.g2p(s)
        return len(ps)

    passage_chunks: dict[str, list[SpeechChunk]] = {}
    for key, pdata in passages.items():
        chunks = build_chapter_chunks(pdata["items"], phoneme_len_fn=phoneme_len)
        passage_chunks[key] = chunks
        print(f"\n--- {pdata['title']} ({len(chunks)} chunks) ---")
        for i, ch in enumerate(chunks, 1):
            print(f"  {i}. [{ch.pause_after:14s}] {ch.text}")

    for voice, speed in AUDITION_CONFIGS:
        for key, chunks in passage_chunks.items():
            out_name = f"v2_{voice}_s{speed:.2f}_{key}.wav"
            out_path = AUDITION_DIR / out_name
            audio = render_chunks(pipeline, chunks, voice=voice, speed=speed)
            sf.write(out_path, audio, SAMPLE_RATE)
            print(f"Wrote {out_name} ({len(audio) / SAMPLE_RATE:.2f}s)")

    # Build clean side-by-side HTML page
    sections: list[str] = []
    for key, pdata in passages.items():
        chunks = passage_chunks[key]
        chunk_list_html = "".join(
            f"<li><code>{ch.pause_after}</code> — {ch.text}</li>" for ch in chunks
        )
        cards: list[str] = []
        for voice, speed in AUDITION_CONFIGS:
            fname = f"v2_{voice}_s{speed:.2f}_{key}.wav"
            cards.append(
                f"""
                <div class="card">
                  <div class="label"><strong>{voice}</strong> &middot; speed {speed:.2f}</div>
                  <audio controls preload="metadata" src="{fname}"></audio>
                </div>
                """
            )
        sections.append(
            f"""
            <section>
              <h2>{pdata['title']}</h2>
              <details>
                <summary>View exact full-sentence chunks sent to Kokoro ({len(chunks)})</summary>
                <ol>{chunk_list_html}</ol>
              </details>
              <div class="grid">{''.join(cards)}</div>
            </section>
            """
        )

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>BSB Kokoro Audition — Full-Sentence Pacing</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 980px; margin: 2rem auto; padding: 0 1rem; color: #1f2937; }}
    h1 {{ margin-bottom: 0.25rem; }}
    .sub {{ color: #4b5563; margin-bottom: 2rem; }}
    section {{ margin-bottom: 2.25rem; padding-bottom: 1.5rem; border-bottom: 1px solid #e5e7eb; }}
    .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.9rem; margin-top: 0.9rem; }}
    .card {{ padding: 0.85rem; border: 1px solid #d1d5db; border-radius: 10px; background: #f9fafb; }}
    .label {{ margin-bottom: 0.45rem; font-size: 0.95rem; }}
    audio {{ width: 100%; }}
    details {{ margin: 0.5rem 0; font-size: 0.9rem; color: #374151; }}
    code {{ background: #e5e7eb; padding: 0.1rem 0.35rem; border-radius: 4px; font-size: 0.82rem; }}
  </style>
</head>
<body>
  <h1>BSB Kokoro Audition (Full-Sentence Chunking)</h1>
  <p class="sub">Side-by-side comparison of <strong>am_fenrir</strong> and <strong>af_bella</strong> at speeds <strong>0.95</strong> and <strong>0.90</strong> (<code>lang_code="a"</code>).</p>
  {''.join(sections)}
</body>
</html>"""
    (AUDITION_DIR / "index.html").write_text(html, encoding="utf-8")
    print(f"\nUpdated audition web page at {AUDITION_DIR / 'index.html'}")


if __name__ == "__main__":
    main()
