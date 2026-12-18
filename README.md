# Berean Standard Bible (BSB) Audio & Pronunciation Lexicon

A complete American English audio edition of the **Berean Standard Bible (BSB)** (all 66 books, 1,189 chapters) with **per-verse audio timestamps** and a standalone **human-reviewed Bible pronunciation lexicon**—all dedicated to the public domain (**CC0 1.0 Universal**).

> **AI Narration Disclosure:** All audio in this project is synthesized using the open-weight **Kokoro-82M** TTS model rather than a human voice actor.

---

## Audio Editions & Sample Listening

Complete downloadable `.zip` archives—bundling all 1,189 chapter audio files together with their matching `.timings.json` files—are available on [GitHub Releases](https://github.com/ethnosdev/bsb-audio/releases):

| Edition                | Voice      | Length      | Total Size    | Format                                           |
| ---------------------- | ---------- | ----------- | ------------- | ------------------------------------------------ |
| **BSB Audio — Female** | `af_bella` | 77.20 hours | **548.28 MB** | 16 kbps mono Opus (`-16 LUFS`) + `.timings.json` |
| **BSB Audio — Male**   | `am_liam`  | 67.63 hours | **499.53 MB** | 16 kbps mono Opus (`-16 LUFS`) + `.timings.json` |

### Sample Chapters

Listen to three sample chapters comparing both voices across narrative, genealogies, and epistle prose:

| Passage            | Genre                        | Female (`af_bella`)                                                     | Male (`am_liam`)                                                       |
| ------------------ | ---------------------------- | ----------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| **Genesis 1**      | Narrative                    | [01_GEN_001.opus](https://bsb.ethnos.dev/audio/afbella/01_GEN_001.opus) | [01_GEN_001.opus](https://bsb.ethnos.dev/audio/amliam/01_GEN_001.opus) |
| **1 Chronicles 1** | Genealogies & Biblical Names | [13_1CH_001.opus](https://bsb.ethnos.dev/audio/afbella/13_1CH_001.opus) | [13_1CH_001.opus](https://bsb.ethnos.dev/audio/amliam/13_1CH_001.opus) |
| **Romans 8**       | Epistle                      | [45_ROM_008.opus](https://bsb.ethnos.dev/audio/afbella/45_ROM_008.opus) | [45_ROM_008.opus](https://bsb.ethnos.dev/audio/amliam/45_ROM_008.opus) |

---

## Audio & Per-Verse Timings

- **Spoken Content:** Each chapter opens with a spoken book and chapter announcement (e.g., *"Genesis, chapter 1"*, *"Psalm 23"*), includes Psalm superscriptions and *Selah*, and omits section headings, footnotes, and cross-references. Mid-sentence verse boundaries are read seamlessly without artificial pauses.
- **Audio Format:** Encoded as compact **16 kbps mono Opus** files normalized to a consistent **-16 LUFS** loudness across all 1,189 chapters, with embedded book, chapter, and public-domain metadata tags.
- **Per-Verse Timings (`*.timings.json`):** Every audio file has a companion JSON timing file giving exact start and end timestamps (in seconds) for the chapter announcement, optional Psalm superscription (`verse: 0`), and every verse—making it straightforward to build synchronized read-along Bible apps or audio players:

```json
{
  "book_code": "PSA",
  "book_name": "Psalms",
  "chapter": 3,
  "voice": "af_bella",
  "audio_duration": 62.41,
  "items": [
    { "type": "chapter_intro", "verse": null, "start": 0.0, "end": 1.12, "text": "Psalm 3." },
    { "type": "superscription", "verse": 0, "start": 1.87, "end": 5.45, "text": "A Psalm of David, when he fled from his son Absalom." },
    { "type": "verse", "verse": 1, "start": 6.0, "end": 11.28, "text": "O LORD, how many are my foes! How many rise up against me!" }
  ]
}
```

---

## Bible Pronunciation Lexicon (`lexicon/`)

Because biblical names and rare words are challenging for text-to-speech systems, all proper nouns, foreign/transliterated terms, and context-dependent homographs across the BSB were audited and reviewed. The resulting dictionary is published as standalone, tool-agnostic data files for use in any Bible or TTS project:

- [`lexicon/bible_pronunciations.json`](lexicon/bible_pronunciations.json) (777 KB)
- [`lexicon/bible_pronunciations.tsv`](lexicon/bible_pronunciations.tsv) (288 KB)

Each of the **3,269 entries** (**1,637** manual overrides + **1,632** reviewed defaults) includes standard General American IPA alongside Kokoro/Misaki phoneme notation:

| Column          | Example (`Nebuchadnezzar`)          | Description                                           |
| --------------- | ----------------------------------- | ----------------------------------------------------- |
| `word`          | `Nebuchadnezzar`                    | Exact word/name spelling                              |
| `ipa`           | `nˌɛbəkənˈɛzəɹ`                     | General American standard IPA                         |
| `misaki_ipa`    | `nˌɛbəkənˈɛzəɹ`                     | Native Misaki / Kokoro-82M phoneme string             |
| `kokoro_inline` | `[Nebuchadnezzar](/nˌɛbəkənˈɛzəɹ/)` | Ready-to-use inline override for Kokoro-82M           |
| `category`      | `proper_noun`                       | `proper_noun`, `foreign_or_questionable`, or `custom` |
| `source`        | `manual_override`                   | `manual_override` or `misaki_default`                 |
| `bsb_count`     | `95`                                | Total occurrences in the Berean Standard Bible        |

---

## Reproducing or Customizing Locally

Want to regenerate the audio locally, change voices, or export at a different audio format or bitrate (such as higher-bitrate Opus or MP3)? See the **[Local Reproduction & Customization Guide](docs/reproducing.md)**.

---

## Attribution & License

- **Project, Scripts, Pronunciation Lexicon & Generated Audio:** Dedicated to the public domain under **CC0 1.0 Universal** ([LICENSE](LICENSE)).
- **Scripture Text:** **Berean Standard Bible (BSB)** — 3rd printing (7-31-2026) v5.24; explicitly dedicated to the public domain (CC0 / Public Domain) by Bible Hub / Berean Bible.
- **TTS Engine:** [Kokoro-82M](https://huggingface.co/mlx-community/Kokoro-82M-bf16) (`mlx-audio` & `misaki`, Apache 2.0).
