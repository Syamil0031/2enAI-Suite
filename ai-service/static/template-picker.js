/*
 * 2enAI-Suite — Agent 3-Only Template Picker Bar (Standalone IIFE)
 * Mounts a compact dark/light-native pill bar directly above LibreChat's chatbox
 * ONLY when Agent 3 ("Template Builder" / agent_ybZoAOiZk5NEu62fjNZsu) is active.
 */
(function () {
  "use strict";
  try {
    if (window.__plaudTemplatePickerLoaded) return;
    window.__plaudTemplatePickerLoaded = true;

    const API_BASE = window.PLAUD_API_BASE || "http://localhost:8000";
    const AGENT3_ID = "agent_ybZoAOiZk5NEu62fjNZsu";
    const AGENT3_PATTERNS = [/template\s*builder/i, /\bagent\s*3\b/i];
    const EXCLUDED_PATTERNS = [
      /2en\s*apps\s*meeting\s*assistant/i,
      /audio\s*to\s*vtt/i,
      /nextcloud\s*rag/i,
      /^vtt$/i,
    ];

    const I18N = {
      en: {
        label: "Template",
        preview: "Preview",
        openPdf: "Open PDF in New Tab",
        close: "Close",
        saved: "Saved",
        noPreview: "No cached preview image available for this template.",
        builtInNote: "Built-in official SV / DBP format.",
        varsLabel: "Detected variables",
      },
      ms: {
        label: "Templat",
        preview: "Pratonton",
        openPdf: "Buka PDF di Tab Baharu",
        close: "Tutup",
        saved: "Disimpan",
        noPreview: "Tiada lakaran kecil pratonton tersedia untuk templat ini.",
        builtInNote: "Format rasmi terbina dalam SV / DBP.",
        varsLabel: "Pemboleh ubah dikesan",
      },
    };

    const state = {
      templates: [],
      activeTemplateId: "default",
      activeMeta: {
        template_id: "default",
        label: "Default Template",
        engine_type: "jinja2",
        krisa_code: "",
      },
      loaded: false,
      loading: false,
      userEmail: "",
      mounted: false,
      statusText: "",
    };

    let barEl = null;
    let selectEl = null;
    let engineBadgeEl = null;
    let statusEl = null;
    let previewBtnEl = null;
    let modalEl = null;
    let expressSubmitting = false;

    const ATTACHMENT_EXT_RE = /\.(vtt|txt|json|docx|pdf)\b/i;

    function getLang() {
      try {
        const v = String(localStorage.getItem("plaud_ui_lang") || "ms").toLowerCase();
        return v.startsWith("en") ? "en" : "ms";
      } catch (_e) {
        return "ms";
      }
    }

    function t(key) {
      const lang = getLang();
      return (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key;
    }

    function getConversationId() {
      try {
        const m = window.location.pathname.match(/\/c\/([A-Za-z0-9_-]+)/);
        return m ? m[1] : "";
      } catch (_e) {
        return "";
      }
    }

    function getUserEmail() {
      if (typeof window.__2enaiGetUserEmail === "function") {
        const em = window.__2enaiGetUserEmail();
        if (em) {
          state.userEmail = em;
          return em;
        }
      }
      return state.userEmail || "";
    }

    function detectIsDark() {
      try {
        const htmlEl = document.documentElement;
        if (htmlEl.classList.contains("dark")) return true;
        if (htmlEl.classList.contains("light")) return false;
      } catch (_e) {}
      return true;
    }

    // Strict Agent 3 detector: ONLY checks chatbox placeholder & <main> top header (never sidebar/nav)
    function isAgent3Active() {
      try {
        const href = String(window.location.href || "");
        if (href.indexOf(AGENT3_ID) !== -1) return true;

        // 1. Primary signal: chatbox textarea placeholder ("Message Template Builder" / "Agent 3")
        const textareas = document.querySelectorAll("form textarea");
        for (let i = 0; i < textareas.length; i++) {
          const ph = String(textareas[i].getAttribute("placeholder") || "").trim();
          if (!ph) continue;
          for (let e = 0; e < EXCLUDED_PATTERNS.length; e++) {
            if (EXCLUDED_PATTERNS[e].test(ph)) return false;
          }
          for (let p = 0; p < AGENT3_PATTERNS.length; p++) {
            if (AGENT3_PATTERNS[p].test(ph)) return true;
          }
        }

        // 2. Secondary signal: top agent selector button strictly inside <main> (never <nav> / <aside>)
        const mainEl = document.querySelector("main");
        if (!mainEl) return false;
        const headerButtons = mainEl.querySelectorAll(
          'button[aria-haspopup], [data-testid="model-switcher-button"], [data-testid="agent-selector"], header button'
        );
        let matchedAgent3 = false;
        for (let j = 0; j < headerButtons.length; j++) {
          const btn = headerButtons[j];
          if (btn.closest("nav, aside")) continue;
          const txt = String(btn.textContent || "").trim();
          if (!txt || txt.length > 80) continue;
          for (let e = 0; e < EXCLUDED_PATTERNS.length; e++) {
            if (EXCLUDED_PATTERNS[e].test(txt)) return false;
          }
          for (let p = 0; p < AGENT3_PATTERNS.length; p++) {
            if (AGENT3_PATTERNS[p].test(txt)) {
              matchedAgent3 = true;
            }
          }
        }
        return matchedAgent3;
      } catch (_e) {
        return false;
      }
    }

    function injectStyles() {
      if (document.getElementById("plaud-tpl-picker-styles")) return;
      const style = document.createElement("style");
      style.id = "plaud-tpl-picker-styles";
      style.textContent = `
        .plaud-tp-bar {
          display: flex;
          align-items: center;
          gap: 6px;
          padding: 4px 10px;
          margin: 4px auto 6px;
          max-width: 768px;
          width: calc(100% - 16px);
          min-height: 34px;
          border-radius: 999px;
          font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          font-size: 12px;
          line-height: 1.2;
          box-sizing: border-box;
        }
        .plaud-tp-bar.dark {
          background-color: #212121;
          border: 1px solid #333333;
          color: #f3f4f6;
        }
        .plaud-tp-bar.light {
          background-color: #f9fafb;
          border: 1px solid #e5e7eb;
          color: #111827;
        }
        .plaud-tp-label {
          font-weight: 600;
          font-size: 12px;
          white-space: nowrap;
          opacity: 0.85;
        }
        .plaud-tp-select {
          flex: 1;
          min-width: 140px;
          max-width: 360px;
          height: 26px;
          border-radius: 999px;
          padding: 2px 9px;
          font-size: 12px;
          line-height: 20px;
          outline: none;
          cursor: pointer;
          box-sizing: border-box;
        }
        .plaud-tp-bar.dark .plaud-tp-select {
          background-color: #2a2a2a;
          border: 1px solid #404040;
          color: #f3f4f6;
          color-scheme: dark;
        }
        .plaud-tp-bar.light .plaud-tp-select {
          background-color: #ffffff;
          border: 1px solid #d1d5db;
          color: #111827;
          color-scheme: light;
        }
        .plaud-tp-btn {
          height: 26px;
          border-radius: 999px;
          padding: 2px 10px;
          font-size: 11.5px;
          line-height: 20px;
          font-weight: 500;
          cursor: pointer;
          white-space: nowrap;
          box-sizing: border-box;
        }
        .plaud-tp-bar.dark .plaud-tp-btn {
          background-color: #2a2a2a;
          border: 1px solid #404040;
          color: #f3f4f6;
        }
        .plaud-tp-bar.dark .plaud-tp-btn:hover { background-color: #333333; }
        .plaud-tp-bar.light .plaud-tp-btn {
          background-color: #ffffff;
          border: 1px solid #d1d5db;
          color: #111827;
        }
        .plaud-tp-bar.light .plaud-tp-btn:hover { background-color: #f3f4f6; }
        .plaud-tp-status {
          font-size: 11.5px;
          opacity: 0.75;
          margin-left: auto;
          white-space: nowrap;
        }
        .plaud-tp-badge {
          border-radius: 999px;
          padding: 1px 7px;
          font-size: 10px;
          line-height: 16px;
          font-weight: 600;
          letter-spacing: 0.02em;
          white-space: nowrap;
        }
        .plaud-tp-badge.krisa {
          background-color: #1f4e79;
          color: #ffffff;
        }
        .plaud-tp-badge.jinja2 {
          background-color: rgba(128, 128, 128, 0.22);
          color: inherit;
        }
        .plaud-tp-modal-overlay {
          position: fixed;
          inset: 0;
          z-index: 10050;
          background: rgba(0, 0, 0, 0.68);
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 18px;
          font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        .plaud-tp-modal {
          width: min(560px, 94vw);
          max-height: 86vh;
          border-radius: 12px;
          overflow: hidden;
          display: flex;
          flex-direction: column;
        }
        .plaud-tp-modal.dark {
          background-color: #171717;
          border: 1px solid #333333;
          color: #f3f4f6;
        }
        .plaud-tp-modal.light {
          background-color: #ffffff;
          border: 1px solid #e5e7eb;
          color: #111827;
        }
        .plaud-tp-modal-hdr {
          padding: 12px 16px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          border-bottom: 1px solid rgba(128, 128, 128, 0.22);
          font-weight: 600;
          font-size: 14px;
        }
        .plaud-tp-modal-body {
          padding: 16px;
          overflow-y: auto;
          display: flex;
          flex-direction: column;
          gap: 12px;
          align-items: center;
        }
        .plaud-tp-modal-body img {
          max-width: 100%;
          max-height: 460px;
          border-radius: 6px;
          box-shadow: 0 4px 16px rgba(0, 0, 0, 0.28);
          background: #ffffff;
        }
        .plaud-tp-modal-body iframe {
          width: 100%;
          height: 460px;
          border: 0;
          border-radius: 6px;
          background: #ffffff;
        }
        .plaud-tp-modal-foot {
          padding: 10px 16px;
          display: flex;
          justify-content: flex-end;
          gap: 8px;
          border-top: 1px solid rgba(128, 128, 128, 0.22);
        }
      `;
      document.head.appendChild(style);
    }

    async function fetchPublicTemplates() {
      if (state.loading) return;
      state.loading = true;
      try {
        const headers = {};
        const em = getUserEmail();
        if (em) headers["X-2enAI-Email"] = em;
        const resp = await fetch(API_BASE + "/api/v1/templates/public", { headers: headers });
        if (!resp.ok) return;
        const data = await resp.json();
        if (Array.isArray(data.templates)) {
          state.templates = data.templates;
          state.activeTemplateId = data.active_template_id || "default";
          state.loaded = true;
          renderSelectOptions();
        }
      } catch (_err) {
      } finally {
        state.loading = false;
      }
    }

    async function saveActiveSelection(templateId) {
      state.activeTemplateId = templateId;
      try {
        const headers = { "Content-Type": "application/json" };
        const em = getUserEmail();
        if (em) headers["X-2enAI-Email"] = em;
        const resp = await fetch(API_BASE + "/api/v1/templates/active-selection", {
          method: "POST",
          headers: headers,
          body: JSON.stringify({
            template_id: templateId,
            conversation_id: getConversationId(),
          }),
        });
        if (resp.ok && statusEl) {
          statusEl.textContent = "✓ " + t("saved");
          setTimeout(function () {
            if (statusEl) statusEl.textContent = "";
          }, 2200);
        }
      } catch (_err) {}
    }

    function updateEngineBadge() {
      if (!engineBadgeEl) return;
      const tpl = state.templates.find(function (x) {
        return x.id === state.activeTemplateId;
      });
      const isKrisa = tpl && String(tpl.engine_type || "jinja2").toLowerCase() === "krisa_mcp";
      engineBadgeEl.className = "plaud-tp-badge " + (isKrisa ? "krisa" : "jinja2");
      engineBadgeEl.textContent = isKrisa ? "KRISA MCP" : "Jinja2";
    }

    function renderSelectOptions() {
      if (!selectEl) return;
      selectEl.textContent = "";
      state.templates.forEach(function (tpl) {
        const opt = document.createElement("option");
        opt.value = tpl.id;
        const isKrisa = String(tpl.engine_type || "jinja2").toLowerCase() === "krisa_mcp";
        const prefix = isKrisa ? "[KRISA MCP] " : (tpl.is_default ? "★ " : "");
        opt.textContent = prefix + tpl.name;
        if (tpl.id === state.activeTemplateId) opt.selected = true;
        selectEl.appendChild(opt);
      });
      updateEngineBadge();
    }

    function closePreviewModal() {
      if (modalEl) {
        modalEl.remove();
        modalEl = null;
      }
    }

    function resolveApiUrl(url) {
      if (!url) return "";
      const s = String(url).trim();
      if (!s) return "";
      if (/^https?:\/\//i.test(s)) return s;
      return API_BASE.replace(/\/+$/, "") + (s.startsWith("/") ? s : "/" + s);
    }

    function openPreviewModal() {
      closePreviewModal();
      const liveId =
        selectEl && selectEl.value ? String(selectEl.value) : String(state.activeTemplateId || "default");
      const tpl = state.templates.find(function (x) {
        return x.id === liveId;
      });
      if (!tpl) return;

      const isDark = detectIsDark();
      modalEl = document.createElement("div");
      modalEl.className = "plaud-tp-modal-overlay";
      modalEl.addEventListener("click", function (e) {
        if (e.target === modalEl) closePreviewModal();
      });

      const box = document.createElement("div");
      box.className = "plaud-tp-modal " + (isDark ? "dark" : "light");

      const hdr = document.createElement("div");
      hdr.className = "plaud-tp-modal-hdr";
      const titleSpan = document.createElement("span");
      titleSpan.textContent = tpl.name;
      const xBtn = document.createElement("button");
      xBtn.type = "button";
      xBtn.className = "plaud-tp-btn";
      xBtn.textContent = "✕";
      xBtn.addEventListener("click", closePreviewModal);
      hdr.append(titleSpan, xBtn);

      const previewPngUrl = resolveApiUrl(tpl.preview_png_url);
      const previewPdfUrl = resolveApiUrl(tpl.preview_pdf_url);

      function buildPdfFrame(pdfUrl) {
        const frame = document.createElement("iframe");
        frame.src = pdfUrl + "#toolbar=0&navpanes=0&view=FitH";
        frame.title = tpl.name;
        return frame;
      }

      const body = document.createElement("div");
      body.className = "plaud-tp-modal-body";
      if (tpl.id === "default") {
        const note = document.createElement("div");
        note.style.fontSize = "13px";
        note.textContent = t("builtInNote");
        body.appendChild(note);
      } else if (previewPngUrl) {
        const img = document.createElement("img");
        img.src = previewPngUrl;
        img.alt = tpl.name;
        img.loading = "lazy";
        img.addEventListener("error", function () {
          if (previewPdfUrl && tpl.has_preview_pdf) {
            img.replaceWith(buildPdfFrame(previewPdfUrl));
          } else {
            const note = document.createElement("div");
            note.style.fontSize = "13px";
            note.textContent = t("noPreview");
            img.replaceWith(note);
          }
        });
        body.appendChild(img);
      } else if (previewPdfUrl && tpl.has_preview_pdf) {
        body.appendChild(buildPdfFrame(previewPdfUrl));
      } else {
        const note = document.createElement("div");
        note.style.fontSize = "13px";
        note.textContent = t("noPreview");
        body.appendChild(note);
      }

      if (Array.isArray(tpl.fields_schema) && tpl.fields_schema.length) {
        const varsInfo = document.createElement("div");
        varsInfo.style.cssText = "font-size:12px;opacity:0.8;text-align:center;";
        varsInfo.textContent =
          t("varsLabel") + ": " + tpl.fields_schema.map(function (v) { return "{{ " + v + " }}"; }).join(", ");
        body.appendChild(varsInfo);
      }

      const foot = document.createElement("div");
      foot.className = "plaud-tp-modal-foot";
      if (previewPdfUrl) {
        const pdfLink = document.createElement("a");
        pdfLink.className = "plaud-tp-btn";
        pdfLink.style.textDecoration = "none";
        pdfLink.href = previewPdfUrl;
        pdfLink.target = "_blank";
        pdfLink.rel = "noopener noreferrer";
        pdfLink.textContent = t("openPdf") + " ↗";
        foot.appendChild(pdfLink);
      }
      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "plaud-tp-btn";
      closeBtn.textContent = t("close");
      closeBtn.addEventListener("click", closePreviewModal);
      foot.appendChild(closeBtn);

      box.tabIndex = -1;
      box.append(hdr, body, foot);
      modalEl.appendChild(box);
      document.body.appendChild(modalEl);
      try {
        box.focus({ preventScroll: true });
      } catch (_) {}
    }

    function applyChatScrollClearance(active) {
      if (!document.body) return;
      document.body.classList.toggle("plaud-agent3-picker-mounted", Boolean(active));
      let styleTag = document.getElementById("plaud-tp-clearance-css");
      if (active) {
        if (!styleTag) {
          styleTag = document.createElement("style");
          styleTag.id = "plaud-tp-clearance-css";
          styleTag.textContent = [
            "body.plaud-agent3-picker-mounted main .scrollbar-gutter-stable.overflow-y-auto > div:last-child {",
            "  padding-bottom: 36px !important;",
            "}",
            "body.plaud-agent3-picker-mounted button[aria-label*='scroll' i],",
            "body.plaud-agent3-picker-mounted button[aria-label*='bottom' i] {",
            "  margin-bottom: 8px !important;",
            "}",
          ].join("\n");
          document.head.appendChild(styleTag);
        }
      } else if (styleTag) {
        styleTag.remove();
      }
    }

    function unmountBar() {
      if (barEl && barEl.parentElement) {
        barEl.remove();
        console.debug("[2enAI TemplatePicker] Unmounted (non-Agent 3 view)");
      }
      barEl = null;
      selectEl = null;
      engineBadgeEl = null;
      statusEl = null;
      previewBtnEl = null;
      state.mounted = false;
      applyChatScrollClearance(false);
      closePreviewModal();
    }

    function mountBarIfAgent3() {
      if (!isAgent3Active()) {
        if (state.mounted) unmountBar();
        return;
      }

      const ta = document.querySelector("main form textarea") || document.querySelector("form textarea");
      const form = ta ? ta.closest("form") : null;
      if (!form || !form.parentElement) return;

      injectStyles();
      const isDark = detectIsDark();
      if (barEl && document.body.contains(barEl)) {
        barEl.className = "plaud-tp-bar " + (isDark ? "dark" : "light");
        return;
      }

      barEl = document.createElement("div");
      barEl.id = "plaud-agent3-template-picker";
      barEl.className = "plaud-tp-bar " + (isDark ? "dark" : "light");

      const lbl = document.createElement("span");
      lbl.className = "plaud-tp-label";
      lbl.textContent = t("label") + ":";

      selectEl = document.createElement("select");
      selectEl.className = "plaud-tp-select";
      selectEl.addEventListener("change", function () {
        const nextId = String(selectEl.value || "default");
        state.activeTemplateId = nextId;
        state.activeMeta = getActiveTemplateMeta();
        updateEngineBadge();
        saveActiveSelection(nextId);
      });

      engineBadgeEl = document.createElement("span");
      engineBadgeEl.className = "plaud-tp-badge jinja2";
      engineBadgeEl.textContent = "Jinja2";

      previewBtnEl = document.createElement("button");
      previewBtnEl.type = "button";
      previewBtnEl.className = "plaud-tp-btn";
      previewBtnEl.textContent = t("preview");
      previewBtnEl.addEventListener("click", openPreviewModal);

      statusEl = document.createElement("span");
      statusEl.className = "plaud-tp-status";

      barEl.append(lbl, selectEl, engineBadgeEl, previewBtnEl, statusEl);
      form.parentElement.insertBefore(barEl, form);
      state.mounted = true;
      applyChatScrollClearance(true);
      console.debug("[2enAI TemplatePicker] Mounted on Agent 3 (Template Builder)", {
        path: window.location.pathname,
      });

      if (!state.loaded) {
        fetchPublicTemplates();
      } else {
        renderSelectOptions();
      }
    }

    // -----------------------------------------------------------------------
    // Express Mode (Zero-Prompt Attachment Generation) — Strictly Agent 3 Only
    // -----------------------------------------------------------------------

    function extractKrisaCode(templateId, label) {
      const mId = String(templateId || "").match(/krisa_(d\d{2})/i);
      if (mId) return mId[1].toUpperCase();
      const mLbl = String(label || "").match(/\b(D\d{2})\b/i);
      if (mLbl) return mLbl[1].toUpperCase();
      return "";
    }

    function getActiveTemplateMeta() {
      // Always prefer the live <select> DOM value as source of truth so switching templates never needs a refresh
      const liveId =
        selectEl && selectEl.value ? String(selectEl.value) : String(state.activeTemplateId || "default");
      state.activeTemplateId = liveId;

      const tpl = state.templates.find(function (x) {
        return x.id === liveId;
      });
      if (tpl) {
        const cleanLabel = String(tpl.name || tpl.id || "Default Template").trim();
        const engineType = String(tpl.engine_type || "jinja2").toLowerCase();
        const meta = {
          template_id: String(tpl.id || liveId),
          label: cleanLabel,
          engine_type: engineType,
          krisa_code: extractKrisaCode(tpl.id || liveId, cleanLabel),
        };
        state.activeMeta = meta;
        return meta;
      }

      let liveLabel = liveId || "Default Template";
      let optionLooksKrisa = false;
      if (selectEl && selectEl.selectedOptions && selectEl.selectedOptions[0]) {
        const rawOpt = String(selectEl.selectedOptions[0].textContent || "").trim();
        optionLooksKrisa = /^\[KRISA MCP\]/i.test(rawOpt);
        const cleaned = rawOpt.replace(/^(\[KRISA MCP\]\s*|★\s*)/i, "").trim();
        if (cleaned) liveLabel = cleaned;
      }
      const isKrisa =
        optionLooksKrisa ||
        /^krisa_/i.test(liveId) ||
        (engineBadgeEl && engineBadgeEl.classList.contains("krisa"));
      const fallbackMeta = {
        template_id: liveId || "default",
        label: liveLabel,
        engine_type: isKrisa ? "krisa_mcp" : "jinja2",
        krisa_code: extractKrisaCode(liveId, liveLabel),
      };
      state.activeMeta = fallbackMeta;
      return fallbackMeta;
    }

    function buildExpressPrompt(meta) {
      const safeLabel = (meta && meta.label) || "Default Template";
      if (meta && meta.engine_type === "krisa_mcp") {
        const code = (meta && meta.krisa_code) || "D01";
        return (
          '[EXPRESS MODE] Call generate_krisa_from_attachment(template_code="' +
          code +
          '") for "' +
          safeLabel +
          '" and output ONLY its returned markdown_response verbatim. Do not call any other tool.'
        );
      }
      return (
        '[EXPRESS MODE] Process the attached file and generate the document using the active template "' +
        safeLabel +
        '". Use ONLY facts from the attachment.'
      );
    }

    function getComposerElements() {
      const ta =
        document.querySelector("main form textarea") ||
        document.querySelector("form textarea");
      const form = ta ? ta.closest("form") : null;
      if (!ta || !form) return { ta: null, form: null, sendBtn: null };

      const candidates = [
        form.querySelector('button[data-testid="send-button"]'),
        form.querySelector('button[type="submit"]'),
        form.querySelector('button[aria-label*="send" i]'),
        form.querySelector('button[aria-label*="hantar" i]'),
      ];
      let sendBtn = null;
      for (let i = 0; i < candidates.length; i++) {
        const btn = candidates[i];
        if (!btn) continue;
        if (barEl && barEl.contains(btn)) continue;
        const testId = String(btn.getAttribute("data-testid") || "").toLowerCase();
        const aria = String(btn.getAttribute("aria-label") || "").toLowerCase();
        if (testId.indexOf("stop") !== -1 || /\bstop\b/.test(aria)) continue;
        sendBtn = btn;
        break;
      }
      return { ta: ta, form: form, sendBtn: sendBtn };
    }

    function hasReadyAttachment(form) {
      if (!form) return false;

      // 1. Ensure no file upload is still in progress inside the composer
      const uploadIndicators = form.querySelectorAll(
        '[role="progressbar"], .animate-spin, [aria-busy="true"], [data-uploading="true"]'
      );
      for (let i = 0; i < uploadIndicators.length; i++) {
        if (barEl && barEl.contains(uploadIndicators[i])) continue;
        return false;
      }

      // 2. Check explicit attachment/file-preview chip selectors in LibreChat composer
      const chipNodes = form.querySelectorAll(
        '[data-testid="file-preview"], [data-testid*="file-preview" i], [data-testid*="attachment" i], [data-testid*="file-chip" i], [data-testid*="file-item" i], .file-preview'
      );
      for (let j = 0; j < chipNodes.length; j++) {
        if (barEl && barEl.contains(chipNodes[j])) continue;
        return true;
      }

      // 3. Check remove-attachment buttons inside the composer form (e.g., LibreChat FileRow remove 'X' button)
      const removeBtns = form.querySelectorAll(
        'button[aria-label*="remove" i], button[aria-label*="delete" i], button[aria-label*="buang" i], button[title*="remove" i]'
      );
      for (let k = 0; k < removeBtns.length; k++) {
        const rbtn = removeBtns[k];
        if (barEl && barEl.contains(rbtn)) continue;
        if (rbtn.disabled) continue;
        return true;
      }

      // 4. Fallback: check non-input elements inside form for staged filename with supported extension
      const textNodes = form.querySelectorAll("span, div, p, a");
      for (let m = 0; m < textNodes.length; m++) {
        const el = textNodes[m];
        if (barEl && barEl.contains(el)) continue;
        if (el.children && el.children.length > 0) continue;
        const txt = String(el.textContent || "").trim();
        if (txt && txt.length <= 180 && ATTACHMENT_EXT_RE.test(txt)) {
          return true;
        }
      }

      return false;
    }

    function canTriggerExpressMode(ta, form) {
      if (expressSubmitting) return false;
      if (!isAgent3Active()) return false;
      if (!state.mounted || !barEl || !document.body.contains(barEl)) return false;
      if (!ta || !form) return false;
      // Zero impact on normal prompts: only trigger when textarea is completely empty/whitespace
      if (String(ta.value || "").trim() !== "") return false;
      return hasReadyAttachment(form);
    }

    function setReactTextareaValue(ta, text) {
      const desc = Object.getOwnPropertyDescriptor(
        window.HTMLTextAreaElement.prototype,
        "value"
      );
      if (desc && typeof desc.set === "function") {
        desc.set.call(ta, text);
      } else {
        ta.value = text;
      }
      ta.dispatchEvent(new Event("input", { bubbles: true }));
    }

    function runExpressSubmit(ta, form, sendBtn) {
      expressSubmitting = true;
      setTimeout(function () {
        expressSubmitting = false;
      }, 400);

      const meta = getActiveTemplateMeta();
      const promptText = buildExpressPrompt(meta);
      setReactTextareaValue(ta, promptText);
      console.debug("[2enAI TemplatePicker] Express Mode triggered", {
        template_id: meta.template_id,
        engine_type: meta.engine_type,
      });

      const flush =
        typeof window.requestAnimationFrame === "function"
          ? window.requestAnimationFrame
          : function (cb) {
              setTimeout(cb, 0);
            };
      flush(function () {
        setTimeout(function () {
          const live = getComposerElements();
          const btn = live.sendBtn || sendBtn;
          if (btn && !btn.disabled && btn.getAttribute("aria-disabled") !== "true") {
            btn.click();
          } else if (form && typeof form.requestSubmit === "function") {
            form.requestSubmit();
          }
        }, 0);
      });
    }

    document.addEventListener(
      "click",
      function (e) {
        if (expressSubmitting) return;
        const { ta, form, sendBtn } = getComposerElements();
        if (!sendBtn) return;
        if (e.target !== sendBtn && !sendBtn.contains(e.target)) return;
        if (sendBtn.disabled || sendBtn.getAttribute("aria-disabled") === "true") return;
        if (!canTriggerExpressMode(ta, form)) return;

        e.preventDefault();
        e.stopPropagation();
        if (typeof e.stopImmediatePropagation === "function") {
          e.stopImmediatePropagation();
        }
        runExpressSubmit(ta, form, sendBtn);
      },
      true
    );

    document.addEventListener(
      "keydown",
      function (e) {
        if (e.key === "Escape" && modalEl) {
          e.preventDefault();
          e.stopPropagation();
          closePreviewModal();
          return;
        }
        if (expressSubmitting) return;
        if (e.key !== "Enter") return;
        if (e.shiftKey || e.ctrlKey || e.metaKey || e.altKey || e.isComposing || e.keyCode === 229) {
          return;
        }
        const { ta, form, sendBtn } = getComposerElements();
        if (!ta || e.target !== ta) return;
        if (!canTriggerExpressMode(ta, form)) return;

        e.preventDefault();
        e.stopPropagation();
        if (typeof e.stopImmediatePropagation === "function") {
          e.stopImmediatePropagation();
        }
        runExpressSubmit(ta, form, sendBtn);
      },
      true
    );

    window.addEventListener("2enai:templates-updated", function () {
      fetchPublicTemplates();
    });
    window.addEventListener("plaud:templates-updated", function () {
      fetchPublicTemplates();
    });
    window.addEventListener("plaud:lang-changed", function () {
      if (barEl) {
        const lblEl = barEl.querySelector(".plaud-tp-label");
        if (lblEl) lblEl.textContent = t("label") + ":";
      }
      if (previewBtnEl) previewBtnEl.textContent = t("preview");
    });

    function init() {
      mountBarIfAgent3();
      if (typeof MutationObserver !== "undefined" && document.body) {
        let timer = null;
        const obs = new MutationObserver(function () {
          if (timer) return;
          timer = setTimeout(function () {
            timer = null;
            mountBarIfAgent3();
          }, 180);
        });
        obs.observe(document.body, { childList: true, subtree: true });
      }
    }

    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", init);
    } else {
      init();
    }
  } catch (err) {
    console.error("[2enAI TemplatePicker] Init error:", err);
  }
})();
