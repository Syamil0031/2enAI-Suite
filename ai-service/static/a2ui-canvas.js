/**
 * PLAUD Transcript Editor, VTT File Card & Live AI Queue Workspace for LibreChat
 * Production UI: unified neutral charcoal tokens, monochrome SVG icon system,
 * zero emojis / raw Unicode glyphs, and XSS-safe DOM rendering.
 */
(function () {
  if (window.__PLAUD_A2UI_CANVAS_LOADED__) return;
  window.__PLAUD_A2UI_CANVAS_LOADED__ = true;

  const API_BASE = "http://localhost:8000";
  const CANVAS_URL_RE = /\/api\/v1\/canvas\/([a-zA-Z0-9_-]{6,32})\/surface/;

  function svgIcon(inner, extraClass = "") {
    const clsAttr = extraClass ? ` class="${extraClass}"` : "";
    return `<svg${clsAttr} width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
  }

  const SVG = {
    play: svgIcon(`<polygon points="6 4 20 12 6 20 6 4"/>`),
    square: svgIcon(`<rect x="5" y="5" width="14" height="14" rx="2"/>`),
    plus: svgIcon(`<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>`),
    minus: svgIcon(`<line x1="5" y1="12" x2="19" y2="12"/>`),
    trash: svgIcon(`<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>`),
    moreVertical: svgIcon(`<circle cx="12" cy="5" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="12" cy="19" r="1"/>`),
    edit: svgIcon(`<path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>`),
    check: svgIcon(`<polyline points="20 6 9 17 4 12"/>`),
    x: svgIcon(`<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>`),
    download: svgIcon(`<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>`),
    save: svgIcon(`<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/>`),
    refresh: svgIcon(`<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>`),
    arrowLeft: svgIcon(`<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>`),
    fileText: svgIcon(`<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>`),
    layers: svgIcon(`<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>`),
    panelRight: svgIcon(`<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="15" y1="3" x2="15" y2="21"/>`),
    chevron: svgIcon(`<polyline points="6 9 12 15 18 9"/>`, "a2ui-chevron"),
    film: svgIcon(`<rect x="2" y="2" width="20" height="20" rx="2.18" ry="2.18"/><line x1="7" y1="2" x2="7" y2="22"/><line x1="17" y1="2" x2="17" y2="22"/><line x1="2" y1="12" x2="22" y2="12"/><line x1="2" y1="7" x2="7" y2="7"/><line x1="2" y1="17" x2="7" y2="17"/><line x1="17" y1="17" x2="22" y2="17"/><line x1="17" y1="7" x2="22" y2="7"/>`),
    audio: svgIcon(`<path d="M2 10v3"/><path d="M6 6v11"/><path d="M10 3v18"/><path d="M14 8v7"/><path d="M18 5v13"/><path d="M22 10v3"/>`),
    eye: svgIcon(`<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>`),
    externalLink: svgIcon(`<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>`),
    search: svgIcon(`<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>`),
    pause: svgIcon(`<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>`),
    volume2: svgIcon(`<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>`),
    volumeX: svgIcon(`<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>`),
    book: svgIcon(`<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>`),
    tag: svgIcon(`<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/>`),
  };

  let currentJobId = null;
  let currentSurface = null;
  let cuesState = [];
  let isOpen = false;
  let isBusy = false;
  let busyAction = null;
  let statusMsg = "";
  let statusType = "info";
  let audioEl = null;
  let activeCueId = null;
  let previewStopAt = null;
  let isProgrammaticSeek = false;
  let hasUnsavedChanges = false;
  let unsavedIndicatorEl = null;
  let isFindReplaceOpen = false;
  let findQuery = "";
  let replaceQuery = "";
  let findStatusMsg = "";
  let lastHighlightedCueIndex = -1;
  let cueItemEls = [];
  const seenJobIds = new Set();

  if (!window.__PLAUD_BEFOREUNLOAD_BOUND__) {
    window.__PLAUD_BEFOREUNLOAD_BOUND__ = true;
    window.addEventListener("beforeunload", (e) => {
      if (hasUnsavedChanges) {
        e.preventDefault();
        e.returnValue = "";
      }
    });
  }

  const style = document.createElement("style");
  style.textContent = `
    :root,
    html.dark {
      --plaud-bg: #171717;
      --plaud-surface: #212121;
      --plaud-surface-hover: #2a2a2a;
      --plaud-border: rgba(255, 255, 255, 0.10);
      --plaud-border-strong: rgba(255, 255, 255, 0.18);
      --plaud-text: #ececec;
      --plaud-text-muted: #9b9b9b;
      --plaud-input-bg: #141414;
      --plaud-focus-ring: rgba(255, 255, 255, 0.32);

      --plaud-btn-primary-bg: #f4f4f5;
      --plaud-btn-primary-fg: #18181b;
      --plaud-btn-primary-hover: #e4e4e7;

      --plaud-btn-secondary-bg: rgba(255, 255, 255, 0.06);
      --plaud-btn-secondary-fg: #ececec;
      --plaud-btn-secondary-hover: rgba(255, 255, 255, 0.12);

      --plaud-btn-ghost-hover: rgba(255, 255, 255, 0.08);

      --plaud-ts-start-bg: rgba(59, 130, 246, 0.12);
      --plaud-ts-start-fg: #93c5fd;
      --plaud-ts-start-border: rgba(59, 130, 246, 0.25);
      --plaud-ts-start-hover: rgba(59, 130, 246, 0.20);

      --plaud-ts-end-bg: rgba(16, 185, 129, 0.12);
      --plaud-ts-end-fg: #6ee7b7;
      --plaud-ts-end-border: rgba(16, 185, 129, 0.25);
      --plaud-ts-end-hover: rgba(16, 185, 129, 0.20);
    }

    html:not(.dark) {
      --plaud-bg: #ffffff;
      --plaud-surface: #f7f7f8;
      --plaud-surface-hover: #ececef;
      --plaud-border: rgba(0, 0, 0, 0.10);
      --plaud-border-strong: rgba(0, 0, 0, 0.18);
      --plaud-text: #171717;
      --plaud-text-muted: #6b7280;
      --plaud-input-bg: #ffffff;
      --plaud-focus-ring: rgba(24, 24, 27, 0.28);

      --plaud-btn-primary-bg: #18181b;
      --plaud-btn-primary-fg: #fafafa;
      --plaud-btn-primary-hover: #27272a;

      --plaud-btn-secondary-bg: rgba(0, 0, 0, 0.04);
      --plaud-btn-secondary-fg: #171717;
      --plaud-btn-secondary-hover: rgba(0, 0, 0, 0.08);

      --plaud-btn-ghost-hover: rgba(0, 0, 0, 0.06);

      --plaud-ts-start-bg: rgba(59, 130, 246, 0.10);
      --plaud-ts-start-fg: #1d4ed8;
      --plaud-ts-start-border: rgba(59, 130, 246, 0.28);
      --plaud-ts-start-hover: rgba(59, 130, 246, 0.16);

      --plaud-ts-end-bg: rgba(16, 185, 129, 0.10);
      --plaud-ts-end-fg: #047857;
      --plaud-ts-end-border: rgba(16, 185, 129, 0.28);
      --plaud-ts-end-hover: rgba(16, 185, 129, 0.16);
    }

    body.plaud-a2ui-open #root {
      width: calc(100vw - 540px) !important;
      max-width: calc(100vw - 540px) !important;
      transition: width 0.2s ease;
    }

    #plaud-a2ui-panel {
      position: fixed;
      top: 0;
      right: 0;
      width: 540px;
      max-width: 100vw;
      height: 100vh;
      background: var(--plaud-bg);
      color: var(--plaud-text);
      border-left: 1px solid var(--plaud-border);
      z-index: 9999;
      display: none;
      flex-direction: column;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      box-shadow: -8px 0 28px rgba(0, 0, 0, 0.35);
    }
    body.plaud-a2ui-open #plaud-a2ui-panel {
      display: flex;
    }

    /* Shared Button & Focus Reset */
    #plaud-a2ui-panel button:focus-visible,
    #plaud-a2ui-panel a:focus-visible,
    #plaud-a2ui-panel input:focus-visible,
    #plaud-a2ui-panel textarea:focus-visible,
    #plaud-queue-panel button:focus-visible,
    #plaud-queue-panel a:focus-visible,
    #plaud-queue-panel input:focus-visible,
    button[data-plaud-queue-btn="true"]:focus-visible,
    .plaud-vtt-file-card button:focus-visible,
    .plaud-vtt-file-card a:focus-visible,
    .a2ui-preview-header:focus-visible,
    a.a2ui-canvas-pill:focus-visible {
      outline: 2px solid var(--plaud-focus-ring);
      outline-offset: 2px;
    }

    .a2ui-header {
      padding: 14px 16px;
      background: var(--plaud-surface);
      border-bottom: 1px solid var(--plaud-border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }
    .a2ui-header h3 {
      margin: 0;
      font-size: 15px;
      font-weight: 600;
      color: var(--plaud-text);
      letter-spacing: -0.01em;
    }
    .a2ui-header small {
      color: var(--plaud-text-muted);
      font-size: 12px;
      margin-top: 2px;
      display: flex;
      align-items: center;
      gap: 6px;
      min-width: 0;
    }
    .a2ui-header-text {
      min-width: 0;
      flex: 1;
    }
    .a2ui-header-filename {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      min-width: 0;
    }
    .a2ui-meta-dot {
      width: 3px;
      height: 3px;
      border-radius: 9999px;
      background: currentColor;
      opacity: 0.6;
      flex-shrink: 0;
    }

    .a2ui-body {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .a2ui-audio-pinned {
      flex-shrink: 0;
      background: var(--plaud-surface);
      border-bottom: 1px solid var(--plaud-border);
      padding: 8px 16px 10px;
    }
    .a2ui-audio-label {
      font-size: 11px;
      font-weight: 500;
      color: var(--plaud-text-muted);
      margin-bottom: 6px;
      line-height: 1.2;
    }
    .a2ui-audio {
      display: none !important;
    }
    .plaud-wave-player {
      display: flex;
      flex-direction: column;
      gap: 8px;
      background: var(--plaud-bg);
      border: 1px solid var(--plaud-border);
      border-radius: 9px;
      padding: 8px 10px;
      box-sizing: border-box;
    }
    .plaud-wave-canvas {
      width: 100%;
      height: 44px;
      display: block;
      cursor: pointer;
      touch-action: none;
      user-select: none;
    }
    .plaud-wave-controls {
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
    }
    .plaud-wave-play-btn {
      width: 28px;
      height: 28px;
      padding: 0;
      border-radius: 9999px;
      background: var(--plaud-btn-primary-bg);
      color: var(--plaud-btn-primary-fg) !important;
      border: 1px solid transparent;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      transition: background 150ms ease, opacity 150ms ease;
    }
    .plaud-wave-play-btn:hover:not(:disabled) {
      background: var(--plaud-btn-primary-hover);
    }
    .plaud-wave-time {
      font-size: 12px;
      font-weight: 500;
      font-family: ui-monospace, SFMono-Regular, monospace;
      font-variant-numeric: tabular-nums;
      color: var(--plaud-text-muted);
      white-space: nowrap;
      user-select: none;
    }
    .plaud-wave-right {
      margin-left: auto;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
    }
    .plaud-wave-speed-btn {
      background: var(--plaud-surface);
      color: var(--plaud-text);
      border: 1px solid var(--plaud-border);
      border-radius: 9999px;
      padding: 3px 9px;
      min-width: 44px;
      font-size: 11.5px;
      font-weight: 600;
      font-family: ui-monospace, SFMono-Regular, monospace;
      font-variant-numeric: tabular-nums;
      cursor: pointer;
      line-height: 1.3;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .plaud-wave-speed-btn:hover {
      background: var(--plaud-surface-hover);
      border-color: var(--plaud-border-strong);
    }

    .a2ui-card {
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      border-radius: 10px;
      padding: 12px;
    }
    .a2ui-section-title {
      font-size: 13px;
      font-weight: 600;
      color: var(--plaud-text);
    }
    .a2ui-speaker-row {
      display: flex;
      gap: 8px;
      align-items: center;
      margin-top: 8px;
    }
    .a2ui-speaker-label {
      min-width: 92px;
      font-size: 12px;
      color: var(--plaud-text-muted);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .a2ui-input,
    .a2ui-textarea {
      background: var(--plaud-input-bg);
      color: var(--plaud-text);
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      padding: 6px 9px;
      font-size: 13px;
      transition: border-color 150ms ease;
    }
    .a2ui-input:hover,
    .a2ui-textarea:hover {
      border-color: var(--plaud-border-strong);
    }
    .a2ui-textarea {
      width: 100%;
      box-sizing: border-box;
      resize: vertical;
      min-height: 46px;
      font-family: inherit;
      line-height: 1.45;
    }

    /* Unified Button Hierarchy */
    .a2ui-btn,
    .a2ui-close-btn,
    .plaud-q-btn,
    button.plaud-vtt-open-canvas,
    a.plaud-vtt-file-dl,
    .a2ui-open-pill,
    a.a2ui-canvas-pill {
      border-radius: 8px;
      padding: 7px 12px;
      font-size: 12.5px;
      font-weight: 500;
      line-height: 1.2;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      text-decoration: none !important;
      white-space: nowrap;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease, opacity 150ms ease;
    }
    .a2ui-btn:disabled,
    .a2ui-close-btn:disabled,
    .plaud-q-btn:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    @keyframes plaud-q-spin {
      from { transform: rotate(0deg); }
      to { transform: rotate(360deg); }
    }
    .plaud-q-btn-refreshing svg {
      animation: plaud-q-spin 0.65s linear infinite;
    }

    /* Primary Button */
    .a2ui-btn-primary,
    .plaud-q-btn-primary {
      background: var(--plaud-btn-primary-bg);
      color: var(--plaud-btn-primary-fg) !important;
      border: 1px solid transparent;
    }
    .a2ui-btn-primary:hover:not(:disabled),
    .plaud-q-btn-primary:hover:not(:disabled) {
      background: var(--plaud-btn-primary-hover);
    }

    /* Secondary Button */
    .a2ui-btn-secondary,
    .a2ui-close-btn,
    .plaud-q-btn:not(.plaud-q-btn-primary),
    button.plaud-vtt-open-canvas,
    a.plaud-vtt-file-dl,
    .a2ui-open-pill,
    a.a2ui-canvas-pill {
      background: var(--plaud-btn-secondary-bg);
      color: var(--plaud-btn-secondary-fg) !important;
      border: 1px solid var(--plaud-border);
    }
    .a2ui-btn-secondary:hover:not(:disabled),
    .a2ui-close-btn:hover:not(:disabled),
    .plaud-q-btn:not(.plaud-q-btn-primary):hover:not(:disabled),
    button.plaud-vtt-open-canvas:hover,
    a.plaud-vtt-file-dl:hover,
    .a2ui-open-pill:hover,
    a.a2ui-canvas-pill:hover {
      background: var(--plaud-btn-secondary-hover);
      border-color: var(--plaud-border-strong);
    }

    /* Ghost / Icon-Only Button */
    .a2ui-btn-ghost,
    .a2ui-icon-btn {
      background: transparent;
      color: var(--plaud-text-muted) !important;
      border: 1px solid transparent;
      border-radius: 8px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .a2ui-btn-ghost:hover:not(:disabled),
    .a2ui-icon-btn:hover:not(:disabled) {
      background: var(--plaud-btn-ghost-hover);
      color: var(--plaud-text) !important;
    }
    .a2ui-icon-btn {
      width: 28px;
      height: 28px;
      padding: 0;
      text-decoration: none !important;
      flex-shrink: 0;
    }

    /* Destructive Ghost Trash Button (soft red on hover only) */
    .a2ui-btn-danger {
      background: transparent;
      color: var(--plaud-text-muted);
      border: 1px solid transparent;
      border-radius: 8px;
      width: 28px;
      height: 28px;
      padding: 0;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .a2ui-btn-danger:hover:not(:disabled) {
      color: #f87171;
      background: rgba(239, 68, 68, 0.12);
      border-color: rgba(239, 68, 68, 0.25);
    }

    .a2ui-cue {
      background: var(--plaud-bg);
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      padding: 10px;
      margin-bottom: 8px;
      transition: background 150ms ease, border-color 150ms ease;
    }
    .a2ui-cue:last-child {
      margin-bottom: 0;
    }
    .a2ui-cue.active {
      border-color: rgba(59, 130, 246, 0.55);
      box-shadow: 0 0 0 1px rgba(59, 130, 246, 0.35);
    }
    .a2ui-cue.plaud-cue-active {
      border-color: rgba(147, 197, 253, 0.45);
      background: rgba(59, 130, 246, 0.06);
    }
    .a2ui-seg-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      margin-bottom: 10px;
    }
    .a2ui-seg-head-actions {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .a2ui-btn-toggle-active {
      background: var(--plaud-btn-secondary-hover) !important;
      border-color: var(--plaud-border-strong) !important;
      color: var(--plaud-text) !important;
    }
    .a2ui-find-bar {
      display: none;
      flex-direction: column;
      gap: 8px;
      padding: 10px;
      margin-bottom: 10px;
      background: var(--plaud-bg);
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
    }
    .a2ui-find-bar.open {
      display: flex;
    }
    .a2ui-find-inputs {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }
    @media (max-width: 480px) {
      .a2ui-find-inputs {
        grid-template-columns: 1fr;
      }
    }
    .a2ui-find-inputs .a2ui-input {
      background: var(--plaud-surface);
      width: 100%;
      box-sizing: border-box;
    }
    .a2ui-find-footer {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .a2ui-find-meta {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      min-width: 0;
    }
    .a2ui-find-badge {
      font-size: 11px;
      font-weight: 500;
      color: var(--plaud-text-muted);
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      padding: 2px 8px;
      border-radius: 9999px;
      font-variant-numeric: tabular-nums;
    }
    .a2ui-find-status {
      font-size: 11.5px;
      color: var(--plaud-ts-end-fg);
    }
    .a2ui-unsaved-indicator {
      display: none;
      align-items: center;
      gap: 6px;
      margin-left: auto;
      font-size: 12px;
      font-weight: 500;
      color: var(--plaud-text-muted);
      white-space: nowrap;
    }
    .a2ui-unsaved-dot {
      width: 6px;
      height: 6px;
      border-radius: 9999px;
      background: #f59e0b;
      flex-shrink: 0;
    }
    .a2ui-cue-top {
      display: flex;
      align-items: center;
      gap: 6px;
      margin-bottom: 6px;
      flex-wrap: wrap;
    }

    /* Timestamp Start / End Tinted Pills & Steppers */
    .a2ui-cue-ts-row {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 6px;
    }
    .a2ui-ts-group {
      display: inline-flex;
      align-items: center;
      gap: 2px;
    }
    .a2ui-ts-btn {
      background: var(--plaud-ts-start-bg);
      color: var(--plaud-ts-start-fg);
      border: 1px solid var(--plaud-ts-start-border);
      border-radius: 8px;
      padding: 4px 9px;
      font-size: 12px;
      font-weight: 500;
      font-family: ui-monospace, SFMono-Regular, monospace;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .a2ui-ts-btn svg {
      width: 12px;
      height: 12px;
    }
    .a2ui-ts-btn:hover {
      background: var(--plaud-ts-start-hover);
    }
    .a2ui-ts-btn-end {
      background: var(--plaud-ts-end-bg);
      color: var(--plaud-ts-end-fg);
      border-color: var(--plaud-ts-end-border);
    }
    .a2ui-ts-btn-end:hover {
      background: var(--plaud-ts-end-hover);
    }
    .a2ui-ts-step {
      background: transparent;
      color: var(--plaud-text-muted);
      border: 1px solid transparent;
      border-radius: 6px;
      width: 24px;
      height: 24px;
      padding: 0;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .a2ui-ts-step svg {
      width: 12px;
      height: 12px;
    }
    .a2ui-ts-step:hover {
      background: var(--plaud-btn-ghost-hover);
      color: var(--plaud-text);
    }
    .a2ui-ts-menu-btn {
      margin-left: auto;
      background: transparent;
      color: var(--plaud-text-muted);
      border: 1px solid transparent;
      border-radius: 6px;
      width: 26px;
      height: 26px;
      padding: 0;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .a2ui-ts-menu-btn:hover {
      background: var(--plaud-btn-ghost-hover);
      color: var(--plaud-text);
    }

    /* Inline Timestamp Editor Bar */
    .a2ui-ts-inline-bar {
      display: none;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      padding: 6px 8px;
      margin-bottom: 6px;
      font-size: 12px;
    }
    .a2ui-ts-inline-bar.open {
      display: flex;
    }
    .a2ui-ts-inline-btn {
      background: var(--plaud-btn-secondary-bg);
      color: var(--plaud-text);
      border: 1px solid var(--plaud-border);
      border-radius: 6px;
      padding: 4px 9px;
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 5px;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .a2ui-ts-inline-btn:hover {
      background: var(--plaud-btn-secondary-hover);
      border-color: var(--plaud-border-strong);
    }
    .a2ui-ts-inline-save {
      background: var(--plaud-btn-primary-bg);
      color: var(--plaud-btn-primary-fg);
      border-color: transparent;
      width: 26px;
      height: 26px;
      padding: 0;
    }
    .a2ui-ts-inline-save:hover {
      background: var(--plaud-btn-primary-hover);
      border-color: transparent;
    }
    .a2ui-ts-inline-close {
      margin-left: auto;
      background: transparent;
      color: var(--plaud-text-muted);
      border-color: transparent;
      width: 26px;
      height: 26px;
      padding: 0;
    }
    .a2ui-ts-inline-close:hover {
      background: var(--plaud-btn-ghost-hover);
      color: var(--plaud-text);
      border-color: transparent;
    }
    .a2ui-ts-inline-input {
      width: 112px;
      padding: 4px 7px;
      font-size: 12px;
      font-family: ui-monospace, SFMono-Regular, monospace;
    }
    .a2ui-ts-inline-input.invalid {
      border-color: #ef4444;
      box-shadow: 0 0 0 1px #ef4444;
    }

    .a2ui-status {
      padding: 8px 12px;
      border-radius: 8px;
      font-size: 12px;
      font-weight: 500;
      border: 1px solid var(--plaud-border);
    }
    .a2ui-status.info {
      background: rgba(59, 130, 246, 0.10);
      color: var(--plaud-ts-start-fg);
      border-color: var(--plaud-ts-start-border);
    }
    .a2ui-status.success {
      background: rgba(16, 185, 129, 0.10);
      color: var(--plaud-ts-end-fg);
      border-color: var(--plaud-ts-end-border);
    }
    .a2ui-status.error {
      background: rgba(239, 68, 68, 0.12);
      color: #f87171;
      border-color: rgba(239, 68, 68, 0.25);
    }

    .a2ui-footer {
      padding: 12px 16px;
      background: var(--plaud-surface);
      border-top: 1px solid var(--plaud-border);
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    a.a2ui-canvas-pill {
      margin: 4px 0;
    }
    a.a2ui-canvas-pill::before {
      content: "";
      display: inline-block;
      width: 14px;
      height: 14px;
      flex-shrink: 0;
      background-repeat: no-repeat;
      background-position: center;
      background-size: contain;
      background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%23ececec' stroke-width='1.75' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='18' height='18' rx='2'/%3E%3Cline x1='15' y1='3' x2='15' y2='21'/%3E%3C/svg%3E");
    }
    html:not(.dark) a.a2ui-canvas-pill::before {
      background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%23171717' stroke-width='1.75' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='18' height='18' rx='2'/%3E%3Cline x1='15' y1='3' x2='15' y2='21'/%3E%3C/svg%3E");
    }

    .a2ui-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
      margin-top: 6px;
    }
    .a2ui-table th,
    .a2ui-table td {
      border: 1px solid var(--plaud-border);
      padding: 6px 8px;
      text-align: left;
    }
    .a2ui-table th {
      background: var(--plaud-bg);
      color: var(--plaud-text-muted);
      font-weight: 500;
    }

    /* Collapsible Thinking-style VTT Preview Accordion (React-safe in-place) */
    .a2ui-preview-header {
      width: 100%;
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      color: var(--plaud-text);
      padding: 9px 12px;
      margin: 8px 0 0 0;
      font-size: 12.5px;
      font-weight: 500;
      display: flex;
      align-items: center;
      justify-content: space-between;
      cursor: pointer;
      text-align: left;
      transition: background 150ms ease, border-color 150ms ease;
    }
    .a2ui-preview-header.expanded {
      border-bottom-left-radius: 0;
      border-bottom-right-radius: 0;
    }
    .a2ui-preview-header:hover {
      background: var(--plaud-surface-hover);
      border-color: var(--plaud-border-strong);
    }
    .a2ui-preview-header-left {
      display: inline-flex;
      align-items: center;
      gap: 8px;
    }
    .a2ui-chevron {
      transition: transform 150ms ease;
      color: var(--plaud-text-muted);
    }
    .a2ui-preview-header.expanded .a2ui-chevron {
      transform: rotate(180deg);
    }
    pre.a2ui-vtt-pre {
      display: none !important;
      margin-top: 0 !important;
      border: 1px solid var(--plaud-border) !important;
      border-top: none !important;
      border-top-left-radius: 0 !important;
      border-top-right-radius: 0 !important;
      border-bottom-left-radius: 8px !important;
      border-bottom-right-radius: 8px !important;
      max-height: 260px !important;
      overflow-y: auto !important;
    }
    pre.a2ui-vtt-pre.a2ui-vtt-expanded {
      display: block !important;
    }

    /* Sleek Horizontal VTT File Download Card (React-safe) */
    .plaud-vtt-file-card {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px 12px;
      padding: 10px 14px;
      margin: 8px 0;
      border-radius: 10px;
      border: 1px solid var(--plaud-border);
      background: var(--plaud-surface);
      color: var(--plaud-text);
      box-sizing: border-box;
      width: 100%;
    }
    .plaud-vtt-file-actions {
      display: inline-flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
      flex-shrink: 0;
    }
    .plaud-vtt-file-left {
      min-width: 0;
      flex: 1;
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .plaud-vtt-file-icon {
      flex-shrink: 0;
      display: inline-flex;
      align-items: center;
      color: var(--plaud-text-muted);
    }
    .plaud-vtt-file-name {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-size: 13px;
      font-weight: 500;
      font-family: ui-monospace, SFMono-Regular, monospace;
    }
    .plaud-doc-cards-wrap {
      display: flex;
      flex-direction: column;
      gap: 8px;
      margin: 8px 0;
      width: 100%;
      box-sizing: border-box;
    }
    .plaud-doc-cards-wrap .plaud-vtt-file-card {
      margin: 0;
    }
    .plaud-doc-type-badge {
      font-size: 10.5px;
      font-weight: 600;
      letter-spacing: 0.02em;
      color: var(--plaud-text-muted);
      background: var(--plaud-btn-secondary-bg);
      border: 1px solid var(--plaud-border);
      padding: 1px 6px;
      border-radius: 6px;
      flex-shrink: 0;
    }
    #plaud-vtt-view,
    #plaud-pdf-view {
      display: flex;
      flex-direction: column;
      flex: 1;
      min-height: 0;
      width: 100%;
      height: 100%;
    }
    .a2ui-pdf-body {
      flex: 1;
      min-height: 0;
      padding: 12px 16px;
      display: flex;
      flex-direction: column;
    }
    .a2ui-pdf-iframe {
      width: 100%;
      height: 100%;
      flex: 1;
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      background: #1e1e1e;
      display: block;
    }

    /* Global AI Queue Far-Left Rail Button & Full-Workspace View */
    button[data-plaud-queue-btn="true"] {
      position: relative;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 40px;
      height: 40px;
      padding: 0;
      margin: 2px auto;
      border: none;
      border-radius: 10px;
      background: transparent;
      color: var(--plaud-text-muted);
      cursor: pointer;
      transition: background 150ms ease, color 150ms ease;
      flex-shrink: 0;
    }
    button[data-plaud-queue-btn="true"] svg {
      width: 18px;
      height: 18px;
    }
    button[data-plaud-queue-btn="true"]:hover,
    button[data-plaud-queue-btn="true"].active {
      background: var(--plaud-btn-ghost-hover);
      color: var(--plaud-text);
    }
    .plaud-queue-badge {
      position: absolute;
      top: 2px;
      right: 2px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 16px;
      height: 16px;
      padding: 0 4px;
      border-radius: 9999px;
      background: var(--plaud-btn-primary-bg);
      color: var(--plaud-btn-primary-fg);
      font-size: 10px;
      font-weight: 700;
      line-height: 1;
      pointer-events: none;
      box-sizing: border-box;
    }
    .plaud-queue-badge[hidden] {
      display: none !important;
    }

    #plaud-queue-panel {
      position: fixed;
      top: 0;
      left: 60px;
      width: calc(100vw - 60px);
      height: 100vh;
      background-color: #171717;
      color: var(--plaud-text);
      opacity: 1 !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
      border-left: 1px solid var(--plaud-border);
      z-index: 9995;
      display: none;
      flex-direction: column;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      overflow-y: auto;
      box-sizing: border-box;
    }
    #plaud-queue-panel.plaud-q-light {
      background-color: #ffffff;
    }
    #plaud-queue-panel.open {
      display: flex;
    }
    .plaud-q-container {
      width: 100%;
      max-width: 1100px;
      margin: 0 auto;
      padding: 28px 32px;
      box-sizing: border-box;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }
    .plaud-q-topbar {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 12px 16px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--plaud-border);
    }
    .plaud-q-title {
      margin: 0;
      font-size: 20px;
      font-weight: 600;
      color: var(--plaud-text);
      letter-spacing: -0.01em;
      line-height: 1.3;
    }
    .plaud-q-subtitle {
      margin-top: 4px;
      font-size: 13px;
      color: var(--plaud-text-muted);
    }
    .plaud-q-actions {
      display: inline-flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
    }
    .plaud-q-live-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 10px;
      border-radius: 9999px;
      background: var(--plaud-btn-secondary-bg);
      border: 1px solid var(--plaud-border);
      color: var(--plaud-text-muted);
      font-size: 12px;
      font-weight: 500;
    }
    .plaud-q-live-dot {
      width: 6px;
      height: 6px;
      border-radius: 9999px;
      background: #10b981;
      flex-shrink: 0;
    }
    .plaud-q-metrics {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
    }
    @media (max-width: 720px) {
      .plaud-q-container {
        padding: 20px 16px;
      }
      .plaud-q-metrics {
        grid-template-columns: 1fr;
      }
    }
    .plaud-q-metric-card {
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      border-radius: 10px;
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .plaud-q-metric-label {
      font-size: 12px;
      font-weight: 500;
      color: var(--plaud-text-muted);
    }
    .plaud-q-metric-value {
      font-size: 22px;
      font-weight: 600;
      color: var(--plaud-text);
      font-variant-numeric: tabular-nums;
    }
    .plaud-q-section {
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      border-radius: 10px;
      padding: 18px 20px;
    }
    .plaud-q-sec-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px 12px;
      margin-bottom: 12px;
      font-size: 13.5px;
      font-weight: 600;
      color: var(--plaud-text);
    }
    .plaud-q-filter-group {
      display: inline-flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
    }
    .plaud-q-filter-pill {
      background: var(--plaud-btn-secondary-bg);
      color: var(--plaud-text-muted);
      border: 1px solid var(--plaud-border);
      border-radius: 9999px;
      padding: 3px 10px;
      font-size: 11.5px;
      font-weight: 500;
      line-height: 1.3;
      cursor: pointer;
      font-variant-numeric: tabular-nums;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    .plaud-q-filter-pill:hover {
      background: var(--plaud-btn-secondary-hover);
      border-color: var(--plaud-border-strong);
      color: var(--plaud-text);
    }
    .plaud-q-filter-pill.active {
      background: var(--plaud-btn-primary-bg);
      color: var(--plaud-btn-primary-fg);
      border-color: transparent;
    }
    .plaud-q-count {
      font-size: 11px;
      font-weight: 500;
      color: var(--plaud-text-muted);
      background: var(--plaud-btn-secondary-bg);
      border: 1px solid var(--plaud-border);
      padding: 2px 8px;
      border-radius: 9999px;
    }
    .plaud-q-empty {
      font-size: 13px;
      color: var(--plaud-text-muted);
      padding: 6px 0;
    }
    .plaud-q-recent-list {
      max-height: clamp(280px, 52vh, 620px);
      overflow-y: auto;
      overscroll-behavior: contain;
      padding-right: 4px;
      scrollbar-gutter: stable;
    }
    .plaud-q-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 11px 14px;
      background: var(--plaud-bg);
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      margin-bottom: 8px;
      content-visibility: auto;
      contain-intrinsic-size: auto 62px;
    }
    .plaud-q-row:last-child {
      margin-bottom: 0;
    }
    .plaud-q-thumb {
      width: 56px;
      height: 36px;
      border-radius: 6px;
      flex-shrink: 0;
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      color: var(--plaud-text-muted);
      box-sizing: border-box;
    }
    .plaud-q-thumb svg {
      width: 16px;
      height: 16px;
    }
    .plaud-q-thumb-img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }
    .plaud-q-row-main {
      min-width: 0;
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 5px;
    }
    .plaud-q-row-top {
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
    }
    .plaud-q-pos {
      font-size: 12px;
      font-weight: 600;
      color: var(--plaud-ts-start-fg);
      flex-shrink: 0;
      font-variant-numeric: tabular-nums;
    }
    .plaud-q-file {
      font-size: 13px;
      font-weight: 500;
      color: var(--plaud-text);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      min-width: 0;
      font-family: ui-monospace, SFMono-Regular, monospace;
    }
    .plaud-q-task-pill {
      font-size: 11px;
      font-weight: 500;
      color: var(--plaud-text-muted);
      background: var(--plaud-btn-secondary-bg);
      border: 1px solid var(--plaud-border);
      padding: 1px 7px;
      border-radius: 9999px;
      flex-shrink: 0;
    }
    .plaud-q-prog-track {
      width: 100%;
      height: 4px;
      border-radius: 999px;
      background: var(--plaud-border);
      overflow: hidden;
    }
    .plaud-q-prog-fill {
      height: 100%;
      border-radius: 999px;
      background: var(--plaud-btn-primary-bg);
      transition: width 250ms ease;
    }
    .plaud-q-submeta {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
      font-size: 12px;
      color: var(--plaud-text-muted);
      font-variant-numeric: tabular-nums;
    }
    .plaud-q-pct {
      font-weight: 600;
      color: var(--plaud-text);
      font-variant-numeric: tabular-nums;
    }
    .plaud-q-meta {
      font-size: 12px;
      color: var(--plaud-text-muted);
      flex-shrink: 0;
      font-variant-numeric: tabular-nums;
    }
    .plaud-q-row-actions {
      flex-shrink: 0;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .plaud-q-btn-cancel {
      background: transparent;
      color: var(--plaud-text-muted);
      border: 1px solid transparent;
      border-radius: 8px;
      padding: 6px 10px;
      font-size: 12px;
      font-weight: 500;
      line-height: 1.2;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 5px;
      white-space: nowrap;
      transition: background 150ms ease, border-color 150ms ease, color 150ms ease, opacity 150ms ease;
    }
    .plaud-q-btn-cancel:hover:not(:disabled) {
      color: #f87171;
      background: rgba(239, 68, 68, 0.12);
      border-color: rgba(239, 68, 68, 0.25);
    }
    .plaud-q-btn-cancel:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }
    .plaud-q-pulse {
      width: 7px;
      height: 7px;
      border-radius: 9999px;
      background: #10b981;
      box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.55);
      flex-shrink: 0;
      animation: plaudQueuePulse 1.8s infinite;
    }
    @keyframes plaudQueuePulse {
      0% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.55); }
      70% { box-shadow: 0 0 0 5px rgba(16, 185, 129, 0); }
      100% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }
    }
    .plaud-q-pill {
      font-size: 11px;
      font-weight: 500;
      padding: 2px 8px;
      border-radius: 9999px;
      flex-shrink: 0;
    }
    .plaud-q-pill-ok {
      background: var(--plaud-ts-end-bg);
      color: var(--plaud-ts-end-fg);
      border: 1px solid var(--plaud-ts-end-border);
    }
    .plaud-q-pill-cancelled {
      background: var(--plaud-btn-secondary-bg);
      color: var(--plaud-text-muted);
      border: 1px solid var(--plaud-border);
    }
    .plaud-q-pill-err {
      background: rgba(239, 68, 68, 0.12);
      color: #f87171;
      border: 1px solid rgba(239, 68, 68, 0.25);
    }
    @media (max-width: 600px) {
      .plaud-q-row {
        flex-wrap: wrap;
      }
      .plaud-q-row-actions {
        width: 100%;
        justify-content: flex-end;
      }
    }

    /* Persistent Custom Glossary Card (Kamus Istilah Syarikat) */
    #plaud-queue-polled-root {
      display: flex;
      flex-direction: column;
      gap: 20px;
    }
    #plaud-glossary-card {
      display: none;
      flex-direction: column;
      gap: 12px;
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      border-radius: 10px;
      padding: 16px 20px;
      box-sizing: border-box;
    }
    #plaud-glossary-card.open {
      display: flex;
    }
    .plaud-glossary-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px 12px;
    }
    .plaud-glossary-title {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 13.5px;
      font-weight: 600;
      color: var(--plaud-text);
    }
    .plaud-glossary-title svg {
      color: var(--plaud-text-muted);
    }
    .plaud-glossary-status {
      font-size: 12px;
      font-weight: 500;
      color: var(--plaud-text-muted);
      min-height: 16px;
    }
    .plaud-glossary-status.ok {
      color: var(--plaud-ts-end-fg);
    }
    .plaud-glossary-status.err {
      color: #f87171;
    }
    .plaud-glossary-sub {
      font-size: 12.5px;
      color: var(--plaud-text-muted);
      line-height: 1.4;
      margin-top: -4px;
    }
    .plaud-glossary-form {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .plaud-glossary-input {
      flex: 1;
      min-width: 220px;
      padding: 7px 10px;
      font-size: 13px;
    }
    .plaud-glossary-tags {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
    }
    .plaud-glossary-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      background: var(--plaud-bg);
      border: 1px solid var(--plaud-border);
      border-radius: 9999px;
      padding: 3px 6px 3px 10px;
      font-size: 12px;
      font-weight: 500;
      color: var(--plaud-text);
      max-width: 100%;
    }
    .plaud-glossary-pill-text {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      max-width: 260px;
    }
    .plaud-glossary-remove {
      width: 18px;
      height: 18px;
      padding: 0;
      border-radius: 9999px;
      border: none;
      background: transparent;
      color: var(--plaud-text-muted);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      transition: background 150ms ease, color 150ms ease;
    }
    .plaud-glossary-remove svg {
      width: 11px;
      height: 11px;
    }
    .plaud-glossary-remove:hover:not(:disabled) {
      background: rgba(239, 68, 68, 0.14);
      color: #f87171;
    }
    .plaud-glossary-remove:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }
    .plaud-glossary-empty {
      font-size: 12.5px;
      color: var(--plaud-text-muted);
      padding: 2px 0;
    }
  `;
  document.head.appendChild(style);

  const panel = document.createElement("aside");
  panel.id = "plaud-a2ui-panel";
  const vttView = document.createElement("div");
  vttView.id = "plaud-vtt-view";
  const pdfView = document.createElement("div");
  pdfView.id = "plaud-pdf-view";
  pdfView.style.display = "none";
  panel.append(vttView, pdfView);
  document.body.appendChild(panel);

  let activePanelView = "vtt";
  let currentPdfInlineUrl = "";
  let pdfHeaderSubEl = null;
  let pdfIframeEl = null;
  let pdfDownloadLinkEl = null;
  let pdfNewTabLinkEl = null;

  function fmtSec(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = (s % 60).toFixed(2).padStart(5, "0");
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${r}`;
  }

  function setUnsavedChanges(dirty) {
    hasUnsavedChanges = Boolean(dirty);
    if (unsavedIndicatorEl) {
      unsavedIndicatorEl.style.display = hasUnsavedChanges ? "inline-flex" : "none";
    }
  }

  function clearLiveCueHighlight() {
    if (lastHighlightedCueIndex >= 0 && cueItemEls[lastHighlightedCueIndex]) {
      cueItemEls[lastHighlightedCueIndex].classList.remove("plaud-cue-active");
    }
    vttView.querySelectorAll(".a2ui-cue.plaud-cue-active").forEach((el) => {
      el.classList.remove("plaud-cue-active");
    });
    lastHighlightedCueIndex = -1;
  }

  function syncLiveCueHighlight(audio) {
    if (!audio) return;
    const currentTime = audio.currentTime;
    let nextIdx = -1;
    for (let i = 0; i < cuesState.length; i++) {
      const start = Number(cuesState[i]?.start);
      const end = Number(cuesState[i]?.end);
      if (Number.isFinite(start) && Number.isFinite(end) && currentTime >= start && currentTime < end) {
        nextIdx = i;
        break;
      }
    }
    if (nextIdx === lastHighlightedCueIndex) return;

    if (lastHighlightedCueIndex >= 0 && cueItemEls[lastHighlightedCueIndex]) {
      cueItemEls[lastHighlightedCueIndex].classList.remove("plaud-cue-active");
    }
    lastHighlightedCueIndex = nextIdx;

    if (nextIdx >= 0 && cueItemEls[nextIdx]) {
      const targetEl = cueItemEls[nextIdx];
      targetEl.classList.add("plaud-cue-active");
      const isVttVisible = isOpen && activePanelView === "vtt" && vttView.style.display !== "none";
      const activeDom = document.activeElement;
      const isEditingInput = Boolean(
        activeDom &&
        vttView.contains(activeDom) &&
        (activeDom.tagName === "INPUT" || activeDom.tagName === "TEXTAREA")
      );
      if (!audio.paused && isVttVisible && !isEditingInput) {
        targetEl.scrollIntoView({ block: "nearest", behavior: "smooth" });
      }
    }
  }

  function escapeRegExp(str) {
    return String(str).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function countFindMatches(query) {
    const q = String(query ?? "");
    if (!q.length) return 0;
    const re = new RegExp(escapeRegExp(q), "g");
    let count = 0;
    for (let i = 0; i < cuesState.length; i++) {
      const m = String(cuesState[i]?.text || "").match(re);
      if (m) count += m.length;
    }
    return count;
  }

  function closePanel() {
    isOpen = false;
    previewStopAt = null;
    if (audioEl && !audioEl.paused) {
      audioEl.pause();
    }
    clearLiveCueHighlight();
    clearLiveCueHighlight();
    document.body.classList.remove("plaud-a2ui-open");
  }

  function ensurePdfPreviewDom() {
    if (pdfIframeEl) return;
    pdfView.textContent = "";

    const header = document.createElement("div");
    header.className = "a2ui-header";
    header.style.flexShrink = "0";
    const headerText = document.createElement("div");
    headerText.className = "a2ui-header-text";
    const titleEl = document.createElement("h3");
    titleEl.textContent = "Pratonton PDF";
    const subEl = document.createElement("small");
    pdfHeaderSubEl = document.createElement("span");
    pdfHeaderSubEl.className = "a2ui-header-filename";
    subEl.appendChild(pdfHeaderSubEl);
    headerText.append(titleEl, subEl);
    header.appendChild(headerText);

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "a2ui-close-btn";
    closeBtn.style.flexShrink = "0";
    closeBtn.title = "Tutup panel";
    setButtonIconLabel(closeBtn, SVG.x, "Tutup");
    closeBtn.onclick = closePanel;
    header.appendChild(closeBtn);

    const body = document.createElement("div");
    body.className = "a2ui-pdf-body";
    pdfIframeEl = document.createElement("iframe");
    pdfIframeEl.className = "a2ui-pdf-iframe";
    pdfIframeEl.title = "Pratonton PDF";
    body.appendChild(pdfIframeEl);

    const footer = document.createElement("div");
    footer.className = "a2ui-footer";

    pdfDownloadLinkEl = document.createElement("a");
    pdfDownloadLinkEl.className = "a2ui-btn a2ui-btn-secondary";
    pdfDownloadLinkEl.rel = "noopener noreferrer";
    setButtonIconLabel(pdfDownloadLinkEl, SVG.download, "Muat Turun PDF");

    pdfNewTabLinkEl = document.createElement("a");
    pdfNewTabLinkEl.className = "a2ui-btn a2ui-btn-ghost";
    pdfNewTabLinkEl.target = "_blank";
    pdfNewTabLinkEl.rel = "noopener noreferrer";
    setButtonIconLabel(pdfNewTabLinkEl, SVG.externalLink, "Buka Tab Baharu");

    footer.append(pdfDownloadLinkEl, pdfNewTabLinkEl);
    pdfView.append(header, body, footer);
  }

  function openPdfPreview(pdfHref, rawFilename) {
    if (!pdfHref) return;
    let parsedUrl;
    try {
      parsedUrl = new URL(pdfHref, API_BASE);
    } catch {
      return;
    }
    if (parsedUrl.protocol !== "http:" && parsedUrl.protocol !== "https:") return;

    const downloadUrlObj = new URL(parsedUrl.toString());
    downloadUrlObj.searchParams.delete("inline");
    const downloadUrl = downloadUrlObj.toString();

    parsedUrl.searchParams.set("inline", "1");
    const inlineUrl = parsedUrl.toString();

    previewStopAt = null;
    if (audioEl && !audioEl.paused) {
      audioEl.pause();
    }
    clearLiveCueHighlight();

    ensurePdfPreviewDom();
    const fullName = String(rawFilename || "minit_mesyuarat.pdf").trim();
    const displayName = stripUuidPrefix(fullName) || fullName;
    pdfHeaderSubEl.title = fullName;
    pdfHeaderSubEl.textContent = displayName;

    if (currentPdfInlineUrl !== inlineUrl) {
      currentPdfInlineUrl = inlineUrl;
      pdfIframeEl.src = inlineUrl;
    }

    pdfDownloadLinkEl.href = downloadUrl;
    pdfDownloadLinkEl.setAttribute("download", fullName);
    pdfNewTabLinkEl.href = inlineUrl;

    activePanelView = "pdf";
    vttView.style.display = "none";
    pdfView.style.display = "flex";
    isOpen = true;
    document.body.classList.add("plaud-a2ui-open");
  }

  async function openCanvas(jobId, opts = {}) {
    if (!jobId) return;
    if (currentJobId === jobId && currentSurface) {
      activePanelView = "vtt";
      pdfView.style.display = "none";
      vttView.style.display = "flex";
      isOpen = true;
      document.body.classList.add("plaud-a2ui-open");
      if (typeof activeWaveRedrawFn === "function") {
        requestAnimationFrame(activeWaveRedrawFn);
      }
      return;
    }
    if (currentJobId && currentJobId !== jobId && hasUnsavedChanges) {
      if (opts && opts.auto) {
        return;
      }
      const confirmSwitch = window.confirm(
        "Anda mempunyai perubahan yang belum disimpan. Tukar transkrip tanpa menyimpan?"
      );
      if (!confirmSwitch) {
        return;
      }
    }
    activePanelView = "vtt";
    pdfView.style.display = "none";
    vttView.style.display = "flex";
    previewStopAt = null;
    if (audioEl && !audioEl.paused) {
      audioEl.pause();
    }
    clearLiveCueHighlight();
    clearLiveCueHighlight();
    setUnsavedChanges(false);
    isFindReplaceOpen = false;
    findQuery = "";
    replaceQuery = "";
    findStatusMsg = "";
    currentJobId = jobId;
    currentSurface = null;
    isOpen = true;
    statusMsg = "Memuatkan transkrip...";
    statusType = "info";
    document.body.classList.add("plaud-a2ui-open");
    renderPanel();
    try {
      const resp = await fetch(`${API_BASE}/api/v1/canvas/${encodeURIComponent(jobId)}/surface`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      currentSurface = await resp.json();
      cuesState = JSON.parse(JSON.stringify(currentSurface.dataModel?.cues || []));
      setUnsavedChanges(false);
      statusMsg = "";
      renderPanel();
    } catch (err) {
      statusMsg = `Gagal memuatkan transkrip: ${err.message}`;
      statusType = "error";
      renderPanel();
    }
  }

  function isMinutesEnabled(surface) {
    const dm = surface?.dataModel || {};
    return Boolean(surface?.enableMinutes === true || dm.enableMinutes === true);
  }

  function fmtVttTs(sec) {
    const totalMs = Math.max(0, Math.round((Number(sec) || 0) * 1000));
    const h = Math.floor(totalMs / 3600000);
    const m = Math.floor((totalMs % 3600000) / 60000);
    const s = Math.floor((totalMs % 60000) / 1000);
    const ms = totalMs % 1000;
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}.${String(ms).padStart(3, "0")}`;
  }

  function cuesToVtt(cues) {
    const lines = ["WEBVTT", ""];
    const sorted = (cues || [])
      .filter((c) => String(c?.text || "").trim().length > 0)
      .slice()
      .sort((a, b) => (Number(a?.start) || 0) - (Number(b?.start) || 0));
    for (const c of sorted) {
      const start = Number(c.start) || 0;
      const end = Math.max(start, Number(c.end ?? start) || start);
      const speaker = String(c.speaker || "").trim();
      const text = String(c.text || "").trim();
      const cueLine = speaker && !text.startsWith(`${speaker}:`) ? `${speaker}: ${text}` : text;
      lines.push(`${fmtVttTs(start)} --> ${fmtVttTs(end)}`);
      lines.push(cueLine);
      lines.push("");
    }
    return lines.join("\n").replace(/\s+$/, "") + "\n";
  }

  function sanitizeVttFilename(rawName, jobId) {
    const base = String(rawName || "")
      .trim()
      .replace(/^.*[\\/]/, "")
      .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_");
    if (!base) return `transkrip_${jobId || "edited"}.vtt`;
    return base.toLowerCase().endsWith(".vtt") ? base : `${base}.vtt`;
  }

  function downloadEditedVtt() {
    const dm = currentSurface?.dataModel || {};
    const vttContent = cuesToVtt(cuesState);
    const filename = sanitizeVttFilename(dm.vtt_filename, currentJobId);
    const blob = new Blob([vttContent], { type: "text/vtt;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function runAction(actionName, extra = {}) {
    if (!currentJobId || isBusy) return;
    if (actionName === "generate_minutes" && !isMinutesEnabled(currentSurface)) return;
    isBusy = true;
    busyAction = actionName;
    statusMsg = actionName === "generate_minutes"
      ? "Menjana Minit Mesyuarat..."
      : "Menyimpan perubahan ke Nextcloud...";
    statusType = "info";
    renderPanel();
    try {
      const resp = await fetch(`${API_BASE}/api/v1/canvas/${encodeURIComponent(currentJobId)}/action`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: actionName, cues: cuesState, ...extra }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
      if (data.surface) {
        currentSurface = data.surface;
        if (actionName === "save_vtt_nextcloud" && !isMinutesEnabled(currentSurface)) {
          currentSurface.mode = "vtt";
        }
        cuesState = JSON.parse(JSON.stringify(currentSurface.dataModel?.cues || cuesState));
      }
      if (actionName === "save_vtt_nextcloud") {
        setUnsavedChanges(false);
      }
      statusMsg = actionName === "save_vtt_nextcloud"
        ? (data.message || "Perubahan disimpan ke Nextcloud.")
        : (data.message || "Tindakan berjaya.");
      statusType = "success";
    } catch (err) {
      statusMsg = `Ralat: ${err.message}`;
      statusType = "error";
    } finally {
      isBusy = false;
      busyAction = null;
      renderPanel();
    }
  }

  function roundTs(val) {
    return Math.round(val * 100) / 100;
  }

  function parseTimestampInput(str) {
    const raw = String(str ?? "").trim().replace(",", ".");
    if (!raw) return NaN;
    const parts = raw.split(":");
    let val = NaN;
    if (parts.length === 1) {
      if (!/^\d+(\.\d+)?$/.test(parts[0])) return NaN;
      val = Number(parts[0]);
    } else if (parts.length === 2) {
      if (!/^\d+$/.test(parts[0]) || !/^\d+(\.\d+)?$/.test(parts[1])) return NaN;
      const m = Number(parts[0]);
      const s = Number(parts[1]);
      if (s >= 60) return NaN;
      val = m * 60 + s;
    } else if (parts.length === 3) {
      if (!/^\d+$/.test(parts[0]) || !/^\d+$/.test(parts[1]) || !/^\d+(\.\d+)?$/.test(parts[2])) return NaN;
      const h = Number(parts[0]);
      const m = Number(parts[1]);
      const s = Number(parts[2]);
      if (m >= 60 || s >= 60) return NaN;
      val = h * 3600 + m * 60 + s;
    } else {
      return NaN;
    }
    if (!Number.isFinite(val) || val < 0) return NaN;
    return roundTs(val);
  }

  function highlightCue(cueId) {
    activeCueId = cueId;
    panel.querySelectorAll(".a2ui-cue").forEach((el) => {
      el.classList.toggle("active", el.dataset.cueId === cueId);
    });
  }

  function playFrom(seconds, cueId, stopAt = null) {
    highlightCue(cueId);
    previewStopAt = stopAt;
    if (audioEl) {
      isProgrammaticSeek = true;
      audioEl.currentTime = Math.max(0, Number(seconds) || 0);
      setTimeout(() => { isProgrammaticSeek = false; }, 120);
      audioEl.play().catch(() => {});
    }
  }

  function stripUuidPrefix(name) {
    const base = String(name || "").trim().replace(/^.*[\\/]/, "");
    if (!base) return "";
    return (
      base.replace(
        /^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32})_+/i,
        ""
      ) || base
    );
  }

  function setButtonIconLabel(btn, svgMarkup, labelText) {
    btn.innerHTML = svgMarkup;
    if (labelText) {
      const span = document.createElement("span");
      span.textContent = labelText;
      btn.appendChild(span);
    }
  }

  // ---------------------------------------------------------------------------
  // Monochrome 2D Canvas Audio Waveform Player (Single <audio> Source of Truth)
  // ---------------------------------------------------------------------------
  const WAVE_SPEEDS = [1, 1.25, 1.5, 2];
  const WAVE_CACHE_MAX = 10;
  const waveformPeaksCache = new Map();
  let waveDecodeSeq = 0;
  let waveDecodeAbortController = null;
  let waveResizeObserver = null;
  let cachedAudioPinnedEl = null;
  let cachedAudioPinnedUrl = "";
  let activeWaveRedrawFn = null;
  let currentWaveSpeed = 1;

  function fmtWaveClock(sec) {
    const n = Number(sec);
    const safe = Number.isFinite(n) && n > 0 ? Math.floor(n) : 0;
    const h = Math.floor(safe / 3600);
    const m = Math.floor((safe % 3600) / 60);
    const s = safe % 60;
    if (h > 0) {
      return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function storeWaveformPeaksInCache(urlKey, peaks) {
    if (!urlKey || !Array.isArray(peaks)) return;
    if (waveformPeaksCache.has(urlKey)) {
      waveformPeaksCache.delete(urlKey);
    } else if (waveformPeaksCache.size >= WAVE_CACHE_MAX) {
      const oldestKey = waveformPeaksCache.keys().next().value;
      if (oldestKey !== undefined) {
        waveformPeaksCache.delete(oldestKey);
      }
    }
    waveformPeaksCache.set(urlKey, peaks);
  }

  function extractNormalizedAudioPeaks(audioBuffer, bucketCount = 180) {
    const totalSamples = audioBuffer ? audioBuffer.length : 0;
    const channels = audioBuffer ? audioBuffer.numberOfChannels : 0;
    if (!totalSamples || !channels || bucketCount <= 0) {
      return new Array(Math.max(1, bucketCount)).fill(0.16);
    }
    const ch0 = audioBuffer.getChannelData(0);
    const ch1 = channels > 1 ? audioBuffer.getChannelData(1) : null;
    const blockSize = Math.max(1, Math.floor(totalSamples / bucketCount));
    const stride = Math.max(1, Math.floor(blockSize / 64));
    const raw = new Float32Array(bucketCount);
    let maxPeak = 0;
    for (let i = 0; i < bucketCount; i++) {
      const start = i * blockSize;
      const end = i === bucketCount - 1 ? totalSamples : Math.min(totalSamples, start + blockSize);
      let peak = 0;
      for (let j = start; j < end; j += stride) {
        let amp = Math.abs(ch0[j] || 0);
        if (ch1) {
          const amp1 = Math.abs(ch1[j] || 0);
          if (amp1 > amp) amp = amp1;
        }
        if (amp > peak) peak = amp;
      }
      raw[i] = peak;
      if (peak > maxPeak) maxPeak = peak;
    }
    const normalized = new Array(bucketCount);
    if (maxPeak <= 1e-6) {
      for (let i = 0; i < bucketCount; i++) normalized[i] = 0.12;
      return normalized;
    }
    for (let i = 0; i < bucketCount; i++) {
      normalized[i] = Math.max(0.08, Math.min(1.0, 0.08 + (raw[i] / maxPeak) * 0.92));
    }
    return normalized;
  }

  function fillRoundedBar(ctx2d, x, y, w, h, r) {
    const radius = Math.max(0, Math.min(r, w / 2, h / 2));
    ctx2d.beginPath();
    if (typeof ctx2d.roundRect === "function") {
      ctx2d.roundRect(x, y, w, h, radius);
    } else {
      ctx2d.moveTo(x + radius, y);
      ctx2d.lineTo(x + w - radius, y);
      ctx2d.quadraticCurveTo(x + w, y, x + w, y + radius);
      ctx2d.lineTo(x + w, y + h - radius);
      ctx2d.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
      ctx2d.lineTo(x + radius, y + h);
      ctx2d.quadraticCurveTo(x, y + h, x, y + h - radius);
      ctx2d.lineTo(x, y + radius);
      ctx2d.quadraticCurveTo(x, y, x + radius, y);
      ctx2d.closePath();
    }
    ctx2d.fill();
  }

  function teardownWaveformSection() {
    if (waveDecodeAbortController) {
      try {
        waveDecodeAbortController.abort();
      } catch {}
      waveDecodeAbortController = null;
    }
    if (waveResizeObserver) {
      try {
        waveResizeObserver.disconnect();
      } catch {}
      waveResizeObserver = null;
    }
    if (audioEl && !audioEl.paused) {
      try {
        audioEl.pause();
      } catch {}
    }
    cachedAudioPinnedEl = null;
    cachedAudioPinnedUrl = "";
    activeWaveRedrawFn = null;
    audioEl = null;
  }

  function mountOrReuseAudioWaveformSection(rawAudioUrl) {
    let resolvedUrl = String(rawAudioUrl || "").trim();
    try {
      resolvedUrl = new URL(resolvedUrl, API_BASE).toString();
    } catch {
      // Keep raw URL if relative resolution fails
    }

    if (cachedAudioPinnedEl && cachedAudioPinnedUrl === resolvedUrl && audioEl) {
      if (typeof activeWaveRedrawFn === "function") {
        requestAnimationFrame(activeWaveRedrawFn);
      }
      return cachedAudioPinnedEl;
    }

    teardownWaveformSection();
    currentWaveSpeed = 1;

    const audioPinned = document.createElement("div");
    audioPinned.className = "a2ui-audio-pinned";

    const audioLabel = document.createElement("div");
    audioLabel.className = "a2ui-audio-label";
    audioLabel.textContent = "Audio Asal";
    audioPinned.appendChild(audioLabel);

    const audio = document.createElement("audio");
    audio.className = "a2ui-audio";
    audio.controls = false;
    audio.removeAttribute("controls");
    audio.style.display = "none";
    audio.preload = "metadata";
    audio.src = resolvedUrl;
    previewStopAt = null;

    if (!audio.dataset.plaudSyncBound) {
      audio.dataset.plaudSyncBound = "true";
      audio.addEventListener("timeupdate", () => {
        if (previewStopAt !== null && audio.currentTime >= previewStopAt) {
          previewStopAt = null;
          audio.pause();
        }
        syncLiveCueHighlight(audio);
      });
      audio.addEventListener("pause", () => {
        previewStopAt = null;
      });
      audio.addEventListener("ended", () => {
        previewStopAt = null;
        clearLiveCueHighlight();
      });
      audio.addEventListener("seeking", () => {
        if (!isProgrammaticSeek) {
          previewStopAt = null;
        }
        syncLiveCueHighlight(audio);
      });
    }

    const wavePlayer = document.createElement("div");
    wavePlayer.className = "plaud-wave-player";

    const canvas = document.createElement("canvas");
    canvas.className = "plaud-wave-canvas";
    canvas.setAttribute("aria-label", "Gelombang audio interaktif");

    const controlsRow = document.createElement("div");
    controlsRow.className = "plaud-wave-controls";

    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "plaud-wave-play-btn";
    playBtn.title = "Main / Jeda";
    playBtn.setAttribute("aria-label", "Main / Jeda");
    playBtn.innerHTML = SVG.play;

    const timeEl = document.createElement("span");
    timeEl.className = "plaud-wave-time";
    timeEl.textContent = "00:00 / 00:00";

    const rightControls = document.createElement("div");
    rightControls.className = "plaud-wave-right";

    const speedBtn = document.createElement("button");
    speedBtn.type = "button";
    speedBtn.className = "plaud-wave-speed-btn";
    speedBtn.title = "Kelajuan main balik";
    speedBtn.setAttribute("aria-label", "Kelajuan main balik");
    speedBtn.textContent = "1x";

    const muteBtn = document.createElement("button");
    muteBtn.type = "button";
    muteBtn.className = "a2ui-icon-btn plaud-wave-mute-btn";
    muteBtn.title = "Senyapkan";
    muteBtn.setAttribute("aria-label", "Senyapkan");
    muteBtn.innerHTML = SVG.volume2;

    rightControls.append(speedBtn, muteBtn);
    controlsRow.append(playBtn, timeEl, rightControls);
    wavePlayer.append(canvas, controlsRow);

    let peaksData = waveformPeaksCache.get(resolvedUrl) || null;
    let hoverRatio = null;
    let isScrubbing = false;
    let scrubRatio = null;

    const syncControlsState = () => {
      playBtn.innerHTML = audio.paused ? SVG.play : SVG.pause;
      const dur = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
      const cur = dur > 0 ? Math.max(0, Math.min(dur, Number(audio.currentTime) || 0)) : (Number.isFinite(audio.currentTime) && audio.currentTime > 0 ? audio.currentTime : 0);
      timeEl.textContent = `${fmtWaveClock(cur)} / ${fmtWaveClock(dur)}`;
      const isMuted = Boolean(audio.muted || audio.volume === 0);
      muteBtn.innerHTML = isMuted ? SVG.volumeX : SVG.volume2;
      const rate = Number.isFinite(audio.playbackRate) && audio.playbackRate > 0 ? audio.playbackRate : currentWaveSpeed;
      speedBtn.textContent = `${rate}x`;
    };

    const drawWaveform = () => {
      const rect = canvas.getBoundingClientRect();
      if (!rect || rect.width <= 0 || rect.height <= 0) return;

      const dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
      const targetW = Math.round(rect.width * dpr);
      const targetH = Math.round(rect.height * dpr);
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
      }

      const ctx2d = canvas.getContext("2d");
      if (!ctx2d) return;
      ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx2d.clearRect(0, 0, rect.width, rect.height);

      const isLight = !document.documentElement.classList.contains("dark") && document.documentElement.classList.contains("light");
      const playedColor = isLight ? "#18181b" : "#e4e4e7";
      const unplayedColor = isLight ? "rgba(0, 0, 0, 0.18)" : "rgba(255, 255, 255, 0.18)";
      const hoverLineColor = isLight ? "rgba(24, 24, 27, 0.35)" : "rgba(255, 255, 255, 0.35)";
      const playheadColor = isLight ? "#18181b" : "#f4f4f5";

      const dur = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
      const rawRatio = isScrubbing && scrubRatio !== null
        ? scrubRatio
        : (dur > 0 ? Math.max(0, Math.min(1, (Number(audio.currentTime) || 0) / dur)) : 0);

      const barWidth = 2.5;
      const barGap = 2;
      const step = barWidth + barGap;
      const barCount = Math.max(16, Math.floor((rect.width + barGap) / step));
      const totalContentW = barCount * barWidth + (barCount - 1) * barGap;
      const offsetX = Math.max(0, (rect.width - totalContentW) / 2);
      const maxBarH = Math.max(8, rect.height - 8);
      const midY = rect.height / 2;
      const playheadX = rawRatio * rect.width;

      for (let i = 0; i < barCount; i++) {
        let amp = 0.18;
        if (peaksData && peaksData.length > 0) {
          const srcPos = (i / Math.max(1, barCount - 1)) * (peaksData.length - 1);
          const idx0 = Math.floor(srcPos);
          const idx1 = Math.min(peaksData.length - 1, idx0 + 1);
          const frac = srcPos - idx0;
          amp = peaksData[idx0] * (1 - frac) + peaksData[idx1] * frac;
        }
        const barH = Math.max(3, Math.min(maxBarH, amp * maxBarH));
        const x = offsetX + i * step;
        const y = midY - barH / 2;
        const barCenter = x + barWidth / 2;
        ctx2d.fillStyle = dur > 0 && rawRatio > 0 && barCenter <= playheadX ? playedColor : unplayedColor;
        fillRoundedBar(ctx2d, x, y, barWidth, barH, 1.25);
      }

      if (hoverRatio !== null && hoverRatio >= 0 && hoverRatio <= 1) {
        const hx = Math.max(0.5, Math.min(rect.width - 0.5, hoverRatio * rect.width));
        ctx2d.fillStyle = hoverLineColor;
        ctx2d.fillRect(hx - 0.5, 2, 1, Math.max(1, rect.height - 4));
      }

      if (dur > 0 && (rawRatio > 0 || !audio.paused)) {
        const px = Math.max(1, Math.min(rect.width - 1, playheadX));
        ctx2d.fillStyle = playheadColor;
        fillRoundedBar(ctx2d, px - 1, 1, 2, Math.max(2, rect.height - 2), 1);
      }
    };

    const seekByClientX = (clientX) => {
      const rect = canvas.getBoundingClientRect();
      if (!rect || rect.width <= 0) return;
      const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
      scrubRatio = ratio;
      if (Number.isFinite(audio.duration) && audio.duration > 0) {
        previewStopAt = null;
        audio.currentTime = ratio * audio.duration;
      }
      syncControlsState();
      drawWaveform();
    };

    if (!audio.dataset.plaudWaveBound) {
      audio.dataset.plaudWaveBound = "true";
      const refreshWaveUi = () => {
        syncControlsState();
        drawWaveform();
      };
      audio.addEventListener("loadedmetadata", () => {
        if (audio.playbackRate !== currentWaveSpeed) {
          audio.playbackRate = currentWaveSpeed;
        }
        refreshWaveUi();
      });
      audio.addEventListener("durationchange", refreshWaveUi);
      audio.addEventListener("timeupdate", refreshWaveUi);
      audio.addEventListener("play", refreshWaveUi);
      audio.addEventListener("pause", refreshWaveUi);
      audio.addEventListener("ended", refreshWaveUi);
      audio.addEventListener("volumechange", syncControlsState);
      audio.addEventListener("ratechange", syncControlsState);
    }

    if (!canvas.dataset.plaudWaveBound) {
      canvas.dataset.plaudWaveBound = "true";
      canvas.addEventListener("pointerdown", (e) => {
        if (e.button !== undefined && e.button !== 0) return;
        isScrubbing = true;
        try {
          canvas.setPointerCapture(e.pointerId);
        } catch {}
        seekByClientX(e.clientX);
      });
      canvas.addEventListener("pointermove", (e) => {
        const rect = canvas.getBoundingClientRect();
        if (rect && rect.width > 0) {
          hoverRatio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
        }
        if (isScrubbing) {
          seekByClientX(e.clientX);
        } else {
          drawWaveform();
        }
      });
      const endScrub = (e) => {
        if (!isScrubbing) return;
        isScrubbing = false;
        scrubRatio = null;
        try {
          canvas.releasePointerCapture(e.pointerId);
        } catch {}
        drawWaveform();
      };
      canvas.addEventListener("pointerup", endScrub);
      canvas.addEventListener("pointercancel", endScrub);
      canvas.addEventListener("pointerleave", () => {
        hoverRatio = null;
        if (!isScrubbing) {
          drawWaveform();
        }
      });
    }

    playBtn.addEventListener("click", () => {
      if (audio.paused) {
        audio.play().catch(() => {});
      } else {
        audio.pause();
      }
    });

    speedBtn.addEventListener("click", () => {
      const idx = WAVE_SPEEDS.indexOf(currentWaveSpeed);
      currentWaveSpeed = WAVE_SPEEDS[(idx + 1) % WAVE_SPEEDS.length];
      audio.playbackRate = currentWaveSpeed;
      syncControlsState();
    });

    muteBtn.addEventListener("click", () => {
      audio.muted = !audio.muted;
      syncControlsState();
    });

    if (typeof ResizeObserver !== "undefined") {
      waveResizeObserver = new ResizeObserver(() => {
        drawWaveform();
      });
      waveResizeObserver.observe(wavePlayer);
    }

    // Async Web Audio decode with AbortController + monotonic sequence + finally ctx.close()
    const mySeq = ++waveDecodeSeq;
    if (!peaksData) {
      const controller = new AbortController();
      waveDecodeAbortController = controller;
      (async () => {
        let ctx = null;
        try {
          const resp = await fetch(resolvedUrl, { signal: controller.signal });
          if (!resp.ok) return;
          const arrayBuf = await resp.arrayBuffer();
          if (controller.signal.aborted || mySeq !== waveDecodeSeq) return;
          const AudioCtx = window.AudioContext || window.webkitAudioContext;
          if (!AudioCtx) return;
          ctx = new AudioCtx();
          const decoded = await ctx.decodeAudioData(arrayBuf.slice(0));
          if (controller.signal.aborted || mySeq !== waveDecodeSeq) return;
          const computed = extractNormalizedAudioPeaks(decoded, 180);
          storeWaveformPeaksInCache(resolvedUrl, computed);
          peaksData = computed;
          drawWaveform();
        } catch {
          // Graceful fallback: keep clean low-profile flat bar waveform
        } finally {
          if (ctx && typeof ctx.close === "function") {
            try {
              ctx.close().catch(() => {});
            } catch {}
          }
        }
      })();
    }

    audioEl = audio;
    cachedAudioPinnedEl = audioPinned;
    cachedAudioPinnedUrl = resolvedUrl;
    activeWaveRedrawFn = () => {
      syncControlsState();
      drawWaveform();
    };

    audioPinned.append(wavePlayer, audio);
    requestAnimationFrame(activeWaveRedrawFn);
    return audioPinned;
  }

  function renderPanel() {
    if (!isOpen && activePanelView !== "vtt") return;
    const dm = currentSurface?.dataModel || {};
    const allowMinutes = isMinutesEnabled(currentSurface) || (currentSurface?.mode === "minutes" && cuesState.length === 0);
    const mode = allowMinutes && currentSurface?.mode === "minutes" ? "minutes" : "vtt";
    const headerTitle = mode === "vtt" ? "Editor Transkrip" : "Pratonton Minit Mesyuarat";
    const fullFilename = String(dm.source_filename || dm.vtt_filename || dm.display_filename || currentJobId || "").trim();
    const displayFilename = String(dm.display_filename || stripUuidPrefix(fullFilename) || currentJobId || "").trim();

    vttView.textContent = "";
    cueItemEls = [];
    lastHighlightedCueIndex = -1;
    unsavedIndicatorEl = null;

    const header = document.createElement("div");
    header.className = "a2ui-header";
    header.style.flexShrink = "0";
    const headerText = document.createElement("div");
    headerText.className = "a2ui-header-text";
    const titleEl = document.createElement("h3");
    titleEl.textContent = headerTitle;
    headerText.appendChild(titleEl);
    if (displayFilename) {
      const subEl = document.createElement("small");
      const fileSpan = document.createElement("span");
      fileSpan.className = "a2ui-header-filename";
      fileSpan.title = fullFilename || displayFilename;
      fileSpan.textContent = displayFilename;
      const dotSpan = document.createElement("span");
      dotSpan.className = "a2ui-meta-dot";
      dotSpan.setAttribute("aria-hidden", "true");
      const segSpan = document.createElement("span");
      segSpan.style.flexShrink = "0";
      segSpan.textContent = `${cuesState.length} segmen`;
      subEl.append(fileSpan, dotSpan, segSpan);
      headerText.appendChild(subEl);
    }
    header.appendChild(headerText);

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "a2ui-close-btn";
    closeBtn.style.flexShrink = "0";
    closeBtn.title = "Tutup panel";
    setButtonIconLabel(closeBtn, SVG.x, "Tutup");
    closeBtn.onclick = closePanel;
    header.appendChild(closeBtn);
    vttView.appendChild(header);

    if (dm.audio_url) {
      const audioPinned = mountOrReuseAudioWaveformSection(dm.audio_url);
      vttView.appendChild(audioPinned);
    } else {
      teardownWaveformSection();
    }

    const body = document.createElement("div");
    body.className = "a2ui-body";

    if (statusMsg) {
      const st = document.createElement("div");
      st.className = `a2ui-status ${statusType}`;
      st.textContent = statusMsg;
      body.appendChild(st);
    }

    if (mode === "vtt") {
      const speakers = Array.from(new Set(cuesState.map((c) => c.speaker || "Speaker_1")));
      if (speakers.length > 0) {
        const spkCard = document.createElement("div");
        spkCard.className = "a2ui-card";
        const spkHeading = document.createElement("div");
        spkHeading.className = "a2ui-section-title";
        spkHeading.style.marginBottom = "4px";
        spkHeading.textContent = "Penutur";
        spkCard.appendChild(spkHeading);

        speakers.forEach((spk) => {
          const row = document.createElement("div");
          row.className = "a2ui-speaker-row";
          const lbl = document.createElement("span");
          lbl.className = "a2ui-speaker-label";
          lbl.title = spk;
          lbl.textContent = spk;
          const inp = document.createElement("input");
          inp.type = "text";
          inp.className = "a2ui-input";
          inp.style.flex = "1";
          inp.placeholder = "Nama penutur...";
          const applyBtn = document.createElement("button");
          applyBtn.type = "button";
          applyBtn.className = "a2ui-btn a2ui-btn-secondary";
          applyBtn.textContent = "Tukar";
          applyBtn.onclick = () => {
            const newName = inp.value.trim();
            if (!newName || newName === spk) return;
            cuesState = cuesState.map((c) => (c.speaker === spk ? { ...c, speaker: newName } : c));
            setUnsavedChanges(true);
            statusMsg = `Penutur '${spk}' ditukar kepada '${newName}'. Klik 'Simpan' untuk menyimpan perubahan.`;
            statusType = "info";
            renderPanel();
          };
          row.append(lbl, inp, applyBtn);
          spkCard.appendChild(row);
        });
        body.appendChild(spkCard);
      }

      const cueCard = document.createElement("div");
      cueCard.className = "a2ui-card";
      const cueHead = document.createElement("div");
      cueHead.className = "a2ui-seg-head";
      const cueTitle = document.createElement("span");
      cueTitle.className = "a2ui-section-title";
      cueTitle.textContent = "Segmen";

      const cueHeadActions = document.createElement("div");
      cueHeadActions.className = "a2ui-seg-head-actions";

      const findToggleBtn = document.createElement("button");
      findToggleBtn.type = "button";
      findToggleBtn.className = `a2ui-btn a2ui-btn-secondary${isFindReplaceOpen ? " a2ui-btn-toggle-active" : ""}`;
      findToggleBtn.style.padding = "5px 10px";
      findToggleBtn.setAttribute("aria-expanded", isFindReplaceOpen ? "true" : "false");
      setButtonIconLabel(findToggleBtn, SVG.search, "Cari & Ganti");

      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "a2ui-btn a2ui-btn-secondary";
      addBtn.style.padding = "5px 10px";
      setButtonIconLabel(addBtn, SVG.plus, "Tambah Segmen");
      addBtn.onclick = () => {
        const lastEnd = cuesState.length ? Number(cuesState[cuesState.length - 1].end || 0) : 0;
        cuesState.push({
          id: `cue_${Date.now()}`,
          start: Number(lastEnd.toFixed(2)),
          end: Number((lastEnd + 3).toFixed(2)),
          speaker: "Speaker_1",
          text: "",
        });
        setUnsavedChanges(true);
        renderPanel();
      };

      cueHeadActions.append(findToggleBtn, addBtn);
      cueHead.append(cueTitle, cueHeadActions);
      cueCard.appendChild(cueHead);

      // Collapsible Cari & Ganti bar
      const findBar = document.createElement("div");
      findBar.className = `a2ui-find-bar${isFindReplaceOpen ? " open" : ""}`;

      const findInputs = document.createElement("div");
      findInputs.className = "a2ui-find-inputs";

      const findInp = document.createElement("input");
      findInp.type = "text";
      findInp.className = "a2ui-input";
      findInp.placeholder = "Cari...";
      findInp.setAttribute("aria-label", "Cari teks dalam segmen");
      findInp.value = findQuery;

      const replaceInp = document.createElement("input");
      replaceInp.type = "text";
      replaceInp.className = "a2ui-input";
      replaceInp.placeholder = "Ganti dengan...";
      replaceInp.setAttribute("aria-label", "Teks pengganti");
      replaceInp.value = replaceQuery;

      findInputs.append(findInp, replaceInp);

      const findFooter = document.createElement("div");
      findFooter.className = "a2ui-find-footer";

      const findMeta = document.createElement("div");
      findMeta.className = "a2ui-find-meta";

      const matchBadge = document.createElement("span");
      matchBadge.className = "a2ui-find-badge";

      const findStatusEl = document.createElement("span");
      findStatusEl.className = "a2ui-find-status";
      findStatusEl.textContent = findStatusMsg;

      findMeta.append(matchBadge, findStatusEl);

      const replaceAllBtn = document.createElement("button");
      replaceAllBtn.type = "button";
      replaceAllBtn.className = "a2ui-btn a2ui-btn-secondary";
      replaceAllBtn.style.padding = "5px 10px";
      replaceAllBtn.textContent = "Ganti Semua";

      const cueTextareaEls = [];

      const refreshFindCounter = () => {
        const count = countFindMatches(findQuery);
        matchBadge.textContent = `${count} padanan`;
        replaceAllBtn.disabled = isBusy || !findQuery.length || count === 0;
      };
      refreshFindCounter();

      findInp.addEventListener("input", (e) => {
        findQuery = e.target.value;
        findStatusMsg = "";
        findStatusEl.textContent = "";
        refreshFindCounter();
      });

      replaceInp.addEventListener("input", (e) => {
        replaceQuery = e.target.value;
      });

      replaceAllBtn.addEventListener("click", () => {
        if (!findQuery.length || isBusy) return;
        const total = countFindMatches(findQuery);
        if (total === 0) return;
        const re = new RegExp(escapeRegExp(findQuery), "g");
        cuesState.forEach((c, idx) => {
          const prevTxt = String(c.text || "");
          if (!prevTxt) return;
          const nextTxt = prevTxt.replace(re, () => replaceQuery);
          if (nextTxt !== prevTxt) {
            c.text = nextTxt;
            if (cueTextareaEls[idx]) {
              cueTextareaEls[idx].value = nextTxt;
            }
          }
        });
        setUnsavedChanges(true);
        findStatusMsg = `${total} padanan diganti`;
        findStatusEl.textContent = findStatusMsg;
        refreshFindCounter();
      });

      findToggleBtn.addEventListener("click", () => {
        isFindReplaceOpen = !isFindReplaceOpen;
        findBar.classList.toggle("open", isFindReplaceOpen);
        findToggleBtn.classList.toggle("a2ui-btn-toggle-active", isFindReplaceOpen);
        findToggleBtn.setAttribute("aria-expanded", isFindReplaceOpen ? "true" : "false");
        if (isFindReplaceOpen) {
          refreshFindCounter();
          findInp.focus();
        }
      });

      findFooter.append(findMeta, replaceAllBtn);
      findBar.append(findInputs, findFooter);
      cueCard.appendChild(findBar);

      cuesState.forEach((cue, idx) => {
        const item = document.createElement("div");
        item.className = `a2ui-cue ${activeCueId === cue.id ? "active" : ""}`;
        item.dataset.cueId = cue.id;
        cueItemEls.push(item);

        const top = document.createElement("div");
        top.className = "a2ui-cue-top";

        const spkInp = document.createElement("input");
        spkInp.type = "text";
        spkInp.className = "a2ui-input";
        spkInp.style.width = "148px";
        spkInp.value = cue.speaker || "Speaker_1";
        spkInp.setAttribute("aria-label", "Nama penutur segmen");
        spkInp.oninput = (e) => {
          if (cuesState[idx].speaker !== e.target.value) {
            cuesState[idx].speaker = e.target.value;
            setUnsavedChanges(true);
          }
        };
        spkInp.onchange = (e) => {
          if (cuesState[idx].speaker !== e.target.value) {
            cuesState[idx].speaker = e.target.value;
            setUnsavedChanges(true);
          }
        };

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "a2ui-btn-danger";
        delBtn.style.marginLeft = "auto";
        delBtn.title = "Padam segmen";
        delBtn.setAttribute("aria-label", "Padam segmen");
        delBtn.innerHTML = SVG.trash;
        delBtn.onclick = () => {
          cuesState.splice(idx, 1);
          setUnsavedChanges(true);
          renderPanel();
        };

        top.append(spkInp, delBtn);

        const tsRow = document.createElement("div");
        tsRow.className = "a2ui-cue-ts-row";

        // Start stepper group
        const startGroup = document.createElement("div");
        startGroup.className = "a2ui-ts-group";

        const startMinus = document.createElement("button");
        startMinus.type = "button";
        startMinus.className = "a2ui-ts-step";
        startMinus.title = "Tolak 0.5 saat";
        startMinus.setAttribute("aria-label", "Tolak 0.5 saat mula");
        startMinus.innerHTML = SVG.minus;

        const startBtn = document.createElement("button");
        startBtn.type = "button";
        startBtn.className = "a2ui-ts-btn";
        startBtn.title = "Main dari mula segmen";
        const startLabel = document.createElement("span");
        startLabel.textContent = fmtSec(cue.start);
        startBtn.innerHTML = SVG.play;
        startBtn.appendChild(startLabel);
        startBtn.onclick = () => playFrom(cue.start, cue.id, null);

        const startPlus = document.createElement("button");
        startPlus.type = "button";
        startPlus.className = "a2ui-ts-step";
        startPlus.title = "Tambah 0.5 saat";
        startPlus.setAttribute("aria-label", "Tambah 0.5 saat mula");
        startPlus.innerHTML = SVG.plus;

        const nudgeStart = (delta) => {
          const newStart = roundTs(Number(cue.start || 0) + delta);
          const clampedStart = roundTs(Math.max(0, Math.min(newStart, Number(cue.end || 0) - 0.1)));
          if (clampedStart !== cue.start) {
            cue.start = clampedStart;
            setUnsavedChanges(true);
          }
          startLabel.textContent = fmtSec(cue.start);
          const stopAt = roundTs(Math.min(Number(cue.end || 0), cue.start + 1.5));
          playFrom(cue.start, cue.id, stopAt);
        };
        startMinus.onclick = () => nudgeStart(-0.5);
        startPlus.onclick = () => nudgeStart(0.5);

        startGroup.append(startMinus, startBtn, startPlus);

        // End stepper group
        const endGroup = document.createElement("div");
        endGroup.className = "a2ui-ts-group";

        const endMinus = document.createElement("button");
        endMinus.type = "button";
        endMinus.className = "a2ui-ts-step";
        endMinus.title = "Tolak 0.5 saat";
        endMinus.setAttribute("aria-label", "Tolak 0.5 saat tamat");
        endMinus.innerHTML = SVG.minus;

        const endBtn = document.createElement("button");
        endBtn.type = "button";
        endBtn.className = "a2ui-ts-btn a2ui-ts-btn-end";
        endBtn.title = "Semak 1.5s terakhir segmen";
        const endLabel = document.createElement("span");
        endLabel.textContent = fmtSec(cue.end);
        endBtn.appendChild(endLabel);
        endBtn.insertAdjacentHTML("beforeend", SVG.square);
        endBtn.onclick = () => {
          const from = roundTs(Math.max(Number(cue.start || 0), Number(cue.end || 0) - 1.5));
          playFrom(from, cue.id, Number(cue.end || 0));
        };

        const endPlus = document.createElement("button");
        endPlus.type = "button";
        endPlus.className = "a2ui-ts-step";
        endPlus.title = "Tambah 0.5 saat";
        endPlus.setAttribute("aria-label", "Tambah 0.5 saat tamat");
        endPlus.innerHTML = SVG.plus;

        const nudgeEnd = (delta) => {
          let newEnd = roundTs(Number(cue.end || 0) + delta);
          if (audioEl && Number.isFinite(audioEl.duration) && audioEl.duration > 0) {
            newEnd = Math.min(newEnd, roundTs(audioEl.duration));
          }
          const clampedEnd = roundTs(Math.max(Number(cue.start || 0) + 0.1, newEnd));
          if (clampedEnd !== cue.end) {
            cue.end = clampedEnd;
            setUnsavedChanges(true);
          }
          endLabel.textContent = fmtSec(cue.end);
          const from = roundTs(Math.max(Number(cue.start || 0), cue.end - 1.5));
          playFrom(from, cue.id, cue.end);
        };
        endMinus.onclick = () => nudgeEnd(-0.5);
        endPlus.onclick = () => nudgeEnd(0.5);

        endGroup.append(endMinus, endBtn, endPlus);

        const tsMenuBtn = document.createElement("button");
        tsMenuBtn.type = "button";
        tsMenuBtn.className = "a2ui-ts-menu-btn";
        tsMenuBtn.title = "Pilihan cap masa";
        tsMenuBtn.setAttribute("aria-label", "Pilihan cap masa");
        tsMenuBtn.innerHTML = SVG.moreVertical;

        tsRow.append(startGroup, endGroup, tsMenuBtn);

        const inlineBar = document.createElement("div");
        inlineBar.className = "a2ui-ts-inline-bar";

        const closeInlineBar = () => {
          inlineBar.classList.remove("open");
          inlineBar.textContent = "";
        };

        const showInlineEditor = (field) => {
          inlineBar.textContent = "";
          inlineBar.classList.add("open");

          const lbl = document.createElement("span");
          lbl.style.color = "var(--plaud-text-muted)";
          lbl.textContent = field === "start" ? "Mula:" : "Tamat:";

          const inp = document.createElement("input");
          inp.type = "text";
          inp.className = "a2ui-input a2ui-ts-inline-input";
          inp.value = fmtSec(field === "start" ? cue.start : cue.end);
          inp.setAttribute("aria-label", field === "start" ? "Cap masa mula" : "Cap masa tamat");

          const saveInlineBtn = document.createElement("button");
          saveInlineBtn.type = "button";
          saveInlineBtn.className = "a2ui-ts-inline-btn a2ui-ts-inline-save";
          saveInlineBtn.title = "Simpan cap masa";
          saveInlineBtn.setAttribute("aria-label", "Simpan cap masa");
          saveInlineBtn.innerHTML = SVG.check;

          const cancelBtn = document.createElement("button");
          cancelBtn.type = "button";
          cancelBtn.className = "a2ui-ts-inline-btn a2ui-ts-inline-close";
          cancelBtn.title = "Batal";
          cancelBtn.setAttribute("aria-label", "Batal");
          cancelBtn.innerHTML = SVG.x;

          const commitEdit = () => {
            const parsed = parseTimestampInput(inp.value);
            if (Number.isNaN(parsed)) {
              inp.classList.add("invalid");
              setTimeout(() => inp.classList.remove("invalid"), 900);
              return;
            }
            if (field === "start") {
              const nextStart = roundTs(Math.max(0, Math.min(parsed, Number(cue.end || 0) - 0.1)));
              if (nextStart !== cue.start) {
                cue.start = nextStart;
                setUnsavedChanges(true);
              }
              startLabel.textContent = fmtSec(cue.start);
              const stopAt = roundTs(Math.min(Number(cue.end || 0), cue.start + 1.5));
              playFrom(cue.start, cue.id, stopAt);
            } else {
              let nextEnd = parsed;
              if (audioEl && Number.isFinite(audioEl.duration) && audioEl.duration > 0) {
                nextEnd = Math.min(nextEnd, roundTs(audioEl.duration));
              }
              const clampedEnd = roundTs(Math.max(Number(cue.start || 0) + 0.1, nextEnd));
              if (clampedEnd !== cue.end) {
                cue.end = clampedEnd;
                setUnsavedChanges(true);
              }
              endLabel.textContent = fmtSec(cue.end);
              const from = roundTs(Math.max(Number(cue.start || 0), cue.end - 1.5));
              playFrom(from, cue.id, cue.end);
            }
            closeInlineBar();
          };

          saveInlineBtn.onclick = commitEdit;
          cancelBtn.onclick = closeInlineBar;
          inp.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              commitEdit();
            } else if (e.key === "Escape") {
              e.preventDefault();
              closeInlineBar();
            }
          });

          inlineBar.append(lbl, inp, saveInlineBtn, cancelBtn);
          inp.focus();
          inp.select();
        };

        const showInlinePicker = () => {
          inlineBar.textContent = "";
          inlineBar.classList.add("open");

          const editStartBtn = document.createElement("button");
          editStartBtn.type = "button";
          editStartBtn.className = "a2ui-ts-inline-btn";
          setButtonIconLabel(editStartBtn, SVG.edit, "Masa Mula");
          editStartBtn.onclick = () => showInlineEditor("start");

          const editEndBtn = document.createElement("button");
          editEndBtn.type = "button";
          editEndBtn.className = "a2ui-ts-inline-btn";
          setButtonIconLabel(editEndBtn, SVG.edit, "Masa Tamat");
          editEndBtn.onclick = () => showInlineEditor("end");

          const pickerCloseBtn = document.createElement("button");
          pickerCloseBtn.type = "button";
          pickerCloseBtn.className = "a2ui-ts-inline-btn a2ui-ts-inline-close";
          pickerCloseBtn.title = "Tutup";
          pickerCloseBtn.setAttribute("aria-label", "Tutup pilihan cap masa");
          pickerCloseBtn.innerHTML = SVG.x;
          pickerCloseBtn.onclick = closeInlineBar;

          inlineBar.append(editStartBtn, editEndBtn, pickerCloseBtn);
        };

        tsMenuBtn.onclick = () => {
          if (inlineBar.classList.contains("open")) {
            closeInlineBar();
          } else {
            showInlinePicker();
          }
        };

        const txt = document.createElement("textarea");
        txt.className = "a2ui-textarea";
        txt.value = cue.text || "";
        txt.setAttribute("aria-label", "Teks segmen");
        txt.oninput = (e) => {
          cuesState[idx].text = e.target.value;
          setUnsavedChanges(true);
          if (isFindReplaceOpen) {
            refreshFindCounter();
          }
        };
        cueTextareaEls.push(txt);

        item.append(top, tsRow, inlineBar, txt);
        cueCard.appendChild(item);
      });
      body.appendChild(cueCard);
    } else {
      const m = dm.minutes || {};
      const minCard = document.createElement("div");
      minCard.className = "a2ui-card";

      const mTitle = document.createElement("h4");
      mTitle.style.cssText = "margin:0 0 8px 0;font-size:15px;color:var(--plaud-text);";
      mTitle.textContent = String(m.title || "Minit Mesyuarat");
      minCard.appendChild(mTitle);

      if (m.executive_summary) {
        const mSum = document.createElement("div");
        mSum.style.cssText = "font-size:12.5px;color:var(--plaud-text-muted);margin-bottom:10px;line-height:1.5;";
        mSum.textContent = String(m.executive_summary);
        minCard.appendChild(mSum);
      }

      const decisionList = m.keputusan_mesyuarat || m.decisions_made || [];
      if (Array.isArray(decisionList) && decisionList.length > 0) {
        const dHead = document.createElement("div");
        dHead.className = "a2ui-section-title";
        dHead.style.marginTop = "8px";
        dHead.textContent = "Keputusan Mesyuarat";
        const ul = document.createElement("ul");
        ul.style.cssText = "margin:4px 0 10px 18px;font-size:12.5px;line-height:1.5;";
        decisionList.forEach((d) => {
          const li = document.createElement("li");
          li.textContent = String(d || "");
          ul.appendChild(li);
        });
        minCard.append(dHead, ul);
      }

      const actionList = m.tindakan_susulan || m.action_items || [];
      if (Array.isArray(actionList) && actionList.length > 0) {
        const aHead = document.createElement("div");
        aHead.className = "a2ui-section-title";
        aHead.style.marginTop = "8px";
        aHead.textContent = "Tindakan Susulan";

        const tbl = document.createElement("table");
        tbl.className = "a2ui-table";
        const thead = document.createElement("thead");
        const headRow = document.createElement("tr");
        ["#", "Tindakan", "Pihak", "Sasaran"].forEach((col) => {
          const th = document.createElement("th");
          th.textContent = col;
          headRow.appendChild(th);
        });
        thead.appendChild(headRow);

        const tbody = document.createElement("tbody");
        actionList.forEach((a, i) => {
          const tr = document.createElement("tr");
          [
            String(i + 1),
            String(a?.tindakan || a?.task || ""),
            String(a?.pihak_berkaitan || a?.assignee || ""),
            String(a?.sasaran_status || a?.deadline || ""),
          ].forEach((cellVal) => {
            const td = document.createElement("td");
            td.textContent = cellVal;
            tr.appendChild(td);
          });
          tbody.appendChild(tr);
        });
        tbl.append(thead, tbody);
        minCard.append(aHead, tbl);
      }

      body.appendChild(minCard);
    }

    vttView.appendChild(body);

    const footer = document.createElement("div");
    footer.className = "a2ui-footer";
    if (mode === "vtt") {
      const isSaving = isBusy && busyAction === "save_vtt_nextcloud";
      const saveBtn = document.createElement("button");
      saveBtn.type = "button";
      saveBtn.className = "a2ui-btn a2ui-btn-primary";
      saveBtn.title = "Simpan perubahan ke Nextcloud";
      saveBtn.disabled = isBusy;
      setButtonIconLabel(saveBtn, SVG.save, isSaving ? "Menyimpan..." : "Simpan");
      saveBtn.onclick = () => runAction("save_vtt_nextcloud");

      const dlVttBtn = document.createElement("button");
      dlVttBtn.type = "button";
      dlVttBtn.className = "a2ui-btn a2ui-btn-secondary";
      dlVttBtn.disabled = isBusy;
      setButtonIconLabel(dlVttBtn, SVG.download, "Muat Turun .vtt");
      dlVttBtn.onclick = downloadEditedVtt;

      unsavedIndicatorEl = document.createElement("span");
      unsavedIndicatorEl.className = "a2ui-unsaved-indicator";
      unsavedIndicatorEl.style.display = hasUnsavedChanges ? "inline-flex" : "none";
      const unsavedDot = document.createElement("span");
      unsavedDot.className = "a2ui-unsaved-dot";
      unsavedDot.setAttribute("aria-hidden", "true");
      const unsavedTxt = document.createElement("span");
      unsavedTxt.textContent = "Belum disimpan";
      unsavedIndicatorEl.append(unsavedDot, unsavedTxt);

      footer.append(saveBtn, dlVttBtn, unsavedIndicatorEl);
    } else {
      if (dm.pdf_download_url) {
        const pdfLink = document.createElement("a");
        pdfLink.className = "a2ui-btn a2ui-btn-primary";
        pdfLink.href = dm.pdf_download_url;
        pdfLink.target = "_blank";
        pdfLink.rel = "noopener noreferrer";
        setButtonIconLabel(pdfLink, SVG.download, "Muat Turun PDF");
        footer.appendChild(pdfLink);
      }
      if (dm.docx_download_url) {
        const docxLink = document.createElement("a");
        docxLink.className = "a2ui-btn a2ui-btn-secondary";
        docxLink.href = dm.docx_download_url;
        docxLink.target = "_blank";
        docxLink.rel = "noopener noreferrer";
        setButtonIconLabel(docxLink, SVG.download, "Muat Turun DOCX");
        footer.appendChild(docxLink);
      }
      if (cuesState.length > 0) {
        const backBtn = document.createElement("button");
        backBtn.type = "button";
        backBtn.className = "a2ui-btn a2ui-btn-secondary";
        setButtonIconLabel(backBtn, SVG.arrowLeft, "Semak Transkrip");
        backBtn.onclick = () => runAction("switch_mode", { mode: "vtt" });
        footer.appendChild(backBtn);
      }
    }
    vttView.appendChild(footer);
  }

  function enhanceVttPreviews() {
    document.querySelectorAll("button.a2ui-preview-header[data-a2ui-toggle='1']").forEach((btn) => {
      const next = btn.nextElementSibling;
      if (!next || next.tagName !== "PRE" || next.dataset.a2uiVttEnhanced !== "1") {
        btn.remove();
      }
    });

    const codeBlocks = document.querySelectorAll("pre > code, pre code");
    codeBlocks.forEach((codeEl) => {
      const pre = codeEl.closest("pre");
      if (!pre || pre.dataset.a2uiVttEnhanced === "1") return;
      if (pre.closest("#plaud-a2ui-panel")) return;

      const cls = (codeEl.className || "").toLowerCase();
      const rawText = (codeEl.textContent || "").trim();
      const isVttClass = cls.includes("vtt-preview") || cls.includes("language-vtt");
      const isVttContent =
        rawText.startsWith("WEBVTT") ||
        /\d{2}:\d{2}:\d{2}[.,]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[.,]\d{3}/.test(rawText);
      if (!isVttClass && !isVttContent) return;

      pre.dataset.a2uiVttEnhanced = "1";
      pre.classList.add("a2ui-vtt-pre");

      const prev = pre.previousElementSibling;
      if (prev && prev.classList.contains("a2ui-preview-header")) return;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "a2ui-preview-header";
      btn.dataset.a2uiToggle = "1";
      btn.setAttribute("aria-expanded", "false");

      const leftSpan = document.createElement("span");
      leftSpan.className = "a2ui-preview-header-left";
      leftSpan.innerHTML = SVG.fileText;
      const lblSpan = document.createElement("span");
      lblSpan.textContent = "Pratonton Transkrip";
      leftSpan.appendChild(lblSpan);

      btn.appendChild(leftSpan);
      btn.insertAdjacentHTML("beforeend", SVG.chevron);
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        const expanded = pre.classList.toggle("a2ui-vtt-expanded");
        btn.classList.toggle("expanded", expanded);
        btn.setAttribute("aria-expanded", expanded ? "true" : "false");
      });

      pre.insertAdjacentElement("beforebegin", btn);
    });
  }

  function extractVttFilenameFromHref(href) {
    if (!href || !href.includes("/api/v1/vtt/")) return null;
    try {
      const parsed = new URL(href, window.location.origin);
      const pathname = parsed.pathname || "";
      if (!pathname.includes("/api/v1/vtt/") || !/\.vtt$/i.test(pathname)) {
        return null;
      }
      const rawSeg = pathname.split("/").filter(Boolean).pop() || "";
      if (!rawSeg) return "transkrip.vtt";
      try {
        return decodeURIComponent(rawSeg) || "transkrip.vtt";
      } catch {
        return rawSeg;
      }
    } catch {
      return null;
    }
  }

  function extractCanvasJobIdFromContainer(container) {
    if (!container) return null;
    const canvasLink = container.querySelector('a[href*="/api/v1/canvas/"]');
    if (!canvasLink) return null;
    const m = (canvasLink.getAttribute("href") || "").match(CANVAS_URL_RE);
    return m ? m[1] : null;
  }

  function createOpenCanvasCardBtn(jobId) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "plaud-vtt-open-canvas";
    btn.dataset.plaudOpenCanvasBtn = "true";
    btn.dataset.jobId = jobId;
    setButtonIconLabel(btn, SVG.panelRight, "Semak Transkrip");
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      openCanvas(jobId);
    });
    return btn;
  }

  function enhanceVttDownloadCards() {
    document.querySelectorAll('[data-plaud-vtt-card="true"]').forEach((card) => {
      if (card.closest("#plaud-queue-panel")) {
        card.remove();
        return;
      }
      const prev = card.previousElementSibling;
      if (!prev || prev.dataset.plaudVttHidden !== "true") {
        card.remove();
      }
    });

    const links = document.querySelectorAll('a[href*="/api/v1/vtt/"]');
    links.forEach((a) => {
      if (a.closest("#plaud-a2ui-panel, #plaud-queue-panel, pre, code, [data-plaud-vtt-card]")) return;
      const href = a.getAttribute("href") || "";
      const filename = extractVttFilenameFromHref(href);
      if (!filename) return;

      const container = a.closest("p, li") || a;
      if (container.closest("#plaud-a2ui-panel, #plaud-queue-panel")) return;
      const existingCard = container.nextElementSibling?.dataset?.plaudVttCard === "true"
        ? container.nextElementSibling
        : null;

      if (existingCard) {
        if (!existingCard.querySelector('[data-plaud-open-canvas-btn="true"]')) {
          const lateJobId = extractCanvasJobIdFromContainer(container);
          const actionsEl = existingCard.querySelector(".plaud-vtt-file-actions");
          if (lateJobId && actionsEl) {
            actionsEl.insertBefore(createOpenCanvasCardBtn(lateJobId), actionsEl.firstChild);
          }
        }
        return;
      }

      if (container.dataset.plaudVttHidden === "true") return;

      container.style.display = "none";
      container.dataset.plaudVttHidden = "true";

      const card = document.createElement("div");
      card.className = "plaud-vtt-file-card";
      card.dataset.plaudVttCard = "true";

      const left = document.createElement("div");
      left.className = "plaud-vtt-file-left";

      const icon = document.createElement("span");
      icon.className = "plaud-vtt-file-icon";
      icon.innerHTML = SVG.fileText;

      const nameEl = document.createElement("span");
      nameEl.className = "plaud-vtt-file-name";
      const displayVttName = stripUuidPrefix(filename) || filename;
      nameEl.title = displayVttName;
      nameEl.textContent = displayVttName;

      left.append(icon, nameEl);

      const actions = document.createElement("div");
      actions.className = "plaud-vtt-file-actions";

      const jobId = extractCanvasJobIdFromContainer(container);
      if (jobId) {
        actions.appendChild(createOpenCanvasCardBtn(jobId));
      }

      const dlBtn = document.createElement("a");
      dlBtn.className = "plaud-vtt-file-dl";
      dlBtn.href = href;
      dlBtn.setAttribute("download", filename);
      dlBtn.rel = "noopener noreferrer";
      setButtonIconLabel(dlBtn, SVG.download, "Muat Turun .vtt");

      actions.appendChild(dlBtn);
      card.append(left, actions);
      container.insertAdjacentElement("afterend", card);
    });
  }

  function parseDocLinkInfo(href) {
    if (!href) return null;
    try {
      const parsed = new URL(href, window.location.origin);
      if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
      const pathname = parsed.pathname || "";
      const lowPath = pathname.toLowerCase();
      let kind = null;
      if (lowPath.includes("/api/v1/pdf/") && lowPath.endsWith(".pdf")) {
        kind = "pdf";
      } else if (lowPath.includes("/api/v1/docx/") && lowPath.endsWith(".docx")) {
        kind = "docx";
      } else {
        return null;
      }
      const rawSeg = pathname.split("/").filter(Boolean).pop() || "";
      const fallbackName = kind === "pdf" ? "minit_mesyuarat.pdf" : "minit_mesyuarat.docx";
      let filename = fallbackName;
      if (rawSeg) {
        try {
          filename = decodeURIComponent(rawSeg) || fallbackName;
        } catch {
          filename = rawSeg;
        }
      }
      return {
        kind,
        rawHref: href,
        normalizedHref: parsed.toString(),
        pathname,
        filename,
      };
    } catch {
      return null;
    }
  }

  function resolveDocBlockContainer(anchorEl) {
    const listEl = anchorEl.closest("ul, ol");
    if (listEl && !listEl.closest("#plaud-a2ui-panel, #plaud-queue-panel, pre, code")) {
      const liChildren = Array.from(listEl.children).filter((ch) => ch.tagName === "LI");
      const allAreExportLinks = liChildren.length > 0 && liChildren.every((li) => {
        const liAnchors = Array.from(li.querySelectorAll("a[href]"));
        if (liAnchors.length === 0) return false;
        return liAnchors.every((la) => {
          const h = (la.getAttribute("href") || "").toLowerCase();
          return h.includes("/api/v1/pdf/") || h.includes("/api/v1/docx/") || h.includes("/api/v1/canvas/");
        });
      });
      if (allAreExportLinks) {
        return listEl;
      }
    }
    return anchorEl.closest("p, li") || anchorEl;
  }

  function populateDocCardsWrap(wrap, docItems) {
    wrap.textContent = "";
    docItems.forEach((item) => {
      const card = document.createElement("div");
      card.className = "plaud-vtt-file-card";

      const left = document.createElement("div");
      left.className = "plaud-vtt-file-left";

      const icon = document.createElement("span");
      icon.className = "plaud-vtt-file-icon";
      icon.innerHTML = SVG.fileText;

      const nameEl = document.createElement("span");
      nameEl.className = "plaud-vtt-file-name";
      const displayDocName = stripUuidPrefix(item.filename) || item.filename;
      nameEl.title = displayDocName;
      nameEl.textContent = displayDocName;

      const badge = document.createElement("span");
      badge.className = "plaud-doc-type-badge";
      badge.textContent = item.kind === "pdf" ? "PDF" : "DOCX";

      left.append(icon, nameEl, badge);

      const actions = document.createElement("div");
      actions.className = "plaud-vtt-file-actions";

      if (item.kind === "pdf") {
        const previewBtn = document.createElement("button");
        previewBtn.type = "button";
        previewBtn.className = "a2ui-btn a2ui-btn-secondary";
        previewBtn.title = "Pratonton PDF";
        setButtonIconLabel(previewBtn, SVG.eye, "Pratonton");
        previewBtn.addEventListener("click", (e) => {
          e.preventDefault();
          openPdfPreview(item.rawHref, item.filename);
        });
        actions.appendChild(previewBtn);
      }

      const dlBtn = document.createElement("a");
      dlBtn.className = "plaud-vtt-file-dl";
      dlBtn.href = item.rawHref;
      dlBtn.setAttribute("download", item.filename);
      dlBtn.rel = "noopener noreferrer";
      setButtonIconLabel(dlBtn, SVG.download, "Muat Turun");
      actions.appendChild(dlBtn);

      card.append(left, actions);
      wrap.appendChild(card);
    });
  }

  function enhanceDocDownloadCards() {
    document.querySelectorAll('[data-plaud-doc-cards="true"]').forEach((wrap) => {
      if (wrap.closest("#plaud-queue-panel")) {
        wrap.remove();
        return;
      }
      const prev = wrap.previousElementSibling;
      if (!prev || prev.dataset.plaudDocHidden !== "true") {
        wrap.remove();
      }
    });

    const links = document.querySelectorAll('a[href*="/api/v1/pdf/"], a[href*="/api/v1/docx/"]');
    const visitedBlocks = new Set();

    links.forEach((a) => {
      if (a.closest("#plaud-a2ui-panel, #plaud-queue-panel, pre, code, [data-plaud-vtt-card], [data-plaud-doc-cards]")) {
        return;
      }
      if (!parseDocLinkInfo(a.getAttribute("href") || "")) return;

      const block = resolveDocBlockContainer(a);
      if (!block || visitedBlocks.has(block) || block.closest("#plaud-a2ui-panel, #plaud-queue-panel")) return;
      visitedBlocks.add(block);

      const blockLinks = block.matches("a")
        ? [block]
        : Array.from(block.querySelectorAll('a[href*="/api/v1/pdf/"], a[href*="/api/v1/docx/"]'));

      const seenPaths = new Set();
      const docItems = [];
      blockLinks.forEach((linkEl) => {
        if (linkEl.closest("#plaud-a2ui-panel, #plaud-queue-panel, pre, code, [data-plaud-vtt-card], [data-plaud-doc-cards]")) {
          return;
        }
        const info = parseDocLinkInfo(linkEl.getAttribute("href") || "");
        if (!info) return;
        const dedupKey = `${info.kind}:${info.pathname}`;
        if (seenPaths.has(dedupKey)) return;
        seenPaths.add(dedupKey);
        docItems.push(info);
      });

      if (docItems.length === 0) return;

      const sig = docItems.map((it) => `${it.kind}:${it.normalizedHref}`).join("|");
      const existingWrap = block.nextElementSibling?.dataset?.plaudDocCards === "true"
        ? block.nextElementSibling
        : null;

      if (existingWrap) {
        if (block.dataset.plaudDocSig !== sig) {
          block.dataset.plaudDocSig = sig;
          populateDocCardsWrap(existingWrap, docItems);
        }
        return;
      }

      block.style.display = "none";
      block.dataset.plaudDocHidden = "true";
      block.dataset.plaudDocSig = sig;

      const wrap = document.createElement("div");
      wrap.className = "plaud-doc-cards-wrap";
      wrap.dataset.plaudDocCards = "true";
      populateDocCardsWrap(wrap, docItems);
      block.insertAdjacentElement("afterend", wrap);
    });
  }

  // ---------------------------------------------------------------------------
  // Global AI Queue Rail Icon, Full-Page Workspace & Smart Polling
  // ---------------------------------------------------------------------------
  let isQueueOpen = false;
  let isQueueFetching = false;
  let queuePollTimer = null;
  let queueCountdownTickTimer = null;
  let lastQueueFetchedAtMs = 0;
  let queueRecentFilter = "all";
  let queueStatusData = {
    max_concurrency: 1,
    active: null,
    queued: [],
    recent: [],
    total_waiting: 0,
  };
  let lastQueueData = queueStatusData;

  const queuePanel = document.createElement("aside");
  queuePanel.id = "plaud-queue-panel";
  queuePanel.setAttribute("aria-label", "Giliran AI");
  document.body.appendChild(queuePanel);

  function toFiniteQueueNumber(val) {
    if (val === null || val === undefined || typeof val === "boolean") return NaN;
    if (typeof val === "string" && val.trim() === "") return NaN;
    const n = Number(val);
    return Number.isFinite(n) ? n : NaN;
  }

  function fmtQueueDuration(sec) {
    const n = toFiniteQueueNumber(sec);
    const s = Number.isFinite(n) && n > 0 ? Math.floor(n) : 0;
    if (s < 60) return `${s}s`;
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${m}m ${rem}s`;
  }

  function computeActiveEtaLabel(progressVal, elapsedVal, expectedDurationVal) {
    const progress = toFiniteQueueNumber(progressVal);
    const elapsedSec = toFiniteQueueNumber(elapsedVal);
    const expectedTotalSec = toFiniteQueueNumber(expectedDurationVal);
    if (
      !Number.isFinite(elapsedSec) ||
      elapsedSec < 0 ||
      !Number.isFinite(expectedTotalSec) ||
      expectedTotalSec <= 0 ||
      (Number.isFinite(progress) && progress >= 100)
    ) {
      return "";
    }
    if (elapsedSec >= expectedTotalSec) {
      return "Hampir selesai...";
    }
    const remainingSec = Math.max(0, Math.round(expectedTotalSec - elapsedSec));
    if (!Number.isFinite(remainingSec) || remainingSec > 86400) {
      return "";
    }
    if (remainingSec <= 0) {
      return "Hampir selesai...";
    }
    if (remainingSec < 60) {
      return `~${remainingSec}s lagi`;
    }
    if (remainingSec < 3600) {
      return `~${Math.floor(remainingSec / 60)}m ${remainingSec % 60}s lagi`;
    }
    return `~${Math.floor(remainingSec / 3600)}j ${Math.floor((remainingSec % 3600) / 60)}m lagi`;
  }

  function getLiveQueueOffsetSeconds() {
    if (!Number.isFinite(lastQueueFetchedAtMs) || lastQueueFetchedAtMs <= 0) return 0;
    const diffMs = Date.now() - lastQueueFetchedAtMs;
    return Number.isFinite(diffMs) && diffMs > 0 ? Math.floor(diffMs / 1000) : 0;
  }

  function stopQueueCountdownTicker() {
    if (queueCountdownTickTimer !== null) {
      clearInterval(queueCountdownTickTimer);
      queueCountdownTickTimer = null;
    }
  }

  function tickQueueLiveTimers() {
    if (!isQueueOpen || document.hidden || !queuePolledRootEl) {
      stopQueueCountdownTicker();
      return;
    }
    const sourceData = lastQueueData || queueStatusData || {};
    const active = sourceData?.active && typeof sourceData.active === "object" ? sourceData.active : null;
    const queued = Array.isArray(sourceData?.queued)
      ? sourceData.queued.filter((item) => item && typeof item === "object")
      : [];
    if (!active && queued.length === 0) {
      stopQueueCountdownTicker();
      return;
    }
    const offsetSec = getLiveQueueOffsetSeconds();
    if (active) {
      const baseElapsed = toFiniteQueueNumber(active.elapsed_seconds);
      const liveElapsedSec = Number.isFinite(baseElapsed) && baseElapsed >= 0 ? baseElapsed + offsetSec : 0;
      const elapsedEl = queuePolledRootEl.querySelector('[data-plaud-active-elapsed="1"]');
      if (elapsedEl) {
        elapsedEl.textContent = fmtQueueDuration(liveElapsedSec);
      }
      const etaText = computeActiveEtaLabel(active.progress, liveElapsedSec, active.expected_duration_sec);
      const etaEl = queuePolledRootEl.querySelector('[data-plaud-active-eta="1"]');
      const etaDotEl = queuePolledRootEl.querySelector('[data-plaud-active-eta-dot="1"]');
      if (etaEl) {
        etaEl.textContent = etaText;
        etaEl.hidden = !etaText;
      }
      if (etaDotEl) {
        etaDotEl.hidden = !etaText;
      }
    }
    const waitEls = queuePolledRootEl.querySelectorAll("[data-plaud-queued-base-wait]");
    waitEls.forEach((el) => {
      const baseWait = toFiniteQueueNumber(el.dataset.plaudQueuedBaseWait);
      const safeWait = Number.isFinite(baseWait) && baseWait >= 0 ? baseWait + offsetSec : 0;
      el.textContent = fmtQueueDuration(safeWait);
    });
  }

  function syncQueueCountdownTicker() {
    const sourceData = lastQueueData || queueStatusData || {};
    const hasActive = Boolean(sourceData?.active && typeof sourceData.active === "object");
    const hasQueued =
      Array.isArray(sourceData?.queued) &&
      sourceData.queued.some((item) => item && typeof item === "object");
    if (!isQueueOpen || document.hidden || (!hasActive && !hasQueued)) {
      stopQueueCountdownTicker();
      return;
    }
    if (queueCountdownTickTimer === null) {
      queueCountdownTickTimer = setInterval(tickQueueLiveTimers, 1000);
    }
  }

  function resolveSafeQueueApiUrl(rawUrl) {
    const raw = String(rawUrl || "").trim();
    if (!raw) return null;
    try {
      const u = new URL(raw, API_BASE);
      if (u.protocol !== "http:" && u.protocol !== "https:") return null;
      return u.toString();
    } catch {
      return null;
    }
  }

  function extractFilenameFromResolvedUrl(urlStr, fallbackName) {
    try {
      const u = new URL(urlStr, API_BASE);
      const seg = (u.pathname || "").split("/").filter(Boolean).pop() || "";
      if (!seg) return fallbackName;
      try {
        return decodeURIComponent(seg) || fallbackName;
      } catch {
        return seg;
      }
    } catch {
      return fallbackName;
    }
  }

  function findMcpRailAnchor() {
    const controls = document.querySelectorAll("button, a");
    for (const el of controls) {
      if (el.closest("#plaud-a2ui-panel, #plaud-queue-panel")) continue;
      if (el.dataset.plaudQueueBtn === "true") continue;
      const rect = el.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0 || rect.left > 28 || rect.width > 64 || rect.height > 64) continue;
      const meta = [
        el.getAttribute("aria-label") || "",
        el.getAttribute("title") || "",
        el.getAttribute("data-testid") || "",
        el.id || "",
        el.getAttribute("href") || "",
      ].join(" ").toLowerCase();
      if (meta.includes("mcp")) {
        const parent = el.parentElement;
        if (parent && parent.children.length === 1 && parent.parentElement && parent.parentElement.children.length >= 3) {
          return parent;
        }
        return el;
      }
    }

    const containers = document.querySelectorAll("nav, ul, div");
    for (const box of containers) {
      if (box.closest("#plaud-a2ui-panel, #plaud-queue-panel")) continue;
      const rect = box.getBoundingClientRect();
      if (rect.left > 24 || rect.width < 32 || rect.width > 76 || rect.height < 160) continue;
      const cs = window.getComputedStyle(box);
      if (cs.display === "none" || cs.visibility === "hidden") continue;
      const isVertical = (cs.display.includes("flex") && cs.flexDirection.startsWith("column")) || box.tagName === "UL";
      if (!isVertical) continue;
      const directItems = Array.from(box.children).filter((ch) => {
        if (ch.dataset?.plaudQueueBtn === "true") return false;
        const r = ch.getBoundingClientRect();
        return r.width > 0 && r.height > 0 && r.height <= 64 && (ch.matches("button, a") || ch.querySelector("button, a"));
      });
      if (directItems.length >= 4) {
        return directItems[directItems.length - 1];
      }
    }
    return null;
  }

  function createQueueRailButton() {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.plaudQueueBtn = "true";
    btn.title = "Giliran AI";
    btn.setAttribute("aria-label", "Giliran AI");
    btn.innerHTML = SVG.layers;

    const badge = document.createElement("span");
    badge.className = "plaud-queue-badge";
    badge.hidden = true;
    badge.textContent = "0";
    btn.appendChild(badge);

    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      toggleQueuePanel();
    });
    return btn;
  }

  function updateQueueBadge() {
    const btn = document.querySelector('[data-plaud-queue-btn="true"]');
    if (!btn) return;
    btn.classList.toggle("active", isQueueOpen);
    const badge = btn.querySelector(".plaud-queue-badge");
    if (!badge) return;
    const activeCount = queueStatusData?.active && typeof queueStatusData.active === "object" ? 1 : 0;
    const rawQueued = Array.isArray(queueStatusData?.queued) ? queueStatusData.queued : [];
    const queuedCount = rawQueued.filter((item) => item && typeof item === "object").length;
    const total = activeCount + queuedCount;
    if (total > 0) {
      badge.textContent = String(total);
      badge.hidden = false;
    } else {
      badge.textContent = "0";
      badge.hidden = true;
    }
  }

  let queueResizeObserver = null;
  const observedLayoutNodes = new WeakSet();

  function parseOpaqueRgb(bgStr) {
    const m = String(bgStr || "").trim().match(/^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$/i);
    if (!m) return null;
    const r = Number(m[1]);
    const g = Number(m[2]);
    const b = Number(m[3]);
    return { css: `rgb(${r}, ${g}, ${b})`, luminance: (0.299 * r + 0.587 * g + 0.114 * b) / 255 };
  }

  function syncQueueSolidTheme(viewportEl) {
    const htmlEl = document.documentElement;
    let solid = null;
    for (const candidate of [viewportEl, document.querySelector("main"), document.body, htmlEl]) {
      if (!candidate) continue;
      const parsed = parseOpaqueRgb(window.getComputedStyle(candidate).backgroundColor);
      if (parsed) {
        solid = parsed;
        break;
      }
    }
    const isDark = htmlEl.classList.contains("dark") || (!htmlEl.classList.contains("light") && (!solid || solid.luminance < 0.5));
    queuePanel.classList.toggle("plaud-q-light", !isDark);
    if (solid && ((isDark && solid.luminance < 0.5) || (!isDark && solid.luminance >= 0.5))) {
      queuePanel.style.backgroundColor = solid.css;
    } else {
      queuePanel.style.backgroundColor = isDark ? "#171717" : "#ffffff";
    }
  }

  function findMainChatViewport() {
    const mainEl = document.querySelector("main");
    if (mainEl && !mainEl.closest("#plaud-a2ui-panel, #plaud-queue-panel")) {
      const mr = mainEl.getBoundingClientRect();
      if (mr.width > 120 && mr.height > 120) {
        let target = mainEl;
        let cur = mainEl.parentElement;
        while (cur && cur !== document.body) {
          const pr = cur.getBoundingClientRect();
          if (Math.abs(pr.left - mr.left) <= 2 && Math.abs(pr.width - mr.width) <= 2 && pr.top >= 0 && pr.top <= mr.top) {
            target = cur;
            if (pr.top === 0) break;
            cur = cur.parentElement;
          } else {
            break;
          }
        }
        return target;
      }
    }
    return null;
  }

  function ensureQueueResizeObserver() {
    if (typeof ResizeObserver === "undefined") return;
    if (!queueResizeObserver) {
      queueResizeObserver = new ResizeObserver(() => {
        if (isQueueOpen) {
          updateQueuePanelOffset();
        }
      });
    }
    const mainEl = document.querySelector("main");
    const viewportEl = findMainChatViewport();
    for (const node of [mainEl, viewportEl, document.body]) {
      if (node && !observedLayoutNodes.has(node)) {
        observedLayoutNodes.add(node);
        queueResizeObserver.observe(node);
      }
    }
  }

  function getLeftRailContainer(btn) {
    let cur = btn?.parentElement || null;
    let best = null;
    while (cur && cur !== document.body) {
      const r = cur.getBoundingClientRect();
      if (r.left <= 24 && r.width >= 36 && r.width <= 120 && r.height >= 200) {
        best = cur;
      }
      cur = cur.parentElement;
    }
    return best || btn?.parentElement || null;
  }

  function updateQueuePanelOffset() {
    ensureQueueResizeObserver();
    const viewportEl = findMainChatViewport();
    syncQueueSolidTheme(viewportEl);

    if (viewportEl) {
      const rect = viewportEl.getBoundingClientRect();
      queuePanel.style.top = `${Math.max(0, Math.round(rect.top))}px`;
      queuePanel.style.left = `${Math.max(0, Math.round(rect.left))}px`;
      queuePanel.style.width = `${Math.max(200, Math.round(rect.width))}px`;
      queuePanel.style.height = `${Math.max(200, Math.round(rect.height))}px`;
      queuePanel.style.right = "auto";
      queuePanel.style.bottom = "auto";
      return;
    }

    let leftPx = 60;
    const sidebars = document.querySelectorAll("nav, aside");
    sidebars.forEach((sb) => {
      if (sb.id === "plaud-a2ui-panel" || sb.id === "plaud-queue-panel") return;
      if (sb.closest("#plaud-a2ui-panel, #plaud-queue-panel")) return;
      const cs = window.getComputedStyle(sb);
      if (cs.display === "none" || cs.visibility === "hidden") return;
      const r = sb.getBoundingClientRect();
      if (r.width > 0 && r.height >= 200 && r.left <= 120 && r.right <= Math.max(480, window.innerWidth * 0.6)) {
        leftPx = Math.max(leftPx, Math.round(r.right));
      }
    });
    const btn = document.querySelector('[data-plaud-queue-btn="true"]');
    if (btn) {
      const rail = getLeftRailContainer(btn);
      const r = (rail || btn).getBoundingClientRect();
      if (r && r.right >= 40 && r.right <= 120) {
        leftPx = Math.max(leftPx, Math.round(r.right));
      }
    }
    queuePanel.style.top = "0px";
    queuePanel.style.left = `${leftPx}px`;
    queuePanel.style.width = `${Math.max(200, window.innerWidth - leftPx)}px`;
    queuePanel.style.height = `${window.innerHeight}px`;
    queuePanel.style.right = "auto";
    queuePanel.style.bottom = "auto";
  }

  function closeQueuePanel() {
    if (!isQueueOpen) return;
    isQueueOpen = false;
    renderQueuePanel();
    scheduleQueuePoll();
  }

  function bindLeftRailAutoClose(btn) {
    const rail = getLeftRailContainer(btn);
    if (!rail || rail.dataset.plaudQueueRailBound === "1") return;
    rail.dataset.plaudQueueRailBound = "1";
    rail.addEventListener("click", (e) => {
      if (!isQueueOpen) return;
      const target = e.target;
      if (!target || typeof target.closest !== "function") return;
      if (target.closest('[data-plaud-queue-btn="true"]')) return;
      if (target.closest("button, a")) {
        closeQueuePanel();
      }
    });
  }

  function ensureQueueSidebarButton() {
    const existing = document.querySelector('[data-plaud-queue-btn="true"]');
    if (existing) {
      bindLeftRailAutoClose(existing);
      return;
    }
    const anchor = findMcpRailAnchor();
    if (!anchor) return;
    const btn = createQueueRailButton();
    anchor.insertAdjacentElement("afterend", btn);
    bindLeftRailAutoClose(btn);
    updateQueueBadge();
  }

  const pendingQueueJobIds = new Set();
  let queueNoticeMsg = "";
  let queueNoticeType = "info";
  let queueNoticeTimer = null;

  function showQueueNotice(msg, type = "info") {
    queueNoticeMsg = String(msg || "");
    queueNoticeType = type;
    if (queueNoticeTimer !== null) {
      clearTimeout(queueNoticeTimer);
      queueNoticeTimer = null;
    }
    if (queueNoticeMsg) {
      queueNoticeTimer = setTimeout(() => {
        queueNoticeMsg = "";
        if (isQueueOpen) {
          renderQueuePanel();
        }
      }, 4500);
    }
    if (isQueueOpen) {
      renderQueuePanel();
    }
  }

  function inferQueueMediaType(item) {
    const mt = String(item?.media_type || "").toLowerCase();
    if (mt === "video" || mt === "audio" || mt === "text") return mt;
    const ext = String(item?.filename || "").toLowerCase().split(".").pop() || "";
    if (["mp4", "webm", "mov", "mkv", "avi"].includes(ext)) return "video";
    if (["mp3", "wav", "m4a", "ogg", "flac", "aac"].includes(ext)) return "audio";
    return "text";
  }

  function createQueueThumbEl(item) {
    const box = document.createElement("div");
    box.className = "plaud-q-thumb";
    const mediaType = inferQueueMediaType(item);
    const fallbackSvg = mediaType === "video" ? SVG.film : (mediaType === "audio" ? SVG.audio : SVG.fileText);
    const thumbUrl = String(item?.thumbnail_url || "").trim();
    if (thumbUrl) {
      const img = document.createElement("img");
      img.className = "plaud-q-thumb-img";
      img.alt = "";
      img.loading = "lazy";
      img.onerror = () => {
        img.onerror = null;
        box.innerHTML = SVG.film;
      };
      img.src = thumbUrl;
      box.appendChild(img);
    } else {
      box.innerHTML = fallbackSvg;
    }
    return box;
  }

  async function executeQueueControl(jobId, pathSuffix, method, triggerBtn) {
    const safeId = String(jobId || "").trim();
    if (!safeId || pendingQueueJobIds.has(safeId)) return;
    pendingQueueJobIds.add(safeId);
    if (triggerBtn) {
      triggerBtn.disabled = true;
    }
    try {
      const resp = await fetch(`${API_BASE}/api/v1/queue/${encodeURIComponent(safeId)}${pathSuffix}`, {
        method,
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        showQueueNotice(data.detail || `Permintaan gagal (HTTP ${resp.status})`, "error");
      } else if (data.message) {
        showQueueNotice(data.message, "info");
      }
    } catch {
      showQueueNotice("Gagal menghubungi pelayan giliran AI.", "error");
    } finally {
      pendingQueueJobIds.delete(safeId);
      await fetchQueueStatus();
      if (isQueueOpen) {
        renderQueuePanel();
      }
    }
  }

  // Persistent Queue Shell & Custom Glossary Card (isolated from 3s polling)
  let queueShellBuilt = false;
  let queueSubtitleEl = null;
  let queueGlossaryToggleBtn = null;
  let queueRefreshBtn = null;
  let isQueueManualRefreshing = false;
  let queueFetchController = null;
  let glossaryCardEl = null;
  let glossaryCountEl = null;
  let glossaryStatusEl = null;
  let glossaryStatusTimer = null;
  let glossaryInputEl = null;
  let glossaryAddBtn = null;
  let glossaryTagsEl = null;
  let queuePolledRootEl = null;

  let isGlossaryOpen = false;
  let isGlossarySaving = false;
  let isGlossaryLoading = false;
  let glossaryTerms = [];

  function setGlossaryStatus(msg, kind = "muted", autoClearMs = 0) {
    if (glossaryStatusTimer !== null) {
      clearTimeout(glossaryStatusTimer);
      glossaryStatusTimer = null;
    }
    if (!glossaryStatusEl) return;
    glossaryStatusEl.className = `plaud-glossary-status${kind === "ok" ? " ok" : (kind === "err" ? " err" : "")}`;
    glossaryStatusEl.textContent = String(msg || "");
    if (autoClearMs > 0 && msg) {
      glossaryStatusTimer = setTimeout(() => {
        if (glossaryStatusEl) {
          glossaryStatusEl.className = "plaud-glossary-status";
          glossaryStatusEl.textContent = "";
        }
        glossaryStatusTimer = null;
      }, autoClearMs);
    }
  }

  function renderGlossaryTags() {
    if (!glossaryTagsEl) return;
    if (glossaryCountEl) {
      glossaryCountEl.textContent = `${glossaryTerms.length} istilah`;
    }
    glossaryTagsEl.textContent = "";
    if (!Array.isArray(glossaryTerms) || glossaryTerms.length === 0) {
      const empty = document.createElement("div");
      empty.className = "plaud-glossary-empty";
      empty.textContent = "Tiada istilah disimpan.";
      glossaryTagsEl.appendChild(empty);
      return;
    }
    glossaryTerms.forEach((term, idx) => {
      const pill = document.createElement("span");
      pill.className = "plaud-glossary-pill";

      const txt = document.createElement("span");
      txt.className = "plaud-glossary-pill-text";
      const safeTerm = String(term || "");
      txt.title = safeTerm;
      txt.textContent = safeTerm;

      const rmBtn = document.createElement("button");
      rmBtn.type = "button";
      rmBtn.className = "plaud-glossary-remove";
      rmBtn.title = "Buang istilah";
      rmBtn.setAttribute("aria-label", "Buang istilah");
      rmBtn.disabled = isGlossarySaving;
      rmBtn.innerHTML = SVG.x;
      rmBtn.addEventListener("click", () => {
        if (isGlossarySaving) return;
        const nextTerms = glossaryTerms.filter((_, i) => i !== idx);
        saveGlossaryTerms(nextTerms, false);
      });

      pill.append(txt, rmBtn);
      glossaryTagsEl.appendChild(pill);
    });
  }

  function syncGlossaryDisabledState() {
    const busy = isGlossarySaving || isGlossaryLoading;
    if (glossaryInputEl) glossaryInputEl.disabled = isGlossarySaving;
    if (glossaryAddBtn) glossaryAddBtn.disabled = busy;
    if (glossaryTagsEl) {
      glossaryTagsEl.querySelectorAll(".plaud-glossary-remove").forEach((btn) => {
        btn.disabled = isGlossarySaving;
      });
    }
  }

  async function fetchGlossaryTerms() {
    if (isGlossaryLoading || isGlossarySaving) return;
    isGlossaryLoading = true;
    syncGlossaryDisabledState();
    setGlossaryStatus("Memuatkan...", "muted");
    try {
      const resp = await fetch(`${API_BASE}/api/v1/glossary`, { cache: "no-store" });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(data.detail || `HTTP ${resp.status}`);
      }
      glossaryTerms = Array.isArray(data?.terms) ? data.terms : [];
      setGlossaryStatus("", "muted");
      renderGlossaryTags();
    } catch {
      setGlossaryStatus("Gagal memuatkan kamus istilah.", "err");
      renderGlossaryTags();
    } finally {
      isGlossaryLoading = false;
      syncGlossaryDisabledState();
    }
  }

  async function saveGlossaryTerms(nextTerms, clearInputOnSuccess = false) {
    if (isGlossarySaving) return;
    isGlossarySaving = true;
    syncGlossaryDisabledState();
    setGlossaryStatus("Menyimpan...", "muted");
    try {
      const resp = await fetch(`${API_BASE}/api/v1/glossary`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ terms: Array.isArray(nextTerms) ? nextTerms : [] }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(data.detail || `HTTP ${resp.status}`);
      }
      glossaryTerms = Array.isArray(data?.terms) ? data.terms : [];
      if (clearInputOnSuccess && glossaryInputEl) {
        glossaryInputEl.value = "";
      }
      setGlossaryStatus("Disimpan", "ok", 2500);
    } catch (err) {
      setGlossaryStatus(err?.message ? `Ralat: ${err.message}` : "Gagal menyimpan istilah.", "err");
    } finally {
      isGlossarySaving = false;
      renderGlossaryTags();
      syncGlossaryDisabledState();
      if (clearInputOnSuccess && isGlossaryOpen && glossaryInputEl) {
        glossaryInputEl.focus();
      }
    }
  }

  function submitGlossaryInput() {
    if (!glossaryInputEl || isGlossarySaving || isGlossaryLoading) return;
    const raw = String(glossaryInputEl.value || "");
    const parts = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (parts.length === 0) return;
    saveGlossaryTerms([...glossaryTerms, ...parts], true);
  }

  function ensureQueuePanelShell() {
    if (queueShellBuilt && queuePolledRootEl) return;
    queuePanel.textContent = "";

    const container = document.createElement("div");
    container.className = "plaud-q-container";

    // Persistent Top Header Bar
    const topbar = document.createElement("div");
    topbar.className = "plaud-q-topbar";

    const titleGroup = document.createElement("div");
    const title = document.createElement("h2");
    title.className = "plaud-q-title";
    title.textContent = "Giliran AI";
    queueSubtitleEl = document.createElement("div");
    queueSubtitleEl.className = "plaud-q-subtitle";
    queueSubtitleEl.textContent = "1 tugasan serentak";
    titleGroup.append(title, queueSubtitleEl);

    const actions = document.createElement("div");
    actions.className = "plaud-q-actions";

    const livePill = document.createElement("span");
    livePill.className = "plaud-q-live-pill";
    const liveDot = document.createElement("span");
    liveDot.className = "plaud-q-live-dot";
    liveDot.setAttribute("aria-hidden", "true");
    const liveTxt = document.createElement("span");
    liveTxt.textContent = "Langsung";
    livePill.append(liveDot, liveTxt);

    queueGlossaryToggleBtn = document.createElement("button");
    queueGlossaryToggleBtn.type = "button";
    queueGlossaryToggleBtn.className = "plaud-q-btn";
    queueGlossaryToggleBtn.title = "Kamus Istilah Syarikat";
    queueGlossaryToggleBtn.setAttribute("aria-expanded", "false");
    setButtonIconLabel(queueGlossaryToggleBtn, SVG.book, "Kamus Istilah");
    queueGlossaryToggleBtn.addEventListener("click", () => {
      isGlossaryOpen = !isGlossaryOpen;
      if (glossaryCardEl) {
        glossaryCardEl.classList.toggle("open", isGlossaryOpen);
      }
      queueGlossaryToggleBtn.classList.toggle("a2ui-btn-toggle-active", isGlossaryOpen);
      queueGlossaryToggleBtn.setAttribute("aria-expanded", isGlossaryOpen ? "true" : "false");
      if (isGlossaryOpen) {
        fetchGlossaryTerms();
        if (glossaryInputEl) {
          setTimeout(() => glossaryInputEl && glossaryInputEl.focus(), 0);
        }
      }
    });

    const refreshBtn = document.createElement("button");
    refreshBtn.type = "button";
    refreshBtn.className = "plaud-q-btn";
    refreshBtn.title = "Muat semula status giliran";
    refreshBtn.setAttribute("aria-label", "Muat semula status giliran");
    setButtonIconLabel(refreshBtn, SVG.refresh, "Muat Semula");
    refreshBtn.addEventListener("click", (e) => {
      e.preventDefault();
      fetchQueueStatus({ manual: true });
    });
    queueRefreshBtn = refreshBtn;

    const backBtn = document.createElement("button");
    backBtn.type = "button";
    backBtn.className = "plaud-q-btn plaud-q-btn-primary";
    backBtn.title = "Kembali ke ruang sembang";
    setButtonIconLabel(backBtn, SVG.arrowLeft, "Kembali");
    backBtn.addEventListener("click", () => {
      closeQueuePanel();
    });

    actions.append(livePill, queueGlossaryToggleBtn, refreshBtn, backBtn);
    topbar.append(titleGroup, actions);
    container.appendChild(topbar);

    // Persistent Collapsible Kamus Istilah Card (OUTSIDE polled root)
    glossaryCardEl = document.createElement("div");
    glossaryCardEl.id = "plaud-glossary-card";
    glossaryCardEl.classList.toggle("open", isGlossaryOpen);

    const gHead = document.createElement("div");
    gHead.className = "plaud-glossary-head";

    const gTitle = document.createElement("div");
    gTitle.className = "plaud-glossary-title";
    const gIconWrap = document.createElement("span");
    gIconWrap.style.display = "inline-flex";
    gIconWrap.innerHTML = SVG.tag;
    const gTitleTxt = document.createElement("span");
    gTitleTxt.textContent = "Kamus Istilah Syarikat";
    glossaryCountEl = document.createElement("span");
    glossaryCountEl.className = "plaud-q-count";
    glossaryCountEl.textContent = "0 istilah";
    gTitle.append(gIconWrap, gTitleTxt, glossaryCountEl);

    glossaryStatusEl = document.createElement("span");
    glossaryStatusEl.className = "plaud-glossary-status";
    glossaryStatusEl.setAttribute("aria-live", "polite");

    gHead.append(gTitle, glossaryStatusEl);

    const gSub = document.createElement("div");
    gSub.className = "plaud-glossary-sub";
    gSub.textContent = "Nama staf, klien, atau akronim rasmi untuk meningkatkan ketepatan transkrip dan minit.";

    const gForm = document.createElement("div");
    gForm.className = "plaud-glossary-form";

    glossaryInputEl = document.createElement("input");
    glossaryInputEl.type = "text";
    glossaryInputEl.className = "a2ui-input plaud-glossary-input";
    glossaryInputEl.placeholder = "Tambah istilah (pisah dengan koma untuk banyak)...";
    glossaryInputEl.setAttribute("aria-label", "Tambah istilah kamus syarikat");
    glossaryInputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) {
        e.preventDefault();
        submitGlossaryInput();
      }
    });

    glossaryAddBtn = document.createElement("button");
    glossaryAddBtn.type = "button";
    glossaryAddBtn.className = "plaud-q-btn";
    setButtonIconLabel(glossaryAddBtn, SVG.plus, "Tambah");
    glossaryAddBtn.addEventListener("click", () => {
      submitGlossaryInput();
    });

    gForm.append(glossaryInputEl, glossaryAddBtn);

    glossaryTagsEl = document.createElement("div");
    glossaryTagsEl.className = "plaud-glossary-tags";

    glossaryCardEl.append(gHead, gSub, gForm, glossaryTagsEl);
    renderGlossaryTags();
    container.appendChild(glossaryCardEl);

    // Polled Sections Wrapper (refreshed every 3s without touching header or glossary card)
    queuePolledRootEl = document.createElement("div");
    queuePolledRootEl.id = "plaud-queue-polled-root";
    container.appendChild(queuePolledRootEl);

    queuePanel.appendChild(container);
    queueShellBuilt = true;
  }

  function renderQueuePanel() {
    if (isQueueOpen) {
      updateQueuePanelOffset();
    }
    queuePanel.classList.toggle("open", isQueueOpen);
    updateQueueBadge();
    if (!isQueueOpen) {
      stopQueueCountdownTicker();
      return;
    }

    ensureQueuePanelShell();

    const sourceData = lastQueueData || queueStatusData || {};
    const rawMaxConc = toFiniteQueueNumber(sourceData?.max_concurrency);
    const maxConc = Number.isFinite(rawMaxConc) && rawMaxConc >= 1 ? Math.floor(rawMaxConc) : 1;
    const active = sourceData?.active && typeof sourceData.active === "object" ? sourceData.active : null;
    const queued = Array.isArray(sourceData?.queued)
      ? sourceData.queued.filter((item) => item && typeof item === "object")
      : [];
    const recent = Array.isArray(sourceData?.recent)
      ? sourceData.recent.filter((item) => item && typeof item === "object")
      : [];

    if (queueSubtitleEl) {
      queueSubtitleEl.textContent = `${maxConc} tugasan serentak`;
    }
    if (queueGlossaryToggleBtn) {
      queueGlossaryToggleBtn.classList.toggle("a2ui-btn-toggle-active", isGlossaryOpen);
      queueGlossaryToggleBtn.setAttribute("aria-expanded", isGlossaryOpen ? "true" : "false");
    }
    if (glossaryCardEl) {
      glossaryCardEl.classList.toggle("open", isGlossaryOpen);
    }

    const prevPanelScrollTop = queuePanel.scrollTop;
    const prevRecentListEl = queuePolledRootEl.querySelector(".plaud-q-recent-list");
    const prevRecentScrollTop = prevRecentListEl ? prevRecentListEl.scrollTop : 0;

    queuePolledRootEl.textContent = "";
    const container = queuePolledRootEl;

    if (queueNoticeMsg) {
      const notice = document.createElement("div");
      notice.className = `a2ui-status ${queueNoticeType}`;
      notice.textContent = queueNoticeMsg;
      container.appendChild(notice);
    }

    // Summary Metric Cards Row (3-column grid)
    const metrics = document.createElement("div");
    metrics.className = "plaud-q-metrics";
    [
      { label: "Sedang Diproses", value: `${active ? 1 : 0}/${maxConc}` },
      { label: "Dalam Giliran", value: `${queued.length} menunggu` },
      { label: "Baru Selesai", value: `${recent.length} tugasan` },
    ].forEach((m) => {
      const card = document.createElement("div");
      card.className = "plaud-q-metric-card";
      const lbl = document.createElement("div");
      lbl.className = "plaud-q-metric-label";
      lbl.textContent = m.label;
      const val = document.createElement("div");
      val.className = "plaud-q-metric-value";
      val.textContent = m.value;
      card.append(lbl, val);
      metrics.appendChild(card);
    });
    container.appendChild(metrics);

    // Section 1: Sedang Diproses
    const secActive = document.createElement("div");
    secActive.className = "plaud-q-section";
    const activeHead = document.createElement("div");
    activeHead.className = "plaud-q-sec-head";
    const activeLbl = document.createElement("span");
    activeLbl.textContent = "Sedang Diproses";
    const activeCnt = document.createElement("span");
    activeCnt.className = "plaud-q-count";
    activeCnt.textContent = `${active ? 1 : 0}/${maxConc}`;
    activeHead.append(activeLbl, activeCnt);
    secActive.appendChild(activeHead);

    if (active) {
      const activeId = String(active.id || "");
      const rawPct = toFiniteQueueNumber(active.progress);
      const pct = Number.isFinite(rawPct) ? Math.max(0, Math.min(100, Math.round(rawPct))) : 0;
      const stageStr = String(active.stage || "Mentranskrip");
      const liveOffsetSec = getLiveQueueOffsetSeconds();
      const baseElapsed = toFiniteQueueNumber(active.elapsed_seconds);
      const liveElapsedSec =
        Number.isFinite(baseElapsed) && baseElapsed >= 0 ? baseElapsed + liveOffsetSec : 0;

      const row = document.createElement("div");
      row.className = "plaud-q-row";

      const thumb = createQueueThumbEl(active);

      const main = document.createElement("div");
      main.className = "plaud-q-row-main";

      const top = document.createElement("div");
      top.className = "plaud-q-row-top";
      const fileEl = document.createElement("span");
      fileEl.className = "plaud-q-file";
      const fname = String(active.filename || "dokumen");
      const activeCleanName = stripUuidPrefix(fname) || fname;
      fileEl.title = activeCleanName;
      fileEl.textContent = activeCleanName;
      const taskPill = document.createElement("span");
      taskPill.className = "plaud-q-task-pill";
      taskPill.textContent = String(active.task_type || "Tugasan AI");
      top.append(fileEl, taskPill);

      const progTrack = document.createElement("div");
      progTrack.className = "plaud-q-prog-track";
      const progFill = document.createElement("div");
      progFill.className = "plaud-q-prog-fill";
      progFill.style.width = `${pct}%`;
      progTrack.appendChild(progFill);

      const submeta = document.createElement("div");
      submeta.className = "plaud-q-submeta";
      const pulse = document.createElement("span");
      pulse.className = "plaud-q-pulse";
      pulse.setAttribute("aria-hidden", "true");
      const stageEl = document.createElement("span");
      stageEl.textContent = stageStr;
      const pctEl = document.createElement("span");
      pctEl.className = "plaud-q-pct";
      pctEl.textContent = `${pct}%`;
      const dot1 = document.createElement("span");
      dot1.className = "a2ui-meta-dot";
      dot1.setAttribute("aria-hidden", "true");
      const elapsedEl = document.createElement("span");
      elapsedEl.dataset.plaudActiveElapsed = "1";
      elapsedEl.textContent = fmtQueueDuration(liveElapsedSec);
      submeta.append(pulse, stageEl, pctEl, dot1, elapsedEl);

      const etaText = computeActiveEtaLabel(
        active.progress,
        liveElapsedSec,
        active.expected_duration_sec
      );
      const dot2 = document.createElement("span");
      dot2.className = "a2ui-meta-dot";
      dot2.dataset.plaudActiveEtaDot = "1";
      dot2.setAttribute("aria-hidden", "true");
      dot2.hidden = !etaText;
      const etaEl = document.createElement("span");
      etaEl.dataset.plaudActiveEta = "1";
      etaEl.textContent = etaText;
      etaEl.hidden = !etaText;
      submeta.append(dot2, etaEl);

      main.append(top, progTrack, submeta);

      const rowActions = document.createElement("div");
      rowActions.className = "plaud-q-row-actions";
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "plaud-q-btn-cancel";
      cancelBtn.title = "Batalkan tugasan";
      cancelBtn.setAttribute("aria-label", "Batalkan tugasan");
      cancelBtn.disabled = pendingQueueJobIds.has(activeId) || stageStr === "Dibatalkan";
      setButtonIconLabel(cancelBtn, SVG.x, "Batal");
      cancelBtn.addEventListener("click", () => {
        executeQueueControl(activeId, "/cancel", "POST", cancelBtn);
      });
      rowActions.appendChild(cancelBtn);

      row.append(thumb, main, rowActions);
      secActive.appendChild(row);
    } else {
      const empty = document.createElement("div");
      empty.className = "plaud-q-empty";
      empty.textContent = "Tiada tugasan aktif";
      secActive.appendChild(empty);
    }
    container.appendChild(secActive);

    // Section 2: Dalam Giliran
    const secQueued = document.createElement("div");
    secQueued.className = "plaud-q-section";
    const queuedHead = document.createElement("div");
    queuedHead.className = "plaud-q-sec-head";
    const queuedLbl = document.createElement("span");
    queuedLbl.textContent = "Dalam Giliran";
    const queuedCnt = document.createElement("span");
    queuedCnt.className = "plaud-q-count";
    queuedCnt.textContent = `${queued.length} menunggu`;
    queuedHead.append(queuedLbl, queuedCnt);
    secQueued.appendChild(queuedHead);

    if (queued.length === 0) {
      const empty = document.createElement("div");
      empty.className = "plaud-q-empty";
      empty.textContent = "Tiada giliran menunggu";
      secQueued.appendChild(empty);
    } else {
      queued.forEach((item, idx) => {
        const qId = String(item.id || "");
        const row = document.createElement("div");
        row.className = "plaud-q-row";

        const thumb = createQueueThumbEl(item);

        const main = document.createElement("div");
        main.className = "plaud-q-row-main";

        const top = document.createElement("div");
        top.className = "plaud-q-row-top";
        const pos = document.createElement("span");
        pos.className = "plaud-q-pos";
        const rawPos = toFiniteQueueNumber(item.position);
        const displayPos = Number.isFinite(rawPos) && rawPos >= 1 ? Math.floor(rawPos) : idx + 1;
        pos.textContent = `#${displayPos}`;
        const fileEl = document.createElement("span");
        fileEl.className = "plaud-q-file";
        const fname = String(item.filename || "dokumen");
        const queuedCleanName = stripUuidPrefix(fname) || fname;
        fileEl.title = queuedCleanName;
        fileEl.textContent = queuedCleanName;
        const taskPill = document.createElement("span");
        taskPill.className = "plaud-q-task-pill";
        taskPill.textContent = String(item.task_type || "Tugasan AI");
        top.append(pos, fileEl, taskPill);

        const submeta = document.createElement("div");
        submeta.className = "plaud-q-submeta";
        const stageEl = document.createElement("span");
        stageEl.textContent = String(item.stage || "Menunggu");
        const dot = document.createElement("span");
        dot.className = "a2ui-meta-dot";
        dot.setAttribute("aria-hidden", "true");
        const waitEl = document.createElement("span");
        const rawWait = toFiniteQueueNumber(item.wait_seconds);
        const safeBaseWait = Number.isFinite(rawWait) && rawWait >= 0 ? rawWait : 0;
        waitEl.dataset.plaudQueuedBaseWait = String(safeBaseWait);
        waitEl.textContent = fmtQueueDuration(safeBaseWait + getLiveQueueOffsetSeconds());
        submeta.append(stageEl, dot, waitEl);

        main.append(top, submeta);

        const rowActions = document.createElement("div");
        rowActions.className = "plaud-q-row-actions";
        const cancelBtn = document.createElement("button");
        cancelBtn.type = "button";
        cancelBtn.className = "plaud-q-btn-cancel";
        cancelBtn.title = "Batalkan tugasan dalam giliran";
        cancelBtn.setAttribute("aria-label", "Batalkan tugasan dalam giliran");
        cancelBtn.disabled = pendingQueueJobIds.has(qId);
        setButtonIconLabel(cancelBtn, SVG.x, "Batal");
        cancelBtn.addEventListener("click", () => {
          executeQueueControl(qId, "/cancel", "POST", cancelBtn);
        });
        rowActions.appendChild(cancelBtn);

        row.append(thumb, main, rowActions);
        secQueued.appendChild(row);
      });
    }
    container.appendChild(secQueued);

    // Section 3: Baru Selesai (with persistent status filter pills & direct completed actions)
    const secRecent = document.createElement("div");
    secRecent.className = "plaud-q-section";
    const recentHead = document.createElement("div");
    recentHead.className = "plaud-q-sec-head";
    const recentLbl = document.createElement("span");
    recentLbl.textContent = "Baru Selesai";

    const completedCount = recent.filter((r) => r?.status === "completed").length;
    const failedCount = recent.filter((r) => r?.status === "failed" || r?.status === "cancelled").length;

    const filterGroup = document.createElement("div");
    filterGroup.className = "plaud-q-filter-group";
    filterGroup.setAttribute("role", "tablist");
    filterGroup.setAttribute("aria-label", "Tapis rekod terkini");
    [
      { key: "all", label: `Semua (${recent.length})` },
      { key: "completed", label: `Selesai (${completedCount})` },
      { key: "failed", label: `Gagal (${failedCount})` },
    ].forEach((f) => {
      const fBtn = document.createElement("button");
      fBtn.type = "button";
      const isSelected = queueRecentFilter === f.key;
      fBtn.className = `plaud-q-filter-pill${isSelected ? " active" : ""}`;
      fBtn.setAttribute("role", "tab");
      fBtn.setAttribute("aria-selected", isSelected ? "true" : "false");
      fBtn.textContent = f.label;
      fBtn.addEventListener("click", () => {
        if (queueRecentFilter === f.key) return;
        queueRecentFilter = f.key;
        renderQueuePanel();
      });
      filterGroup.appendChild(fBtn);
    });

    recentHead.append(recentLbl, filterGroup);
    secRecent.appendChild(recentHead);

    const filteredRecent = recent.filter((item) => {
      if (queueRecentFilter === "completed") return item?.status === "completed";
      if (queueRecentFilter === "failed") return item?.status === "failed" || item?.status === "cancelled";
      return true;
    });

    if (filteredRecent.length === 0) {
      const empty = document.createElement("div");
      empty.className = "plaud-q-empty";
      empty.textContent =
        queueRecentFilter === "completed"
          ? "Tiada rekod selesai"
          : (queueRecentFilter === "failed" ? "Tiada rekod gagal" : "Tiada rekod terkini");
      secRecent.appendChild(empty);
    } else {
      const recentListEl = document.createElement("div");
      recentListEl.className = "plaud-q-recent-list";
      filteredRecent.forEach((item) => {
        const rId = String(item.id || "");
        const isPending = pendingQueueJobIds.has(rId);
        const row = document.createElement("div");
        row.className = "plaud-q-row";

        const thumb = createQueueThumbEl(item);

        const main = document.createElement("div");
        main.className = "plaud-q-row-main";

        const top = document.createElement("div");
        top.className = "plaud-q-row-top";
        const fileEl = document.createElement("span");
        fileEl.className = "plaud-q-file";
        const outputs = item && typeof item.outputs === "object" && item.outputs ? item.outputs : {};
        const resolvedVttUrl = resolveSafeQueueApiUrl(outputs.vtt_url);
        const resolvedPdfUrl = resolveSafeQueueApiUrl(outputs.pdf_url);
        const resolvedDocxUrl = resolveSafeQueueApiUrl(outputs.docx_url);
        let primaryOutName = "";
        if (String(item.status || "") === "completed") {
          if (resolvedVttUrl) {
            primaryOutName = extractFilenameFromResolvedUrl(resolvedVttUrl, "");
          } else if (resolvedPdfUrl) {
            primaryOutName = extractFilenameFromResolvedUrl(resolvedPdfUrl, "");
          } else if (resolvedDocxUrl) {
            primaryOutName = extractFilenameFromResolvedUrl(resolvedDocxUrl, "");
          }
        }
        const fname = String(primaryOutName || item.filename || "dokumen");
        const cleanDisplayName = stripUuidPrefix(fname) || fname;
        fileEl.title = cleanDisplayName;
        fileEl.textContent = cleanDisplayName;
        const taskPill = document.createElement("span");
        taskPill.className = "plaud-q-task-pill";
        taskPill.textContent = String(item.task_type || "Tugasan AI");
        top.append(fileEl, taskPill);

        const submeta = document.createElement("div");
        submeta.className = "plaud-q-submeta";
        const statusVal = String(item.status || "");
        const pill = document.createElement("span");
        if (statusVal === "completed") {
          pill.className = "plaud-q-pill plaud-q-pill-ok";
          pill.textContent = "Selesai";
        } else if (statusVal === "cancelled") {
          pill.className = "plaud-q-pill plaud-q-pill-cancelled";
          pill.textContent = "Dibatalkan";
        } else {
          pill.className = "plaud-q-pill plaud-q-pill-err";
          pill.textContent = "Gagal";
        }

        const durEl = document.createElement("span");
        durEl.textContent = fmtQueueDuration(item.duration_seconds);
        submeta.append(pill, durEl);

        main.append(top, submeta);

        const rowActions = document.createElement("div");
        rowActions.className = "plaud-q-row-actions";

        if (statusVal === "completed") {
          const canvasId = String(outputs.canvas_job_id || "").trim();

          if (/^[a-zA-Z0-9_-]{6,36}$/.test(canvasId)) {
            const reviewBtn = document.createElement("button");
            reviewBtn.type = "button";
            reviewBtn.className = "plaud-q-btn";
            reviewBtn.title = "Semak transkrip";
            reviewBtn.setAttribute("aria-label", "Semak transkrip");
            setButtonIconLabel(reviewBtn, SVG.panelRight, "Semak");
            reviewBtn.addEventListener("click", () => {
              if (currentJobId && currentJobId !== canvasId && hasUnsavedChanges) {
                const confirmDiscard = window.confirm(
                  "Anda mempunyai perubahan yang belum disimpan. Tukar transkrip tanpa menyimpan?"
                );
                if (!confirmDiscard) return;
                setUnsavedChanges(false);
              }
              closeQueuePanel();
              openCanvas(canvasId);
            });
            rowActions.appendChild(reviewBtn);
          }

          if (resolvedVttUrl) {
            const vttDlName = extractFilenameFromResolvedUrl(resolvedVttUrl, "transkrip.vtt");
            const vttDlLink = document.createElement("a");
            vttDlLink.className = "a2ui-icon-btn";
            vttDlLink.href = resolvedVttUrl;
            vttDlLink.setAttribute("download", vttDlName);
            vttDlLink.rel = "noopener noreferrer";
            vttDlLink.title = "Muat turun VTT";
            vttDlLink.setAttribute("aria-label", "Muat turun VTT");
            vttDlLink.innerHTML = SVG.download;
            rowActions.appendChild(vttDlLink);
          }

          if (resolvedPdfUrl) {
            const pdfDlName = extractFilenameFromResolvedUrl(resolvedPdfUrl, "minit_mesyuarat.pdf");
            const previewPdfBtn = document.createElement("button");
            previewPdfBtn.type = "button";
            previewPdfBtn.className = "plaud-q-btn";
            previewPdfBtn.title = `Pratonton ${pdfDlName}`;
            previewPdfBtn.setAttribute("aria-label", "Pratonton PDF");
            setButtonIconLabel(previewPdfBtn, SVG.eye, "Pratonton");
            previewPdfBtn.addEventListener("click", () => {
              closeQueuePanel();
              openPdfPreview(resolvedPdfUrl, pdfDlName);
            });
            rowActions.appendChild(previewPdfBtn);

            const pdfDlLink = document.createElement("a");
            pdfDlLink.className = "a2ui-icon-btn";
            pdfDlLink.href = resolvedPdfUrl;
            pdfDlLink.setAttribute("download", pdfDlName);
            pdfDlLink.rel = "noopener noreferrer";
            pdfDlLink.title = "Muat turun PDF";
            pdfDlLink.setAttribute("aria-label", "Muat turun PDF");
            pdfDlLink.innerHTML = SVG.download;
            rowActions.appendChild(pdfDlLink);
          }

          if (resolvedDocxUrl) {
            const docxDlName = extractFilenameFromResolvedUrl(resolvedDocxUrl, "minit_mesyuarat.docx");
            const docxDlLink = document.createElement("a");
            docxDlLink.className = "a2ui-icon-btn";
            docxDlLink.href = resolvedDocxUrl;
            docxDlLink.setAttribute("download", docxDlName);
            docxDlLink.rel = "noopener noreferrer";
            docxDlLink.title = "Muat turun DOCX";
            docxDlLink.setAttribute("aria-label", "Muat turun DOCX");
            docxDlLink.innerHTML = SVG.fileText;
            rowActions.appendChild(docxDlLink);
          }
        }

        if ((statusVal === "failed" || statusVal === "cancelled") && item.can_retry === true) {
          const retryBtn = document.createElement("button");
          retryBtn.type = "button";
          retryBtn.className = "plaud-q-btn";
          retryBtn.title = "Cuba semula tugasan";
          retryBtn.setAttribute("aria-label", "Cuba semula tugasan");
          retryBtn.disabled = isPending;
          setButtonIconLabel(retryBtn, SVG.refresh, "Cuba Semula");
          retryBtn.addEventListener("click", () => {
            executeQueueControl(rId, "/retry", "POST", retryBtn);
          });
          rowActions.appendChild(retryBtn);
        }

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "a2ui-btn-danger";
        delBtn.title = "Padam rekod";
        delBtn.setAttribute("aria-label", "Padam rekod");
        delBtn.disabled = isPending;
        delBtn.innerHTML = SVG.trash;
        delBtn.addEventListener("click", () => {
          executeQueueControl(rId, "", "DELETE", delBtn);
        });
        rowActions.appendChild(delBtn);

        row.append(thumb, main, rowActions);
        recentListEl.appendChild(row);
      });
      secRecent.appendChild(recentListEl);
    }
    container.appendChild(secRecent);
    const nextRecentListEl = secRecent.querySelector(".plaud-q-recent-list");
    if (nextRecentListEl && prevRecentScrollTop > 0) {
      nextRecentListEl.scrollTop = prevRecentScrollTop;
    }
    if (prevPanelScrollTop > 0) {
      queuePanel.scrollTop = prevPanelScrollTop;
    }
    syncQueueCountdownTicker();
  }

  window.addEventListener("resize", () => {
    if (isQueueOpen) {
      updateQueuePanelOffset();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && isQueueOpen) {
      closeQueuePanel();
    }
  });

  async function fetchQueueStatus(options = {}) {
    const manual = Boolean(options && options.manual);
    if (!manual && (isQueueFetching || document.hidden)) return;
    if (manual && isQueueManualRefreshing) return;

    if (manual && queueFetchController) {
      try {
        queueFetchController.abort();
      } catch {
        // Ignore abort error
      }
      queueFetchController = null;
    }

    isQueueFetching = true;
    const startedAt = Date.now();
    if (manual) {
      isQueueManualRefreshing = true;
      if (queueRefreshBtn) {
        queueRefreshBtn.disabled = true;
        queueRefreshBtn.classList.add("plaud-q-btn-refreshing");
        setButtonIconLabel(queueRefreshBtn, SVG.refresh, "Memuat semula...");
      }
    }

    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    queueFetchController = controller;
    const timeoutId = controller
      ? setTimeout(() => {
          try {
            controller.abort();
          } catch {
            // Ignore abort error
          }
        }, 8000)
      : null;

    try {
      const url = `${API_BASE}/api/v1/queue/status?t=${Date.now()}`;
      const fetchOpts = {
        cache: "no-store",
        headers: {
          "Cache-Control": "no-cache",
          Pragma: "no-cache",
        },
      };
      if (controller) {
        fetchOpts.signal = controller.signal;
      }
      const resp = await fetch(url, fetchOpts);
      if (!resp.ok) {
        if (manual) {
          showQueueNotice(`Gagal memuat semula status giliran (HTTP ${resp.status}).`, "error");
        }
        return;
      }
      const data = await resp.json();
      if (manual) {
        const elapsed = Date.now() - startedAt;
        if (elapsed < 220) {
          await new Promise((r) => setTimeout(r, 220 - elapsed));
        }
      }
      if (data && typeof data === "object") {
        lastQueueFetchedAtMs = Date.now();
        queueStatusData = data;
        lastQueueData = data;
        updateQueueBadge();
        if (isQueueOpen) {
          renderQueuePanel();
        }
      }
    } catch (err) {
      if (manual && err?.name !== "AbortError") {
        showQueueNotice("Gagal menghubungi pelayan giliran AI.", "error");
      }
    } finally {
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
      }
      if (queueFetchController === controller) {
        queueFetchController = null;
      }
      isQueueFetching = false;
      if (manual) {
        isQueueManualRefreshing = false;
        if (queueRefreshBtn) {
          queueRefreshBtn.disabled = false;
          queueRefreshBtn.classList.remove("plaud-q-btn-refreshing");
          setButtonIconLabel(queueRefreshBtn, SVG.refresh, "Muat Semula");
        }
        if (isQueueOpen) {
          scheduleQueuePoll();
        }
      }
    }
  }

  function scheduleQueuePoll() {
    if (queuePollTimer !== null) {
      clearTimeout(queuePollTimer);
      queuePollTimer = null;
    }
    if (document.hidden) return;
    const intervalMs = isQueueOpen ? 3000 : 10000;
    queuePollTimer = setTimeout(async () => {
      await fetchQueueStatus();
      scheduleQueuePoll();
    }, intervalMs);
  }

  function toggleQueuePanel() {
    isQueueOpen = !isQueueOpen;
    renderQueuePanel();
    if (isQueueOpen) {
      fetchQueueStatus();
    }
    scheduleQueuePoll();
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      stopQueueCountdownTicker();
      if (queuePollTimer !== null) {
        clearTimeout(queuePollTimer);
        queuePollTimer = null;
      }
    } else {
      fetchQueueStatus();
      scheduleQueuePoll();
      syncQueueCountdownTicker();
    }
  });

  function scanForCanvasLinks() {
    ensureQueueSidebarButton();
    if (isQueueOpen) {
      updateQueuePanelOffset();
    }
    enhanceVttPreviews();
    enhanceVttDownloadCards();
    enhanceDocDownloadCards();

    const anchors = document.querySelectorAll('a[href*="/api/v1/canvas/"]');
    anchors.forEach((a) => {
      if (a.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-doc-hidden='true']")) return;
      const m = (a.getAttribute("href") || "").match(CANVAS_URL_RE);
      if (!m) return;
      const jobId = m[1];
      if (!a.dataset.plaudA2uiBound) {
        a.dataset.plaudA2uiBound = "1";
        a.classList.add("a2ui-canvas-pill");
        a.addEventListener("click", (e) => {
          e.preventDefault();
          openCanvas(jobId);
        });
      }
      if (!seenJobIds.has(jobId)) {
        seenJobIds.add(jobId);
        openCanvas(jobId, { auto: true });
      }
    });
  }

  const observer = new MutationObserver(() => scanForCanvasLinks());
  observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class"],
  });
  setTimeout(() => {
    scanForCanvasLinks();
    fetchQueueStatus();
    scheduleQueuePoll();
  }, 1000);
  window.openPlaudA2UICanvas = openCanvas;
})();
