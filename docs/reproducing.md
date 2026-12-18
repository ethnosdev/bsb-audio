# Reproducing & Customizing BSB Audio Locally

This guide explains how to regenerate the Berean Standard Bible (BSB) audio locally on an **Apple Silicon Mac**, customize voices or audio quality (such as higher-bitrate Opus or MP3), and edit pronunciations.

---

## 1. Prerequisites & Environment Setup

- **Hardware / OS:** Apple Silicon macOS (uses MLX GPU acceleration via `mlx-audio`)
- **System dependencies:** `espeak-ng`, `ffmpeg`, and `uv` (installable via Homebrew)

Create the local Python 3.12 virtual environment and install dependencies:

```bash
uv venv --python 3.12 --seed .venv
uv pip install --python ./.venv/bin/python \
  mlx-audio soundfile "misaki[en]<0.9" num2words spacy \
  phonemizer-fork espeakng-loader fastapi uvicorn
./.venv/bin/python -m spacy download en_core_web_sm
```

All project scripts should be run with `./.venv/bin/python`.

---

## 2. Customizing Voices, Pacing & Audio Quality

Most generation options live in [`config/settings.json`](../config/settings.json):

### Changing Voices, Speed, or Pauses
- **`voices` / `primary_voice`:** Defaults to `["af_bella", "am_liam"]` with `primary_voice: "af_bella"`. Other American English (`lang_code: "a"`) Kokoro voices tested in this project include `am_michael`, `am_adam`, `am_onyx`, `am_fenrir`, `am_eric`, and `af_heart`.
- **`speed`:** Defaults to `0.95`.
- **`pauses`:** Silence durations (in seconds) inserted after `chapter_intro` (`0.75`), `superscription` (`0.55`), `stanza` (`0.45`), `paragraph` (`0.45`), `sentence` (`0.22`), and `clause` (`0.05`) boundaries.

### Changing Audio Format, Bitrate, or Loudness
Edit the `"audio"` block in [`config/settings.json`](../config/settings.json):

```json
"audio": {
  "format": "opus",
  "channels": 1,
  "bitrate": "16k",
  "target_lufs": -16.0
}
```

- **`format`:** Supports `"opus"` (default; mono `libopus` at 48 kHz with `-application voip`) or `"mp3"` (mono `libmp3lame` at 24 kHz with ID3v2 tags).
- **`bitrate`:** E.g., `"16k"`, `"24k"`, `"32k"`, `"64k"`, or `"128k"` (useful if switching `format` to `"mp3"`).
- **`target_lufs`:** Target integrated loudness for two-pass `ffmpeg` EBU R128 normalization (default `-16.0` LUFS, `-1.0` dBTP).

Because [`src/build_all.py`](../src/build_all.py) hashes the active settings into per-voice manifests (`data/manifest_{voice}.json`), updating `config/settings.json` automatically marks affected chapters for rebuild on the next run.

---

## 3. Pipeline Commands

### Step 1: Parse Source USFM (`./bsb_usfm/` -> `data/bsb_parsed.json`)
```bash
./.venv/bin/python src/parse_usfm.py
```
Parses all 66 books while preserving paragraph/stanza breaks, Psalm `\d` superscriptions, and `\qs Selah\qs*`, and stripping section headings, footnotes, cross-references, and inline USFM tags.

### Step 2: Audit Pronunciations & Homographs (Optional)
```bash
./.venv/bin/python src/analyze_pronunciations.py
```
Scans `data/bsb_parsed.json` with Misaki G2P to update `data/pronunciation_audit.json`. Curated overrides are already committed in [`config/pronunciations.json`](../config/pronunciations.json) and [`config/verse_overrides.json`](../config/verse_overrides.json).

### Step 3: Review Pronunciations or Check Audio Sync in the Local Web UI
```bash
./.venv/bin/python review_app/server.py
```
- **Pronunciation & Homograph Editor:** `http://localhost:8000`
- **Live Verse-Highlighting Sync Tester:** `http://localhost:8000/sync`

### Step 4: Render Sample Chapters First
Use [`src/render_chapter.py`](../src/render_chapter.py) to test settings changes on a single chapter or the 5 golden test chapters before running a full build:

```bash
# Render Genesis 1 in af_bella using settings.json defaults
./.venv/bin/python src/render_chapter.py --voice af_bella --book GEN --chapter 1

# Override format/bitrate on the fly (e.g., 128 kbps MP3)
./.venv/bin/python src/render_chapter.py --voice af_bella --book PSA --chapter 23 --format mp3 --bitrate 128k
```

### Step 5: Run the Resumable Full-Bible Batch Build
Preview what will be built first, then run the full build under `caffeinate -i` so macOS stays awake:

```bash
./.venv/bin/python src/build_all.py --voice af_bella --dry-run
caffeinate -i ./.venv/bin/python src/build_all.py --voice af_bella
caffeinate -i ./.venv/bin/python src/build_all.py --voice am_liam
```

Useful [`src/build_all.py`](../src/build_all.py) flags:
- `--book RUT,PHM`: Build only specific books.
- `--chapters 1-5`: Limit to specific chapters.
- `--force`: Re-render chapters even if their manifest hash matches.
- Safe to interrupt with `Ctrl+C` and re-run later; progress is saved atomically per chapter in `data/manifest_{voice}.json`.

### Step 6: Verify Audio, Timings & Loudness Integrity
```bash
./.venv/bin/python src/verify_build.py --voice af_bella
./.venv/bin/python src/verify_build.py --voice am_liam
```
Checks all 1,189 chapters for missing files, duration alignment, strictly monotonic verse timings, speaking-rate outliers (WPM), loudness range (LUFS), and metadata tags.

### Step 7: Export the Standalone Pronunciation Lexicon
If you edit [`config/pronunciations.json`](../config/pronunciations.json), regenerate [`lexicon/bible_pronunciations.json`](../lexicon/bible_pronunciations.json) and [`lexicon/bible_pronunciations.tsv`](../lexicon/bible_pronunciations.tsv):

```bash
./.venv/bin/python src/export_pronunciations.py
```
