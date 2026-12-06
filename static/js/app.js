/**
 * OLLM — Otus' Languages Learned from Music
 * Default Live SSE Streaming, Edge Neural TTS, and Universal Morphology
 */

document.addEventListener('DOMContentLoaded', () => {
  // DOM Elements
  const btnThemeToggle = document.getElementById('btnThemeToggle');
  const themeIcon = document.getElementById('themeIcon');
  const themeLabel = document.getElementById('themeLabel');
  
  const songTitleInput = document.getElementById('songTitleInput');
  const artistInput = document.getElementById('artistInput');
  const languageSelect = document.getElementById('languageSelect');
  const lyricsInput = document.getElementById('lyricsInput');
  const modelSelect = document.getElementById('modelSelect');
  const voiceSelect = document.getElementById('voiceSelect');
  const compressionBadge = document.getElementById('compressionBadge');
  
  const btnTranslate = document.getElementById('btnTranslate');
  const btnTranslateText = document.getElementById('btnTranslateText');
  const btnCancel = document.getElementById('btnCancel');
  const btnCancelInLoader = document.getElementById('btnCancelInLoader');
  const btnClearForm = document.getElementById('btnClearForm');
  const btnPasteClipboard = document.getElementById('btnPasteClipboard');
  const customModelInput = document.getElementById('customModelInput');
  
  const loadingCard = document.getElementById('loadingCard');
  const loadingStatusText = document.getElementById('loadingStatusText');
  const loadingSubText = document.getElementById('loadingSubText');
  const liveStreamSnippet = document.getElementById('liveStreamSnippet');
  
  const resultsWrapper = document.getElementById('resultsWrapper');
  const breakdownSectionsContainer = document.getElementById('breakdownSectionsContainer');
  
  const resultTitle = document.getElementById('resultTitle');
  const resultSubtitle = document.getElementById('resultSubtitle');
  
  const caseListContainer = document.getElementById('caseListContainer');
  const vocabTableBody = document.getElementById('vocabTableBody');
  const vocabCount = document.getElementById('vocabCount');
  const flashcardsContainer = document.getElementById('flashcardsContainer');
  const contextText = document.getElementById('contextText');
  
  const btnExportHtml = document.getElementById('btnExportHtml');
  const btnCopyMarkdown = document.getElementById('btnCopyMarkdown');
  const btnExportAnki = document.getElementById('btnExportAnki');
  const btnHistory = document.getElementById('btnHistory');
  
  // Word Inspector Modal Elements
  const wordInspectorModal = document.getElementById('wordInspectorModal');
  const btnInspectorClose = document.getElementById('btnInspectorClose');
  const inspWord = document.getElementById('inspWord');
  const inspLemma = document.getElementById('inspLemma');
  const inspGrammar = document.getElementById('inspGrammar');
  const inspTrans = document.getElementById('inspTrans');
  const btnInspSpeak = document.getElementById('btnInspSpeak');
  const wikEntriesContainer = document.getElementById('wikEntriesContainer');
  const wikLoader = document.getElementById('wikLoader');
  
  const toastMsg = document.getElementById('toastMsg');
  const sourceLangTag = document.getElementById('sourceLangTag');
  const headerTokenCount = document.getElementById('headerTokenCount');
  const chkRepeatCompression = document.getElementById('chkRepeatCompression');
  const tagHelperStrip = document.getElementById('tagHelperStrip');

  // Grounding Toggles Elements
  const chkCulturalContext = document.getElementById('chkCulturalContext');
  const chkWikipediaGrounding = document.getElementById('chkWikipediaGrounding');
  const chkDdgGrounding = document.getElementById('chkDdgGrounding');
  const lblWikiGrounding = document.getElementById('lblWikiGrounding');
  const lblDdgGrounding = document.getElementById('lblDdgGrounding');
  const groundingStatusBadge = document.getElementById('groundingStatusBadge');

  // Error Alert Elements
  const errorAlertCard = document.getElementById('errorAlertCard');
  const errorAlertMessage = document.getElementById('errorAlertMessage');
  const btnDismissError = document.getElementById('btnDismissError');
  const btnDismissError2 = document.getElementById('btnDismissError2');
  const btnRetryWithGemini = document.getElementById('btnRetryWithGemini');
  
  const btnRegenerate = document.getElementById('btnRegenerate');

  let currentBreakdownData = null;

  // Model output, dictionary text, and web-research snippets are untrusted:
  // escape them before they go anywhere near innerHTML.
  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, ch => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[ch]));
  }
  let currentActiveWord = null;
  let currentAbortController = null;
  let currentAudio = null;

  // ---- Modal handling: focus moves into the dialog, Escape / backdrop close it,
  // ---- and focus returns to whatever opened it.
  const openModals = [];

  function openModal(modalEl, focusEl) {
    if (!modalEl) return;
    if (!openModals.some(m => m.el === modalEl)) {
      openModals.push({ el: modalEl, returnFocus: document.activeElement });
    }
    modalEl.style.display = 'flex';
    const target = focusEl || modalEl.querySelector('button, input, select, textarea, [tabindex]');
    if (target) target.focus();
  }

  function closeModal(modalEl) {
    if (!modalEl) return;
    modalEl.style.display = 'none';
    const idx = openModals.findIndex(m => m.el === modalEl);
    if (idx !== -1) {
      const [entry] = openModals.splice(idx, 1);
      if (entry.returnFocus && document.contains(entry.returnFocus)) entry.returnFocus.focus();
    }
  }

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && openModals.length > 0) {
      e.preventDefault();
      closeModal(openModals[openModals.length - 1].el);
    }
  });

  function updateGroundingState() {
    const masterEnabled = chkCulturalContext ? chkCulturalContext.checked : true;
    const wikiEnabled = chkWikipediaGrounding ? chkWikipediaGrounding.checked : true;
    const ddgEnabled = chkDdgGrounding ? chkDdgGrounding.checked : true;

    if (chkWikipediaGrounding) chkWikipediaGrounding.disabled = !masterEnabled;
    if (chkDdgGrounding) chkDdgGrounding.disabled = !masterEnabled;
    if (lblWikiGrounding) lblWikiGrounding.classList.toggle('disabled', !masterEnabled);
    if (lblDdgGrounding) lblDdgGrounding.classList.toggle('disabled', !masterEnabled);

    if (!groundingStatusBadge) return;

    if (!masterEnabled) {
      groundingStatusBadge.textContent = '❌ Context Disabled';
      groundingStatusBadge.style.color = 'var(--muted)';
      groundingStatusBadge.style.borderColor = 'var(--border-subtle)';
    } else if (wikiEnabled && ddgEnabled) {
      groundingStatusBadge.textContent = '⚡ Multi-Source Cross-Validation';
      groundingStatusBadge.style.color = 'var(--accent-warm)';
      groundingStatusBadge.style.borderColor = 'rgba(var(--accent-warm-rgb), 0.3)';
    } else if (wikiEnabled && !ddgEnabled) {
      groundingStatusBadge.textContent = '📖 Wikipedia Grounding';
      groundingStatusBadge.style.color = '#61afef';
      groundingStatusBadge.style.borderColor = 'rgba(97, 175, 239, 0.3)';
    } else if (!wikiEnabled && ddgEnabled) {
      groundingStatusBadge.textContent = '🦆 DuckDuckGo Search';
      groundingStatusBadge.style.color = '#e5c07b';
      groundingStatusBadge.style.borderColor = 'rgba(229, 192, 123, 0.3)';
    } else {
      groundingStatusBadge.textContent = '🧠 Pure Parametric AI Knowledge';
      groundingStatusBadge.style.color = '#98c379';
      groundingStatusBadge.style.borderColor = 'rgba(152, 195, 121, 0.3)';
    }
  }

  if (chkCulturalContext) {
    chkCulturalContext.addEventListener('change', () => {
      localStorage.setItem('enable_cultural_context', chkCulturalContext.checked);
      updateGroundingState();
    });
  }
  if (chkWikipediaGrounding) {
    chkWikipediaGrounding.addEventListener('change', () => {
      localStorage.setItem('use_wikipedia_grounding', chkWikipediaGrounding.checked);
      updateGroundingState();
    });
  }
  if (chkDdgGrounding) {
    chkDdgGrounding.addEventListener('change', () => {
      localStorage.setItem('use_ddg_grounding', chkDdgGrounding.checked);
      updateGroundingState();
    });
  }

  // Restore saved preferences
  if (localStorage.getItem('enable_cultural_context') !== null) {
    chkCulturalContext.checked = localStorage.getItem('enable_cultural_context') === 'true';
  }
  if (localStorage.getItem('use_wikipedia_grounding') !== null) {
    chkWikipediaGrounding.checked = localStorage.getItem('use_wikipedia_grounding') === 'true';
  }
  if (localStorage.getItem('use_ddg_grounding') !== null) {
    chkDdgGrounding.checked = localStorage.getItem('use_ddg_grounding') === 'true';
  }
  updateGroundingState();

  function showErrorAlert(message, rawText = '') {
    if (!errorAlertCard || !errorAlertMessage) return;
    let fullMsg = message || 'Unknown model error.';
    if (rawText) {
      fullMsg += `\n\n--- Output Snippet ---\n${rawText}`;
    }
    errorAlertMessage.textContent = fullMsg;
    errorAlertCard.style.display = 'block';
    errorAlertCard.scrollIntoView({ behavior: 'smooth' });
  }

  function dismissErrorAlert() {
    if (errorAlertCard) errorAlertCard.style.display = 'none';
  }

  if (btnDismissError) btnDismissError.addEventListener('click', dismissErrorAlert);
  if (btnDismissError2) btnDismissError2.addEventListener('click', dismissErrorAlert);
  if (btnRetryWithGemini) {
    btnRetryWithGemini.addEventListener('click', () => {
      dismissErrorAlert();
      modelSelect.value = 'gemini-3.5-flash-lite';
      localStorage.setItem('selected_model', 'gemini-3.5-flash-lite');
      startStreamingTranslation();
    });
  }

  const LANG_VOICES_MAP = {
    'Russian': [
      { id: 'ru-RU-SvetlanaNeural', name: 'Svetlana (Neural RU Female)' },
      { id: 'ru-RU-DmitryNeural', name: 'Dmitry (Neural RU Male)' }
    ],
    'Turkish': [
      { id: 'tr-TR-EmelNeural', name: 'Emel (Neural TR Female)' },
      { id: 'tr-TR-AhmetNeural', name: 'Ahmet (Neural TR Male)' }
    ],
    'Japanese': [
      { id: 'ja-JP-NanamiNeural', name: 'Nanami (Neural JA Female)' },
      { id: 'ja-JP-KeitaNeural', name: 'Keita (Neural JA Male)' }
    ],
    'Spanish': [
      { id: 'es-ES-ElviraNeural', name: 'Elvira (Neural ES Female)' },
      { id: 'es-ES-AlvaroNeural', name: 'Alvaro (Neural ES Male)' }
    ],
    'French': [
      { id: 'fr-FR-DeniseNeural', name: 'Denise (Neural FR Female)' },
      { id: 'fr-FR-HenriNeural', name: 'Henri (Neural FR Male)' }
    ],
    'German': [
      { id: 'de-DE-KatjaNeural', name: 'Katja (Neural DE Female)' },
      { id: 'de-DE-ConradNeural', name: 'Conrad (Neural DE Male)' }
    ],
    'Italian': [
      { id: 'it-IT-ElsaNeural', name: 'Elsa (Neural IT Female)' },
      { id: 'it-IT-DiegoNeural', name: 'Diego (Neural IT Male)' }
    ],
    'Korean': [
      { id: 'ko-KR-SunHiNeural', name: 'Sun-Hi (Neural KO Female)' },
      { id: 'ko-KR-InJoonNeural', name: 'InJoon (Neural KO Male)' }
    ],
    'Chinese': [
      { id: 'zh-CN-XiaoxiaoNeural', name: 'Xiaoxiao (Neural ZH Female)' },
      { id: 'zh-CN-YunjianNeural', name: 'Yunjian (Neural ZH Male)' }
    ],
    'Ukrainian': [
      { id: 'uk-UA-PolinaNeural', name: 'Polina (Neural UK Female)' },
      { id: 'uk-UA-OstapNeural', name: 'Ostap (Neural UK Male)' }
    ],
    'Polish': [
      { id: 'pl-PL-ZofiaNeural', name: 'Zofia (Neural PL Female)' },
      { id: 'pl-PL-MarekNeural', name: 'Marek (Neural PL Male)' }
    ],
    'Swedish': [
      { id: 'sv-SE-SofieNeural', name: 'Sofie (Neural SV Female)' },
      { id: 'sv-SE-MattiasNeural', name: 'Mattias (Neural SV Male)' }
    ],
    'Arabic': [
      { id: 'ar-SA-ZariyahNeural', name: 'Zariyah (Neural AR Female)' },
      { id: 'ar-SA-HamedNeural', name: 'Hamed (Neural AR Male)' }
    ],
    'Portuguese': [
      { id: 'pt-BR-FranciscaNeural', name: 'Francisca (Neural PT Female)' },
      { id: 'pt-PT-RaquelNeural', name: 'Raquel (Neural PT Female)' }
    ],
    'English': [
      { id: 'en-US-JennyNeural', name: 'Jenny (Neural EN Female)' },
      { id: 'en-US-GuyNeural', name: 'Guy (Neural EN Male)' }
    ],
    'Other': [
      { id: 'en-US-JennyNeural', name: 'Jenny (Neural EN Female)' },
      { id: 'ru-RU-SvetlanaNeural', name: 'Svetlana (Neural RU Female)' }
    ]
  };

  const LANG_TAGS_MAP = {
    'Russian': ['[Интро]', '[Куплет 1]', '[Припев]', '[Куплет 2]', '[Предприпев]', '[Бридж]', '[Аутро]'],
    'Ukrainian': ['[Інтро]', '[Куплет 1]', '[Приспів]', '[Куплет 2]', '[Бридж]', '[Аутро]'],
    'Turkish': ['[Giriş]', '[Kıta 1]', '[Nakarat]', '[Kıta 2]', '[Köprü]', '[Çıkış]'],
    'Spanish': ['[Intro]', '[Verso 1]', '[Estribillo]', '[Verso 2]', '[Puente]', '[Outro]'],
    'French': ['[Intro]', '[Couplet 1]', '[Refrain]', '[Couplet 2]', '[Pont]', '[Outro]'],
    'German': ['[Intro]', '[Strophe 1]', '[Refrain]', '[Strophe 2]', '[Bridge]', '[Outro]'],
    'Italian': ['[Intro]', '[Strofa 1]', '[Ritornello]', '[Strofa 2]', '[Ponte]', '[Outro]'],
    'Polish': ['[Intro]', '[Zwrotka 1]', '[Refren]', '[Zwrotka 2]', '[Bridge]', '[Outro]'],
    'Swedish': ['[Intro]', '[Vers 1]', '[Refräng]', '[Vers 2]', '[Brygga]', '[Outro]'],
    'Portuguese': ['[Intro]', '[Verso 1]', '[Refrão]', '[Verso 2]', '[Ponte]', '[Outro]'],
    'Other': ['[Intro]', '[Verse 1]', '[Chorus]', '[Verse 2]', '[Bridge]', '[Outro]']
  };

  // =========================================================================
  // 1. THEME TOGGLING (Dark Manuscript / Warm Parchment)
  // =========================================================================
  const savedTheme = localStorage.getItem('manuscript_theme') || 'dark';
  applyTheme(savedTheme);

  btnThemeToggle.addEventListener('click', () => {
    const currentTheme = document.documentElement.getAttribute('data-theme') || 'dark';
    const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
    applyTheme(newTheme);
    localStorage.setItem('manuscript_theme', newTheme);
  });

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    if (theme === 'light') {
      themeIcon.textContent = '🌙';
      themeLabel.textContent = 'Manuscript';
    } else {
      themeIcon.textContent = '🕯️';
      themeLabel.textContent = 'Parchment';
    }
  }

  // =========================================================================
  // 2. WORKBENCH ACTIONS & MULTI-LANGUAGE DYNAMICS
  // =========================================================================
  function updateLiveTokenCount(completionTokens = 0) {
    const text = (lyricsInput.value || '').trim();
    const estPromptTokens = text ? Math.ceil(text.length / 3.2) + 220 : 0;
    const total = estPromptTokens + completionTokens;
    if (headerTokenCount) {
      headerTokenCount.textContent = total > 0 ? total.toLocaleString() : '0';
    }
  }

  function showRealTokenCount(usage) {
    if (!headerTokenCount || !usage) return;
    const total = usage.totalTokens || ((usage.promptTokens || 0) + (usage.completionTokens || 0) + (usage.thinkingTokens || 0));
    if (!total) return;
    headerTokenCount.textContent = total.toLocaleString();
    headerTokenCount.title = `Reported by provider — prompt: ${usage.promptTokens || 0}, output: ${usage.completionTokens || 0}, thinking: ${usage.thinkingTokens || 0}`;
  }

  function updateLanguageControls() {
    const lang = languageSelect.value;
    if (sourceLangTag) sourceLangTag.textContent = lang;

    // 1. Update Voice Dropdown
    const voices = LANG_VOICES_MAP[lang] || LANG_VOICES_MAP['Other'];
    if (voiceSelect && voices) {
      voiceSelect.innerHTML = '';
      voices.forEach(v => {
        const opt = document.createElement('option');
        opt.value = v.id;
        opt.textContent = v.name;
        voiceSelect.appendChild(opt);
      });
    }

    // 2. Update Dynamic Section Tag Helpers
    const tags = LANG_TAGS_MAP[lang] || LANG_TAGS_MAP['Other'];
    if (tagHelperStrip && tags) {
      tagHelperStrip.innerHTML = '<span class="tag-helper-label">Insert Section:</span>';
      tags.forEach(t => {
        const btn = document.createElement('button');
        btn.className = 'tag-btn';
        btn.setAttribute('data-tag', t);
        btn.textContent = t;
        btn.addEventListener('click', () => {
          insertTextAtCursor(lyricsInput, t + '\n');
          updateCompressionStats();
          updateLiveTokenCount();
        });
        tagHelperStrip.appendChild(btn);
      });
    }

    updateLiveTokenCount();
  }

  languageSelect.addEventListener('change', updateLanguageControls);

  lyricsInput.addEventListener('input', () => {
    updateCompressionStats();
    updateLiveTokenCount();
  });

  if (chkRepeatCompression) {
    chkRepeatCompression.addEventListener('change', () => {
      updateCompressionStats();
    });
  }

  btnClearForm.addEventListener('click', () => {
    songTitleInput.value = '';
    artistInput.value = '';
    lyricsInput.value = '';
    updateCompressionStats();
    updateLiveTokenCount();
  });

  btnPasteClipboard.addEventListener('click', async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        lyricsInput.value = text;
        updateCompressionStats();
        updateLiveTokenCount();
        showToast('Pasted lyrics from clipboard.');
      }
    } catch (e) {
      showToast('Please paste directly into the textarea.');
    }
  });

  const chkStanzaMode = document.getElementById('chkStanzaMode');
  if (chkStanzaMode) {
    chkStanzaMode.checked = localStorage.getItem('stanza_mode') === 'true';
    chkStanzaMode.addEventListener('change', () => localStorage.setItem('stanza_mode', chkStanzaMode.checked));
  }

  const btnFindLyrics = document.getElementById('btnFindLyrics');
  const btnNowPlaying = document.getElementById('btnNowPlaying');

  // Looks up lyrics for the title / artist in the form. Returns true when lyrics were filled in.
  async function findLyrics({ confirmReplace = true } = {}) {
    const title = songTitleInput.value.trim();
    const artist = artistInput.value.trim();
    if (!title) {
      showToast('Enter the song title (and ideally the artist) first.');
      songTitleInput.focus();
      return false;
    }
    if (confirmReplace && lyricsInput.value.trim() && !confirm('Replace the lyrics currently in the box?')) return false;

    if (btnFindLyrics) btnFindLyrics.disabled = true;
    try {
      const res = await fetch(`/api/find-lyrics?title=${encodeURIComponent(title)}&artist=${encodeURIComponent(artist)}&lang=${encodeURIComponent(languageSelect.value)}`);
      const data = await res.json();
      if (data.found) {
        lyricsInput.value = data.lyrics;
        // Use the names the lyrics were found under (not what was typed) from here on:
        // they go to the translation, the research, and the saved history entry.
        if (data.title) songTitleInput.value = data.title;
        if (data.artist) artistInput.value = data.artist;
        // Switch the language selector to what the lyrics are written in, when it is one of the listed languages.
        if (data.language && data.language !== languageSelect.value
            && Array.from(languageSelect.options).some(o => o.value === data.language)) {
          languageSelect.value = data.language;
          updateLanguageControls();
        }
        updateCompressionStats();
        updateLiveTokenCount();
        showToast(`Found "${data.title}" by ${data.artist || 'unknown artist'} on ${data.source || 'LRCLIB'} — check it is the right song.`);
        return true;
      }
      showToast(data.message || 'No lyrics found.');
    } catch (e) {
      showToast(`Lyrics lookup failed: ${e.message}`);
    } finally {
      if (btnFindLyrics) btnFindLyrics.disabled = false;
    }
    return false;
  }

  if (btnFindLyrics) btnFindLyrics.addEventListener('click', () => findLyrics());

  // ListenBrainz / Libre.fm / Last.fm: fill in the track being played (or played last) and fetch its lyrics.
  // `automatic` is the page-load pull, which never overwrites anything already typed.
  async function pullNowPlaying({ automatic = false } = {}) {
    const formIsEmpty = !songTitleInput.value.trim() && !artistInput.value.trim() && !lyricsInput.value.trim();
    if (automatic && !formIsEmpty) return;
    if (btnNowPlaying) btnNowPlaying.disabled = true;
    try {
      const res = await fetch('/api/now-playing');
      const track = await res.json();
      if (!track.found) {
        if (!automatic) showToast(track.message || 'No recent track found.');
        return;
      }
      const sameSong = songTitleInput.value.trim() === track.title && artistInput.value.trim() === track.artist;
      if (!automatic && !sameSong && lyricsInput.value.trim()
          && !confirm(`Replace the current song with "${track.title}" by ${track.artist}?`)) return;

      songTitleInput.value = track.title;
      artistInput.value = track.artist;
      if (!sameSong) lyricsInput.value = '';
      updateCompressionStats();
      updateLiveTokenCount();
      const found = await findLyrics({ confirmReplace: false });
      if (!found) {
        showToast(`${track.nowPlaying ? 'Now playing' : 'Last played'} on ${track.source}: "${track.title}" by ${track.artist} — no lyrics found, paste them in.`);
      }
    } catch (e) {
      if (!automatic) showToast(`Now-playing lookup failed: ${e.message}`);
    } finally {
      if (btnNowPlaying) btnNowPlaying.disabled = false;
    }
  }

  if (btnNowPlaying) btnNowPlaying.addEventListener('click', () => pullNowPlaying());

  function updateCompressionStats() {
    const isEnabled = !chkRepeatCompression || chkRepeatCompression.checked;
    const text = lyricsInput.value;

    if (!isEnabled) {
      compressionBadge.textContent = '⚡ Repeat Compression: Disabled';
      compressionBadge.style.opacity = '0.6';
      return;
    }

    compressionBadge.style.opacity = '1';
    if (!text.trim()) {
      compressionBadge.textContent = '⚡ Repeat Compression: Active';
      return;
    }

    // Mirrors the server: every distinct line is sent to the model only once.
    const seen = new Set();
    let lineCount = 0;
    let duplicateCount = 0;
    text.split('\n').forEach(raw => {
      const trimmed = raw.trim();
      if (!trimmed || (trimmed.startsWith('[') && trimmed.endsWith(']'))) return;
      lineCount++;
      const norm = trimmed.replace(/^[«\"\(]+|[»\"\)]+$/g, '').trim().toLowerCase() || trimmed;
      if (seen.has(norm)) duplicateCount++;
      else seen.add(norm);
    });
    if (duplicateCount > 0) {
      compressionBadge.textContent = `⚡ ${duplicateCount} of ${lineCount} lines are repeats (translated once)`;
    } else {
      compressionBadge.textContent = `⚡ Repeat Compression: Active (${lineCount} lines)`;
    }
  }

  function insertTextAtCursor(textarea, text) {
    const start = textarea.selectionStart;
    const end = textarea.selectionEnd;
    const val = textarea.value;
    textarea.value = val.substring(0, start) + text + val.substring(end);
    textarea.focus();
    textarea.selectionStart = textarea.selectionEnd = start + text.length;
  }

  // =========================================================================
  // 3. TRANSLATION (LIVE STREAMING BY DEFAULT WITH CANCEL SUPPORT)
  // =========================================================================
  btnTranslate.addEventListener('click', () => startStreamingTranslation());
  if (btnRegenerate) {
    btnRegenerate.addEventListener('click', () => startStreamingTranslation({ forceRefresh: true }));
  }
  btnCancel.addEventListener('click', cancelOngoingTranslation);
  btnCancelInLoader.addEventListener('click', cancelOngoingTranslation);

  // Lines drawn ahead of the model stay on screen after a cancel or an error,
  // but must stop claiming to be in progress.
  function settlePendingLines(reason) {
    const pending = breakdownSectionsContainer.querySelectorAll('.pending');
    if (pending.length === 0) return;
    pending.forEach(el => el.classList.remove('pending'));
    streamingSkeleton = null;
    if (resultTitle.textContent === 'Translating…') resultTitle.textContent = songTitleInput.value.trim() || 'Lyrics';
    resultSubtitle.textContent = reason;
  }

  function cancelOngoingTranslation() {
    if (currentAbortController) {
      currentAbortController.abort();
      currentAbortController = null;
    }
    settlePendingLines('translation cancelled — untranslated lines are shown as entered');
    btnTranslate.disabled = false;
    btnCancel.style.display = 'none';
    btnTranslateText.textContent = 'Translate & Annotate';
    loadingCard.style.display = 'none';
    showToast('Translation request cancelled.');
  }

  // Custom Provider Modal Elements
  const customProviderModal = document.getElementById('customProviderModal');
  const btnOpenCustomProviderModal = document.getElementById('btnOpenCustomProviderModal');
  const btnCloseCustomProviderModal = document.getElementById('btnCloseCustomProviderModal');
  const btnCancelCustomProvider = document.getElementById('btnCancelCustomProvider');
  const btnSaveCustomProvider = document.getElementById('btnSaveCustomProvider');
  const btnTestProviderConnection = document.getElementById('btnTestProviderConnection');
  const cfgBaseUrl = document.getElementById('cfgBaseUrl');
  const cfgModelName = document.getElementById('cfgModelName');
  const cfgApiKey = document.getElementById('cfgApiKey');
  const cfgTestResult = document.getElementById('cfgTestResult');

  const btnPresetOllama = document.getElementById('btnPresetOllama');
  const btnPresetLMStudio = document.getElementById('btnPresetLMStudio');
  const btnPresetOpenRouter = document.getElementById('btnPresetOpenRouter');
  const btnPresetDeepSeek = document.getElementById('btnPresetDeepSeek');

  function openCustomProviderModal() {
    if (!customProviderModal) return;
    cfgBaseUrl.value = localStorage.getItem('custom_provider_base_url') || 'http://localhost:11434/v1';
    cfgModelName.value = localStorage.getItem('custom_provider_model') || 'llama3.2';
    cfgApiKey.value = localStorage.getItem('custom_provider_api_key') || '';
    if (cfgTestResult) cfgTestResult.style.display = 'none';
    openModal(customProviderModal, cfgBaseUrl);
  }

  function closeCustomProviderModal() {
    closeModal(customProviderModal);
  }

  if (customProviderModal) {
    customProviderModal.addEventListener('click', (e) => {
      if (e.target === customProviderModal) closeCustomProviderModal();
    });
  }
  if (btnOpenCustomProviderModal) btnOpenCustomProviderModal.addEventListener('click', openCustomProviderModal);
  if (btnCloseCustomProviderModal) btnCloseCustomProviderModal.addEventListener('click', closeCustomProviderModal);
  if (btnCancelCustomProvider) btnCancelCustomProvider.addEventListener('click', closeCustomProviderModal);

  if (btnPresetOllama) {
    btnPresetOllama.addEventListener('click', () => {
      cfgBaseUrl.value = 'http://localhost:11434/v1';
      cfgModelName.value = 'llama3.2';
      cfgApiKey.value = '';
    });
  }
  if (btnPresetLMStudio) {
    btnPresetLMStudio.addEventListener('click', () => {
      cfgBaseUrl.value = 'http://localhost:1234/v1';
      cfgModelName.value = 'local-model';
      cfgApiKey.value = '';
    });
  }
  if (btnPresetOpenRouter) {
    btnPresetOpenRouter.addEventListener('click', () => {
      cfgBaseUrl.value = 'https://openrouter.ai/api/v1';
      cfgModelName.value = 'nvidia/nemotron-3-super-120b-a12b:free';
      cfgApiKey.value = localStorage.getItem('openrouter_key') || '';
    });
  }
  if (btnPresetDeepSeek) {
    btnPresetDeepSeek.addEventListener('click', () => {
      cfgBaseUrl.value = 'https://api.deepseek.com/v1';
      cfgModelName.value = 'deepseek-chat';
      cfgApiKey.value = '';
    });
  }

  if (btnTestProviderConnection) {
    btnTestProviderConnection.addEventListener('click', async () => {
      if (!cfgTestResult) return;
      cfgTestResult.style.display = 'block';
      cfgTestResult.style.background = 'rgba(255,255,255,0.05)';
      cfgTestResult.style.color = 'var(--muted)';
      cfgTestResult.textContent = '⏳ Testing connection to provider...';

      try {
        const resp = await fetch('/api/test-provider', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            endpoint: cfgBaseUrl.value.trim(),
            apiKey: cfgApiKey.value.trim(),
            model: cfgModelName.value.trim()
          })
        });
        const data = await resp.json();
        if (data.success) {
          cfgTestResult.style.background = 'rgba(57, 181, 74, 0.15)';
          cfgTestResult.style.color = '#39b54a';
          cfgTestResult.textContent = `✓ ${data.message}`;
        } else {
          cfgTestResult.style.background = 'rgba(224, 108, 117, 0.15)';
          cfgTestResult.style.color = '#e06c75';
          cfgTestResult.textContent = `✕ ${data.message}`;
        }
      } catch (err) {
        cfgTestResult.style.background = 'rgba(224, 108, 117, 0.15)';
        cfgTestResult.style.color = '#e06c75';
        cfgTestResult.textContent = `✕ Connection test failed: ${err.message}`;
      }
    });
  }

  if (btnSaveCustomProvider) {
    btnSaveCustomProvider.addEventListener('click', () => {
      localStorage.setItem('custom_provider_base_url', cfgBaseUrl.value.trim());
      localStorage.setItem('custom_provider_model', cfgModelName.value.trim());
      localStorage.setItem('custom_provider_api_key', cfgApiKey.value.trim());
      modelSelect.value = 'custom_endpoint';
      localStorage.setItem('selected_model', 'custom_endpoint');
      closeCustomProviderModal();
      showToast(`Custom provider set to ${cfgModelName.value.trim() || 'Custom Model'}`);
    });
  }

  if (modelSelect) {
    modelSelect.addEventListener('change', () => {
      if (modelSelect.value === 'custom') {
        if (customModelInput) {
          customModelInput.style.display = 'inline-block';
          customModelInput.focus();
        }
      } else if (modelSelect.value === 'custom_endpoint') {
        if (customModelInput) customModelInput.style.display = 'none';
        openCustomProviderModal();
      } else {
        if (customModelInput) {
          customModelInput.style.display = 'none';
        }
        localStorage.setItem('selected_model', modelSelect.value);
      }
    });

    const savedModel = localStorage.getItem('selected_model');
    if (savedModel) {
      const matchOpt = Array.from(modelSelect.options).find(o => o.value === savedModel);
      if (matchOpt) {
        modelSelect.value = savedModel;
      } else {
        modelSelect.value = 'custom';
        if (customModelInput) {
          customModelInput.style.display = 'inline-block';
          customModelInput.value = savedModel;
        }
      }
    }
  }

  if (customModelInput) {
    customModelInput.addEventListener('input', () => {
      if (customModelInput.value.trim()) {
        localStorage.setItem('selected_model', customModelInput.value.trim());
      }
    });
  }

  async function startStreamingTranslation({ forceRefresh = false } = {}) {
    dismissErrorAlert();
    const lyrics = lyricsInput.value.trim();
    if (!lyrics) {
      showToast('Please enter or paste lyrics first.');
      lyricsInput.focus();
      return;
    }

    const resolvedModel = modelSelect.value === 'custom' 
      ? (customModelInput.value.trim() || 'nvidia/nemotron-3-super-120b-a12b:free') 
      : modelSelect.value;

    const payload = {
      lyrics: lyrics,
      songTitle: songTitleInput.value.trim(),
      artist: artistInput.value.trim(),
      language: languageSelect.value,
      model: resolvedModel,
      customEndpoint: localStorage.getItem('custom_provider_base_url') || '',
      customApiKey: localStorage.getItem('custom_provider_api_key') || '',
      customModel: localStorage.getItem('custom_provider_model') || '',
      disableCompression: chkRepeatCompression ? !chkRepeatCompression.checked : false,
      enableCulturalContext: chkCulturalContext ? chkCulturalContext.checked : true,
      useWikipedia: chkWikipediaGrounding ? chkWikipediaGrounding.checked : true,
      useDdg: chkDdgGrounding ? chkDdgGrounding.checked : true,
      forceRefresh: forceRefresh,
      mode: chkStanzaMode && chkStanzaMode.checked ? 'stanza' : 'line'
    };

    const liveStreamBody = document.getElementById('liveStreamBody');
    const terminalConsole = document.getElementById('terminalConsole');
    const streamCharCount = document.getElementById('streamCharCount');
    const streamPhaseBadge = document.getElementById('streamPhaseBadge');

    currentAbortController = new AbortController();
    btnTranslate.disabled = true;
    btnCancel.style.display = 'inline-flex';
    btnTranslateText.textContent = 'Drafting...';
    
    loadingCard.style.display = 'block';
    resultsWrapper.style.display = 'none';
    const modelDisplayName = modelSelect.value === 'custom' ? resolvedModel : (modelSelect.options[modelSelect.selectedIndex]?.text || 'AI');
    loadingStatusText.textContent = `Streaming with ${modelDisplayName}...`;
    loadingSubText.textContent = 'Analyzing lyrics and streaming breakdown...';
    if (liveStreamBody) liveStreamBody.textContent = '';
    if (streamCharCount) streamCharCount.textContent = '0';
    if (streamPhaseBadge) {
      streamPhaseBadge.textContent = 'Connecting...';
      streamPhaseBadge.style.color = 'var(--accent-cool)';
    }

    try {
      const response = await fetch('/api/translate-stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: currentAbortController.signal
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let receivedChars = 0;
      let accumulatedText = '';
      let streamHasCompleted = false;
      let reportedUsage = null;
      let sawSkeleton = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split('\n\n');
        buffer = lines.pop();

        for (const line of lines) {
          if (line.startsWith('data:')) {
            try {
              const eventData = JSON.parse(line.substring(5).trim());
              if (eventData.type === 'status') {
                loadingSubText.textContent = eventData.message;
              } else if (eventData.type === 'chunk') {
                accumulatedText += eventData.text;
                receivedChars = accumulatedText.length;
                if (streamCharCount) streamCharCount.textContent = receivedChars;
                updateLiveTokenCount(Math.ceil(receivedChars / 3.4));

                // Detect if currently in reasoning or JSON phase
                if (accumulatedText.includes('<think>') && !accumulatedText.includes('</think>')) {
                  if (streamPhaseBadge) {
                    streamPhaseBadge.textContent = '🧠 Reasoning & Poetic Analysis';
                    streamPhaseBadge.style.color = '#e5c07b';
                  }
                } else if (accumulatedText.includes('{')) {
                  if (streamPhaseBadge) {
                    streamPhaseBadge.textContent = '📜 Drafting Translation JSON';
                    streamPhaseBadge.style.color = '#98c379';
                  }
                }

                if (liveStreamBody) {
                  liveStreamBody.textContent = accumulatedText;
                  if (terminalConsole) {
                    terminalConsole.scrollTop = terminalConsole.scrollHeight;
                  }
                }
              } else if (eventData.type === 'skeleton') {
                sawSkeleton = true;
                renderSkeleton(eventData);
                resultsWrapper.scrollIntoView({ behavior: 'smooth' });
              } else if (eventData.type === 'meta') {
                renderOverview(eventData.summary, eventData.themes);
              } else if (eventData.type === 'line') {
                applyStreamedLine(eventData.id, eventData.line);
              } else if (eventData.type === 'stanza') {
                applyStreamedStanza(eventData.indexes, eventData.section);
              } else if (eventData.type === 'reset') {
                // A provider attempt failed mid-stream; discard its partial output.
                accumulatedText = '';
                if (liveStreamBody) liveStreamBody.textContent = '';
                if (streamCharCount) streamCharCount.textContent = '0';
              } else if (eventData.type === 'usage') {
                reportedUsage = eventData;
                showRealTokenCount(eventData);
              } else if (eventData.type === 'complete') {
                streamHasCompleted = true;
                const result = eventData.data;
                currentBreakdownData = result;
                // Lines were already on screen while streaming: don't yank the viewport.
                renderBreakdown(result, { scroll: !sawSkeleton });
                saveSongToHistory(result);
                if (btnRegenerate) btnRegenerate.style.display = result._cached ? 'inline-flex' : 'none';

                if (result._cached) {
                  if (headerTokenCount) {
                    headerTokenCount.textContent = '0 (cached)';
                    headerTokenCount.title = 'Served from the local translation cache — no tokens used.';
                  }
                  showToast('Loaded from cache — no tokens used.', {
                    label: '↻ Regenerate',
                    onClick: () => startStreamingTranslation({ forceRefresh: true })
                  });
                } else {
                  if (reportedUsage) showRealTokenCount(reportedUsage);
                  else updateLiveTokenCount(Math.ceil(accumulatedText.length / 3.4));

                  if (result._missingLines) {
                    showToast(`Incomplete: the model returned no translation for ${result._missingLines} line(s). Output was likely cut off.`);
                  } else if (result._glossMismatches) {
                    showToast(`Translation complete, but word glosses could not be aligned for ${result._glossMismatches} line(s).`);
                  } else {
                    showToast(result._linesSaved ? `Complete! (${result._linesSaved} repeat lines translated once)` : 'Translation complete!');
                  }
                }
              } else if (eventData.type === 'error') {
                settlePendingLines('translation failed — untranslated lines are shown as entered');
                showErrorAlert(eventData.message, eventData.raw);
                showToast('Model stream error encountered.');
                return;
              }
            } catch (pErr) {
              console.warn('Stream parse error:', pErr);
            }
          }
        }
      }

      if (!streamHasCompleted && sawSkeleton) {
        // Keep whatever lines arrived, but they are not a finished result.
        settlePendingLines('translation did not finish — untranslated lines are shown as entered');
      }

      if (!streamHasCompleted && !accumulatedText) {
        showErrorAlert('No stream chunks received from model. Please verify that the selected provider is responsive.');
      }

    } catch (err) {
      if (err.name === 'AbortError') {
        return;
      }
      settlePendingLines('translation failed — untranslated lines are shown as entered');
      console.error(err);
      showErrorAlert(err.message);
      showToast(`Error: ${err.message}`);
    } finally {
      btnTranslate.disabled = false;
      btnCancel.style.display = 'none';
      btnTranslateText.textContent = 'Translate & Annotate';
      loadingCard.style.display = 'none';
      currentAbortController = null;
    }
  }

  // =========================================================================
  // 4. RENDER BREAKDOWN
  // =========================================================================
  const learningTabsSection = document.querySelector('.learning-tabs');
  const exportToolbar = document.querySelector('.export-toolbar');

  // Tools that only make sense for a finished translation
  function setResultsComplete(isComplete) {
    if (learningTabsSection) learningTabsSection.style.display = isComplete ? '' : 'none';
    if (exportToolbar) exportToolbar.style.display = isComplete ? '' : 'none';
  }

  const songOverview = document.getElementById('songOverview');
  const songSummary = document.getElementById('songSummary');
  const songThemes = document.getElementById('songThemes');

  // Short "what this song is about" paragraph and theme tags above the lyrics.
  function renderOverview(summary, themes) {
    if (!songOverview) return;
    const tags = Array.isArray(themes) ? themes.filter(Boolean) : [];
    songSummary.textContent = summary || '';
    songSummary.style.display = summary ? '' : 'none';
    songThemes.innerHTML = '';
    tags.forEach(tag => {
      const li = document.createElement('li');
      li.className = 'theme-tag';
      li.textContent = tag;
      songThemes.appendChild(li);
    });
    songThemes.style.display = tags.length ? '' : 'none';
    songOverview.style.display = (summary || tags.length) ? '' : 'none';
  }

  function buildSectionLabel(label, isChorus) {
    const el = document.createElement('div');
    el.className = isChorus ? 'section-label chorus' : 'section-label';
    el.textContent = label;
    return el;
  }

  // One lyric line: original + audio, romanization, word-for-word, translation, note.
  // A line with no translation yet (still streaming) is rendered as pending.
  function buildLineBlock(line, isChorus, language) {
    const origText = line.ru || line.orig || '';
    const romText = line.rom || '';
    const transText = line.translation || line.en || line.natural || line.trans || line.english || '';
    const noteText = line.note || '';
    const repCount = line.repeatCount || 1;

    const lineBlock = document.createElement('div');
    lineBlock.className = isChorus ? 'line-block chorus-line' : 'line-block';
    if (line.pending) lineBlock.classList.add('pending');

    const lineHeaderRow = document.createElement('div');
    lineHeaderRow.className = 'line-header-row';

    const ruEl = document.createElement('div');
    ruEl.className = 'ru';
    ruEl.textContent = origText;

    if (repCount > 1) {
      const repBadge = document.createElement('span');
      repBadge.className = 'repeat-badge';
      repBadge.textContent = `×${repCount}`;
      repBadge.title = `This line repeats ${repCount} times in this section`;
      ruEl.appendChild(repBadge);
    }

    const audioBtn = document.createElement('button');
    audioBtn.className = 'audio-btn';
    audioBtn.type = 'button';
    audioBtn.title = 'Listen with Microsoft Neural Voice';
    audioBtn.setAttribute('aria-label', `Listen to: ${origText}`);
    audioBtn.textContent = '🔊';
    audioBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      playNeuralAudio(origText, audioBtn);
    });

    lineHeaderRow.appendChild(ruEl);
    lineHeaderRow.appendChild(audioBtn);
    lineBlock.appendChild(lineHeaderRow);

    if (romText) {
      const romEl = document.createElement('div');
      romEl.className = 'rom';
      romEl.textContent = romText;
      lineBlock.appendChild(romEl);
    }

    const wfwTokens = line.wfw || [];
    if (wfwTokens.length > 0) {
      const wfwEl = document.createElement('div');
      wfwEl.className = 'wfw';

      wfwTokens.forEach(token => {
        const pairEl = document.createElement('button');
        pairEl.type = 'button';
        pairEl.className = 'word-pair';
        pairEl.title = 'Open dictionary & morphology';

        const origSpan = document.createElement('span');
        origSpan.className = 'orig';
        origSpan.textContent = token.orig || '';

        const transSpan = document.createElement('span');
        transSpan.className = 'gloss';
        transSpan.textContent = token.trans || token.gloss || token.grammar || '';

        pairEl.appendChild(origSpan);
        pairEl.appendChild(document.createTextNode(' '));
        pairEl.appendChild(transSpan);

        pairEl.addEventListener('click', () => {
          openWordInspector(token, language || 'Russian');
        });

        wfwEl.appendChild(pairEl);
      });

      lineBlock.appendChild(wfwEl);
    }

    if (transText) {
      const trEl = document.createElement('div');
      trEl.className = 'translation';
      trEl.textContent = transText;
      lineBlock.appendChild(trEl);
    }

    if (noteText) {
      const noteEl = document.createElement('div');
      noteEl.className = 'note';
      noteEl.textContent = `// ${noteText}`;
      lineBlock.appendChild(noteEl);
    }

    return lineBlock;
  }

  // Stanza mode: the whole stanza side by side with its translation, followed by
  // what it means and notes on individual phrases.
  function buildStanzaCard(section, language, { pending = false } = {}) {
    const card = document.createElement('div');
    card.className = section.isChorus ? 'stanza-card chorus-line' : 'stanza-card';
    if (pending) card.classList.add('pending');

    // One grid row per line: original (with its romanization underneath) on the
    // left, that line of the translation on the right, so the two stay level.
    const columns = document.createElement('div');
    columns.className = 'stanza-columns';
    const lines = section.lines || [];
    const hasLineTranslations = lines.some(line => line.translation);

    lines.forEach(line => {
      const origText = line.ru || '';
      const cell = document.createElement('div');
      cell.className = 'stanza-original';

      const row = document.createElement('div');
      row.className = 'stanza-line';

      const text = document.createElement('span');
      text.className = 'ru';
      text.textContent = origText;
      if ((line.repeatCount || 1) > 1) {
        const repBadge = document.createElement('span');
        repBadge.className = 'repeat-badge';
        repBadge.textContent = `×${line.repeatCount}`;
        repBadge.title = `This line repeats ${line.repeatCount} times in this section`;
        text.appendChild(repBadge);
      }

      const audioBtn = document.createElement('button');
      audioBtn.type = 'button';
      audioBtn.className = 'audio-btn';
      audioBtn.title = 'Listen with Microsoft Neural Voice';
      audioBtn.setAttribute('aria-label', `Listen to: ${origText}`);
      audioBtn.textContent = '🔊';
      audioBtn.addEventListener('click', () => playNeuralAudio(origText, audioBtn));

      row.appendChild(text);
      row.appendChild(audioBtn);
      cell.appendChild(row);

      if (line.rom) {
        const rom = document.createElement('div');
        rom.className = 'rom';
        rom.textContent = line.rom;
        cell.appendChild(rom);
      }
      columns.appendChild(cell);

      if (hasLineTranslations || pending) {
        const tr = document.createElement('div');
        tr.className = 'stanza-translation';
        tr.textContent = line.translation || '';
        columns.appendChild(tr);
      }
    });

    // A translation the model did not split into lines is shown as one passage beside the whole stanza.
    if (!hasLineTranslations && !pending && section.stanzaTranslation) {
      const passage = document.createElement('div');
      passage.className = 'stanza-translation as-passage';
      passage.style.gridRow = `1 / span ${Math.max(lines.length, 1)}`;
      passage.style.gridColumn = '2';
      passage.textContent = section.stanzaTranslation;
      columns.appendChild(passage);
    }

    card.appendChild(columns);

    if (section.stanzaMeaning) {
      const meaning = document.createElement('p');
      meaning.className = 'stanza-meaning';
      meaning.textContent = section.stanzaMeaning;
      card.appendChild(meaning);
    }

    const notes = section.stanzaNotes || [];
    if (notes.length > 0) {
      const list = document.createElement('ul');
      list.className = 'stanza-notes';
      notes.forEach(note => {
        const li = document.createElement('li');
        const phrase = document.createElement('strong');
        phrase.textContent = note.phrase || '';
        li.appendChild(phrase);
        li.appendChild(document.createTextNode(note.phrase && note.explanation ? ' — ' : ''));
        li.appendChild(document.createTextNode(note.explanation || ''));
        list.appendChild(li);
      });
      card.appendChild(list);
    }
    return card;
  }

  const resultsLegend = document.getElementById('resultsLegend');

  function applyStreamedStanza(indexes, section) {
    if (!streamingSkeleton) return;
    (indexes || []).forEach(idx => {
      const oldCard = breakdownSectionsContainer.querySelector(`[data-stanza-index="${Number(idx)}"]`);
      if (!oldCard) return;
      const card = buildStanzaCard({ ...section, isChorus: oldCard.dataset.chorus === '1' }, streamingSkeleton.language);
      card.dataset.stanzaIndex = oldCard.dataset.stanzaIndex;
      card.dataset.chorus = oldCard.dataset.chorus;
      oldCard.replaceWith(card);
    });
  }

  // Draws the song's original text as soon as the request starts; lines are
  // filled in by applyStreamedLine() as the model finishes each one.
  let streamingSkeleton = null;

  function renderSkeleton(skeleton) {
    streamingSkeleton = skeleton;
    resultTitle.textContent = songTitleInput.value.trim() || 'Translating…';
    resultSubtitle.textContent = `${artistInput.value.trim() ? artistInput.value.trim() + ' // ' : ''}translating line by line // ${skeleton.language || ''}`;
    breakdownSectionsContainer.innerHTML = '';
    renderOverview('', []);

    const stanzaMode = skeleton.mode === 'stanza';
    if (resultsLegend) resultsLegend.style.display = stanzaMode ? 'none' : '';

    (skeleton.sections || []).forEach((section, sectionIdx) => {
      breakdownSectionsContainer.appendChild(buildSectionLabel(section.sectionLabel || '· · ·', section.isChorus));
      if (stanzaMode) {
        const card = buildStanzaCard(section, skeleton.language, { pending: true });
        card.dataset.stanzaIndex = sectionIdx;
        card.dataset.chorus = section.isChorus ? '1' : '';
        breakdownSectionsContainer.appendChild(card);
        return;
      }
      (section.lines || []).forEach(line => {
        const block = buildLineBlock({ ru: line.ru, repeatCount: line.repeatCount, pending: true }, section.isChorus, skeleton.language);
        block.dataset.lineId = line.id;
        block.dataset.repeat = line.repeatCount || 1;
        block.dataset.chorus = section.isChorus ? '1' : '';
        breakdownSectionsContainer.appendChild(block);
      });
    });

    setResultsComplete(false);
    if (btnRegenerate) btnRegenerate.style.display = 'none';
    resultsWrapper.style.display = 'block';
  }

  function applyStreamedLine(lineId, line) {
    if (!streamingSkeleton) return;
    breakdownSectionsContainer.querySelectorAll(`[data-line-id="${Number(lineId)}"]`).forEach(oldBlock => {
      const block = buildLineBlock(
        { ...line, repeatCount: Number(oldBlock.dataset.repeat) || 1 },
        oldBlock.dataset.chorus === '1',
        streamingSkeleton.language
      );
      block.dataset.lineId = oldBlock.dataset.lineId;
      block.dataset.repeat = oldBlock.dataset.repeat;
      block.dataset.chorus = oldBlock.dataset.chorus;
      oldBlock.replaceWith(block);
    });
  }

  function renderBreakdown(data, { scroll = true } = {}) {
    streamingSkeleton = null;
    const titleOrig = data.songTitle?.orig || songTitleInput.value || 'Song Breakdown';
    const titleEn = data.songTitle?.en || '';
    const artistOrig = data.artist?.orig || artistInput.value || '';

    resultTitle.textContent = titleEn ? `${titleOrig} — «${titleEn}»` : titleOrig;
    const viewLabel = data.mode === 'stanza'
      ? `stanza-by-stanza translation & commentary // ${data.language || 'Russian'}`
      : `line-by-line breakdown // ${data.language || 'Russian'} → romanized → word-for-word → natural`;
    resultSubtitle.textContent = artistOrig ? `${artistOrig} // ${viewLabel}` : viewLabel;

    breakdownSectionsContainer.innerHTML = '';
    renderOverview(data.summary, data.themes);
    if (resultsLegend) resultsLegend.style.display = data.mode === 'stanza' ? 'none' : '';

    (data.sections || []).forEach(section => {
      const secLabel = section.sectionLabel || section.sectionType || 'Section';
      const isChorusSec = section.sectionType === 'chorus' || section.isChorus || /припев|chorus/i.test(secLabel);
      breakdownSectionsContainer.appendChild(buildSectionLabel(secLabel, isChorusSec));

      if (data.mode === 'stanza') {
        breakdownSectionsContainer.appendChild(buildStanzaCard({ ...section, isChorus: isChorusSec }, data.language));
        return;
      }
      (section.lines || []).forEach(line => {
        breakdownSectionsContainer.appendChild(buildLineBlock(line, line.isChorus || isChorusSec, data.language));
      });
    });

    renderLearningTools(data);
    setResultsComplete(true);
    resultsWrapper.style.display = 'block';
    if (scroll) resultsWrapper.scrollIntoView({ behavior: 'smooth' });
  }

  // =========================================================================
  // 5. SCHOLARLY LEARNING TOOLS & TABS
  // =========================================================================
  function renderLearningTools(data) {
    caseListContainer.innerHTML = '';
    const cases = data.caseGlossary || [];
    if (cases.length === 0) {
      caseListContainer.innerHTML = '<p class="note">// No specific case notes generated.</p>';
    } else {
      cases.forEach(item => {
        const itemEl = document.createElement('div');
        itemEl.className = 'case-item';
        itemEl.innerHTML = `
          <strong>// ${escapeHtml(item.case)}</strong> = ${escapeHtml(item.usage)}
          ${item.example ? `<div class="case-example">↳ Example: <em>${escapeHtml(item.example)}</em></div>` : ''}
        `;
        caseListContainer.appendChild(itemEl);
      });
    }

    vocabTableBody.innerHTML = '';
    const vocab = data.keyVocabulary || [];
    vocabCount.textContent = vocab.length;

    vocab.forEach(v => {
      const row = document.createElement('tr');
      row.innerHTML = `
        <td class="word-cell">${escapeHtml(v.word)}</td>
        <td class="lemma-cell">${escapeHtml(v.lemma || '—')}</td>
        <td><span class="pos-tag">${escapeHtml(v.pos || 'noun')}</span></td>
        <td>${escapeHtml(v.trans)} ${v.note ? `<small style="color:var(--muted)">(${escapeHtml(v.note)})</small>` : ''}</td>
        <td>${v.level ? `<span class="level-badge">${escapeHtml(v.level)}</span>` : '—'}</td>
      `;
      vocabTableBody.appendChild(row);
    });

    flashcardsContainer.innerHTML = '';
    vocab.forEach(v => {
      const card = document.createElement('div');
      card.className = 'flashcard';
      card.innerHTML = `
        <div>
          <div class="card-front">${escapeHtml(v.word)}</div>
          <div class="card-pos">${escapeHtml(v.pos)} ${v.level ? `• ${escapeHtml(v.level)}` : ''}</div>
        </div>
        <div class="card-back">
          <div style="font-weight:600; color:var(--accent-warm);">${escapeHtml(v.trans)}</div>
          <div style="font-family:var(--font-mono); font-size:0.75rem; color:var(--accent-cool); margin-top:4px;">Base: ${escapeHtml(v.lemma || '—')}</div>
        </div>
      `;
      card.tabIndex = 0;
      card.setAttribute('role', 'button');
      card.setAttribute('aria-pressed', 'false');
      const flip = () => {
        card.setAttribute('aria-pressed', String(card.classList.toggle('revealed')));
      };
      card.addEventListener('click', flip);
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          flip();
        }
      });
      flashcardsContainer.appendChild(card);
    });

    contextText.textContent = data.culturalContext || 'No additional cultural notes provided.';
  }

  const tabButtons = Array.from(document.querySelectorAll('.tab-btn'));

  function activateTab(btn, { focus = false } = {}) {
    tabButtons.forEach(b => {
      const isActive = b === btn;
      b.classList.toggle('active', isActive);
      b.setAttribute('aria-selected', String(isActive));
      b.tabIndex = isActive ? 0 : -1;
      const panel = document.getElementById(b.getAttribute('data-tab'));
      if (panel) panel.classList.toggle('active', isActive);
    });
    if (focus) btn.focus();
  }

  tabButtons.forEach((btn, idx) => {
    btn.tabIndex = btn.classList.contains('active') ? 0 : -1;
    btn.addEventListener('click', () => activateTab(btn));
    btn.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      e.preventDefault();
      const step = e.key === 'ArrowRight' ? 1 : -1;
      activateTab(tabButtons[(idx + step + tabButtons.length) % tabButtons.length], { focus: true });
    });
  });

  // =========================================================================
  // 6. WORD INSPECTOR WITH WIKTIONARY NON-AI LOOKUP
  // =========================================================================
  async function openWordInspector(token, language) {
    const activeLang = language || currentBreakdownData?.language || languageSelect?.value || 'Russian';
    currentActiveWord = token.orig || '';
    inspWord.textContent = token.orig || '';
    inspLemma.textContent = token.lemma ? `Lemma / Dictionary form: ${token.lemma}` : 'Lemma: —';
    inspGrammar.textContent = token.grammar || 'Unspecified';
    inspTrans.textContent = token.trans || token.gloss || token.grammar || token.lemma || token.orig;
    
    wikEntriesContainer.innerHTML = '<div class="wik-placeholder">Fetching dictionary definition...</div>';
    wikLoader.style.display = 'inline';
    openModal(wordInspectorModal, btnInspectorClose);

    const lookupWord = token.lemma || token.orig || '';
    try {
      const res = await fetch(`/api/dictionary?word=${encodeURIComponent(lookupWord)}&lang=${encodeURIComponent(activeLang)}`);
      const dictData = await res.json();
      wikLoader.style.display = 'none';

      if (dictData.entries && dictData.entries.length > 0) {
        wikEntriesContainer.innerHTML = '';
        dictData.entries.forEach(entry => {
          const entryEl = document.createElement('div');
          entryEl.className = 'wik-entry-item';
          entryEl.innerHTML = `<span class="wik-pos-tag">[${escapeHtml(entry.pos)}]</span> ${escapeHtml(entry.definition)}`;
          wikEntriesContainer.appendChild(entryEl);
        });
      } else {
        wikEntriesContainer.innerHTML = `<div class="wik-placeholder">${escapeHtml(dictData.info || 'No formal Wiktionary entry found for this word form.')}</div>`;
      }
    } catch (e) {
      wikLoader.style.display = 'none';
      wikEntriesContainer.innerHTML = '<div class="wik-placeholder">Could not reach dictionary service.</div>';
    }
  }

  btnInspectorClose.addEventListener('click', () => closeModal(wordInspectorModal));

  wordInspectorModal.addEventListener('click', (e) => {
    if (e.target === wordInspectorModal) closeModal(wordInspectorModal);
  });

  btnInspSpeak.addEventListener('click', () => {
    if (currentActiveWord) {
      playNeuralAudio(currentActiveWord, btnInspSpeak);
    }
  });

  // =========================================================================
  // 7. NEURAL TTS AUDIO PLAYBACK (edge-tts)
  // =========================================================================
  // With "Other" selected, the language the model detected drives the voice and dictionary.
  function resolveLanguage() {
    const selected = languageSelect ? languageSelect.value : 'Russian';
    if (selected === 'Other' && currentBreakdownData?.language && currentBreakdownData.language !== 'Other') {
      return currentBreakdownData.language;
    }
    return selected;
  }

  function resolveVoice() {
    // The voice list belongs to the selected language; for a detected language let the server pick its default.
    if (languageSelect && languageSelect.value === 'Other') return '';
    return voiceSelect ? voiceSelect.value : '';
  }

  function playNeuralAudio(text, buttonEl = null) {
    if (currentAudio) {
      currentAudio.pause();
      currentAudio = null;
    }

    const lang = resolveLanguage();
    const voice = resolveVoice();
    const audioUrl = `/api/tts?text=${encodeURIComponent(text)}&voice=${encodeURIComponent(voice)}&lang=${encodeURIComponent(lang)}`;
    
    const audio = new Audio(audioUrl);
    currentAudio = audio;

    if (buttonEl) {
      buttonEl.classList.add('speaking');
      audio.onended = () => buttonEl.classList.remove('speaking');
      audio.onerror = () => {
        buttonEl.classList.remove('speaking');
        showToast('Audio playback error.');
      };
    }

    audio.play().catch(e => {
      console.warn('Audio autoplay prevented or error:', e);
      if (buttonEl) buttonEl.classList.remove('speaking');
    });
  }

  // =========================================================================
  // 8. EXPORT TOOLS
  // =========================================================================
  btnExportHtml.addEventListener('click', async () => {
    if (!currentBreakdownData) return;
    
    const currentTheme = document.documentElement.getAttribute('data-theme') || 'dark';
    const payload = {
      ...currentBreakdownData,
      theme: currentTheme
    };

    try {
      const res = await fetch('/api/export-html', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      const title = (currentBreakdownData.songTitle?.orig || 'song').replace(/\s+/g, '_');
      a.href = url;
      a.download = `${title}_breakdown.html`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      showToast('Standalone HTML study sheet downloaded!');
    } catch (e) {
      showToast(`Export failed: ${e.message}`);
    }
  });

  btnCopyMarkdown.addEventListener('click', () => {
    if (!currentBreakdownData) return;
    const md = generateMarkdown(currentBreakdownData);
    navigator.clipboard.writeText(md).then(() => {
      showToast('Markdown copied to clipboard!');
    }).catch(() => {
      showToast('Failed to copy markdown.');
    });
  });

  function generateMarkdown(data) {
    const title = data.songTitle?.orig || 'Song';
    const en = data.songTitle?.en ? ` — «${data.songTitle.en}»` : '';
    let md = `# ${title}${en}\n\n`;
    if (data.summary) md += `${data.summary}\n\n`;
    if (data.themes && data.themes.length > 0) md += `**Themes:** ${data.themes.join(', ')}\n\n`;

    (data.sections || []).forEach(sec => {
      md += `### ${sec.sectionLabel}\n\n`;
      if (data.mode === 'stanza') {
        (sec.lines || []).forEach(line => {
          md += `**${line.ru || ''}**${line.repeatCount > 1 ? ` (x${line.repeatCount})` : ''}  \n`;
          if (line.rom) md += `*${line.rom}*  \n`;
        });
        md += `\n`;
        const passage = (sec.lines || []).map(l => l.translation).filter(Boolean).join('  \n') || sec.stanzaTranslation || '';
        if (passage) md += `${passage}\n\n`;
        if (sec.stanzaMeaning) md += `> ${sec.stanzaMeaning}\n\n`;
        (sec.stanzaNotes || []).forEach(n => { md += `- **${n.phrase}**: ${n.explanation}\n`; });
        if ((sec.stanzaNotes || []).length) md += `\n`;
        return;
      }
      (sec.lines || []).forEach(line => {
        const rep = line.repeatCount > 1 ? ` (x${line.repeatCount})` : '';
        md += `**${line.ru || ''}**${rep}\n`;
        if (line.rom) md += `*${line.rom}*\n`;
        if (line.wfw && line.wfw.length > 0) {
          const wfwStr = line.wfw.map(w => `[${w.orig}: ${w.trans || w.grammar || w.lemma}]`).join(' ');
          md += `> ${wfwStr}\n`;
        }
        if (line.translation) md += `Translation: ${line.translation}\n`;
        if (line.note) md += `// Note: ${line.note}\n`;
        md += `\n`;
      });
    });

    if (data.caseGlossary && data.caseGlossary.length > 0) {
      md += `## Case & Grammar Glossary\n`;
      data.caseGlossary.forEach(c => {
        md += `- **${c.case}**: ${c.usage} (${c.example || ''})\n`;
      });
    }

    return md;
  }

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // One card per key word, shown in its lyric line with the word blanked out.
  // The server returns an .apkg deck with line audio, or a .tsv file if genanki is not installed.
  btnExportAnki.addEventListener('click', async () => {
    if (!currentBreakdownData || !(currentBreakdownData.keyVocabulary || []).length) {
      showToast('No key vocabulary to export for this song.');
      return;
    }
    btnExportAnki.disabled = true;
    showToast('Building Anki deck with audio…');
    try {
      const res = await fetch('/api/export-anki', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...currentBreakdownData, voice: resolveVoice() })
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.error || `HTTP ${res.status}`);
      }
      const isDeck = !(res.headers.get('Content-Type') || '').includes('tab-separated');
      const title = (currentBreakdownData.songTitle?.orig || 'song').replace(/\s+/g, '_');
      downloadBlob(await res.blob(), `${title}_anki.${isDeck ? 'apkg' : 'tsv'}`);
      showToast(isDeck
        ? 'Anki deck downloaded — open the .apkg file to import it.'
        : 'Anki TSV downloaded (install genanki on the server for a deck with audio).');
    } catch (e) {
      showToast(`Anki export failed: ${e.message}`);
    } finally {
      btnExportAnki.disabled = false;
    }
  });

  // =========================================================================
  // 9. LOCAL HISTORY & TOAST
  // =========================================================================
  const historyModal = document.getElementById('historyModal');
  const historyList = document.getElementById('historyList');
  const historyCount = document.getElementById('historyCount');
  const btnCloseHistory = document.getElementById('btnCloseHistory');
  const btnClearHistory = document.getElementById('btnClearHistory');
  const HISTORY_KEY = 'lyric_history';
  const HISTORY_MAX = 30;

  function readHistory() {
    try {
      const history = JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]');
      return Array.isArray(history) ? history : [];
    } catch (e) {
      return [];
    }
  }

  // Browser storage is small (about 5 MB): if it is full, drop the oldest entries until it fits.
  function writeHistory(history) {
    let entries = history.slice(0, HISTORY_MAX);
    while (true) {
      try {
        localStorage.setItem(HISTORY_KEY, JSON.stringify(entries));
        return true;
      } catch (e) {
        if (entries.length <= 1) {
          console.warn('Could not save to history:', e);
          return false;
        }
        entries = entries.slice(0, -1);
      }
    }
  }

  function historyIdentity(entry) {
    const title = (entry.songTitle?.orig || '').trim().toLowerCase();
    if (!title) return null;   // untitled songs are never merged with each other
    return `${title}|${(entry.artist?.orig || '').trim().toLowerCase()}|${(entry.language || '').toLowerCase()}`;
  }

  function saveSongToHistory(data) {
    const entry = {
      ...data,
      _historyId: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      _savedAt: new Date().toISOString()
    };
    const identity = historyIdentity(entry);
    const others = readHistory().filter(h => !identity || historyIdentity(h) !== identity);
    writeHistory([entry, ...others]);
  }

  function renderHistoryList() {
    const history = readHistory();
    historyList.innerHTML = '';
    historyCount.textContent = history.length ? `${history.length} saved in this browser` : '';
    btnClearHistory.style.display = history.length ? '' : 'none';

    if (history.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'wik-placeholder';
      empty.textContent = 'No saved translations yet. Finished translations are saved here automatically.';
      historyList.appendChild(empty);
      return;
    }

    history.forEach((entry, idx) => {
      const row = document.createElement('div');
      row.className = 'history-row';

      const loadBtn = document.createElement('button');
      loadBtn.type = 'button';
      loadBtn.className = 'history-load';

      const title = document.createElement('span');
      title.className = 'history-title';
      const titleOrig = entry.songTitle?.orig || 'Untitled';
      title.textContent = entry.songTitle?.en ? `${titleOrig} — ${entry.songTitle.en}` : titleOrig;

      const meta = document.createElement('span');
      meta.className = 'history-meta';
      const savedAt = entry._savedAt ? new Date(entry._savedAt) : null;
      meta.textContent = [
        entry.artist?.orig,
        entry.language,
        savedAt && !isNaN(savedAt) ? savedAt.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) : null
      ].filter(Boolean).join(' · ');

      loadBtn.appendChild(title);
      loadBtn.appendChild(meta);
      loadBtn.addEventListener('click', () => {
        currentBreakdownData = entry;
        if (btnRegenerate) btnRegenerate.style.display = 'none';
        closeModal(historyModal);
        renderBreakdown(entry);
        showToast(`Loaded "${titleOrig}" from history.`);
      });

      const deleteBtn = document.createElement('button');
      deleteBtn.type = 'button';
      deleteBtn.className = 'history-delete';
      deleteBtn.textContent = '×';
      deleteBtn.title = 'Delete this saved translation';
      deleteBtn.setAttribute('aria-label', `Delete saved translation: ${titleOrig}`);
      deleteBtn.addEventListener('click', () => {
        const remaining = readHistory();
        remaining.splice(idx, 1);
        writeHistory(remaining);
        renderHistoryList();
      });

      row.appendChild(loadBtn);
      row.appendChild(deleteBtn);
      historyList.appendChild(row);
    });
  }

  btnHistory.addEventListener('click', () => {
    renderHistoryList();
    openModal(historyModal, btnCloseHistory);
  });
  btnCloseHistory.addEventListener('click', () => closeModal(historyModal));
  historyModal.addEventListener('click', (e) => {
    if (e.target === historyModal) closeModal(historyModal);
  });
  btnClearHistory.addEventListener('click', () => {
    if (confirm('Delete all saved translations from this browser? This cannot be undone.')) {
      writeHistory([]);
      renderHistoryList();
    }
  });

  let toastTimer = null;

  // `action` adds a button inside the toast ({ label, onClick }); such a toast stays up longer.
  function showToast(message, action = null) {
    toastMsg.textContent = message;
    toastMsg.classList.toggle('has-action', Boolean(action));
    if (action) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'toast-action';
      btn.textContent = action.label;
      btn.addEventListener('click', () => {
        toastMsg.classList.remove('show');
        action.onClick();
      });
      toastMsg.appendChild(btn);
    }
    toastMsg.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toastMsg.classList.remove('show');
    }, action ? 8000 : 3200);
  }

  async function fetchDynamicModels() {
    try {
      const res = await fetch('/api/models');
      const data = await res.json();
      if (data.models && data.models.length > 0) {
        modelSelect.innerHTML = '';
        
        // Group by provider
        const geminiModels = data.models.filter(m => m.provider === 'Google Gemini');
        const orModels = data.models.filter(m => m.provider === 'OpenRouter Free');
        const groqModels = data.models.filter(m => m.provider === 'Groq');
        
        if (geminiModels.length > 0) {
          const geminiGroup = document.createElement('optgroup');
          geminiGroup.label = '✨ Google Gemini (Recommended)';
          geminiModels.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m.id;
            opt.textContent = m.name;
            geminiGroup.appendChild(opt);
          });
          modelSelect.appendChild(geminiGroup);
        }

        if (orModels.length > 0) {
          const orGroup = document.createElement('optgroup');
          orGroup.label = '🆓 OpenRouter Free Tier (Unlimited / No Cost)';
          orModels.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m.id;
            opt.textContent = m.name;
            orGroup.appendChild(opt);
          });
          modelSelect.appendChild(orGroup);
        }

        const nvidiaModels = data.models.filter(m => m.provider === 'NVIDIA Build');
        if (nvidiaModels.length > 0) {
          const nvidiaGroup = document.createElement('optgroup');
          nvidiaGroup.label = '🟩 NVIDIA Build';
          nvidiaModels.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m.id;
            opt.textContent = m.name;
            nvidiaGroup.appendChild(opt);
          });
          modelSelect.appendChild(nvidiaGroup);
        }

        if (groqModels.length > 0) {
          const groqGroup = document.createElement('optgroup');
          groqGroup.label = '⚡ Groq (Ultra-Fast Inference)';
          groqModels.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m.id;
            opt.textContent = m.name;
            groqGroup.appendChild(opt);
          });
          modelSelect.appendChild(groqGroup);
        }

        // Local & Self-Hosted Group
        const localGroup = document.createElement('optgroup');
        localGroup.label = '🦙 Local & Self-Hosted';
        localGroup.innerHTML = `
          <option value="ollama_local">🦙 Ollama Local (http://localhost:11434/v1)</option>
          <option value="lmstudio_local">🏛️ LM Studio Local (http://localhost:1234/v1)</option>
        `;
        modelSelect.appendChild(localGroup);

        // Custom Provider Group
        const customGroup = document.createElement('optgroup');
        customGroup.label = '⚙️ Custom Provider';
        customGroup.innerHTML = `
          <option value="custom_endpoint">⚙️ Custom Endpoint / Provider...</option>
          <option value="custom">🔤 Custom Model Name Only...</option>
        `;
        modelSelect.appendChild(customGroup);

        // Restore or default to Gemini 3.5 Flash Lite
        const savedModel = localStorage.getItem('selected_model');
        if (savedModel && Array.from(modelSelect.options).some(o => o.value === savedModel)) {
          modelSelect.value = savedModel;
        } else if (savedModel) {
          modelSelect.value = 'custom';
          if (customModelInput) {
            customModelInput.style.display = 'inline-block';
            customModelInput.value = savedModel;
          }
        } else if (geminiModels.some(m => m.id === 'gemini-3.5-flash-lite')) {
          modelSelect.value = 'gemini-3.5-flash-lite';
        } else if (geminiModels.length > 0) {
          modelSelect.value = geminiModels[0].id;
        }
      }
    } catch (e) {
      console.warn('Could not fetch dynamic models:', e);
    }
  }

  modelSelect.addEventListener('change', () => {
    localStorage.setItem('selected_model', modelSelect.value);
  });

  fetchDynamicModels();
  const setupBanner = document.getElementById('setupBanner');
  fetch('/api/health')
    .then(res => res.json())
    .then(health => {
      // Scrobbler integration is optional: show its button and pull the current track only when one is configured.
      const nowPlayingSources = health.nowPlayingSources || [];
      if (nowPlayingSources.length > 0 && btnNowPlaying) {
        btnNowPlaying.title = `Fill in the track you are playing on ${nowPlayingSources.join(' / ')} (or played last) and look up its lyrics`;
        btnNowPlaying.style.display = '';
        pullNowPlaying({ automatic: true });
      }
      if (!setupBanner) return;
      const hasKey = health.hasGeminiKey || health.hasGroqKey || health.hasOpenRouterKey || health.hasNvidiaKey;
      if (!hasKey) {
        setupBanner.textContent = 'No API key is configured. Add GEMINI_API_KEY (or another provider key) to the .env file and restart the server — or pick a local model under "Custom Provider".';
        setupBanner.style.display = 'block';
      }
    })
    .catch(() => {});
  updateLiveTokenCount();
});
