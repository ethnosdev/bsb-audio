const IPA_BUTTONS = [
  { sym: "ˈ", hint: "stress", key: "1", keyLabel: "^1" },
  { sym: "ˌ", hint: "2nd", key: "2", keyLabel: "^2" },
  { sym: "ə", hint: "uh", key: "u", keyLabel: "^U" },
  { sym: "ʌ", hint: "cup", key: "v", keyLabel: "^V" },
  { sym: "ɜ", hint: "bird", key: "3", keyLabel: "^3" },
  { sym: "æ", hint: "cat", key: "a", keyLabel: "^A" },
  { sym: "ɛ", hint: "bed", key: "e", keyLabel: "^E" },
  { sym: "ɪ", hint: "sit", key: "i", keyLabel: "^I" },
  { sym: "ɑ", hint: "father", key: "f", keyLabel: "^F" },
  { sym: "ɔ", hint: "saw", key: "o", keyLabel: "^O" },
  { sym: "ʊ", hint: "book", key: "b", keyLabel: "^B" },
  { sym: "A", hint: "day", key: null, keyLabel: "A" },
  { sym: "I", hint: "eye", key: null, keyLabel: "I" },
  { sym: "O", hint: "go", key: null, keyLabel: "O" },
  { sym: "W", hint: "now", key: null, keyLabel: "W" },
  { sym: "Y", hint: "boy", key: null, keyLabel: "Y" },
  { sym: "ɹ", hint: "r", key: "r", keyLabel: "^R" },
  { sym: "ʃ", hint: "sh", key: "s", keyLabel: "^S" },
  { sym: "ʒ", hint: "measure", key: "z", keyLabel: "^Z" },
  { sym: "θ", hint: "thin", key: "t", keyLabel: "^T" },
  { sym: "ð", hint: "this", key: "d", keyLabel: "^D" },
  { sym: "ŋ", hint: "ng", key: "n", keyLabel: "^N" },
  { sym: "ɡ", hint: "go", key: "g", keyLabel: "^G" },
  { sym: "ʧ", hint: "ch", key: "c", keyLabel: "^C" },
  { sym: "ʤ", hint: "j", key: "j", keyLabel: "^J" },
];

const IPA_SHORTCUT_MAP = Object.fromEntries(
  IPA_BUTTONS.filter((b) => b.key).map((b) => [b.key, b.sym])
);

const INLINE_IPA_RE = /^\[([^\]]+)\]\(\/([^/]+)\/\)$/;

const state = {
  meta: null,
  femaleVoice: "af_bella",
  maleVoice: localStorage.getItem("bsb_male_voice") || "am_fenrir",
  defaultPlayMode: localStorage.getItem("bsb_play_mode") || "female",
  words: [],
  filteredWords: [],
  selectedWord: null,
  sampleIdx: 0,
  wordFilter: "pending",
  wordSort: "count_desc",
  wordSearch: "",
  wordBook: "",
  targetVoice: "both",
  inputMode: "ipa",

  homographs: [],
  filteredHomographs: [],
  selectedHomoIdx: null,
  homoLemma: "",
  homoPred: "",
  homoStatus: "all",
  homoBook: "",
  homoSearch: "",
  homoTargetVoice: "both",

  playSeq: 0,
};

const audioEl = document.getElementById("audioPlayer");

