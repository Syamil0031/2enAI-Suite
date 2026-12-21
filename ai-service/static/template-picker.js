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

    function openPreviewModal() {
      closePreviewModal();
      const tpl = state.templates.find(function (x) {
        return x.id === state.activeTemplateId;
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

      const body = document.createElement("div");
      body.className = "plaud-tp-modal-body";
      if (tpl.id === "default") {
        const note = document.createElement("div");
        note.style.fontSize = "13px";
        note.textContent = t("builtInNote");
        body.appendChild(note);
      } else if (tpl.preview_png_url) {
        const img = document.createElement("img");
        img.src = tpl.preview_png_url;
        img.alt = tpl.name;
        img.loading = "lazy";
        body.appendChild(img);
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
      if (tpl.preview_pdf_url) {
        const pdfLink = document.createElement("a");
        pdfLink.className = "plaud-tp-btn";
        pdfLink.style.textDecoration = "none";
        pdfLink.href = tpl.preview_pdf_url;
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
        saveActiveSelection(selectEl.value);
        updateEngineBadge();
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

    document.addEventListener(
      "keydown",
      function (e) {
        if (e.key === "Escape" && modalEl) {
          e.preventDefault();
          e.stopPropagation();
          closePreviewModal();
        }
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
