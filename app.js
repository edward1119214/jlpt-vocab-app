(() => {
  "use strict";

  // ==========================================================================
  // 設定常數（日後擴充 N2～N5 只需修改 enabled 與對應 JSON 路徑）
  // ==========================================================================
  const LEVELS = [
    { id: "N1", label: "N1", enabled: true, url: "./data/n1.json", sampleUrl: "./data/n1_sample.json" },
    { id: "N2", label: "N2", enabled: false, url: "./data/n2.json", sampleUrl: "./data/n2_sample.json" },
    { id: "N3", label: "N3", enabled: false, url: "./data/n3.json", sampleUrl: "./data/n3_sample.json" },
    { id: "N4", label: "N4", enabled: false, url: "./data/n4.json", sampleUrl: "./data/n4_sample.json" },
    { id: "N5", label: "N5", enabled: false, url: "./data/n5.json", sampleUrl: "./data/n5_sample.json" },
  ];

const PAGE_SIZE = 100;

  const STATUS_META = {
    new: { label: "未學", cls: "is-new" },
    learning: { label: "不熟", cls: "is-learning" },
    familiar: { label: "略懂", cls: "is-familiar" },
    mastered: { label: "已掌握", cls: "is-mastered" },
  };

  const STORAGE_KEYS = {
    theme: "jlpt_vocab_theme",
    progress: "jlpt_vocab_progress_v1",
    readingBookmarks: "jlpt_vocab_reading_bookmarks_v1",
    prefs: "jlpt_vocab_prefs_v2",
    daily: "jlpt_vocab_daily_v2", // 只存 { date: "YYYY-MM-DD", goal: number, ids: string[] }
    errata: "jlpt_vocab_errata_v1",
  };

  const DEFAULT_PREFS = {
    dailyGoal: 20,
    preferSample: false,
  };

  // 手勢滑動判斷閾值
  const SWIPE_THRESHOLD_X = 60;
  const SWIPE_RATIO = 1.4;

  // 解析「漢字[かな]」振假名格式（不涵蓋平假名／片假名，送假名維持在括號外）
  const RUBY_PATTERN = /([0-9０-９々〆ヶヵ\u4e00-\u9fff]+)\[([^\[\]]+)\]/g;

  // ==========================================================================
  // 狀態
  // ==========================================================================
  const state = {
    view: "home", // "home" | "list" | "detail"
    activeLevel: "N1",
    dataSourceType: "official", // "official" | "sample"
    dataSourceUrl: "./data/n1.json",
    allCards: [],
    cardIndexMap: new Map(), // card.id -> 1-based 原始序號
    filteredCards: [],
    currentPage: 1,
    currentIndex: 0,
    filter: "all", // all | learning | familiar | new | mastered | bookmarked
    searchQuery: "",
    searchTimer: null,
    progress: {}, // { [id]: { status: "new"|"learning"|"familiar"|"mastered", bookmarked: boolean, updatedAt: number } }
    readingBookmarks: {}, // { [levelId]: cardId }
    prefs: { ...DEFAULT_PREFS },
    daily: { date: getTodayKey(), goal: 20, ids: [] },
    errata: [],
    audioToken: 0,
    activeAudioEl: null,
    activeStatusCardId: null,
    touchStart: null,
    swipeTriggered: false,
  };

  // ==========================================================================
  // DOM 參照
  // ==========================================================================
  const el = {
    appShell: document.querySelector(".app-shell"),
    appFooter: document.querySelector(".app-footer"),
    homeView: document.getElementById("homeView"),
    listView: document.getElementById("listView"),
    detailView: document.getElementById("detailView"),

    metaThemeColor: document.getElementById("metaThemeColor"),
    dataSourceBadge: document.getElementById("dataSourceBadge"),
    btnThemeToggle: document.getElementById("btnThemeToggle"),
    themeIcon: document.getElementById("themeIcon"),
    btnOpenSettings: document.getElementById("btnOpenSettings"),

    dailyCountText: document.getElementById("dailyCountText"),
    dailyProgressBar: document.getElementById("dailyProgressBar"),
    dailyProgressFill: document.getElementById("dailyProgressFill"),
    btnEditGoal: document.getElementById("btnEditGoal"),

    noticeBanner: document.getElementById("noticeBanner"),
    noticeText: document.getElementById("noticeText"),
    noticeActions: document.getElementById("noticeActions"),
    homeLevelGrid: document.getElementById("homeLevelGrid"),

    btnBackHome: document.getElementById("btnBackHome"),
    listLevelTitle: document.getElementById("listLevelTitle"),
    searchInput: document.getElementById("searchInput"),
    btnQuizMode: document.getElementById("btnQuizMode"),

    filterGroup: document.getElementById("filterGroup"),
    countAll: document.getElementById("countAll"),
    countLearning: document.getElementById("countLearning"),
    countFamiliar: document.getElementById("countFamiliar"),
    countNew: document.getElementById("countNew"),
    countMastered: document.getElementById("countMastered"),
    countBookmarked: document.getElementById("countBookmarked"),

    bookmarkJumpBar: document.getElementById("bookmarkJumpBar"),
    btnJumpBookmark: document.getElementById("btnJumpBookmark"),
    listResultMeta: document.getElementById("listResultMeta"),
    paginationTop: document.getElementById("paginationTop"),
    listEmptyState: document.getElementById("listEmptyState"),
    listEmptyTitle: document.getElementById("listEmptyTitle"),
    listEmptyDesc: document.getElementById("listEmptyDesc"),
    btnResetFilter: document.getElementById("btnResetFilter"),
    wordList: document.getElementById("wordList"),
    paginationBottom: document.getElementById("paginationBottom"),

    btnBackToList: document.getElementById("btnBackToList"),
    detailIndexText: document.getElementById("detailIndexText"),
    btnErrata: document.getElementById("btnErrata"),

    cardStage: document.getElementById("cardStage"),
    detailEmptyState: document.getElementById("detailEmptyState"),
    detailEmptyTitle: document.getElementById("detailEmptyTitle"),
    detailEmptyDesc: document.getElementById("detailEmptyDesc"),
    btnDetailResetFilter: document.getElementById("btnDetailResetFilter"),

    flashcard: document.getElementById("flashcard"),
    cardBack: document.getElementById("cardBack"),
    backWord: document.getElementById("backWord"),
    backLevelBadge: document.getElementById("backLevelBadge"),
    backPos: document.getElementById("backPos"),
    btnPlayWordBack: document.getElementById("btnPlayWordBack"),
    btnBookmarkBack: document.getElementById("btnBookmarkBack"),
    meaningZh: document.getElementById("meaningZh"),
    btnPlayExample: document.getElementById("btnPlayExample"),
    exampleJa: document.getElementById("exampleJa"),
    exampleZh: document.getElementById("exampleZh"),
    coreNuanceBlock: document.getElementById("coreNuanceBlock"),
    coreNuanceText: document.getElementById("coreNuanceText"),
    collocationsBlock: document.getElementById("collocationsBlock"),
    collocationList: document.getElementById("collocationList"),
    confusablesBlock: document.getElementById("confusablesBlock"),
    confusableText: document.getElementById("confusableText"),

    statusBtns: Array.from(document.querySelectorAll("#detailView .status-btn")),
    statusPopover: document.getElementById("statusPopover"),

    settingsModal: document.getElementById("settingsModal"),
    btnCloseSettings: document.getElementById("btnCloseSettings"),
    modalDataSourceInfo: document.getElementById("modalDataSourceInfo"),
    btnUseOfficial: document.getElementById("btnUseOfficial"),
    btnUseSample: document.getElementById("btnUseSample"),
    inputDailyGoal: document.getElementById("inputDailyGoal"),
    btnSaveGoal: document.getElementById("btnSaveGoal"),
    btnExportProgress: document.getElementById("btnExportProgress"),
    inputImportProgress: document.getElementById("inputImportProgress"),
    errataCount: document.getElementById("errataCount"),
    errataList: document.getElementById("errataList"),
    btnExportErrata: document.getElementById("btnExportErrata"),
    btnClearErrata: document.getElementById("btnClearErrata"),

    errataModal: document.getElementById("errataModal"),
    btnCloseErrata: document.getElementById("btnCloseErrata"),
    errataCardSummary: document.getElementById("errataCardSummary"),
    errataNoteInput: document.getElementById("errataNoteInput"),
    btnCancelErrata: document.getElementById("btnCancelErrata"),
    btnSubmitErrata: document.getElementById("btnSubmitErrata"),

    toast: document.getElementById("toast"),
  };

  // ==========================================================================
  // 目標單字活用比對與安全的「漢字[かな]」→ <ruby> DOM 解析器（嚴禁拼湊未跳脫 HTML）
  // ==========================================================================
  function escapeRegExp(str) {
    return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  // 解析 pos / pos_zh 為詞性代碼集合
  function parsePosTags(pos, posZh, surface) {
    const rawList = Array.isArray(pos)
      ? pos.map((x) => String(x || ""))
      : typeof pos === "string"
        ? pos.split(/[,;\/\s]+/)
        : [];
    const tags = new Set(rawList.map((t) => t.trim().toLowerCase()).filter(Boolean));
    const zh = typeof posZh === "string" ? posZh : "";

    const hasVerbOrAdjTag = Array.from(tags).some(
      (t) => t.startsWith("v5") || t === "v1" || t === "v1-s" || t.startsWith("vs") || t === "vk" || t.startsWith("adj-i")
    );
    if (!hasVerbOrAdjTag && surface) {
      const last = surface.slice(-1);
      if (zh.includes("五段動詞")) {
        const endMap = {
          う: "v5u", く: "v5k", ぐ: "v5g", す: "v5s",
          つ: "v5t", ぬ: "v5n", ぶ: "v5b", む: "v5m", る: "v5r",
        };
        if (endMap[last]) tags.add(endMap[last]);
      } else if (zh.includes("一段動詞") && last === "る") {
        tags.add("v1");
      } else if ((zh.includes("サ行變格") || zh.includes("する動詞")) && surface.endsWith("する")) {
        tags.add("vs-i");
      } else if (zh.includes("カ行變格") && (surface.endsWith("来る") || surface.endsWith("くる"))) {
        tags.add("vk");
      } else if (zh.includes("い形容詞") && last === "い") {
        tags.add("adj-i");
      }
    }
    return tags;
  }

  // 五段動詞活用表（防範 -e段 誤配下一段他動詞，如 赤らむ vs 赤らめる／赤らめた）
  const GODAN_TABLE = {
    v5u:     { end: "う", a: "わ", i: "い", u: "う", e: "え", o: "お", ta: ["った", "って", "ったり", "ったら"] },
    "v5u-s": { end: "う", a: "わ", i: "い", u: "う", e: "え", o: "お", ta: ["った", "って", "ったり", "ったら", "うた", "うて", "うたり", "うたら"] },
    v5k:     { end: "く", a: "か", i: "き", u: "く", e: "け", o: "こ", ta: ["いた", "いて", "いたり", "いたら"] },
    "v5k-s": { end: "く", a: "か", i: "き", u: "く", e: "け", o: "こ", ta: ["った", "って", "ったり", "ったら"] },
    v5g:     { end: "ぐ", a: "が", i: "ぎ", u: "ぐ", e: "げ", o: "ご", ta: ["いだ", "いで", "いだり", "いだら"] },
    v5s:     { end: "す", a: "さ", i: "し", u: "す", e: "せ", o: "そ", ta: ["した", "して", "したり", "したら"] },
    v5t:     { end: "つ", a: "た", i: "ち", u: "つ", e: "て", o: "と", ta: ["った", "って", "ったり", "ったら"] },
    v5n:     { end: "ぬ", a: "な", i: "に", u: "ぬ", e: "ね", o: "の", ta: ["んだ", "んで", "んだり", "んだら"] },
    v5b:     { end: "ぶ", a: "ば", i: "び", u: "ぶ", e: "べ", o: "ぼ", ta: ["んだ", "んで", "んだり", "んだら"] },
    v5m:     { end: "む", a: "ま", i: "み", u: "む", e: "め", o: "も", ta: ["んだ", "んで", "んだり", "んだら"] },
    v5r:     { end: "る", a: "ら", i: "り", u: "る", e: "れ", o: "ろ", ta: ["った", "って", "ったり", "ったら"] },
    "v5r-i": { end: "る", a: "ら", i: "り", u: "る", e: "れ", o: "ろ", ta: ["った", "って", "ったり", "ったら"] },
    v5aru:   { end: "る", a: "ら", i: "い", u: "る", e: "れ", o: "ろ", ta: ["った", "って", "ったり", "ったら"] },
  };

  function buildSurfaceRegex(surface, tags) {
    if (!surface) return null;
    const patterns = [];

    // 1. 五段動詞
    for (const [tag, cfg] of Object.entries(GODAN_TABLE)) {
      if (tags.has(tag) && surface.endsWith(cfg.end) && surface.length > 1) {
        const stem = escapeRegExp(surface.slice(0, -1));
        const taSorted = [...cfg.ta].sort((x, y) => y.length - x.length);
        // -e段 僅放行條件形（-eば）與句尾命令形，排除 -eる / -eた / -eて / -eない / -eます / -eながら
        patterns.push(
          ...taSorted.map((s) => `${stem}${s}`),
          `${stem}${cfg.o}う`,
          `${stem}${cfg.e}ば`,
          `${stem}${cfg.u}`,
          `${stem}${cfg.i}`,
          `${stem}${cfg.a}`,
          `${stem}${cfg.e}(?=$|[、。！？!?…」』）】\\s])`
        );
      }
    }

    // 2. 一段動詞
    if ((tags.has("v1") || tags.has("v1-s")) && surface.endsWith("る") && surface.length > 1) {
      const rawStem = surface.slice(0, -1);
      const stem = escapeRegExp(rawStem);
      const endsWithKanji = /[\u4e00-\u9fff々〆ヶヵ]$/.test(rawStem);
      const bareGuard = endsWithKanji ? "(?![\\u4e00-\\u9fff々〆ヶヵ])" : "";
      patterns.push(
        `${stem}られ(?:た|て|たり|たら|る|ない|ず|ぬ|ます)?`,
        `${stem}させ(?:た|て|たり|たら|る|ない|ず|ぬ|ます)?`,
        `${stem}(?:たり|たら|れば|よう|ろ|よ|る|た|て)`,
        `${stem}${bareGuard}`
      );
    }

    // 3. サ行變格（詞條以「する」結尾時展開）
    if ((tags.has("vs-i") || tags.has("vs-s") || tags.has("vs-c") || tags.has("vs")) && surface.endsWith("する") && surface.length > 2) {
      const stem = escapeRegExp(surface.slice(0, -2));
      patterns.push(
        `${stem}(?:したり|したら|すれば|しよう|しろ|せよ|する|した|して|され|させ|しない|せず|せぬ|し|せ)`,
        ...(tags.has("vs-s") ? [`${stem}さ(?=(?:ない|れる|せる|ず|ぬ))`] : [])
      );
    }

    // 4. カ行變格（来る／くる）
    if (tags.has("vk")) {
      if (surface.endsWith("来る")) {
        const stem = escapeRegExp(surface.slice(0, -2));
        patterns.push(
          `${stem}来(?:たり|たら|れば|よう|い|る|た|て|ない|ます)`,
          `${stem}来(?![\\u4e00-\\u9fff々])`
        );
      } else if (surface.endsWith("くる")) {
        const stem = escapeRegExp(surface.slice(0, -2));
        patterns.push(`${stem}(?:きたり|きたら|くれば|こよう|こい|くる|きた|きて|こない|きます)`);
      }
    }

    // 5. い形容詞
    if ((tags.has("adj-i") || tags.has("adj-ix")) && surface.endsWith("い") && surface.length > 1) {
      if (surface === "いい") {
        patterns.push(
          "いい",
          "(?:良|よ)(?:くなかった|くなくて|くない|かった|くて|ければ|けれ|かろう|すぎた|すぎて|すぎる|すぎ|そう|く|さ|い)"
        );
      } else {
        const stems = [surface.slice(0, -1)];
        if (tags.has("adj-ix") && surface === "良い") stems.push("よ");
        for (const rs of Array.from(new Set(stems))) {
          const stem = escapeRegExp(rs);
          patterns.push(
            `${stem}(?:くなかった|くなくて|くない|かった|くて|ければ|けれ|かろう|すぎた|すぎて|すぎる|すぎ|そう|く|さ|い)`
          );
        }
        if (tags.has("adj-ix") && surface === "良い") patterns.push("いい");
      }
    }

    patterns.unshift(escapeRegExp(surface));
    return new RegExp(Array.from(new Set(patterns)).join("|"), "g");
  }

  function buildTargetRegexes(card) {
    if (!card || !card.word) return null;
    const word = String(card.word).trim();
    const reading = typeof card.reading === "string" ? card.reading.trim() : "";
    const primary = buildSurfaceRegex(word, parsePosTags(card.pos, card.pos_zh, word));
    // 僅當原字完全沒命中且讀音 ≥ 3 字元時，才嘗試純假名活用形（避免「あい」「あか」誤傷）
    const fallback = reading && reading !== word && reading.length >= 3
      ? buildSurfaceRegex(reading, parsePosTags(card.pos, card.pos_zh, reading))
      : null;
    return { primary, fallback };
  }

  function findMatchRanges(plainText, targetRegexes) {
    if (!plainText || !targetRegexes) return [];
    const run = (regex) => {
      if (!regex) return [];
      regex.lastIndex = 0;
      const out = [];
      let m;
      while ((m = regex.exec(plainText)) !== null) {
        if (m[0].length === 0) {
          regex.lastIndex += 1;
          continue;
        }
        out.push([m.index, m.index + m[0].length]);
      }
      return out;
    };
    const primaryHits = run(targetRegexes.primary);
    return primaryHits.length > 0 ? primaryHits : run(targetRegexes.fallback);
  }

  function parseRubyTokens(source) {
    const tokens = [];
    RUBY_PATTERN.lastIndex = 0;
    let lastIdx = 0;
    let match;
    while ((match = RUBY_PATTERN.exec(source)) !== null) {
      if (match.index > lastIdx) {
        tokens.push({ text: source.slice(lastIdx, match.index), rt: null });
      }
      tokens.push({ text: match[1], rt: match[2] });
      lastIdx = RUBY_PATTERN.lastIndex;
    }
    if (lastIdx < source.length) {
      tokens.push({ text: source.slice(lastIdx), rt: null });
    }
    return tokens;
  }

  function renderRubyInto(container, rubyText, fallbackPlainText, targetRegexes = null) {
    container.textContent = "";
    const source = typeof rubyText === "string" && rubyText.trim() ? rubyText : (fallbackPlainText || "");
    if (!source) return;

    // 防呆：若資料誤含 HTML 標籤或缺少振假名標記，改以純文字安全呈現並保留高亮
    const tokens = (/<\/?(?:ruby|rt|rp)\b/i.test(source) || !source.includes("["))
      ? [{ text: fallbackPlainText || source.replace(/\[[^\]]*\]/g, ""), rt: null }]
      : parseRubyTokens(source);

    const plainText = tokens.map((t) => t.text).join("");
    const matches = targetRegexes ? findMatchRanges(plainText, targetRegexes) : [];

    // 計算每個 token 在 plainText 中的範圍，過濾掉只切到單一 <ruby> 一部分的匹配（避免破壞標籤或誤亮複合詞）
    const tokenSpans = [];
    let cursor = 0;
    for (const token of tokens) {
      tokenSpans.push({ token, start: cursor, end: cursor + token.text.length });
      cursor += token.text.length;
    }
    const safeMatches = matches.filter(([mStart, mEnd]) =>
      tokenSpans.every(({ token, start, end }) => {
        if (token.rt === null) return true;
        const overlaps = start < mEnd && end > mStart;
        return !overlaps || (start >= mStart && end <= mEnd);
      })
    );

    const frag = document.createDocumentFragment();
    let activeSpan = null;
    let matchIdx = 0;

    const flushHighlight = () => {
      if (activeSpan) {
        frag.appendChild(activeSpan);
        activeSpan = null;
      }
    };

    const appendNode = (node, highlighted) => {
      if (highlighted) {
        if (!activeSpan) {
          activeSpan = document.createElement("span");
          activeSpan.className = "target-highlight";
        }
        activeSpan.appendChild(node);
      } else {
        flushHighlight();
        frag.appendChild(node);
      }
    };

    for (const { token, start, end } of tokenSpans) {
      while (matchIdx < safeMatches.length && safeMatches[matchIdx][1] <= start) {
        matchIdx += 1;
        flushHighlight();
      }

      if (token.rt !== null) {
        const ruby = document.createElement("ruby");
        ruby.appendChild(document.createTextNode(token.text));
        const rt = document.createElement("rt");
        rt.appendChild(document.createTextNode(token.rt));
        ruby.appendChild(rt);

        const cur = safeMatches[matchIdx];
        const isHit = Boolean(cur && start >= cur[0] && end <= cur[1]);
        appendNode(ruby, isHit);
        if (isHit && end === cur[1]) {
          matchIdx += 1;
          flushHighlight();
        }
      } else {
        let localPos = start;
        while (localPos < end) {
          while (matchIdx < safeMatches.length && safeMatches[matchIdx][1] <= localPos) {
            matchIdx += 1;
            flushHighlight();
          }
          const cur = safeMatches[matchIdx];
          if (!cur || cur[0] >= end) {
            appendNode(document.createTextNode(token.text.slice(localPos - start)), false);
            break;
          }
          if (localPos < cur[0]) {
            appendNode(document.createTextNode(token.text.slice(localPos - start, cur[0] - start)), false);
            localPos = cur[0];
          }
          const hitEnd = Math.min(end, cur[1]);
          appendNode(document.createTextNode(token.text.slice(localPos - start, hitEnd - start)), true);
          localPos = hitEnd;
          if (localPos === cur[1]) {
            matchIdx += 1;
            flushHighlight();
          }
        }
      }
    }

    flushHighlight();
    container.appendChild(frag);
  }

  // ==========================================================================
  // 工具與儲存函式
  // ==========================================================================
  function getTodayKey() {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function safeParse(raw, fallback) {
    if (!raw) return fallback;
    try {
      return JSON.parse(raw);
    } catch {
      return fallback;
    }
  }

  function loadStorage() {
    state.progress = safeParse(localStorage.getItem(STORAGE_KEYS.progress), {});
    const savedPrefs = safeParse(localStorage.getItem(STORAGE_KEYS.prefs), {});
    state.prefs = {
      dailyGoal: Number(savedPrefs?.dailyGoal) || DEFAULT_PREFS.dailyGoal,
      preferSample: Boolean(savedPrefs?.preferSample),
    };

    // 新版每日目標：僅接受含陣列 ids 且符合當日日期的資料（安全忽略舊版誤計瀏覽數）
    const savedDaily = safeParse(localStorage.getItem(STORAGE_KEYS.daily), null);
    const today = getTodayKey();
    if (savedDaily && savedDaily.date === today && Array.isArray(savedDaily.ids)) {
      const uniqueIds = Array.from(new Set(savedDaily.ids.filter((x) => typeof x === "string" && x)));
      state.daily = {
        date: today,
        goal: Math.max(1, Number(savedDaily.goal) || state.prefs.dailyGoal || 20),
        ids: uniqueIds,
      };
    } else {
      state.daily = {
        date: today,
        goal: state.prefs.dailyGoal || 20,
        ids: [],
      };
      saveDaily();
    }

    const savedErrata = safeParse(localStorage.getItem(STORAGE_KEYS.errata), []);
    const savedBookmarks = safeParse(localStorage.getItem(STORAGE_KEYS.readingBookmarks), {});
    state.readingBookmarks =
      savedBookmarks && typeof savedBookmarks === "object" && !Array.isArray(savedBookmarks)
        ? savedBookmarks
        : {};
    state.errata = Array.isArray(savedErrata) ? savedErrata : [];
  }

  function saveProgress() {
    localStorage.setItem(STORAGE_KEYS.progress, JSON.stringify(state.progress));
  }

  function savePrefs() {
    localStorage.setItem(STORAGE_KEYS.prefs, JSON.stringify(state.prefs));
  }

  function saveDaily() {
    localStorage.setItem(STORAGE_KEYS.daily, JSON.stringify(state.daily));
  }

  function saveErrata() {
    localStorage.setItem(STORAGE_KEYS.errata, JSON.stringify(state.errata));
  }
  function saveReadingBookmarks() {
    localStorage.setItem(STORAGE_KEYS.readingBookmarks, JSON.stringify(state.readingBookmarks));
  }

  function getCrossLevelLabel(card) {
    if (!card || !Array.isArray(card.levels)) return "";
    const others = Array.from(new Set(card.levels.filter((lv) => lv && lv !== state.activeLevel)));
    return others.length ? `跨${others.join("/")}` : "";
  }

  function ensureDailyFresh() {
    const today = getTodayKey();
    if (state.daily.date !== today || !Array.isArray(state.daily.ids)) {
      state.daily = {
        date: today,
        goal: state.prefs.dailyGoal || 20,
        ids: [],
      };
      saveDaily();
    }
  }

  /**
   * 僅當單字被標記為「不熟」或「已掌握」時加入當日不重複 ids；
   * 改回「未學」則自當日 ids 移除並更新進度條。
   */
  function syncDailyCountForStatus(cardId, status) {
    ensureDailyFresh();
    const idx = state.daily.ids.indexOf(cardId);
    if (status === "learning" || status === "familiar" || status === "mastered") {
      if (idx === -1) {
        state.daily.ids.push(cardId);
        saveDaily();
      }
    } else if (status === "new" && idx !== -1) {
      state.daily.ids.splice(idx, 1);
      saveDaily();
    }
    renderDailyGoal();
  }

  function getCardRecord(id) {
    const rec = state.progress[id];
    return {
      status: rec?.status || "new",
      bookmarked: Boolean(rec?.bookmarked),
    };
  }

function setCardStatus(id, status, { syncDetail = true } = {}) {
    const prev = getCardRecord(id);
    state.progress[id] = {
      ...prev,
      status,
      updatedAt: Date.now(),
    };
    saveProgress();
    syncDailyCountForStatus(id, status);
    updateCounts();
    renderLevelCards();
    if (syncDetail) renderStatusButtons();
  }

  function toggleBookmark(id, { fromList = false } = {}) {
    const prev = getCardRecord(id);
    const nextBookmarked = !prev.bookmarked;
    state.progress[id] = {
      ...prev,
      bookmarked: nextBookmarked,
      updatedAt: Date.now(),
    };
    saveProgress();
    updateCounts();
    renderBookmarkButtons();
    showToast(nextBookmarked ? "已加入收藏／錯題本" : "已移除收藏");
    if (state.filter === "bookmarked" && !nextBookmarked) {
      applyFilter({ keepPosition: !fromList, preservePage: fromList });
      if (state.view === "list") renderList();
      else if (state.view === "detail") renderDetailCard();
    }
    return nextBookmarked;
  }

  function toggleReadingBookmark(cardId) {
    if (state.readingBookmarks[state.activeLevel] === cardId) {
      delete state.readingBookmarks[state.activeLevel];
      showToast("已取消閱讀書籤");
    } else {
      state.readingBookmarks[state.activeLevel] = cardId;
      const origNum = state.cardIndexMap.get(cardId);
      showToast(origNum ? `已設為閱讀書籤 #${origNum}` : "已設為閱讀書籤");
    }
    saveReadingBookmarks();
    syncListBookmarkUI();
    renderBookmarkJumpBar();
    renderLevelCards();
  }

  let toastTimer = null;
  function showToast(message) {
    el.toast.textContent = message;
    el.toast.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.toast.hidden = true;
    }, 2400);
  }

  function downloadJson(filename, data) {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // ==========================================================================
  // 主題管理
  // ==========================================================================
  function initTheme() {
    const saved = localStorage.getItem(STORAGE_KEYS.theme);
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = saved === "dark" || saved === "light" ? saved : prefersDark ? "dark" : "light";
    applyTheme(theme);
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(STORAGE_KEYS.theme, theme);
    el.themeIcon.textContent = theme === "dark" ? "☀️" : "🌙";
    el.metaThemeColor.setAttribute("content", theme === "dark" ? "#0f141c" : "#2563eb");
  }

  // ==========================================================================
  // 音訊朗讀與自動連播（固定 1.0x）
  // ==========================================================================
function stopAllAudio() {
    state.audioToken += 1;
    if (state.activeAudioEl) {
      try {
        state.activeAudioEl.pause();
        state.activeAudioEl.currentTime = 0;
      } catch {
        // ignore
      }
      state.activeAudioEl = null;
    }
    if ("speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // ignore
      }
    }
  }

  function playAudioOrTTS(audioUrl, fallbackText, token) {
    return new Promise((resolve) => {
      if (token !== state.audioToken) {
        resolve(false);
        return;
      }

      const playTTS = () => {
        if (token !== state.audioToken) {
          resolve(false);
          return;
        }
        if (!("speechSynthesis" in window) || !fallbackText) {
          resolve(false);
          return;
        }
        try {
          window.speechSynthesis.cancel();
          const utter = new SpeechSynthesisUtterance(fallbackText);
          utter.lang = "ja-JP";
          utter.rate = 1.0;
          utter.onend = () => resolve(true);
          utter.onerror = () => resolve(false);
          window.speechSynthesis.speak(utter);
        } catch {
          resolve(false);
        }
      };

      if (audioUrl) {
        try {
          const audio = new Audio(audioUrl);
          audio.playbackRate = 1.0;
          state.activeAudioEl = audio;
          audio.onended = () => {
            if (state.activeAudioEl === audio) state.activeAudioEl = null;
            resolve(true);
          };
          audio.onerror = () => {
            if (state.activeAudioEl === audio) state.activeAudioEl = null;
            playTTS();
          };
          audio.play().catch(() => {
            if (state.activeAudioEl === audio) state.activeAudioEl = null;
            playTTS();
          });
          return;
        } catch {
          // 退回 TTS
        }
      }

      playTTS();
    });
  }

  function speakWord(card) {
    if (!card) return;
    stopAllAudio();
    // 防誤讀規則：單字朗讀強制送讀純假名 reading，而非漢字 word
    playAudioOrTTS(card.audio_word_url, card.reading, state.audioToken);
  }

  function speakExample(card) {
    if (!card) return;
    stopAllAudio();
    // 例句朗讀強制送 example_ja 無括號原文
    playAudioOrTTS(card.audio_example_url, card.example_ja, state.audioToken);
  }

  // ==========================================================================
  // 資料載入
  // ==========================================================================
  async function fetchJsonArray(url) {
    const res = await fetch(url, { cache: "no-cache" });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    if (!Array.isArray(data) || data.length === 0) {
      throw new Error("資料內容為空或格式不是 JSON Array");
    }
    return data;
  }

  function showNotice(text, actions = []) {
    if (!text) {
      hideNotice();
      return;
    }
    el.noticeText.textContent = text;
    el.noticeActions.innerHTML = "";
    for (const action of actions) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = action.primary ? "primary-btn btn-sm" : "secondary-btn btn-sm";
      btn.textContent = action.label;
      btn.addEventListener("click", action.onClick);
      el.noticeActions.appendChild(btn);
    }
    el.noticeBanner.hidden = false;
  }

  function hideNotice() {
    el.noticeText.textContent = "";
    el.noticeActions.innerHTML = "";
    el.noticeBanner.hidden = true;
  }

  async function loadLevelData(levelId, { forceSample = false } = {}) {
    stopAllAudio();
    const levelCfg = LEVELS.find((lv) => lv.id === levelId) || LEVELS[0];
    state.activeLevel = levelCfg.id;

    const targetUrl = forceSample ? levelCfg.sampleUrl : levelCfg.url;
    el.dataSourceBadge.textContent = "載入中...";

    try {
      const data = await fetchJsonArray(targetUrl);
      state.allCards = data;
      state.cardIndexMap = new Map(data.map((card, idx) => [card.id, idx + 1]));
      state.dataSourceType = forceSample ? "sample" : "official";
      state.dataSourceUrl = targetUrl;
      state.prefs.preferSample = forceSample;
      savePrefs();

      hideNotice();
      if (forceSample) {
        showNotice("目前正在使用示範字庫（n1_sample.json）進行預覽測試。", [
          {
            label: "嘗試載入正式字庫 n1.json",
            primary: false,
            onClick: () => loadLevelData(levelCfg.id, { forceSample: false }),
          },
        ]);
      }

      updateDataSourceLabel();
      updateCounts();
      applyFilter();
    } catch (err) {
      state.allCards = [];
      state.filteredCards = [];
      state.cardIndexMap = new Map();
      state.dataSourceUrl = targetUrl;
      el.dataSourceBadge.textContent = `${levelCfg.id} 尚未載入`;

      if (!forceSample) {
        showNotice(
          `找不到或無法載入正式字庫（${levelCfg.url}，原因：${err.message}）。你可以先切換至示範字庫（n1_sample.json）預覽前端介面。`,
          [
            {
              label: "載入示範字庫 n1_sample.json",
              primary: true,
              onClick: () => loadLevelData(levelCfg.id, { forceSample: true }),
            },
          ]
        );
      } else {
        showNotice(`示範字庫載入失敗（${levelCfg.sampleUrl}）：${err.message}`, []);
      }

      updateDataSourceLabel();
      updateCounts();
      applyFilter();
      renderLevelCards();
      if (state.view === "list") renderList();
      else if (state.view === "detail") renderDetailCard();
      renderErrataList();
    }
  }

  function updateDataSourceLabel() {
    const label =
      state.dataSourceType === "sample"
        ? `${state.activeLevel} 示範字庫（${state.allCards.length} 字）`
        : `${state.activeLevel} 正式字庫（${state.allCards.length} 字）`;
    el.dataSourceBadge.textContent = state.allCards.length ? label : `${state.activeLevel} 未載入`;
    el.modalDataSourceInfo.textContent = `目前來源：${state.dataSourceUrl}（${state.allCards.length} 筆）`;
  }

  // ==========================================================================
  // 篩選與渲染
  // ==========================================================================
  function switchView(view) {
    state.view = view;
    closeStatusPopover();
    el.homeView.hidden = view !== "home";
    el.listView.hidden = view !== "list";
    el.detailView.hidden = view !== "detail";
    el.appFooter.hidden = view === "detail";
    el.appShell.classList.toggle("is-detail-mode", view === "detail");
    window.scrollTo(0, 0);
  }

  function renderLevelCards() {
    el.homeLevelGrid.innerHTML = "";
    for (const lv of LEVELS) {
      const cardBtn = document.createElement("button");
      cardBtn.type = "button";
      cardBtn.className = "home-level-card" + (lv.enabled ? " is-enabled" : " is-disabled");
      cardBtn.disabled = !lv.enabled;

      const top = document.createElement("div");
      top.className = "home-level-top";
      const title = document.createElement("span");
      title.className = "home-level-title";
      title.textContent = lv.label;
      top.appendChild(title);

      if (!lv.enabled) {
        const tag = document.createElement("span");
        tag.className = "home-level-badge";
        tag.textContent = "準備中";
        top.appendChild(tag);
        cardBtn.appendChild(top);

        const hint = document.createElement("div");
        hint.className = "home-level-meta";
        hint.textContent = "字庫整理中";
        cardBtn.appendChild(hint);
      } else {
        const loaded = lv.id === state.activeLevel && state.allCards.length > 0;
        const total = loaded ? state.allCards.length : 0;
        let mastered = 0;
        if (loaded) {
          for (const c of state.allCards) {
            if (getCardRecord(c.id).status === "mastered") mastered += 1;
          }
        }
        const pct = total ? Math.round((mastered / total) * 100) : 0;
        const bookmarkId = state.readingBookmarks[lv.id];
        const bookmarkNum = loaded && bookmarkId ? state.cardIndexMap.get(bookmarkId) : null;

        const badge = document.createElement("span");
        badge.className = "home-level-badge is-ready";
        badge.textContent = loaded ? `${total} 字` : "載入中";
        top.appendChild(badge);
        cardBtn.appendChild(top);

        const stats = document.createElement("div");
        stats.className = "home-level-meta";
        stats.textContent = loaded ? `已掌握 ${mastered} / ${total}（${pct}%）` : "正在讀取字庫...";
        cardBtn.appendChild(stats);

        const track = document.createElement("div");
        track.className = "progress-track home-level-progress";
        const fill = document.createElement("div");
        fill.className = "progress-fill is-mastered";
        fill.style.width = `${pct}%`;
        track.appendChild(fill);
        cardBtn.appendChild(track);

        const bm = document.createElement("div");
        bm.className = "home-level-bookmark";
        bm.textContent = bookmarkNum ? `🔖 上次書籤 #${bookmarkNum}` : "🔖 尚未設定書籤";
        cardBtn.appendChild(bm);

        cardBtn.addEventListener("click", () => {
          if (lv.id === state.activeLevel && state.allCards.length === 0) {
            showToast("尚未載入字庫，請先在上方切換示範字庫");
            return;
          }
          el.listLevelTitle.textContent = lv.label;
          switchView("list");
          renderList();
        });
      }

      el.homeLevelGrid.appendChild(cardBtn);
    }
  }

  function renderDailyGoal() {
    ensureDailyFresh();
    const goal = Math.max(1, Number(state.daily.goal || state.prefs.dailyGoal || 20));
    const count = state.daily.ids.length;
    const pct = Math.min(100, Math.round((count / goal) * 100));

    el.dailyCountText.textContent = `${count} / ${goal} 字`;
    el.dailyProgressBar.setAttribute("aria-valuemax", String(goal));
    el.dailyProgressBar.setAttribute("aria-valuenow", String(Math.min(count, goal)));
    el.dailyProgressFill.style.width = `${pct}%`;
    el.inputDailyGoal.value = String(goal);
  }

  function updateCounts() {
    let learning = 0;
    let isNew = 0;
    let mastered = 0;
    let bookmarked = 0;
    let familiar = 0;

    for (const card of state.allCards) {
      const rec = getCardRecord(card.id);
      if (rec.status === "learning") learning += 1;
      else if (rec.status === "familiar") familiar += 1;
      else if (rec.status === "mastered") mastered += 1;
      else isNew += 1;
      if (rec.bookmarked) bookmarked += 1;
    }

    el.countAll.textContent = String(state.allCards.length);
    el.countLearning.textContent = String(learning);
    el.countNew.textContent = String(isNew);
    el.countMastered.textContent = String(mastered);
    el.countBookmarked.textContent = String(bookmarked);
    el.countFamiliar.textContent = String(familiar);
  }

  function applyFilter({ keepPosition = false, preservePage = false } = {}) {
    stopAllAudio();
    const prevId = getCurrentCard()?.id;
    const prevIdx = state.currentIndex;
    const q = state.searchQuery.trim().toLowerCase();

    state.filteredCards = state.allCards.filter((card) => {
      const rec = getCardRecord(card.id);
      let statusOk = true;
      switch (state.filter) {
        case "learning":
          statusOk = rec.status === "learning";
          break;
        case "new":
          statusOk = rec.status === "new";
          break;
        case "familiar":
          statusOk = rec.status === "familiar";
          break;
        case "mastered":
          statusOk = rec.status === "mastered";
          break;
        case "bookmarked":
          statusOk = rec.bookmarked;
          break;
        default:
          statusOk = true;
      }
      if (!statusOk) return false;
      if (!q) return true;
      const fields = [card.word, card.reading, card.furigana, card.meaning_zh];
      return fields.some((f) => typeof f === "string" && f.toLowerCase().includes(q));
    });

    if (keepPosition) {
      const keepIdx = prevId ? state.filteredCards.findIndex((c) => c.id === prevId) : -1;
      state.currentIndex =
        keepIdx >= 0 ? keepIdx : Math.min(prevIdx, Math.max(0, state.filteredCards.length - 1));
      state.currentPage = Math.floor(state.currentIndex / PAGE_SIZE) + 1;
    } else {
      const totalPages = Math.max(1, Math.ceil(state.filteredCards.length / PAGE_SIZE));
      if (preservePage) {
        state.currentPage = Math.min(Math.max(1, state.currentPage), totalPages);
      } else {
        state.currentPage = 1;
      }
      state.currentIndex = Math.min(
        (state.currentPage - 1) * PAGE_SIZE,
        Math.max(0, state.filteredCards.length - 1)
      );
    }

    for (const pill of el.filterGroup.querySelectorAll(".pill")) {
      pill.classList.toggle("active", pill.dataset.filter === state.filter);
    }
    renderBookmarkJumpBar();
  }

  function getCurrentCard() {
    if (!state.filteredCards.length) return null;
    if (state.currentIndex < 0 || state.currentIndex >= state.filteredCards.length) {
      state.currentIndex = 0;
    }
    return state.filteredCards[state.currentIndex];
  }

  function renderBookmarkButtons() {
    const card = getCurrentCard();
    const bookmarked = card ? getCardRecord(card.id).bookmarked : false;
    el.btnBookmarkBack.setAttribute("aria-pressed", String(bookmarked));
    el.btnBookmarkBack.textContent = bookmarked ? "★" : "☆";
  }

  function renderStatusButtons() {
    const card = getCurrentCard();
    const status = card ? getCardRecord(card.id).status : null;
    for (const btn of el.statusBtns) {
      btn.disabled = !card;
      btn.classList.toggle("active", Boolean(card) && btn.dataset.status === status);
    }
  }

  function renderBookmarkJumpBar() {
    const targetId = state.readingBookmarks[state.activeLevel];
    const origNum = targetId ? state.cardIndexMap.get(targetId) : null;
    if (!origNum) {
      el.bookmarkJumpBar.hidden = true;
      return;
    }
    el.btnJumpBookmark.textContent = `🔖 跳到書籤 #${origNum}`;
    el.bookmarkJumpBar.hidden = false;
  }

  function syncListBookmarkUI() {
    const activeBmId = state.readingBookmarks[state.activeLevel] || null;
    for (const btn of el.wordList.querySelectorAll(".row-bookmark-btn")) {
      const isMarked = btn.dataset.cardId === activeBmId;
      btn.setAttribute("aria-pressed", String(isMarked));
      btn.title = isMarked ? "取消閱讀書籤" : "設為閱讀書籤";
    }
  }

  function scrollToCardInList(cardId, { highlight = false } = {}) {
    for (const row of el.wordList.children) {
      if (row.dataset.cardId === cardId) {
        row.scrollIntoView({ behavior: highlight ? "smooth" : "auto", block: "center" });
        if (highlight) {
          row.classList.remove("is-bookmark-flash");
          void row.offsetWidth;
          row.classList.add("is-bookmark-flash");
          setTimeout(() => row.classList.remove("is-bookmark-flash"), 2200);
        }
        return;
      }
    }
  }

  function jumpToReadingBookmark() {
    const targetId = state.readingBookmarks[state.activeLevel];
    if (!targetId || !state.cardIndexMap.has(targetId)) return;
    closeStatusPopover();
    state.filter = "all";
    state.searchQuery = "";
    el.searchInput.value = "";
    applyFilter({ keepPosition: false, preservePage: false });

    const idx = state.filteredCards.findIndex((c) => c.id === targetId);
    if (idx === -1) return;
    state.currentIndex = idx;
    state.currentPage = Math.floor(idx / PAGE_SIZE) + 1;
    renderList();
    requestAnimationFrame(() => scrollToCardInList(targetId, { highlight: true }));
  }

  function renderPaginationBar(container, totalItems, currentPage, totalPages) {
    container.textContent = "";
    if (totalItems === 0) {
      container.hidden = true;
      return;
    }
    container.hidden = false;

    const prevBtn = document.createElement("button");
    prevBtn.type = "button";
    prevBtn.className = "secondary-btn btn-sm";
    prevBtn.textContent = "‹ 上一頁";
    prevBtn.disabled = currentPage <= 1;
    prevBtn.addEventListener("click", () => {
      if (state.currentPage <= 1) return;
      closeStatusPopover();
      state.currentPage -= 1;
      state.currentIndex = (state.currentPage - 1) * PAGE_SIZE;
      renderList();
      window.scrollTo(0, 0);
    });

    const select = document.createElement("select");
    select.className = "page-select";
    select.setAttribute("aria-label", "切換頁數");
    for (let p = 1; p <= totalPages; p += 1) {
      const opt = document.createElement("option");
      opt.value = String(p);
      opt.textContent = `第 ${p} / ${totalPages} 頁`;
      if (p === currentPage) opt.selected = true;
      select.appendChild(opt);
    }
    select.addEventListener("change", () => {
      closeStatusPopover();
      state.currentPage = Number(select.value) || 1;
      state.currentIndex = (state.currentPage - 1) * PAGE_SIZE;
      renderList();
      window.scrollTo(0, 0);
    });

    const nextBtn = document.createElement("button");
    nextBtn.type = "button";
    nextBtn.className = "secondary-btn btn-sm";
    nextBtn.textContent = "下一頁 ›";
    nextBtn.disabled = currentPage >= totalPages;
    nextBtn.addEventListener("click", () => {
      if (state.currentPage >= totalPages) return;
      closeStatusPopover();
      state.currentPage += 1;
      state.currentIndex = (state.currentPage - 1) * PAGE_SIZE;
      renderList();
      window.scrollTo(0, 0);
    });

    container.append(prevBtn, select, nextBtn);
  }

  function applyStatusCircleUI(btn, status) {
    const meta = STATUS_META[status] || STATUS_META.new;
    btn.className = `status-circle-btn ${meta.cls}`;
    btn.setAttribute("aria-label", `記憶狀態：${meta.label}，點擊切換`);
    btn.title = `狀態：${meta.label}`;
  }

  function openStatusPopover(anchorBtn, cardId) {
    if (state.activeStatusCardId === cardId && !el.statusPopover.hidden) {
      closeStatusPopover();
      return;
    }
    state.activeStatusCardId = cardId;
    const curStatus = getCardRecord(cardId).status;
    for (const item of el.statusPopover.querySelectorAll(".status-popover-item")) {
      item.classList.toggle("active", item.dataset.popoverStatus === curStatus);
    }
    el.statusPopover.hidden = false;
    const rect = anchorBtn.getBoundingClientRect();
    const popW = el.statusPopover.offsetWidth;
    const popH = el.statusPopover.offsetHeight;
    const left = Math.min(Math.max(8, rect.right - popW), window.innerWidth - popW - 8);
    let top = rect.bottom + 6;
    if (top + popH > window.innerHeight - 10) {
      top = Math.max(8, rect.top - popH - 6);
    }
    el.statusPopover.style.left = `${left}px`;
    el.statusPopover.style.top = `${top}px`;
  }

  function closeStatusPopover() {
    el.statusPopover.hidden = true;
    state.activeStatusCardId = null;
  }

  function renderList() {
    closeStatusPopover();
    const total = state.filteredCards.length;
    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    state.currentPage = Math.min(Math.max(1, state.currentPage), totalPages);
    el.listLevelTitle.textContent = state.activeLevel;
    el.listResultMeta.textContent = `共 ${total} 字`;
    renderBookmarkJumpBar();

    el.wordList.textContent = "";
    renderPaginationBar(el.paginationTop, total, state.currentPage, totalPages);
    renderPaginationBar(el.paginationBottom, total, state.currentPage, totalPages);

    if (!total) {
      el.listEmptyState.hidden = false;
      el.btnQuizMode.disabled = true;
      if (state.allCards.length === 0) {
        el.listEmptyTitle.textContent = "尚未載入單字資料";
        el.listEmptyDesc.textContent = "請先返回首頁載入正式字庫或示範字庫。";
        el.btnResetFilter.hidden = true;
      } else {
        el.listEmptyTitle.textContent = "目前條件沒有符合的單字";
        el.listEmptyDesc.textContent = "請調整搜尋關鍵字或記憶狀態篩選。";
        el.btnResetFilter.hidden = false;
      }
      return;
    }

    el.listEmptyState.hidden = true;
    el.btnQuizMode.disabled = false;

    const start = (state.currentPage - 1) * PAGE_SIZE;
    const slice = state.filteredCards.slice(start, start + PAGE_SIZE);
    const activeBmId = state.readingBookmarks[state.activeLevel] || null;
    const frag = document.createDocumentFragment();

    for (const card of slice) {
      const rec = getCardRecord(card.id);
      const origNum = state.cardIndexMap.get(card.id) || 0;
      const crossLabel = getCrossLevelLabel(card);
      const posLabel =
        (typeof card.pos_zh === "string" && card.pos_zh.trim()) ||
        (typeof card.pos === "string" ? card.pos.trim() : "");

      const row = document.createElement("article");
      row.className = "word-row";
      row.dataset.cardId = card.id;
      row.addEventListener("click", (e) => {
        if (e.target.closest("button")) return;
        const selected = window.getSelection ? window.getSelection().toString() : "";
        if (selected) return;
        openDetailView(card.id);
      });

      // 頂行：序號 + 完整詞性 + 跨級標籤 ｜ ★收藏 + ○狀態 + 🔖書籤
      const head = document.createElement("div");
      head.className = "row-head";

      const meta = document.createElement("div");
      meta.className = "row-meta";
      const numEl = document.createElement("span");
      numEl.className = "row-index";
      numEl.textContent = String(origNum);
      meta.appendChild(numEl);
      if (posLabel) {
        const posEl = document.createElement("span");
        posEl.className = "pos-tag row-pos";
        posEl.textContent = posLabel;
        meta.appendChild(posEl);
      }
      if (crossLabel) {
        const lvEl = document.createElement("span");
        lvEl.className = "level-badge cross-level row-cross";
        lvEl.textContent = crossLabel;
        meta.appendChild(lvEl);
      }

      const actions = document.createElement("div");
      actions.className = "row-actions";

      const starBtn = document.createElement("button");
      starBtn.type = "button";
      starBtn.className = "star-btn row-star-btn";
      starBtn.setAttribute("aria-label", "收藏此單字");
      starBtn.setAttribute("aria-pressed", String(rec.bookmarked));
      starBtn.textContent = rec.bookmarked ? "★" : "☆";
      starBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        const next = toggleBookmark(card.id, { fromList: true });
        starBtn.setAttribute("aria-pressed", String(next));
        starBtn.textContent = next ? "★" : "☆";
      });

      const statusBtn = document.createElement("button");
      statusBtn.type = "button";
      statusBtn.dataset.cardId = card.id;
      applyStatusCircleUI(statusBtn, rec.status);
      statusBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        openStatusPopover(statusBtn, card.id);
      });

      const bmBtn = document.createElement("button");
      bmBtn.type = "button";
      bmBtn.className = "row-bookmark-btn";
      bmBtn.dataset.cardId = card.id;
      const isBm = card.id === activeBmId;
      bmBtn.setAttribute("aria-pressed", String(isBm));
      bmBtn.title = isBm ? "取消閱讀書籤" : "設為閱讀書籤";
      bmBtn.textContent = "🔖";
      bmBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        toggleReadingBookmark(card.id);
      });

      actions.append(starBtn, statusBtn, bmBtn);
      head.append(meta, actions);

      // 單字 + 振假名 + 發音
      const wordLine = document.createElement("div");
      wordLine.className = "row-word-line";
      const wordEl = document.createElement("div");
      wordEl.className = "row-word";
      renderRubyInto(wordEl, card.word_ruby, card.word || "—");
      const wordAudioBtn = document.createElement("button");
      wordAudioBtn.type = "button";
      wordAudioBtn.className = "audio-btn audio-btn-icon";
      wordAudioBtn.setAttribute("aria-label", "朗讀單字發音");
      wordAudioBtn.textContent = "🔊";
      wordAudioBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        speakWord(card);
      });
      wordLine.append(wordEl, wordAudioBtn);

      // 中文釋義
      const meaningEl = document.createElement("div");
      meaningEl.className = "row-meaning";
      meaningEl.textContent = card.meaning_zh || "—";

      // 例句（日文 + 高亮 + 發音）＋ 例句中譯
      const exampleWrap = document.createElement("div");
      exampleWrap.className = "row-example";
      const exampleTop = document.createElement("div");
      exampleTop.className = "row-example-top";
      const exampleJaEl = document.createElement("div");
      exampleJaEl.className = "row-example-ja";
      renderRubyInto(exampleJaEl, card.example_ja_ruby, card.example_ja || "—", buildTargetRegexes(card));
      const exAudioBtn = document.createElement("button");
      exAudioBtn.type = "button";
      exAudioBtn.className = "audio-btn audio-btn-icon";
      exAudioBtn.setAttribute("aria-label", "朗讀例句發音");
      exAudioBtn.textContent = "🔊";
      exAudioBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        speakExample(card);
      });
      exampleTop.append(exampleJaEl, exAudioBtn);

      const exampleZhEl = document.createElement("div");
      exampleZhEl.className = "row-example-zh";
      exampleZhEl.textContent = card.example_zh || "—";
      exampleWrap.append(exampleTop, exampleZhEl);

      row.append(head, wordLine, meaningEl, exampleWrap);
      frag.appendChild(row);
    }

    el.wordList.appendChild(frag);
  }

  function openDetailView(cardId) {
    const idx = state.filteredCards.findIndex((c) => c.id === cardId);
    if (idx === -1) return;
    stopAllAudio();
    state.currentIndex = idx;
    state.currentPage = Math.floor(idx / PAGE_SIZE) + 1;
    switchView("detail");
    renderDetailCard();
  }

  function renderCollocations(rawCollocations, targetRegexes = null) {
    el.collocationList.textContent = "";
    if (!Array.isArray(rawCollocations) || rawCollocations.length === 0) {
      el.collocationsBlock.hidden = true;
      return;
    }

    let renderedCount = 0;
    for (const item of rawCollocations) {
      const li = document.createElement("li");
      li.className = "collocation-item";

      if (item && typeof item === "object") {
        const jaSpan = document.createElement("span");
        jaSpan.className = "collocation-ja";
        renderRubyInto(jaSpan, item.ja_ruby, item.ja || "", targetRegexes);
        li.appendChild(jaSpan);

        if (typeof item.zh === "string" && item.zh.trim()) {
          const sep = document.createElement("span");
          sep.className = "collocation-sep";
          sep.textContent = "—";
          const zhSpan = document.createElement("span");
          zhSpan.className = "collocation-zh";
          zhSpan.textContent = item.zh.trim();
          li.append(sep, zhSpan);
        }
        el.collocationList.appendChild(li);
        renderedCount += 1;
      } else if (typeof item === "string" && item.trim()) {
        // 舊格式相容退回純文字顯示
        li.textContent = item.trim();
        el.collocationList.appendChild(li);
        renderedCount += 1;
      }
    }

    el.collocationsBlock.hidden = renderedCount === 0;
  }