function escapeHtml(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function highlightWord(text, target) {
  const esc = target.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const re = new RegExp(`(?<![A-Za-z0-9_-])(${esc}(?:[’'][sS])?)(?![A-Za-z0-9_-])`, "g");
  return escapeHtml(text).replace(re, "<mark>$1</mark>");
}

async function fetchWavUrl(payload) {
  const res = await fetch("/api/tts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

async function playSingle(payload) {
  const seq = ++state.playSeq;
  audioEl.pause();
  const url = await fetchWavUrl(payload);
  if (seq !== state.playSeq) {
    URL.revokeObjectURL(url);
    return;
  }
  audioEl.src = url;
  audioEl.onended = () => URL.revokeObjectURL(url);
  await audioEl.play();
}

async function playBothVoices(basePayload) {
  const seq = ++state.playSeq;
  audioEl.pause();
  const [url1, url2] = await Promise.all([
    fetchWavUrl({ ...basePayload, voice: state.femaleVoice }),
    fetchWavUrl({ ...basePayload, voice: state.maleVoice }),
  ]);
  if (seq !== state.playSeq) {
    URL.revokeObjectURL(url1);
    URL.revokeObjectURL(url2);
    return;
  }
  audioEl.src = url1;
  audioEl.onended = () => {
    URL.revokeObjectURL(url1);
    if (seq !== state.playSeq) {
      URL.revokeObjectURL(url2);
      return;
    }
    audioEl.src = url2;
    audioEl.onended = () => URL.revokeObjectURL(url2);
    audioEl.play();
  };
  await audioEl.play();
}

function hasAnyVoiceOverride(item) {
  return Object.values(item.voice_overrides || {}).some((v) => Boolean(v && v.trim()));
}

function isEditedItem(item) {
  return item.status === "edited" || Boolean(item.replacement) || hasAnyVoiceOverride(item);
}

function updateProgressStats() {
  const total = state.words.length;
  const approved = state.words.filter((w) => w.status === "approved").length;
  const edited = state.words.filter((w) => isEditedItem(w)).length;
  const pending = state.words.filter((w) => w.status === "pending").length;
  const espeakPending = state.words.filter((w) => w.espeak_fallback && w.status === "pending").length;
  document.getElementById("progressStats").textContent =
    `Approved: ${approved}/${total} · Edited: ${edited} · Pending: ${pending} · Espeak Pending: ${espeakPending}`;
}

function buildIpaBar(barId = "ipaBar", targetInputId = "edPhonemeInput") {
  const bar = document.getElementById(barId);
  if (!bar) return;
  bar.innerHTML = "";
  for (const b of IPA_BUTTONS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ipa-btn";
    btn.title = b.key ? `Insert ${b.sym} (Ctrl+${b.key.toUpperCase()})` : `Type Shift+${b.sym}`;
    btn.innerHTML = `<span class="ipa-sym">${escapeHtml(b.sym)}</span><span class="ipa-hint">${escapeHtml(b.hint)}</span><span class="ipa-key">${escapeHtml(b.keyLabel)}</span>`;
    btn.addEventListener("click", () => insertAtCursor(b.sym, targetInputId));
    bar.appendChild(btn);
  }
}

function insertAtCursor(str, targetInputId = "edPhonemeInput") {
  const inp = document.getElementById(targetInputId);
  if (!inp) return;
  const start = inp.selectionStart ?? inp.value.length;
  const end = inp.selectionEnd ?? inp.value.length;
  inp.value = inp.value.slice(0, start) + str + inp.value.slice(end);
  const pos = start + str.length;
  inp.focus();
  inp.setSelectionRange(pos, pos);
  if (targetInputId === "edPhonemeInput") updateKokoroPreview();
}

function normalizeIpaPhonemes(ipa) {
  // Kokoro's vocab uses IPA script-g ('ɡ', U+0261) and drops ASCII 'g'.
  return ipa.replaceAll("g", "ɡ");
}

function computeReplacementFromEditor(item) {
  const raw = document.getElementById("edPhonemeInput").value.trim();
  if (!raw) return "";
  const m = raw.match(INLINE_IPA_RE);
  if (m) return `[${m[1]}](/${normalizeIpaPhonemes(m[2])}/)`;
  if (state.inputMode === "respelling") return raw;
  const ipa = normalizeIpaPhonemes(raw);
  // IPA mode: if unchanged from default_phonemes and no existing override, keep ""
  if (ipa === item.default_phonemes) {
    return "";
  }
  return `[${item.word}](/${ipa}/)`;
}

function computePreviewOverrideForTts(item) {
  const raw = document.getElementById("edPhonemeInput").value.trim();
  if (!raw) return "";
  const m = raw.match(INLINE_IPA_RE);
  if (m) return `[${m[1]}](/${normalizeIpaPhonemes(m[2])}/)`;
  if (state.inputMode === "respelling") return raw;
  return `[${item.word}](/${normalizeIpaPhonemes(raw)}/)`;
}

function updateKokoroPreview() {
  const item = state.selectedWord;
  if (!item) return;
  const repl = computeReplacementFromEditor(item);
  document.getElementById("edKokoroPreview").textContent =
    repl || `(default: ${item.word} → /${item.default_phonemes}/)`;
}

function loadEditorFromItem(item) {
  const vo = item.voice_overrides || {};
  let stored = "";
  if (state.targetVoice === "both") {
    stored = item.replacement || "";
  } else {
    stored = vo[state.targetVoice] || item.replacement || "";
  }

  const inp = document.getElementById("edPhonemeInput");
  const m = stored.match(INLINE_IPA_RE);
  if (m) {
    setInputMode("ipa", false);
    inp.value = m[2];
  } else if (stored) {
    setInputMode("respelling", false);
    inp.value = stored;
  } else {
    setInputMode("ipa", false);
    inp.value = item.default_phonemes || "";
  }
  updateKokoroPreview();
}

function setInputMode(mode, updatePreview = true) {
  state.inputMode = mode;
  document.querySelectorAll("#inputModeGroup .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  if (updatePreview) updateKokoroPreview();
}

function setTargetVoice(voice) {
  state.targetVoice = voice;
  document.querySelectorAll("#targetVoiceGroup .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.voice === voice);
  });
  if (state.selectedWord) {
    loadEditorFromItem(state.selectedWord);
  }
}

function applyWordFilters() {
  const q = state.wordSearch.trim().toLowerCase();
  const book = state.wordBook;
  const f = state.wordFilter;

  let rows = state.words.filter((w) => {
    if (f === "pending" && w.status !== "pending") return false;
    if (f === "espeak" && !w.espeak_fallback) return false;
    if (f === "foreign" && w.category !== "foreign_or_questionable" && w.category !== "custom") return false;
    if (f === "allcaps" && w.category !== "deity_or_allcaps") return false;
    if (f === "edited" && !isEditedItem(w)) return false;
    if (f === "approved" && w.status !== "approved") return false;
    if (book && !(w.books || []).includes(book)) return false;
    if (q && !w.word.toLowerCase().includes(q)) return false;
    return true;
  });

  if (state.wordSort === "count_desc") {
    rows.sort((a, b) => b.count - a.count || a.word.localeCompare(b.word));
  } else if (state.wordSort === "alpha_asc") {
    rows.sort((a, b) => a.word.localeCompare(b.word));
  } else if (state.wordSort === "espeak_first") {
    rows.sort(
      (a, b) =>
        Number(b.espeak_fallback) - Number(a.espeak_fallback) ||
        b.count - a.count ||
        a.word.localeCompare(b.word)
    );
  }

  state.filteredWords = rows;
  document.getElementById("wordMatchCount").textContent = `${rows.length} words`;
  renderWordList();
}

function renderWordList() {
  const listEl = document.getElementById("wordList");
  listEl.innerHTML = "";
  const cap = 500;
  const slice = state.filteredWords.slice(0, cap);

  for (const item of slice) {
    const div = document.createElement("div");
    div.className = "list-item" + (state.selectedWord?.word === item.word ? " active" : "");
    const hasCustom = Boolean(item.replacement) || hasAnyVoiceOverride(item);
    const editedBadge = hasCustom ? '<span class="badge badge-edited">edited</span>' : "";
    const statusBadge =
      item.status === "approved"
        ? '<span class="badge badge-approved">approved</span>'
        : item.status === "edited"
        ? (hasCustom ? "" : '<span class="badge badge-edited">edited</span>')
        : '<span class="badge badge-pending">pending</span>';
    const fb = item.espeak_fallback ? '<span class="badge badge-espeak">espeak</span>' : "";
    const subText = item.replacement
      ? `→ ${item.replacement}`
      : `/${item.default_phonemes || ""}/`;
    div.innerHTML = `
      <div>
        <div class="list-word">${escapeHtml(item.word)}</div>
        <div class="list-sub">${escapeHtml(subText)}</div>
      </div>
      <div class="list-right">
        <span class="badge badge-count">${item.count}×</span>
        <div>${fb} ${editedBadge} ${statusBadge}</div>
      </div>
    `;
    div.addEventListener("click", () => selectWord(item));
    listEl.appendChild(div);
  }
  if (state.filteredWords.length > cap) {
    const note = document.createElement("div");
    note.className = "empty-state";
    note.textContent = `Showing first ${cap} of ${state.filteredWords.length} words — refine search or book filter to narrow down.`;
    listEl.appendChild(note);
  }
}

function selectWord(item) {
  state.selectedWord = item;
  state.sampleIdx = 0;
  document.getElementById("wordEmptyState").classList.add("hidden");
  document.getElementById("wordEditorContent").classList.remove("hidden");

  document.getElementById("edWordTitle").textContent = item.word;
  document.getElementById("edDefaultPhonemes").textContent = item.default_phonemes || "—";

  const badges = [];
  badges.push(`<span class="badge badge-count">${item.count} occurrences</span>`);
  if (item.espeak_fallback) badges.push(`<span class="badge badge-espeak">espeak fallback</span>`);
  if (item.category === "deity_or_allcaps") badges.push(`<span class="badge badge-edited">all-caps</span>`);
  if (item.replacement) badges.push(`<span class="badge badge-edited">edited: ${escapeHtml(item.replacement)}</span>`);
  else if (hasAnyVoiceOverride(item)) badges.push(`<span class="badge badge-edited">edited</span>`);
  if (item.status !== "edited") badges.push(`<span class="badge badge-${item.status}">${item.status}</span>`);
  const vo = item.voice_overrides || {};
  for (const v of Object.keys(vo)) {
    if (vo[v]) badges.push(`<span class="badge badge-edited">${v}: ${escapeHtml(vo[v])}</span>`);
  }
  document.getElementById("edBadges").innerHTML = badges.join(" ");

  loadEditorFromItem(item);
  renderSamples(item);
  renderWordList();
}

function renderSamples(item) {
  const samples = item.samples || [];
  const tabsEl = document.getElementById("sampleTabs");
  tabsEl.innerHTML = "";

  if (!samples.length) {
    document.getElementById("sampleRef").textContent = "No sample verse";
    document.getElementById("sampleText").textContent = "";
    return;
  }
  if (state.sampleIdx >= samples.length) state.sampleIdx = 0;

  samples.forEach((s, idx) => {
    const btn = document.createElement("button");
    btn.className = "sample-tab" + (idx === state.sampleIdx ? " active" : "");
    btn.textContent = s.ref;
    btn.addEventListener("click", () => {
      state.sampleIdx = idx;
      renderSamples(item);
    });
    tabsEl.appendChild(btn);
  });

  const cur = samples[state.sampleIdx];
  document.getElementById("sampleRef").textContent = `${cur.book_name} (${cur.ref})`;
  document.getElementById("sampleText").innerHTML = highlightWord(cur.text, item.word);
}

async function saveCurrentWord(status, advanceNext) {
  const item = state.selectedWord;
  if (!item) return;

  const currentIdx = state.filteredWords.findIndex((w) => w.word === item.word);
  const replacement = computeReplacementFromEditor(item);

  const res = await fetch("/api/words/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      word: item.word,
      replacement,
      target_voice: state.targetVoice,
      status,
    }),
  });
  if (!res.ok) {
    alert(await res.text());
    return;
  }
  const data = await res.json();
  Object.assign(item, data.entry);
  updateProgressStats();
  applyWordFilters();

  if (advanceNext) {
    const newIdx = state.filteredWords.findIndex((w) => w.word === item.word);
    const targetIdx = newIdx !== -1 ? newIdx + 1 : currentIdx;
    const nextItem =
      state.filteredWords[targetIdx] ||
      state.filteredWords[0] ||
      null;
    if (nextItem) {
      selectWord(nextItem);
    } else {
      state.selectedWord = null;
      document.getElementById("wordEditorContent").classList.add("hidden");
      document.getElementById("wordEmptyState").classList.remove("hidden");
    }
  } else {
    selectWord(item);
  }
}

async function resetCurrentWord() {
  const item = state.selectedWord;
  if (!item) return;
  const res = await fetch("/api/words/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ word: item.word, target_voice: state.targetVoice }),
  });
  const data = await res.json();
  Object.assign(item, data.entry);
  updateProgressStats();
  applyWordFilters();
  selectWord(item);
}

function wordTtsPayload(mode) {
  const item = state.selectedWord;
  if (!item) return null;
  const ov = computePreviewOverrideForTts(item);
  if (mode === "word") {
    return {
      text: item.word,
      word: item.word,
      override_text: ov,
      apply_dictionaries: true,
    };
  }
  const samp = (item.samples || [])[state.sampleIdx];
  const text = samp ? samp.text : item.word;
  return {
    text,
    word: item.word,
    override_text: ov,
    apply_dictionaries: true,
  };
}

// --- TAB 2: HOMOGRAPHS ---
function populateHomoLemmaDropdown() {
  const counts = {};
  for (const h of state.homographs) {
    counts[h.lemma] = (counts[h.lemma] || 0) + 1;
  }
  const sel = document.getElementById("homoLemmaFilter");
  sel.innerHTML = `<option value="">All Homographs (${state.homographs.length})</option>`;
  for (const lemma of Object.keys(counts).sort()) {
    const opt = document.createElement("option");
    opt.value = lemma;
    opt.textContent = `${lemma} (${counts[lemma]})`;
    sel.appendChild(opt);
  }
  updateHomoPredDropdown();
}