function renderDetailCard() {
    const card = getCurrentCard();
    if (!card) {
      el.flashcard.hidden = true;
      el.detailEmptyState.hidden = false;
      el.detailIndexText.textContent = "0 / 0";
      el.btnErrata.disabled = true;
      renderStatusButtons();
      el.detailEmptyTitle.textContent =
        state.allCards.length === 0 ? "尚未載入單字資料" : "目前篩選條件沒有單字了";
      el.detailEmptyDesc.textContent =
        state.allCards.length === 0
          ? "請返回首頁載入正式字庫或示範字庫。"
          : "可以清除條件檢視全部單字，或返回列表。";
      el.btnDetailResetFilter.hidden = state.allCards.length === 0;
      return;
    }

    el.flashcard.hidden = false;
    el.cardBack.hidden = false;
    el.detailEmptyState.hidden = true;
    el.btnErrata.disabled = false;

    const origNum = state.cardIndexMap.get(card.id) || state.currentIndex + 1;
    el.detailIndexText.textContent =
      state.filteredCards.length === state.allCards.length
        ? `#${origNum} / ${state.allCards.length}`
        : `#${origNum}（${state.currentIndex + 1} / ${state.filteredCards.length}）`;

    const crossLabel = getCrossLevelLabel(card);
    const posLabel =
      (typeof card.pos_zh === "string" && card.pos_zh.trim()) ||
      (typeof card.pos === "string" ? card.pos.trim() : "");

    // 1. 單字本體 + 跨級別標籤 + 中文詞性
    renderRubyInto(el.backWord, card.word_ruby, card.word || "—");
    el.backLevelBadge.className = "level-badge cross-level";
    el.backLevelBadge.textContent = crossLabel;
    el.backLevelBadge.hidden = !crossLabel;
    el.backPos.textContent = posLabel;
    el.backPos.hidden = !posLabel;

    // 2. 釋義
    el.meaningZh.textContent = card.meaning_zh || "—";

    // 3. 例句（含振假名 + 目標單字高亮）
    const targetRegexes = buildTargetRegexes(card);
    renderRubyInto(el.exampleJa, card.example_ja_ruby, card.example_ja || "—", targetRegexes);
    el.exampleZh.textContent = card.example_zh || "—";

    // 4. 核心語感
    const nuance = typeof card.core_nuance === "string" ? card.core_nuance.trim() : "";
    el.coreNuanceText.textContent = nuance;
    el.coreNuanceBlock.hidden = !nuance;

    // 5. 常見搭配詞
    renderCollocations(card.collocations, targetRegexes);

    // 6. 易混淆字（最底部，有值才顯示）
    const confusable = typeof card.confusables === "string" ? card.confusables.trim() : "";
    el.confusableText.textContent = confusable;
    el.confusablesBlock.hidden = !confusable;

    renderBookmarkButtons();
    renderStatusButtons();
    window.scrollTo(0, 0);
  }

  function goToOffset(delta) {
    if (state.view !== "detail" || !state.filteredCards.length) return;
    stopAllAudio();
    const total = state.filteredCards.length;
    state.currentIndex = (state.currentIndex + delta + total) % total;
    state.currentPage = Math.floor(state.currentIndex / PAGE_SIZE) + 1;
    renderDetailCard();
  }

  // ==========================================================================
  // 勘誤清單與設定彈窗
  // ==========================================================================
  function renderErrataList() {
    el.errataCount.textContent = String(state.errata.length);
    el.errataList.textContent = "";
    if (!state.errata.length) {
      const li = document.createElement("li");
      li.className = "errata-empty";
      li.textContent = "目前沒有待勘誤項目。";
      el.errataList.appendChild(li);
      return;
    }

    for (const [idx, item] of state.errata.entries()) {
      const li = document.createElement("li");
      li.className = "errata-item";
      const content = document.createElement("div");

      const title = document.createElement("div");
      const strong = document.createElement("strong");
      strong.textContent = item.word || "";
      title.appendChild(strong);
      title.appendChild(document.createTextNode(`（${item.reading || ""}）`));

      const note = document.createElement("div");
      note.textContent = item.note || "";

      const meta = document.createElement("div");
      meta.className = "errata-item-meta";
      meta.textContent = `${item.id}・${item.createdAt}`;
      content.append(title, note, meta);

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "text-btn danger-text";
      delBtn.textContent = "刪除";
      delBtn.addEventListener("click", () => {
        state.errata.splice(idx, 1);
        saveErrata();
        renderErrataList();
      });

      li.append(content, delBtn);
      el.errataList.appendChild(li);
    }
  }

  function openSettingsModal() {
    updateDataSourceLabel();
    renderErrataList();
    el.settingsModal.hidden = false;
  }

  function openErrataModal() {
    const card = getCurrentCard();
    if (!card) return;
    stopAllAudio();
    el.errataCardSummary.textContent = `${card.word}（${card.reading}）— id: ${card.id}`;
    el.errataNoteInput.value = "";
    el.errataModal.hidden = false;
    setTimeout(() => el.errataNoteInput.focus(), 50);
  }

  function submitErrata() {
    const card = getCurrentCard();
    if (!card) return;
    const note = el.errataNoteInput.value.trim();
    if (!note) {
      showToast("請輸入勘誤備註");
      return;
    }
    state.errata.push({
      id: card.id,
      level: state.activeLevel,
      word: card.word,
      reading: card.reading,
      meaning_zh: card.meaning_zh,
      note,
      createdAt: new Date().toISOString(),
    });
    saveErrata();
    el.errataModal.hidden = true;
    showToast("已加入待勘誤清單");
  }

  // ==========================================================================
  // 進度匯出／匯入
  // ==========================================================================
  function exportProgress() {
    const payload = {
      version: 2,
      exportedAt: new Date().toISOString(),
      progress: state.progress,
      readingBookmarks: state.readingBookmarks,
      prefs: state.prefs,
      daily: state.daily,
      errata: state.errata,
    };
    downloadJson(`jlpt_vocab_progress_${getTodayKey()}.json`, payload);
    showToast("已匯出進度 JSON");
  }

  function importProgressFile(file) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result || "{}"));
        if (!parsed || typeof parsed !== "object" || !parsed.progress || typeof parsed.progress !== "object") {
          throw new Error("格式不符合進度備份檔");
        }
        state.progress = { ...state.progress, ...parsed.progress };
        if (parsed.prefs && typeof parsed.prefs === "object" && Number(parsed.prefs.dailyGoal) > 0) {
          state.prefs.dailyGoal = Number(parsed.prefs.dailyGoal);
          state.daily.goal = state.prefs.dailyGoal;
        }
        if (parsed.daily && parsed.daily.date === getTodayKey() && Array.isArray(parsed.daily.ids)) {
          state.daily.ids = Array.from(new Set([...state.daily.ids, ...parsed.daily.ids.filter((x) => typeof x === "string")]));
          saveDaily();
        }
        if (parsed.readingBookmarks && typeof parsed.readingBookmarks === "object" && !Array.isArray(parsed.readingBookmarks)) {
          state.readingBookmarks = { ...state.readingBookmarks, ...parsed.readingBookmarks };
          saveReadingBookmarks();
        }
        if (Array.isArray(parsed.errata)) {
          state.errata = parsed.errata;
          saveErrata();
        }
        saveProgress();
        savePrefs();
        renderDailyGoal();
        updateCounts();
        applyFilter();
        renderErrataList();
        showToast("進度匯入完成");
      } catch (err) {
        showToast(`匯入失敗：${err.message}`);
      } finally {
        el.inputImportProgress.value = "";
      }
    };
    reader.readAsText(file, "utf-8");
  }

  // ==========================================================================
  // 事件綁定
  // ==========================================================================