function updateHomoPredDropdown() {
  const sel = document.getElementById("homoPredFilter");
  const counts = {};
  for (const h of state.homographs) {
    if (state.homoLemma && h.lemma !== state.homoLemma) continue;
    const p = h.predicted_phonemes || "(none)";
    counts[p] = (counts[p] || 0) + 1;
  }
  sel.innerHTML = `<option value="">All Predicted Phonemes</option>`;
  for (const [ps, cnt] of Object.entries(counts).sort((a, b) => b[1] - a[1])) {
    const opt = document.createElement("option");
    opt.value = ps;
    opt.textContent = `/${ps}/ (${cnt})`;
    sel.appendChild(opt);
  }
  state.homoPred = "";
}

function applyHomoFilters() {
  const q = state.homoSearch.trim().toLowerCase();
  const rows = state.homographs.filter((h) => {
    if (state.homoLemma && h.lemma !== state.homoLemma) return false;
    if (state.homoPred && (h.predicted_phonemes || "(none)") !== state.homoPred) return false;
    if (state.homoBook && h.book_code !== state.homoBook) return false;
    const hasOv = Boolean(
      h.override &&
        (h.override.replacement ||
          Object.values(h.override.voice_overrides || {}).some(Boolean))
    );
    if (state.homoStatus === "pending" && hasOv) return false;
    if (state.homoStatus === "overridden" && !hasOv) return false;
    if (q && !h.text.toLowerCase().includes(q) && !h.ref.toLowerCase().includes(q)) return false;
    return true;
  });
  state.filteredHomographs = rows;
  document.getElementById("homoMatchCount").textContent = `${rows.length} verses`;
  renderHomoList();
}

function extractKwic(text, target, contextWords = 5) {
  const esc = target.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const reExact = new RegExp(`(?<![A-Za-z0-9_-])(${esc}(?:[’'][sS])?)(?![A-Za-z0-9_-])`);
  const reFold = new RegExp(`(?<![A-Za-z0-9_-])(${esc}(?:[’'][sS])?)(?![A-Za-z0-9_-])`, "i");
  const m = reExact.exec(text) || reFold.exec(text);
  if (!m) {
    return {
      before: "",
      tokenPrefix: "",
      match: target,
      tokenSuffix: "",
      after: text.slice(0, 70) + (text.length > 70 ? " …" : ""),
    };
  }

  const matchStart = m.index;
  const matchEnd = matchStart + m[1].length;
  const tokens = [];
  for (const tm of text.matchAll(/\S+/g)) {
    tokens.push({
      word: tm[0],
      start: tm.index,
      end: tm.index + tm[0].length,
    });
  }

  let tokIdx = tokens.findIndex((t) => matchStart >= t.start && matchStart < t.end);
  if (tokIdx === -1) tokIdx = 0;

  const targetTok = tokens[tokIdx];
  const relStart = Math.max(0, matchStart - targetTok.start);
  const relEnd = Math.min(targetTok.word.length, matchEnd - targetTok.start);
  const tokenPrefix = targetTok.word.slice(0, relStart);
  const match = targetTok.word.slice(relStart, relEnd);
  const tokenSuffix = targetTok.word.slice(relEnd);

  const beforeStartIdx = Math.max(0, tokIdx - contextWords);
  const beforeSlice = tokens.slice(beforeStartIdx, tokIdx).map((t) => t.word);
  const before = (beforeStartIdx > 0 ? "… " : "") + beforeSlice.join(" ");

  const afterEndIdx = Math.min(tokens.length, tokIdx + 1 + contextWords);
  const afterSlice = tokens.slice(tokIdx + 1, afterEndIdx).map((t) => t.word);
  const after = afterSlice.join(" ") + (afterEndIdx < tokens.length ? " …" : "");

  return { before, tokenPrefix, match, tokenSuffix, after };
}

function getHomoDisplayIpa(h) {
  const ov = h.override || {};
  const vo = ov.voice_overrides || {};
  const raw =
    ov.replacement ||
    vo[state.femaleVoice] ||
    vo[state.maleVoice] ||
    Object.values(vo).find(Boolean) ||
    "";
  if (raw) {
    const m = raw.trim().match(INLINE_IPA_RE);
    return { text: m ? m[2] : raw.trim(), overridden: true };
  }
  return { text: h.predicted_phonemes || "—", overridden: false };
}

function renderHomoList() {
  const listEl = document.getElementById("homoList");
  listEl.innerHTML = "";
  const frag = document.createDocumentFragment();
  state.filteredHomographs.forEach((h, idx) => {
    const div = document.createElement("div");
    div.className = "homo-row" + (idx === state.selectedHomoIdx ? " active" : "");
    div.dataset.idx = String(idx);
    const hasOv = Boolean(
      h.override &&
        (h.override.replacement ||
          Object.values(h.override.voice_overrides || {}).some(Boolean))
    );
    const badge = hasOv ? `<span class="badge badge-edited">overridden</span>` : "";
    const ipaInfo = getHomoDisplayIpa(h);
    const ipaClass = ipaInfo.overridden ? "kwic-ipa is-overridden" : "kwic-ipa";

    const kwic = extractKwic(h.text, h.matched_word, 5);
    div.innerHTML = `
      <span class="kwic-ref">${escapeHtml(h.ref)}</span>
      <span class="kwic-before">${escapeHtml(kwic.before)}</span>
      <span class="kwic-target">${escapeHtml(kwic.tokenPrefix)}<mark>${escapeHtml(kwic.match)}</mark> <span class="${ipaClass}">(${escapeHtml(ipaInfo.text)})</span>${escapeHtml(kwic.tokenSuffix)}</span>
      <span class="kwic-after">${escapeHtml(kwic.after)}</span>
      <span class="kwic-status">${badge}</span>
    `;
    div.addEventListener("click", () => selectHomograph(idx));
    frag.appendChild(div);
  });
  listEl.appendChild(frag);
}

function closeHomograph() {
  state.selectedHomoIdx = null;
  document.getElementById("homoWorkspace").classList.remove("has-selection");
  document.getElementById("homoEditorContent").classList.add("hidden");
  document.getElementById("homoEmptyState").classList.remove("hidden");
  document.querySelectorAll("#homoList .homo-row.active").forEach((el) => el.classList.remove("active"));
}

function selectHomograph(idx) {
  if (idx === null || idx === undefined || idx < 0 || idx >= state.filteredHomographs.length) {
    closeHomograph();
    return;
  }
  state.selectedHomoIdx = idx;
  const h = state.filteredHomographs[idx];
  document.getElementById("homoWorkspace").classList.add("has-selection");
  document.getElementById("homoEmptyState").classList.add("hidden");
  document.getElementById("homoEditorContent").classList.remove("hidden");

  document.getElementById("hEdTitle").textContent = `${h.book_name} (${h.ref})`;
  document.getElementById("hEdWord").textContent = h.matched_word;
  document.getElementById("hEdPred").textContent = `/${h.predicted_phonemes || "—"}/`;
  document.getElementById("hEdVerseText").innerHTML = highlightWord(h.text, h.matched_word);

  document.getElementById("btnHomoPrev").disabled = idx <= 0;
  document.getElementById("btnHomoNext").disabled = idx >= state.filteredHomographs.length - 1;

  const ov = h.override || {};
  const badges = [`<span class="badge badge-count">lemma: ${escapeHtml(h.lemma)}</span>`];
  if (ov.replacement) badges.push(`<span class="badge badge-edited">shared: ${escapeHtml(ov.replacement)}</span>`);
  for (const [v, val] of Object.entries(ov.voice_overrides || {})) {
    if (val) badges.push(`<span class="badge badge-edited">${v}: ${escapeHtml(val)}</span>`);
  }
  document.getElementById("hEdBadges").innerHTML = badges.join(" ");

  const curVal =
    state.homoTargetVoice === "both"
      ? ov.replacement || ""
      : (ov.voice_overrides || {})[state.homoTargetVoice] || ov.replacement || "";
  document.getElementById("hEdCustomInput").value = curVal;

  const picksEl = document.getElementById("homoQuickPicks");
  picksEl.innerHTML = "";
  const presets = state.meta.homograph_presets[h.lemma] || [];
  for (const p of presets) {
    const btn = document.createElement("button");
    btn.className = "quick-pick";
    btn.textContent = `${p.label} (/${p.ipa}/)`;
    btn.addEventListener("click", async () => {
      document.getElementById("hEdCustomInput").value = p.replacement;
      await saveHomograph(p.replacement, p.label, false);
    });
    picksEl.appendChild(btn);
  }

  document.querySelectorAll("#homoList .homo-row.active").forEach((el) => el.classList.remove("active"));
  const activeRow = document.querySelector(`#homoList .homo-row[data-idx="${idx}"]`);
  if (activeRow) {
    activeRow.classList.add("active");
    activeRow.scrollIntoView({ block: "nearest" });
  }
}