function bindEvents() {
    el.btnThemeToggle.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      applyTheme(current === "dark" ? "light" : "dark");
    });

    // 視圖切換：首頁 ↔ 列表 ↔ 詳情
    el.btnBackHome.addEventListener("click", () => {
      stopAllAudio();
      closeStatusPopover();
      renderLevelCards();
      switchView("home");
    });

    el.btnBackToList.addEventListener("click", () => {
      stopAllAudio();
      const card = getCurrentCard();
      switchView("list");
      renderList();
      if (card) {
        requestAnimationFrame(() => scrollToCardInList(card.id, { highlight: false }));
      }
    });

    el.btnQuizMode.addEventListener("click", () => {
      if (!state.filteredCards.length) return;
      stopAllAudio();
      const startIdx = Math.min(
        Math.max(0, (state.currentPage - 1) * PAGE_SIZE),
        state.filteredCards.length - 1
      );
      state.currentIndex = startIdx;
      switchView("detail");
      renderDetailCard();
    });

    // 列表搜尋（簡易防抖，避免輸入法組字時頻繁重繪）
    let searchTimer = null;
    el.searchInput.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.searchQuery = el.searchInput.value;
        applyFilter();
        renderList();
      }, 150);
    });

    el.filterGroup.addEventListener("click", (e) => {
      const pill = e.target.closest(".pill");
      if (!pill || !pill.dataset.filter) return;
      state.filter = pill.dataset.filter;
      applyFilter();
      renderList();
    });

    el.btnJumpBookmark.addEventListener("click", jumpToReadingBookmark);

    el.btnResetFilter.addEventListener("click", () => {
      state.filter = "all";
      state.searchQuery = "";
      el.searchInput.value = "";
      applyFilter();
      renderList();
    });

    el.btnDetailResetFilter.addEventListener("click", () => {
      state.filter = "all";
      state.searchQuery = "";
      el.searchInput.value = "";
      applyFilter();
      renderDetailCard();
    });

    // 列表四態狀態小選單
    el.statusPopover.addEventListener("click", (e) => {
      const item = e.target.closest(".status-popover-item");
      if (!item || !item.dataset.popoverStatus || !state.activeStatusCardId) return;
      const cardId = state.activeStatusCardId;
      const status = item.dataset.popoverStatus;
      setCardStatus(cardId, status);
      const label = STATUS_META[status]?.label || item.textContent.trim();
      showToast(`已標記為「${label}」`);
      closeStatusPopover();

      if (state.filter !== "all" && state.filter !== "bookmarked" && status !== state.filter) {
        applyFilter({ keepPosition: false, preservePage: true });
        renderList();
      } else {
        for (const btn of el.wordList.querySelectorAll(".status-circle-btn")) {
          if (btn.dataset.cardId === cardId) {
            applyStatusCircleUI(btn, status);
            break;
          }
        }
      }
    });

    document.addEventListener("click", (e) => {
      if (el.statusPopover.hidden) return;
      if (!e.target.closest("#statusPopover") && !e.target.closest(".status-circle-btn")) {
        closeStatusPopover();
      }
    });

    window.addEventListener("resize", closeStatusPopover);
    window.addEventListener(
      "scroll",
      () => {
        if (!el.statusPopover.hidden) closeStatusPopover();
      },
      { passive: true }
    );

    // 詳情卡發音與收藏
    el.btnPlayWordBack.addEventListener("click", (e) => {
      e.stopPropagation();
      const card = getCurrentCard();
      if (card) speakWord(card);
    });

    el.btnPlayExample.addEventListener("click", (e) => {
      e.stopPropagation();
      const card = getCurrentCard();
      if (card) speakExample(card);
    });

    el.btnBookmarkBack.addEventListener("click", (e) => {
      e.stopPropagation();
      const card = getCurrentCard();
      if (card) toggleBookmark(card.id);
    });

    // 詳情卡左右滑動切換單字
    el.cardStage.addEventListener(
      "touchstart",
      (e) => {
        if (state.view !== "detail" || e.touches.length !== 1) return;
        state.touchStart = {
          x: e.touches[0].clientX,
          y: e.touches[0].clientY,
        };
      },
      { passive: true }
    );

    el.cardStage.addEventListener(
      "touchend",
      (e) => {
        if (state.view !== "detail" || !state.touchStart || e.changedTouches.length !== 1) return;
        const dx = e.changedTouches[0].clientX - state.touchStart.x;
        const dy = e.changedTouches[0].clientY - state.touchStart.y;
        state.touchStart = null;

        if (Math.abs(dx) >= SWIPE_THRESHOLD_X && Math.abs(dx) > Math.abs(dy) * SWIPE_RATIO) {
          goToOffset(dx < 0 ? 1 : -1);
        }
      },
      { passive: true }
    );

    // 桌面鍵盤快捷鍵
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (!el.statusPopover.hidden) closeStatusPopover();
        else if (!el.errataModal.hidden) el.errataModal.hidden = true;
        else if (!el.settingsModal.hidden) el.settingsModal.hidden = true;
        return;
      }
      if (state.view !== "detail") return;
      if (!el.settingsModal.hidden || !el.errataModal.hidden) return;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      if (e.key === "ArrowRight") goToOffset(1);
      else if (e.key === "ArrowLeft") goToOffset(-1);
    });

    // 詳情卡底部四態狀態列
    for (const btn of el.statusBtns) {
      btn.addEventListener("click", () => {
        const card = getCurrentCard();
        if (!card) return;
        const status = btn.dataset.status;
        setCardStatus(card.id, status);
        showToast(`已標記為「${btn.textContent.trim()}」`);
        if (state.filter !== "all" && state.filter !== "bookmarked" && status !== state.filter) {
          applyFilter({ keepPosition: true, preservePage: true });
          renderDetailCard();
        }
      });
    }

    // 設定／勘誤彈窗
    el.btnOpenSettings.addEventListener("click", openSettingsModal);
    el.btnEditGoal.addEventListener("click", () => {
      openSettingsModal();
      setTimeout(() => el.inputDailyGoal.focus(), 50);
    });
    el.btnCloseSettings.addEventListener("click", () => (el.settingsModal.hidden = true));
    el.settingsModal.addEventListener("click", (e) => {
      if (e.target === el.settingsModal) el.settingsModal.hidden = true;
    });

    el.btnUseOfficial.addEventListener("click", () => {
      el.settingsModal.hidden = true;
      loadLevelData(state.activeLevel, { forceSample: false });
    });
    el.btnUseSample.addEventListener("click", () => {
      el.settingsModal.hidden = true;
      loadLevelData(state.activeLevel, { forceSample: true });
    });

    el.btnSaveGoal.addEventListener("click", () => {
      const val = Math.max(1, Math.min(500, Math.round(Number(el.inputDailyGoal.value) || 20)));
      state.prefs.dailyGoal = val;
      state.daily.goal = val;
      savePrefs();
      saveDaily();
      renderDailyGoal();
      showToast(`每日目標已更新為 ${val} 字`);
    });

    el.btnExportProgress.addEventListener("click", exportProgress);
    el.inputImportProgress.addEventListener("change", (e) => {
      importProgressFile(e.target.files?.[0]);
    });

    el.btnErrata.addEventListener("click", openErrataModal);
    el.btnCloseErrata.addEventListener("click", () => (el.errataModal.hidden = true));
    el.btnCancelErrata.addEventListener("click", () => (el.errataModal.hidden = true));
    el.errataModal.addEventListener("click", (e) => {
      if (e.target === el.errataModal) el.errataModal.hidden = true;
    });
    el.btnSubmitErrata.addEventListener("click", submitErrata);

    el.btnExportErrata.addEventListener("click", () => {
      if (!state.errata.length) {
        showToast("目前沒有待勘誤項目可匯出");
        return;
      }
      downloadJson("errata_report.json", {
        exportedAt: new Date().toISOString(),
        total: state.errata.length,
        items: state.errata,
      });
      showToast("已匯出 errata_report.json");
    });

    el.btnClearErrata.addEventListener("click", () => {
      if (!state.errata.length) return;
      state.errata = [];
      saveErrata();
      renderErrataList();
      showToast("已清空待勘誤清單");
    });
  }

  function registerServiceWorker() {
    if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
      navigator.serviceWorker.register("./sw.js").catch(() => {
        // 靜默處理
      });
    }
  }

  // ==========================================================================
  // 初始化
  // ==========================================================================
  function init() {
    initTheme();
    loadStorage();
    renderLevelCards();
    switchView("home");
    renderDailyGoal();
    bindEvents();
    registerServiceWorker();
    loadLevelData("N1", { forceSample: false });
  }

  init();
})();