async function saveHomograph(replacementVal, note, advance) {
  if (state.selectedHomoIdx === null) return;
  const h = state.filteredHomographs[state.selectedHomoIdx];
  if (!h) return;
  const curIdx = state.selectedHomoIdx;
  const wasPendingFilter = state.homoStatus === "pending";
  const res = await fetch("/api/homographs/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ref: h.ref,
      word: h.matched_word,
      replacement: replacementVal,
      target_voice: state.homoTargetVoice,
      status: replacementVal ? "approved" : "pending",
      note: note || "",
    }),
  });
  const data = await res.json();
  h.override = data.override || {};
  applyHomoFilters();
  if (!state.filteredHomographs.length) {
    closeHomograph();
    return;
  }
  let nextIdx = curIdx;
  if (advance) {
    nextIdx = wasPendingFilter && replacementVal ? curIdx : curIdx + 1;
  }
  if (nextIdx >= state.filteredHomographs.length) {
    nextIdx = state.filteredHomographs.length - 1;
  }
  selectHomograph(nextIdx);
}

function setDefaultPlayMode(mode) {
  state.defaultPlayMode = mode;
  localStorage.setItem("bsb_play_mode", mode);
  const femaleIds = ["btnPlayWordBella", "btnPlayVerseBella", "btnHomoWordBella", "btnHomoBella"];
  const maleIds = ["btnPlayWordFenrir", "btnPlayVerseFenrir", "btnHomoWordFenrir", "btnHomoFenrir"];
  const bothIds = ["btnPlayWordBoth", "btnPlayVerseBoth", "btnHomoWordBoth", "btnHomoBoth"];
  femaleIds.forEach((id) => document.getElementById(id)?.classList.toggle("active-play", mode === "female"));
  maleIds.forEach((id) => document.getElementById(id)?.classList.toggle("active-play", mode === "male"));
  bothIds.forEach((id) => document.getElementById(id)?.classList.toggle("active-play", mode === "both"));
}

function playWithMode(payload, mode = state.defaultPlayMode) {
  if (!payload) return;
  if (mode === "male") {
    playSingle({ ...payload, voice: state.maleVoice });
  } else if (mode === "both") {
    playBothVoices(payload);
  } else {
    playSingle({ ...payload, voice: state.femaleVoice });
  }
}

function bindEvents() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  document.querySelectorAll("#wordFilterPills .pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("#wordFilterPills .pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      state.wordFilter = pill.dataset.filter;
      applyWordFilters();
      if (state.filteredWords.length) selectWord(state.filteredWords[0]);
    });
  });

  document.getElementById("wordSearch").addEventListener("input", (e) => {
    state.wordSearch = e.target.value;
    applyWordFilters();
  });
  document.getElementById("wordBookFilter").addEventListener("change", (e) => {
    state.wordBook = e.target.value;
    applyWordFilters();
  });
  document.getElementById("wordSort").addEventListener("change", (e) => {
    state.wordSort = e.target.value;
    applyWordFilters();
  });

  async function handleAddWord() {
    const inp = document.getElementById("addWordInput");
    const word = inp.value.trim();
    if (!word) return;
    const res = await fetch("/api/words/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ word }),
    });
    if (!res.ok) {
      alert(await res.text());
      return;
    }
    const data = await res.json();
    const newItem = data.item;
    const existing = state.words.find((w) => w.word === newItem.word);
    if (existing) {
      Object.assign(existing, newItem);
    } else {
      state.words.push(newItem);
    }
    inp.value = "";
    state.wordFilter = "all";
    document.querySelectorAll("#wordFilterPills .pill").forEach((p) => {
      p.classList.toggle("active", p.dataset.filter === "all");
    });
    state.wordSearch = newItem.word;
    document.getElementById("wordSearch").value = newItem.word;
    updateProgressStats();
    applyWordFilters();
    selectWord(existing || newItem);
  }

  document.getElementById("btnAddWord").addEventListener("click", handleAddWord);
  document.getElementById("addWordInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      handleAddWord();
    }
  });

  document.querySelectorAll("#targetVoiceGroup .seg-btn").forEach((b) => {
    b.addEventListener("click", () => setTargetVoice(b.dataset.voice));
  });
  document.querySelectorAll("#inputModeGroup .seg-btn").forEach((b) => {
    b.addEventListener("click", () => setInputMode(b.dataset.mode, true));
  });
  document.getElementById("edPhonemeInput").addEventListener("input", updateKokoroPreview);

  document.getElementById("btnPlayWordFenrir").addEventListener("click", () => {
    setDefaultPlayMode("male");
    playWithMode(wordTtsPayload("word"), "male");
  });
  document.getElementById("btnPlayWordBella").addEventListener("click", () => {
    setDefaultPlayMode("female");
    playWithMode(wordTtsPayload("word"), "female");
  });
  document.getElementById("btnPlayWordBoth").addEventListener("click", () => {
    setDefaultPlayMode("both");
    playWithMode(wordTtsPayload("word"), "both");
  });

  document.getElementById("btnPlayVerseFenrir").addEventListener("click", () => {
    setDefaultPlayMode("male");
    playWithMode(wordTtsPayload("verse"), "male");
  });
  document.getElementById("btnPlayVerseBella").addEventListener("click", () => {
    setDefaultPlayMode("female");
    playWithMode(wordTtsPayload("verse"), "female");
  });
  document.getElementById("btnPlayVerseBoth").addEventListener("click", () => {
    setDefaultPlayMode("both");
    playWithMode(wordTtsPayload("verse"), "both");
  });

  document.getElementById("btnSaveDraft").addEventListener("click", () => saveCurrentWord("edited", false));
  document.getElementById("btnResetWord").addEventListener("click", resetCurrentWord);
  document.getElementById("btnApproveNext").addEventListener("click", () => saveCurrentWord("approved", true));

  // Tab 2 events
  document.getElementById("homoLemmaFilter").addEventListener("change", (e) => {
    state.homoLemma = e.target.value;
    updateHomoPredDropdown();
    applyHomoFilters();
    closeHomograph();
  });
  document.getElementById("homoPredFilter").addEventListener("change", (e) => {
    state.homoPred = e.target.value;
    applyHomoFilters();
    closeHomograph();
  });
  document.getElementById("homoStatusFilter").addEventListener("change", (e) => {
    state.homoStatus = e.target.value;
    applyHomoFilters();
    closeHomograph();
  });
  document.getElementById("homoBookFilter").addEventListener("change", (e) => {
    state.homoBook = e.target.value;
    applyHomoFilters();
    closeHomograph();
  });
  document.getElementById("homoSearch").addEventListener("input", (e) => {
    state.homoSearch = e.target.value;
    applyHomoFilters();
    closeHomograph();
  });
  document.querySelectorAll("#homoTargetVoiceGroup .seg-btn").forEach((b) => {
    b.addEventListener("click", () => {
      state.homoTargetVoice = b.dataset.voice;
      document.querySelectorAll("#homoTargetVoiceGroup .seg-btn").forEach((x) =>
        x.classList.toggle("active", x.dataset.voice === state.homoTargetVoice)
      );
      if (state.selectedHomoIdx !== null) selectHomograph(state.selectedHomoIdx);
    });
  });

  const homoWordPayload = () => {
    if (state.selectedHomoIdx === null) return null;
    const h = state.filteredHomographs[state.selectedHomoIdx];
    if (!h) return null;
    const ov = document.getElementById("hEdCustomInput").value.trim();
    const effectiveOv =
      ov || (h.predicted_phonemes ? `[${h.matched_word}](/${h.predicted_phonemes}/)` : "");
    return {
      text: h.matched_word,
      word: h.matched_word,
      override_text: effectiveOv,
      ref: h.ref,
      apply_dictionaries: true,
    };
  };
  const homoTtsPayload = () => {
    if (state.selectedHomoIdx === null) return null;
    const h = state.filteredHomographs[state.selectedHomoIdx];
    if (!h) return null;
    const ov = document.getElementById("hEdCustomInput").value.trim();
    return {
      text: h.text,
      word: h.matched_word,
      override_text: ov,
      ref: h.ref,
      apply_dictionaries: true,
    };
  };
  document.getElementById("btnHomoWordFenrir").addEventListener("click", () => {
    setDefaultPlayMode("male");
    playWithMode(homoWordPayload(), "male");
  });
  document.getElementById("btnHomoWordBella").addEventListener("click", () => {
    setDefaultPlayMode("female");
    playWithMode(homoWordPayload(), "female");
  });
  document.getElementById("btnHomoWordBoth").addEventListener("click", () => {
    setDefaultPlayMode("both");
    playWithMode(homoWordPayload(), "both");
  });
  document.getElementById("btnHomoFenrir").addEventListener("click", () => {
    setDefaultPlayMode("male");
    playWithMode(homoTtsPayload(), "male");
  });
  document.getElementById("btnHomoBella").addEventListener("click", () => {
    setDefaultPlayMode("female");
    playWithMode(homoTtsPayload(), "female");
  });
  document.getElementById("btnHomoBoth").addEventListener("click", () => {
    setDefaultPlayMode("both");
    playWithMode(homoTtsPayload(), "both");
  });
  document.getElementById("btnHomoPrev").addEventListener("click", () => {
    if (state.selectedHomoIdx !== null && state.selectedHomoIdx > 0) {
      selectHomograph(state.selectedHomoIdx - 1);
    }
  });
  document.getElementById("btnHomoNext").addEventListener("click", () => {
    if (
      state.selectedHomoIdx !== null &&
      state.selectedHomoIdx < state.filteredHomographs.length - 1
    ) {
      selectHomograph(state.selectedHomoIdx + 1);
    }
  });
  document.getElementById("btnHomoClose").addEventListener("click", closeHomograph);
  document.getElementById("btnHomoSave").addEventListener("click", () => {
    const val = document.getElementById("hEdCustomInput").value.trim();
    saveHomograph(val, "custom", true);
  });
  document.getElementById("btnHomoClear").addEventListener("click", () => {
    document.getElementById("hEdCustomInput").value = "";
    saveHomograph("", "", false);
  });

  // Keyboard shortcuts
  document
    .querySelectorAll(".btn-play, .btn-play-both, .pill, .seg-btn, .sample-tab")
    .forEach((btn) => {
      btn.addEventListener("click", () => btn.blur());
    });

  document.addEventListener("keydown", (e) => {
    const activeTab = document.querySelector(".tab-btn.active")?.dataset.tab;
    if (!activeTab) return;
    const activeEl = document.activeElement;
    const tag = activeEl?.tagName;
    const id = activeEl?.id || "";

    if (activeTab === "names" && state.selectedWord) {
      if (e.ctrlKey && !e.metaKey && !e.altKey) {
        const sym = IPA_SHORTCUT_MAP[e.key.toLowerCase()];
        if (sym) {
          e.preventDefault();
          insertAtCursor(sym, "edPhonemeInput");
          return;
        }
      }
      if (
        e.key === "Enter" &&
        id !== "wordSearch" &&
        id !== "addWordInput" &&
        id !== "btnAddWord" &&
        id !== "btnSaveDraft" &&
        id !== "btnResetWord" &&
        tag !== "SELECT" &&
        tag !== "TEXTAREA"
      ) {
        e.preventDefault();
        saveCurrentWord("approved", true);
        return;
      }
      if (
        e.code === "Space" &&
        ((id === "edPhonemeInput" && state.inputMode === "ipa") ||
          !["INPUT", "TEXTAREA", "SELECT"].includes(tag))
      ) {
        e.preventDefault();
        playWithMode(wordTtsPayload(e.shiftKey ? "verse" : "word"));
      }
    } else if (activeTab === "homographs" && state.selectedHomoIdx !== null) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeHomograph();
        return;
      }
      if (e.ctrlKey && !e.metaKey && !e.altKey) {
        const sym = IPA_SHORTCUT_MAP[e.key.toLowerCase()];
        if (sym && id === "hEdCustomInput") {
          e.preventDefault();
          insertAtCursor(sym, "hEdCustomInput");
          return;
        }
      }
      if (
        e.key === "Enter" &&
        id !== "homoSearch" &&
        id !== "btnHomoClear" &&
        id !== "btnHomoClose" &&
        id !== "btnHomoPrev" &&
        id !== "btnHomoNext" &&
        tag !== "SELECT" &&
        tag !== "TEXTAREA"
      ) {
        e.preventDefault();
        const val = document.getElementById("hEdCustomInput").value.trim();
        saveHomograph(val, "custom", true);
        return;
      }
      if (
        e.code === "Space" &&
        (!["INPUT", "TEXTAREA", "SELECT"].includes(tag) ||
          (id === "hEdCustomInput" &&
            (!activeEl.value.trim() || activeEl.value.trim().startsWith("["))))
      ) {
        e.preventDefault();
        playWithMode(e.shiftKey ? homoTtsPayload() : homoWordPayload());
      }
    }
  });
}

function applyMaleVoice(newMale) {
  const prevMale = state.maleVoice;
  state.maleVoice = newMale;
  localStorage.setItem("bsb_male_voice", newMale);

  document.getElementById("brandSubtitle").textContent =
    `Kokoro-82M · American English · ${state.femaleVoice} (default) & ${newMale}`;
  document.getElementById("btnPlayWordFenrir").textContent = newMale;
  document.getElementById("btnPlayVerseFenrir").textContent = newMale;
  document.getElementById("btnHomoWordFenrir").textContent = newMale;
  document.getElementById("btnHomoFenrir").textContent = newMale;

  const tMale = document.getElementById("btnTargetMale");
  tMale.dataset.voice = newMale;
  tMale.textContent = `${newMale} only`;
  if (state.targetVoice === prevMale) {
    setTargetVoice(newMale);
  }

  const hMale = document.getElementById("btnHomoTargetMale");
  hMale.dataset.voice = newMale;
  hMale.textContent = `${newMale} only`;
  if (state.homoTargetVoice === prevMale) {
    state.homoTargetVoice = newMale;
    if (state.selectedHomoIdx !== null) selectHomograph(state.selectedHomoIdx);
  }
}

async function init() {
  buildIpaBar("ipaBar", "edPhonemeInput");
  buildIpaBar("homoIpaBar", "hEdCustomInput");
  bindEvents();

  const [metaRes, wordsRes, homoRes] = await Promise.all([
    fetch("/api/meta"),
    fetch("/api/words"),
    fetch("/api/homographs"),
  ]);
  state.meta = await metaRes.json();
  state.femaleVoice = state.meta.female_voice || "af_bella";
  const maleVoices = state.meta.male_voices || ["am_fenrir"];
  if (!maleVoices.includes(state.maleVoice)) {
    state.maleVoice = maleVoices[0];
  }
  const maleSel = document.getElementById("maleVoiceSelect");
  maleSel.innerHTML = maleVoices
    .map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`)
    .join("");
  maleSel.value = state.maleVoice;
  maleSel.addEventListener("change", (e) => applyMaleVoice(e.target.value));
  applyMaleVoice(state.maleVoice);
  setDefaultPlayMode(state.defaultPlayMode);

  state.words = (await wordsRes.json()).words;
  state.homographs = (await homoRes.json()).homographs;

  const bookOpts = state.meta.books
    .map((b) => `<option value="${b.code}">${b.code} — ${escapeHtml(b.name)}</option>`)
    .join("");
  document.getElementById("wordBookFilter").innerHTML = `<option value="">All Books</option>${bookOpts}`;
  document.getElementById("homoBookFilter").innerHTML = `<option value="">All Books</option>${bookOpts}`;

  updateProgressStats();
  applyWordFilters();
  if (state.filteredWords.length) selectWord(state.filteredWords[0]);

  populateHomoLemmaDropdown();
  applyHomoFilters();
}

init();
