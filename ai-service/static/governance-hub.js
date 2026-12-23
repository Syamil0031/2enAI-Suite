/*
 * 2enAI-Suite — Admin & HOD Governance Hub (Standalone IIFE)
 * Served directly from ai-service (http://localhost:8000/static/governance-hub.js)
 * Native LibreChat far-left rail icon (below RAG Search) + full-workspace panel
 * with automatic Dark & Light mode adaptation via LibreChat CSS variables.
 */
(function () {
  "use strict";
  try {
    if (window.__plaudGovHubLoaded) return;
    window.__plaudGovHubLoaded = true;

    const API_BASE = window.PLAUD_API_BASE || "http://localhost:8000";
    const ROLE_STORAGE_KEY = "plaud_gov_role";
    const VIEW_STORAGE_KEY = "plaud_gov_vault_view";
    const CATEGORIES = [
      "Minit Mesyuarat",
      "Memo Rasmi",
      "Laporan",
      "Dokumen KRISA",
      "Lain-lain",
    ];
    const CATEGORY_ACCENTS = {
      "Minit Mesyuarat": "#52525b",
      "Memo Rasmi": "#059669",
      "Laporan": "#d97706",
      "Dokumen KRISA": "#7c3aed",
      "Lain-lain": "#6b7280",
    };
    const CAPABILITIES = [
      { key: "can_edit_ai_config", ms: "Edit Konfigurasi AI & Kebenaran", en: "Edit AI Config & Permissions" },
      { key: "can_upload_templates", ms: "Muat Naik Templat (.docx)", en: "Upload Templates (.docx)" },
      { key: "can_delete_templates", ms: "Padam Templat", en: "Delete Templates" },
      { key: "can_set_default_template", ms: "Tetapkan Templat Lalai", en: "Set Default Template" },
      { key: "can_preview_templates", ms: "Pratonton Templat (PDF)", en: "Preview Templates (PDF)" },
      { key: "can_use_drawio_mcp", ms: "Guna Draw.io MCP", en: "Use Draw.io MCP" },
      { key: "can_export_thesis", ms: "Eksport Dokumen Tesis", en: "Export Thesis Document" },
    ];

    const DEFAULT_DEPARTMENTS = [
      { code: "GLOBAL", name: "Global (All Departments)" },
      { code: "BA_SA", name: "Business & System Analyst" },
      { code: "QA", name: "Quality Assurance" },
      { code: "PM", name: "Project Management" },
      { code: "DEV", name: "Software Development" },
    ];

    const USE_CASES = [
      { key: "rag_plus", ms: "Carian Pengetahuan RAG+", en: "RAG+ Knowledge Search" },
      { key: "auto_redact_pdf", ms: "Penapisan Automatik PDF", en: "Auto-Redact PDF" },
      { key: "doc_compliance_diff", ms: "Perbandingan Pematuhan Dokumen", en: "Doc Compliance Diff" },
      { key: "exec_summary_translate", ms: "Ringkasan Eksekutif & Terjemahan", en: "Exec Summary & Translate" },
      { key: "rfp_compliance", ms: "Matriks Pematuhan RFP", en: "RFP Compliance Matrix" },
      { key: "scope_creep_cr", ms: "Perubahan Skop & CR", en: "Scope Creep & CR" },
      { key: "uat_bug_triage", ms: "Pengujian UAT & Pepijat", en: "UAT & Bug Triage" },
      { key: "brd_srs_sds_draft", ms: "Draf BRD / SRS / SDS", en: "BRD / SRS / SDS Draft" },
      { key: "sop_iso_audit", ms: "Audit SOP & ISO", en: "SOP & ISO Audit" },
      { key: "krisa_mcp", ms: "Penjana KRISA MCP", en: "KRISA MCP Generator" },
    ];

    const JINJA_STARTER_CHIPS = [
      "{{ tajuk_projek }}",
      "{{ tarikh }}",
      "{{ ringkasan_eksekutif }}",
      "{% for item in senarai_tindakan %}",
    ];

    const BUILTIN_REDACT_RULES = [
      { key: "mykad_ic", ms: "MyKad / No. KP Malaysia", en: "Malaysian MyKad / NRIC" },
      { key: "bank_account", ms: "No. Akaun Bank (Maybank, CIMB, dll.)", en: "Bank Account Numbers (MY)" },
      { key: "phone_my", ms: "Nombor Telefon Malaysia (+60 / 01x)", en: "Malaysian Phone Numbers" },
      { key: "email", ms: "Alamat E-mel", en: "Email Addresses" },
      { key: "address_my", ms: "Alamat & Poskod Malaysia", en: "Malaysian Street Addresses" },
    ];

    const I18N = {
      ms: {
        hubTitle: "Hab Tadbir Urus Admin & HOD",
        tabAdmin: "Admin: Konfigurasi AI & Matriks",
        tabVault: "HOD: Bilik Kebal Templat",
        tabRedact: "Auto-Redact PDF",
        redactToolTitle: "Penapisan Automatik PDF (0 VRAM — Scrub Teks Kekal)",
        redactDropIdle: "Pilih fail PDF (Maks 25 MB) untuk tapisan kekal data sensitif",
        redactBtn: "Tapis PDF Sekarang",
        redactRunning: "Menapis PDF...",
        redactDisabledNote: "Use-case 'auto_redact_pdf' dinyahaktifkan untuk jabatan anda.",
        redactTotalLabel: "Jumlah Tapisan",
        redactVerifiedBadge: "Teks Disahkan Dipadam Kekal ✓",
        redactPreviewBtn: "Pratonton PDF Ditapis",
        redactDownloadBtn: "Muat Turun PDF Ditapis",
        redactRulesTitle: "Peraturan Penapisan PII & Kata Kunci Tersuai",
        redactReadOnly: "Baca sahaja — hanya Admin atau HOD QA boleh mengubah peraturan penapisan.",
        redactCustomLabel: "Label",
        redactCustomPattern: "Kata Kunci / Regex",
        redactIsRegex: "Regex",
        redactAddRule: "Tambah",
        redactSaveRules: "Simpan Peraturan",
        redactSavedOk: "Peraturan penapisan PDF berjaya disimpan.",
        redactNoCustom: "Tiada peraturan tersuai ditambah.",
        close: "Tutup",
        loading: "Memuatkan konfigurasi tadbir urus...",
        readOnlyBanner: "Mod Baca Sahaja: Peranan ini tidak mempunyai kebenaran untuk mengubah konfigurasi tadbir urus.",
        aiCfgTitle: "Konfigurasi AI & Enjin Dokumen",
        defaultLang: "Bahasa Lalai (Default Language)",
        pdfEngine: "Enjin Penjanaan PDF",
        defaultModel: "Model LLM Lalai",
        defaultTemplate: "Templat Dokumen Lalai",
        builtInFormat: "Format Rasmi Terbina Dalam (SV / DBP)",
        strictMalay: "Ketatkan Bahasa Melayu Malaysia (Piawaian DBP)",
        permMatrixTitle: "Matriks Kebenaran Peranan (HOD & Staff)",
        capability: "Keupayaan",
        saveSettings: "Simpan Tetapan",
        saving: "Menyimpan...",
        savedSettings: "Tetapan tadbir urus berjaya disimpan.",
        useCaseMatrixTitle: "Matriks Use-Case Mengikut Jabatan",
        useCaseCol: "Use Case",
        saveUseCases: "Simpan Matriks Use-Case",
        unsavedChanges: "Perubahan belum disimpan",
        savedUseCases: "Matriks Use-Case berjaya dikemas kini.",
        enrolTitle: "Pendaftaran E-mel Pengguna & Jabatan (LibreChat RBAC)",
        emailLabel: "E-mel Akaun LibreChat",
        roleLabel: "Peranan",
        deptLabel: "Jabatan",
        labelField: "Label / Jawatan",
        enrolBtn: "Daftar E-mel",
        bulkToggle: "Tampal E-mel Secara Pukal (Bulk Paste)",
        bulkPlaceholder: "Tampal e-mel dipisahkan koma, koma bertitik atau baris baharu...\ncth: a@2enapps.com, b@2enapps.com",
        bulkPreviewCount: "e-mel dikesan",
        bulkSubmit: "Proses Pendaftaran Pukal",
        bulkProcessing: "Memproses...",
        bulkSummaryAdded: "Ditambah",
        bulkSummaryUpdated: "Dikemas kini",
        bulkSummaryInvalid: "Tidak sah",
        colEmail: "E-mel",
        colRole: "Peranan",
        colDept: "Jabatan",
        colLabel: "Label",
        colDate: "Tarikh",
        colAction: "Tindakan",
        remove: "Padam",
        auditTitle: "Log Audit Terkini",
        show: "▼ Papar",
        hide: "▲ Sembunyi",
        noAudit: "Tiada rekod audit lagi.",
        uploadTitle: "Muat Naik Templat Dokumen (.docx)",
        dropIdle: "Seret & lepas fail .docx di sini, atau klik untuk memilih fail (Maks 15 MB)",
        dropSelected: "Fail dipilih: ",
        tplName: "Nama Templat",
        tplCategory: "Kategori",
        ownerDept: "Jabatan Pemilik",
        sharedWith: "Kongsi Dengan Jabatan",
        useCasePreset: "Pratetap Use-Case",
        advPromptToggle: "Lanjutan: Arahan Sistem Tersuai (Custom System Prompt)",
        advPromptPlaceholder: "Pilihan: Arahan khusus untuk AI apabila menjana dokumen menggunakan templat ini...",
        starterChipsLabel: "Chip Pemula Jinja2 (klik untuk salin):",
        copied: "Disalin!",
        uploadBtn: "Muat Naik Templat",
        uploading: "Memuat naik...",
        uploadOk: "Templat berjaya dimuat naik!",
        searchPlaceholder: "Cari templat mengikut nama...",
        allCategories: "Semua Kategori",
        listView: "☰ Senarai",
        brickView: "▦ Kad",
        filterAll: "Semua",
        filterJinja: "Templat Jinja2",
        filterKrisa: "Dokumen KRISA",
        noMatch: "Tiada templat sepadan dengan carian anda.",
        colVars: "Pemboleh Ubah",
        colSize: "Saiz",
        preview: "Pratonton",
        edit: "Sunting",
        setDefault: "Jadikan Lalai",
        download: "Muat Turun",
        confirmDelete: "Sahkan Padam?",
        cancel: "Batal",
        sharedPrefix: "Kongsi: ",
        editModalTitle: "Sunting Metadata Templat",
        saveChanges: "Simpan Perubahan",
        updateOk: "Metadata templat berjaya dikemas kini.",
        previewTitle: "Pratonton Templat — ",
        openNewTab: "Buka Tab Baharu ↗",
        loadingPdf: "Memuatkan pratonton PDF...",
        pdfReady: "Pratonton PDF sedia",
        builtInPdfNote: "Templat rasmi terbina dalam (SV / DBP) dijana secara dinamik oleh ReportLab apabila minit mesyuarat dieksport.",
        uploadedBy: "Dimuat naik oleh",
        jinjaVarsTitle: "Pemboleh Ubah Jinja2 — klik untuk salin:",
        krisaNote: "Templat rasmi KRISA (JDN) terbina dalam (baca sahaja). Digunakan terus oleh Agent 3 melalui enjin KRISA MCP.",
        downloadDocx: "Muat Turun .docx",
        builtInLabel: "Terbina dalam",
      },
      en: {
        hubTitle: "Admin & HOD Governance Hub",
        tabAdmin: "Admin: AI Config & Matrix",
        tabVault: "HOD: Template Vault",
        tabRedact: "Auto-Redact PDF",
        redactToolTitle: "Auto-Redact PDF (0 VRAM — Permanent Text Scrub)",
        redactDropIdle: "Select a PDF file (Max 25 MB) to permanently scrub sensitive PII",
        redactBtn: "Auto-Redact PDF",
        redactRunning: "Redacting PDF...",
        redactDisabledNote: "Use case 'auto_redact_pdf' is disabled for your department.",
        redactTotalLabel: "Total Redactions",
        redactVerifiedBadge: "Text Stream Verified Scrubbed ✓",
        redactPreviewBtn: "Preview Redacted PDF",
        redactDownloadBtn: "Download Redacted PDF",
        redactRulesTitle: "Malaysian PII & Custom Redaction Rules",
        redactReadOnly: "Read-only — only Admin or HOD QA can modify redaction rules.",
        redactCustomLabel: "Label",
        redactCustomPattern: "Keyword / Regex",
        redactIsRegex: "Regex",
        redactAddRule: "Add Rule",
        redactSaveRules: "Save Rules",
        redactSavedOk: "PDF redaction rules saved successfully.",
        redactNoCustom: "No custom rules configured yet.",
        close: "Close",
        loading: "Loading governance configuration...",
        readOnlyBanner: "Read-Only Mode: Your role does not have permission to edit governance settings.",
        aiCfgTitle: "AI Configuration & Document Engine",
        defaultLang: "Default Language",
        pdfEngine: "PDF Rendering Engine",
        defaultModel: "Default LLM Model",
        defaultTemplate: "Default Document Template",
        builtInFormat: "Built-in Official Format (SV / DBP)",
        strictMalay: "Enforce Malaysian Malay Standard (DBP)",
        permMatrixTitle: "Role Permission Matrix (HOD & Staff)",
        capability: "Capability",
        saveSettings: "Save Settings",
        saving: "Saving...",
        savedSettings: "Governance settings saved successfully.",
        useCaseMatrixTitle: "Department Use-Case Matrix",
        useCaseCol: "Use Case",
        saveUseCases: "Save Use-Case Matrix",
        unsavedChanges: "Unsaved changes",
        savedUseCases: "Use-Case Matrix updated successfully.",
        enrolTitle: "User Email & Department Enrolment (LibreChat RBAC)",
        emailLabel: "LibreChat Account Email",
        roleLabel: "Role",
        deptLabel: "Department",
        labelField: "Label / Title",
        enrolBtn: "Enrol Email",
        bulkToggle: "Bulk Paste Emails",
        bulkPlaceholder: "Paste emails separated by commas, semicolons, or new lines...\ne.g. a@2enapps.com, b@2enapps.com",
        bulkPreviewCount: "emails detected",
        bulkSubmit: "Run Bulk Enrolment",
        bulkProcessing: "Processing...",
        bulkSummaryAdded: "Added",
        bulkSummaryUpdated: "Updated",
        bulkSummaryInvalid: "Invalid",
        colEmail: "Email",
        colRole: "Role",
        colDept: "Department",
        colLabel: "Label",
        colDate: "Date",
        colAction: "Action",
        remove: "Remove",
        auditTitle: "Recent Audit Log",
        show: "▼ Show",
        hide: "▲ Hide",
        noAudit: "No audit records yet.",
        uploadTitle: "Upload Document Template (.docx)",
        dropIdle: "Drag & drop a .docx file here, or click to select (Max 15 MB)",
        dropSelected: "Selected file: ",
        tplName: "Template Name",
        tplCategory: "Category",
        ownerDept: "Owner Department",
        sharedWith: "Shared With Departments",
        useCasePreset: "Use-Case Preset",
        advPromptToggle: "Advanced: Custom System Prompt",
        advPromptPlaceholder: "Optional: Custom system instructions for AI when generating with this template...",
        starterChipsLabel: "Jinja2 Starter Chips (click to copy):",
        copied: "Copied!",
        uploadBtn: "Upload Template",
        uploading: "Uploading...",
        uploadOk: "Template uploaded successfully!",
        searchPlaceholder: "Search templates by name...",
        allCategories: "All Categories",
        listView: "☰ List",
        brickView: "▦ Cards",
        filterAll: "All",
        filterJinja: "Jinja2 Templates",
        filterKrisa: "KRISA Docs",
        noMatch: "No templates match your search.",
        colVars: "Variables",
        colSize: "Size",
        preview: "Preview",
        edit: "Edit",
        setDefault: "Set Default",
        download: "Download",
        confirmDelete: "Confirm Delete?",
        cancel: "Cancel",
        sharedPrefix: "Shared: ",
        editModalTitle: "Edit Template Metadata",
        saveChanges: "Save Changes",
        updateOk: "Template metadata updated.",
        previewTitle: "Template Preview — ",
        openNewTab: "Open New Tab ↗",
        loadingPdf: "Loading PDF preview...",
        pdfReady: "PDF preview ready",
        builtInPdfNote: "Built-in official SV / DBP format is rendered dynamically via ReportLab on export.",
        uploadedBy: "Uploaded by",
        jinjaVarsTitle: "Jinja2 Variables — click to copy:",
        krisaNote: "Built-in official KRISA (JDN) template (read-only). Used directly by Agent 3 via KRISA MCP.",
        downloadDocx: "Download .docx",
        builtInLabel: "Built-in",
      },
    };

    function getUiLang() {
      try {
        const v = String(localStorage.getItem("plaud_ui_lang") || "ms").toLowerCase();
        return v.startsWith("en") ? "en" : "ms";
      } catch (_e) {
        return "ms";
      }
    }

    function setUiLang(lang) {
      const norm = lang === "en" ? "en" : "ms";
      try {
        localStorage.setItem("plaud_ui_lang", norm);
        window.dispatchEvent(new CustomEvent("plaud:lang-changed", { detail: { lang: norm } }));
      } catch (_e) {}
      const prevScroll = bodyEl ? bodyEl.scrollTop : 0;
      renderPanelHeader();
      renderTabs();
      renderPanelBody();
      if (previewModalEl && state.previewTemplate) renderPreviewModal();
      if (editModalEl && state.editTemplate) renderEditModal();
      if (bodyEl) bodyEl.scrollTop = prevScroll;
    }

    function tr(key) {
      const lang = getUiLang();
      return (I18N[lang] && I18N[lang][key]) || I18N.ms[key] || key;
    }

    // Lucide-style Shield / Governance monochrome SVG (stroke-width 1.75, 18px)
    const SVG_GOV_ICON =
      '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>' +
      '<path d="m9 12 2 2 4-4"/>' +
      "</svg>";

    const state = {
      open: false,
      activeTab: "vault",
      role: "staff",
      userEmail: "",
      librechatRole: "",
      userDepartmentId: "GLOBAL",
      userDepartmentName: "Global (All Departments)",
      enabledUseCases: [],
      canAccessHub: false,
      identityResolved: false,
      vaultView: (function () {
        try {
          const v = localStorage.getItem(VIEW_STORAGE_KEY);
          if (v === "list" || v === "brick") return v;
        } catch (_e) {}
        return "brick";
      })(),
      searchQuery: "",
      categoryFilter: "ALL",
      engineFilter: "ALL",
      config: null,
      departments: DEFAULT_DEPARTMENTS.slice(),
      departmentUseCases: {},
      useCaseMatrixDraft: null,
      useCaseMatrixDirty: false,
      savingUseCases: false,
      emailEnrolments: [],
      enrolEmail: "",
      enrolRole: "hod",
      enrolDept: "BA_SA",
      enrolLabel: "",
      enrolBusy: false,
      bulkOpen: false,
      bulkEmailsRaw: "",
      bulkRole: "staff",
      bulkDept: "BA_SA",
      bulkBusy: false,
      bulkResult: null,
      templates: [],
      audit: [],
      auditOpen: false,
      loading: false,
      savingConfig: false,
      uploading: false,
      selectedFile: null,
      uploadName: "",
      uploadCategory: "Minit Mesyuarat",
      uploadDepartment: "GLOBAL",
      uploadSharedWith: [],
      uploadUseCase: "MEETING_MINUTES",
      uploadSystemPrompt: "",
      uploadAdvOpen: false,
      confirmDeleteId: null,
      editTemplate: null,
      editSaving: false,
      toast: null,
      toastTimer: null,
      previewTemplate: null,
      previewMeta: null,
      previewLoading: false,
      redactionRules: {
        builtin: { mykad_ic: true, bank_account: true, phone_my: true, email: true, address_my: true },
        custom_rules: [],
      },
      redactSavingRules: false,
      redactCustomLabel: "",
      redactCustomPattern: "",
      redactCustomRegex: false,
      redactFile: null,
      redactBusy: false,
      redactResult: null,
      redactPreviewOpen: false,
    };

    function setRole(role) {
      state.role = role;
      try {
        sessionStorage.setItem(ROLE_STORAGE_KEY, role);
      } catch (_e) {}
    }

    function setVaultView(view) {
      state.vaultView = view;
      try {
        localStorage.setItem(VIEW_STORAGE_KEY, view);
      } catch (_e) {}
    }

    function hasPermission(cap) {
      const perms = state.config && state.config.permissions;
      if (perms && perms[state.role] && typeof perms[state.role][cap] === "boolean") {
        return perms[state.role][cap];
      }
      if (state.role === "admin") return true;
      if (state.role === "hod") return cap !== "can_edit_ai_config";
      return (
        cap === "can_preview_templates" ||
        cap === "can_use_drawio_mcp" ||
        cap === "can_export_thesis"
      );
    }

    function showToast(msg, type) {
      state.toast = { msg: String(msg || ""), type: type || "info" };
      if (state.toastTimer) clearTimeout(state.toastTimer);
      renderToast();
      state.toastTimer = setTimeout(function () {
        state.toast = null;
        renderToast();
      }, 4000);
    }

    function formatBytes(bytes) {
      const n = Number(bytes) || 0;
      if (n <= 0) return "Terbina dalam";
      if (n < 1024) return n + " B";
      if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
      return (n / (1024 * 1024)).toFixed(2) + " MB";
    }

    function formatTime(iso) {
      if (!iso || iso === "built-in") return "Terbina dalam";
      try {
        const d = new Date(iso);
        if (isNaN(d.getTime())) return iso;
        return d.toLocaleString("ms-MY", {
          day: "2-digit",
          month: "short",
          hour: "2-digit",
          minute: "2-digit",
        });
      } catch (_e) {
        return iso;
      }
    }

    async function apiFetch(path, options) {
      const opts = Object.assign({}, options || {});
      const headers = Object.assign({}, opts.headers || {}, {
        "X-2enAI-Email": state.userEmail || "",
        "X-2enAI-LibreChat-Role": state.librechatRole || "",
      });
      opts.headers = headers;
      const resp = await fetch(API_BASE + path, opts);
      let data = {};
      try {
        data = await resp.json();
      } catch (_e) {}
      if (!resp.ok) {
        const detail = data.detail || data.message || "Ralat HTTP " + resp.status;
        throw new Error(detail);
      }
      return data;
    }

    let capturedBearerToken = "";
    let lastResolvedIdentityKey = "";

    async function resolveWithGovernanceMe(email, lcRole, displayName) {
      const normEmail = String(email || "").trim().toLowerCase();
      const normLcRole = String(lcRole || "").trim();
      const identityKey = normEmail + "|" + normLcRole;
      if (state.identityResolved && identityKey === lastResolvedIdentityKey) {
        return state.canAccessHub;
      }
      state.userEmail = normEmail;
      state.librechatRole = normLcRole;
      if (!normEmail && !normLcRole) {
        state.role = "staff";
        state.canAccessHub = false;
        state.identityResolved = true;
        lastResolvedIdentityKey = identityKey;
        ensureRailButton();
        return false;
      }
      try {
        const me = await apiFetch("/api/v1/governance/me");
        state.role = me.role || "staff";
        state.userDepartmentId = String(me.department_id || me.department_code || "GLOBAL").toUpperCase();
        state.userDepartmentName = me.department_name || "Global (All Departments)";
        state.enabledUseCases = Array.isArray(me.enabled_use_cases) ? me.enabled_use_cases : [];
        if (state.role === "hod" && state.userDepartmentId && state.userDepartmentId !== "GLOBAL") {
          state.uploadDepartment = state.userDepartmentId;
        }
        state.canAccessHub = Boolean(me.can_access_hub);
        state.identityResolved = true;
        lastResolvedIdentityKey = identityKey;
        console.info("[GovHub] Resolved user:", {
          email: state.userEmail,
          name: displayName || "",
          librechat_role: state.librechatRole,
          effective_role: state.role,
          can_access_hub: state.canAccessHub,
        });
        ensureRailButton();
        if (state.open) {
          renderPanelHeader();
          renderPanelBody();
        }
        return state.canAccessHub;
      } catch (err) {
        console.warn("[GovHub] /api/v1/governance/me error:", err);
        state.canAccessHub = false;
        state.identityResolved = true;
        ensureRailButton();
        return false;
      }
    }

    function tryExtractUserFromPayload(data) {
      if (!data || typeof data !== "object") return false;
      if (typeof data.token === "string" && data.token.length > 10) {
        capturedBearerToken = data.token;
      }
      const u = data.user && typeof data.user === "object" ? data.user : data;
      if (u && (typeof u.email === "string" || typeof u.role === "string")) {
        if (u.email || u.role) {
          resolveWithGovernanceMe(u.email || "", u.role || "", u.name || u.username || "");
          return true;
        }
      }
      return false;
    }

    // Strategy A: Passive non-invasive XHR + fetch hooks to capture LibreChat's Bearer token & user payload
    function installAuthHooks() {
      if (window.__plaudGovAuthHooked) return;
      window.__plaudGovAuthHooked = true;

      // 1. Hook XMLHttpRequest (LibreChat uses Axios over XHR)
      try {
        const origOpen = XMLHttpRequest.prototype.open;
        const origSetHeader = XMLHttpRequest.prototype.setRequestHeader;
        const origSend = XMLHttpRequest.prototype.send;

        XMLHttpRequest.prototype.open = function (method, url) {
          try {
            this.__plaudGovUrl = String(url || "");
          } catch (_e) {}
          return origOpen.apply(this, arguments);
        };

        XMLHttpRequest.prototype.setRequestHeader = function (name, value) {
          try {
            if (String(name || "").toLowerCase() === "authorization") {
              const v = String(value || "");
              if (/^Bearer\s+/i.test(v)) {
                capturedBearerToken = v.replace(/^Bearer\s+/i, "").trim();
              }
            }
          } catch (_e) {}
          return origSetHeader.apply(this, arguments);
        };

        XMLHttpRequest.prototype.send = function () {
          try {
            const url = String(this.__plaudGovUrl || "");
            if (
              url.indexOf("/api/user") !== -1 ||
              url.indexOf("/api/auth/refresh") !== -1 ||
              url.indexOf("/api/auth/login") !== -1
            ) {
              this.addEventListener("load", function () {
                try {
                  if (this.status >= 200 && this.status < 300 && this.responseText) {
                    const parsed = JSON.parse(this.responseText);
                    tryExtractUserFromPayload(parsed);
                  }
                } catch (_e) {}
              });
            }
          } catch (_e) {}
          return origSend.apply(this, arguments);
        };
      } catch (_e) {}

      // 2. Hook window.fetch non-invasively
      try {
        if (typeof window.fetch === "function") {
          const origFetch = window.fetch;
          window.fetch = function (input, init) {
            try {
              const hdrs = init && init.headers;
              if (hdrs) {
                const authVal =
                  typeof hdrs.get === "function"
                    ? hdrs.get("Authorization") || hdrs.get("authorization")
                    : hdrs.Authorization || hdrs.authorization;
                if (authVal && /^Bearer\s+/i.test(String(authVal))) {
                  capturedBearerToken = String(authVal).replace(/^Bearer\s+/i, "").trim();
                }
              }
            } catch (_e) {}

            const url = typeof input === "string" ? input : (input && input.url) || "";
            const p = origFetch.apply(this, arguments);
            if (
              url.indexOf("/api/user") !== -1 ||
              url.indexOf("/api/auth/refresh") !== -1 ||
              url.indexOf("/api/auth/login") !== -1
            ) {
              p.then(function (resp) {
                try {
                  if (resp && resp.ok) {
                    resp
                      .clone()
                      .json()
                      .then(function (parsed) {
                        tryExtractUserFromPayload(parsed);
                      })
                      .catch(function () {});
                  }
                } catch (_e) {}
              }).catch(function () {});
            }
            return p;
          };
        }
      } catch (_e) {}
    }

    // Strategy B: Fallback via Bearer token or POST /api/auth/refresh (uses HttpOnly refresh cookie)
    async function resolveLibreChatIdentityFallback() {
      if (state.identityResolved && (state.userEmail || state.librechatRole)) {
        return state.canAccessHub;
      }
      try {
        // B1: If we already captured a Bearer token, call GET /api/user with it
        if (capturedBearerToken) {
          const uResp = await fetch("/api/user", {
            credentials: "include",
            headers: { Authorization: "Bearer " + capturedBearerToken },
          });
          if (uResp.ok) {
            const uData = await uResp.json();
            if (tryExtractUserFromPayload(uData)) return state.canAccessHub;
          }
        }

        // B2: Call POST /api/auth/refresh (LibreChat v0.8.x returns { token, user })
        const refResp = await fetch("/api/auth/refresh", {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
        });
        if (refResp.ok) {
          const refData = await refResp.json();
          if (tryExtractUserFromPayload(refData)) return state.canAccessHub;
          const token = (refData && refData.token) || capturedBearerToken;
          if (token) {
            capturedBearerToken = token;
            const uResp2 = await fetch("/api/user", {
              credentials: "include",
              headers: { Authorization: "Bearer " + token },
            });
            if (uResp2.ok) {
              const uData2 = await uResp2.json();
              if (tryExtractUserFromPayload(uData2)) return state.canAccessHub;
            }
          }
        }
      } catch (_err) {}

      if (!state.identityResolved) {
        console.info("[GovHub] Resolved user:", {
          email: "",
          librechat_role: "",
          effective_role: "staff",
          can_access_hub: false,
        });
        state.identityResolved = true;
      }
      return false;
    }

    function notifyTemplatesUpdated() {
      try {
        window.dispatchEvent(
          new CustomEvent("plaud:templates-updated", {
            detail: { source: "governance-hub", ts: Date.now() },
          })
        );
        window.dispatchEvent(
          new CustomEvent("2enai:templates-updated", {
            detail: { source: "governance-hub", ts: Date.now() },
          })
        );
      } catch (_e) {}
    }

    window.__2enaiGetUserEmail = function () {
      return state.userEmail || "";
    };
    window.__2enaiGetLibreChatRole = function () {
      return state.librechatRole || "";
    };

    async function loadAllData() {
      state.loading = true;
      renderPanelBody();
      try {
        const [cfgRes, tplRes] = await Promise.all([
          apiFetch("/api/v1/governance/config"),
          apiFetch("/api/v1/templates"),
        ]);
        state.config = {
          ai_config: cfgRes.ai_config || {},
          permissions: cfgRes.permissions || {},
        };
        if (Array.isArray(cfgRes.departments) && cfgRes.departments.length) {
          state.departments = cfgRes.departments;
        }
        state.departmentUseCases = cfgRes.department_use_cases || {};
        state.useCaseMatrixDraft = JSON.parse(JSON.stringify(state.departmentUseCases));
        state.useCaseMatrixDirty = false;
        state.emailEnrolments = Array.isArray(cfgRes.email_enrolments) ? cfgRes.email_enrolments : [];
        if (cfgRes.redaction_rules && typeof cfgRes.redaction_rules === "object") {
          state.redactionRules = JSON.parse(JSON.stringify(cfgRes.redaction_rules));
        }
        state.audit = Array.isArray(cfgRes.recent_audit) ? cfgRes.recent_audit : [];
        state.templates = Array.isArray(tplRes.templates) ? tplRes.templates : [];
      } catch (err) {
        showToast("Gagal memuat data tadbir urus: " + err.message, "error");
      } finally {
        state.loading = false;
        renderPanelHeader();
        renderPanelBody();
      }
    }

    // -----------------------------------------------------------------------
    // Native LibreChat Theme Detection (mirrors a2ui-canvas.js syncQueueSolidTheme)
    // -----------------------------------------------------------------------
    function detectIsDarkTheme() {
      try {
        const htmlEl = document.documentElement;
        if (htmlEl.classList.contains("dark")) return true;
        if (htmlEl.classList.contains("light")) return false;
        const candidates = [document.querySelector("main"), document.body, htmlEl];
        for (let i = 0; i < candidates.length; i++) {
          const el = candidates[i];
          if (!el) continue;
          const bg = window.getComputedStyle(el).backgroundColor || "";
          const m = bg.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)/i);
          if (m) {
            const alpha = m[4] !== undefined ? parseFloat(m[4]) : 1;
            if (alpha >= 0.85) {
              const r = parseInt(m[1], 10) / 255;
              const g = parseInt(m[2], 10) / 255;
              const b = parseInt(m[3], 10) / 255;
              const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
              return lum < 0.5;
            }
          }
        }
      } catch (_e) {}
      return true;
    }

    function applyThemeClass(el) {
      if (!el) return;
      const isDark = detectIsDarkTheme();
      el.classList.toggle("plaud-gov-dark", isDark);
      el.classList.toggle("plaud-gov-light", !isDark);
      if (el.id === "plaud-gov-panel") {
        el.style.backgroundColor = isDark ? "#171717" : "#ffffff";
        el.style.color = isDark ? "#f3f4f6" : "#111827";
      }
    }

    function syncAllGovThemes() {
      applyThemeClass(panelEl);
      applyThemeClass(pinModalEl);
      applyThemeClass(previewModalEl);
      applyThemeClass(editModalEl);
      applyThemeClass(toastEl);
    }

    // -----------------------------------------------------------------------
    // Opaque, High-Contrast LibreChat Theme Styles (.plaud-gov-*)
    // -----------------------------------------------------------------------
    function injectStyles() {
      if (document.getElementById("plaud-gov-styles")) return;
      const style = document.createElement("style");
      style.id = "plaud-gov-styles";
      style.textContent = `
        .plaud-gov-dark {
          --gov-bg: #171717;
          --gov-bg-secondary: #212121;
          --gov-bg-tertiary: #2a2a2a;
          --gov-hover: #333333;
          --gov-text: #f3f4f6;
          --gov-text-muted: #9ca3af;
          --gov-border: #333333;
          --gov-border-strong: #404040;
          --gov-primary-bg: #f3f4f6;
          --gov-primary-fg: #171717;
          --gov-primary-hover: #ffffff;
          color-scheme: dark;
        }
        .plaud-gov-light {
          --gov-bg: #ffffff;
          --gov-bg-secondary: #f9fafb;
          --gov-bg-tertiary: #f3f4f6;
          --gov-hover: #e5e7eb;
          --gov-text: #111827;
          --gov-text-muted: #4b5563;
          --gov-border: #e5e7eb;
          --gov-border-strong: #d1d5db;
          --gov-primary-bg: #111827;
          --gov-primary-fg: #ffffff;
          --gov-primary-hover: #1f2937;
          color-scheme: light;
        }

        /* Far-left rail icon button — 100% matches AI Queue & RAG Search */
        button[data-plaud-gov-btn="true"] {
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
          color: var(--plaud-text-muted, #9ca3af);
          cursor: pointer;
          transition: background 150ms ease, color 150ms ease;
          flex-shrink: 0;
        }
        button[data-plaud-gov-btn="true"] svg {
          width: 18px;
          height: 18px;
        }
        button[data-plaud-gov-btn="true"]:hover,
        button[data-plaud-gov-btn="true"].active {
          background: var(--plaud-btn-ghost-hover, rgba(255, 255, 255, 0.08));
          color: var(--plaud-text, #f3f4f6);
        }

        /* Full-workspace panel — 100% solid opaque, covers everything right of the icon rail */
        #plaud-gov-panel {
          position: fixed;
          top: 0;
          left: 56px;
          width: calc(100vw - 56px);
          height: 100vh;
          background-color: var(--gov-bg, #171717);
          color: var(--gov-text, #f3f4f6);
          opacity: 1 !important;
          backdrop-filter: none !important;
          -webkit-backdrop-filter: none !important;
          border-left: 1px solid var(--gov-border, #333333);
          z-index: 9998;
          display: none;
          flex-direction: column;
          font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          box-sizing: border-box;
        }
        #plaud-gov-panel.open {
          display: flex;
        }
        #plaud-gov-panel *, #plaud-gov-panel *::before, #plaud-gov-panel *::after {
          box-sizing: border-box;
        }
        .plaud-gov-header {
          padding: 14px 24px;
          border-bottom: 1px solid var(--gov-border);
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          flex-wrap: wrap;
          background-color: var(--gov-bg);
          color: var(--gov-text);
          flex-shrink: 0;
        }
        .plaud-gov-title {
          font-size: 16px;
          font-weight: 600;
          color: var(--gov-text);
          display: flex;
          align-items: center;
          gap: 8px;
          letter-spacing: -0.01em;
        }
        .plaud-gov-role-group {
          display: inline-flex;
          align-items: center;
          gap: 2px;
          background-color: var(--gov-bg-secondary);
          padding: 3px;
          border-radius: 999px;
          border: 1px solid var(--gov-border);
        }
        .plaud-gov-role-btn {
          border: none;
          background: transparent;
          color: var(--gov-text-muted);
          font-size: 12px;
          font-weight: 500;
          padding: 4px 11px;
          border-radius: 999px;
          cursor: pointer;
          transition: background 140ms ease, color 140ms ease;
        }
        .plaud-gov-role-btn:hover {
          color: var(--gov-text);
        }
        .plaud-gov-role-btn.active {
          background-color: var(--gov-primary-bg);
          color: var(--gov-primary-fg);
          font-weight: 600;
        }
        .plaud-gov-close {
          border: 1px solid var(--gov-border-strong);
          background-color: var(--gov-bg-secondary);
          color: var(--gov-text);
          width: 32px;
          height: 32px;
          border-radius: 8px;
          cursor: pointer;
          font-size: 15px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
        }
        .plaud-gov-close:hover {
          background-color: var(--gov-hover);
        }
        .plaud-gov-tabs {
          display: flex;
          gap: 6px;
          padding: 0 24px;
          border-bottom: 1px solid var(--gov-border);
          background-color: var(--gov-bg);
          flex-shrink: 0;
        }
        .plaud-gov-tab {
          border: none;
          border-bottom: 2px solid transparent;
          background: transparent;
          color: var(--gov-text-muted);
          font-size: 13px;
          font-weight: 500;
          padding: 10px 12px;
          cursor: pointer;
          transition: color 140ms ease, border-color 140ms ease;
        }
        .plaud-gov-tab:hover {
          color: var(--gov-text);
        }
        .plaud-gov-tab.active {
          color: var(--gov-text);
          font-weight: 600;
          border-bottom-color: var(--gov-text);
        }
        .plaud-gov-body {
          flex: 1;
          overflow-y: auto;
          padding: 20px 24px 32px;
          background-color: var(--gov-bg);
          color: var(--gov-text);
        }
        .plaud-gov-container {
          max-width: 1120px;
          margin: 0 auto;
        }
        .plaud-gov-card {
          background-color: var(--gov-bg-secondary);
          color: var(--gov-text);
          border: 1px solid var(--gov-border);
          border-radius: 12px;
          padding: 16px 18px;
          margin-bottom: 16px;
        }
        .plaud-gov-card h3 {
          margin: 0 0 12px;
          font-size: 14px;
          font-weight: 600;
          color: var(--gov-text);
        }
        .plaud-gov-banner {
          background-color: var(--gov-bg-tertiary);
          border: 1px solid var(--gov-border-strong);
          color: var(--gov-text);
          padding: 10px 14px;
          border-radius: 10px;
          font-size: 12.5px;
          margin-bottom: 14px;
        }
        .plaud-gov-grid-2 {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
          gap: 12px;
        }
        .plaud-gov-field label {
          display: block;
          font-size: 12px;
          font-weight: 500;
          color: var(--gov-text-muted);
          margin-bottom: 5px;
        }
        .plaud-gov-input, .plaud-gov-select {
          width: 100%;
          background-color: var(--gov-bg-tertiary);
          border: 1px solid var(--gov-border-strong);
          color: var(--gov-text);
          border-radius: 8px;
          padding: 8px 10px;
          font-size: 13px;
          outline: none;
        }
        .plaud-gov-input::placeholder {
          color: var(--gov-text-muted);
        }
        .plaud-gov-select option {
          background-color: var(--gov-bg-secondary);
          color: var(--gov-text);
        }
        .plaud-gov-input:focus, .plaud-gov-select:focus {
          border-color: var(--gov-text-muted);
        }
        .plaud-gov-input:disabled, .plaud-gov-select:disabled {
          opacity: 0.55;
          cursor: not-allowed;
        }
        .plaud-gov-btn {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 6px;
          border-radius: 8px;
          border: 1px solid var(--gov-border-strong);
          background-color: var(--gov-bg-tertiary);
          color: var(--gov-text);
          font-size: 12.5px;
          font-weight: 500;
          padding: 7px 12px;
          cursor: pointer;
          transition: background 120ms ease, border-color 120ms ease;
        }
        .plaud-gov-btn:hover:not(:disabled) {
          background-color: var(--gov-hover);
        }
        .plaud-gov-btn:disabled { opacity: 0.45; cursor: not-allowed; }
        .plaud-gov-btn-primary {
          background-color: var(--gov-primary-bg);
          border-color: var(--gov-primary-bg);
          color: var(--gov-primary-fg);
          font-weight: 600;
        }
        .plaud-gov-btn-primary:hover:not(:disabled) {
          background-color: var(--gov-primary-hover);
        }
        .plaud-gov-btn-danger {
          background-color: transparent;
          border-color: rgba(239, 68, 68, 0.55);
          color: #f87171;
        }
        .plaud-gov-light .plaud-gov-btn-danger {
          color: #dc2626;
        }
        .plaud-gov-btn-danger:hover:not(:disabled) {
          background-color: rgba(239, 68, 68, 0.14);
        }
        .plaud-gov-btn-sm { padding: 4px 9px; font-size: 11.5px; }
        .plaud-gov-table {
          width: 100%;
          border-collapse: collapse;
          font-size: 12.5px;
          color: var(--gov-text);
        }
        .plaud-gov-table th, .plaud-gov-table td {
          text-align: left;
          padding: 9px 10px;
          border-bottom: 1px solid var(--gov-border);
          color: var(--gov-text);
        }
        .plaud-gov-table th {
          color: var(--gov-text-muted);
          font-weight: 600;
          font-size: 11px;
          text-transform: uppercase;
          letter-spacing: 0.04em;
        }
        .plaud-gov-pill {
          display: inline-flex;
          align-items: center;
          padding: 2px 8px;
          border-radius: 999px;
          font-size: 11px;
          font-weight: 500;
          background-color: var(--gov-bg-tertiary);
          color: var(--gov-text);
          border: 1px solid var(--gov-border-strong);
        }
        .plaud-gov-pill-default {
          background-color: rgba(16, 185, 129, 0.16);
          border-color: rgba(16, 185, 129, 0.45);
          color: #34d399;
          font-weight: 600;
        }
        .plaud-gov-light .plaud-gov-pill-default {
          color: #059669;
        }
        .plaud-gov-pill-krisa {
          background-color: rgba(99, 102, 241, 0.16);
          border-color: rgba(99, 102, 241, 0.45);
          color: #818cf8;
          font-weight: 600;
        }
        .plaud-gov-light .plaud-gov-pill-krisa {
          background-color: rgba(79, 70, 229, 0.10);
          border-color: rgba(79, 70, 229, 0.35);
          color: #4f46e5;
        }
        .plaud-gov-filter-bar {
          display: flex;
          align-items: center;
          gap: 6px;
          flex-wrap: wrap;
          margin-bottom: 12px;
        }
        .plaud-gov-filter-pill {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          padding: 5px 11px;
          border-radius: 999px;
          font-size: 11.5px;
          font-weight: 500;
          cursor: pointer;
          background-color: var(--gov-bg-secondary);
          color: var(--gov-text-muted);
          border: 1px solid var(--gov-border-strong);
          transition: background 140ms ease, color 140ms ease, border-color 140ms ease;
        }
        .plaud-gov-filter-pill:hover {
          background-color: var(--gov-hover);
          color: var(--gov-text);
        }
        .plaud-gov-filter-pill.active {
          background-color: rgba(99, 102, 241, 0.18);
          border-color: rgba(99, 102, 241, 0.55);
          color: #818cf8;
          font-weight: 600;
        }
        .plaud-gov-light .plaud-gov-filter-pill.active {
          background-color: rgba(79, 70, 229, 0.12);
          border-color: rgba(79, 70, 229, 0.45);
          color: #4f46e5;
        }
        .plaud-gov-dropzone {
          border: 1.5px dashed var(--gov-border-strong);
          background-color: var(--gov-bg);
          border-radius: 10px;
          padding: 16px;
          text-align: center;
          font-size: 13px;
          color: var(--gov-text-muted);
          cursor: pointer;
          transition: border-color 140ms ease, background 140ms ease;
        }
        .plaud-gov-dropzone:hover, .plaud-gov-dropzone.dragover {
          border-color: var(--gov-text);
          background-color: var(--gov-hover);
          color: var(--gov-text);
        }
        .plaud-gov-toolbar {
          display: flex;
          align-items: center;
          gap: 10px;
          flex-wrap: wrap;
          margin-bottom: 14px;
        }
        .plaud-gov-bricks {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 14px;
        }
        @media (max-width: 860px) {
          .plaud-gov-bricks { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        }
        @media (max-width: 560px) {
          .plaud-gov-bricks { grid-template-columns: 1fr; }
        }
        .plaud-gov-brick {
          background-color: var(--gov-bg-secondary);
          color: var(--gov-text);
          border: 1px solid var(--gov-border);
          border-radius: 12px;
          overflow: hidden;
          display: flex;
          flex-direction: column;
        }
        .plaud-gov-brick-thumb {
          height: 156px;
          background-color: var(--gov-bg-tertiary);
          border-bottom: 1px solid var(--gov-border);
          padding: 10px;
          display: flex;
          align-items: center;
          justify-content: center;
          overflow: hidden;
          position: relative;
        }
        .plaud-gov-brick-thumb img {
          max-width: 100%;
          max-height: 100%;
          object-fit: contain;
          border-radius: 4px;
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
          background: #ffffff;
        }
        .plaud-gov-mini-doc {
          width: 92px;
          height: 118px;
          background: #ffffff;
          border-radius: 5px;
          box-shadow: 0 3px 10px rgba(0, 0, 0, 0.22);
          overflow: hidden;
          display: flex;
          flex-direction: column;
        }
        .plaud-gov-mini-doc-hdr { height: 16px; width: 100%; }
        .plaud-gov-mini-doc-body {
          padding: 8px;
          display: flex;
          flex-direction: column;
          gap: 5px;
        }
        .plaud-gov-mini-line {
          height: 4px;
          background: #d4d4d8;
          border-radius: 2px;
        }
        .plaud-gov-brick-content {
          padding: 12px 14px 14px;
          display: flex;
          flex-direction: column;
          gap: 8px;
          flex: 1;
        }
        .plaud-gov-brick-title {
          font-size: 13.5px;
          font-weight: 600;
          color: var(--gov-text);
          line-height: 1.35;
          word-break: break-word;
        }
        .plaud-gov-brick-actions {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          margin-top: auto;
          padding-top: 6px;
        }
        .plaud-gov-toast {
          position: fixed;
          bottom: 20px;
          right: 24px;
          z-index: 10060;
          padding: 10px 15px;
          border-radius: 10px;
          font-size: 12.5px;
          font-weight: 500;
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
          max-width: 420px;
          background-color: var(--gov-bg-secondary);
          color: var(--gov-text);
          border: 1px solid var(--gov-border-strong);
        }
        .plaud-gov-toast-success { border-color: #10b981; }
        .plaud-gov-toast-error { border-color: #ef4444; color: #f87171; }
        .plaud-gov-modal-overlay {
          position: fixed;
          inset: 0;
          z-index: 10040;
          background: rgba(0, 0, 0, 0.68);
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 18px;
        }
        .plaud-gov-pin-box {
          width: min(380px, 94vw);
          background-color: var(--gov-bg-secondary);
          border: 1px solid var(--gov-border-strong);
          border-radius: 12px;
          padding: 20px;
          color: var(--gov-text);
        }
        .plaud-gov-preview-box {
          width: min(1120px, 96vw);
          height: min(86vh, 820px);
          background-color: var(--gov-bg);
          color: var(--gov-text);
          border: 1px solid var(--gov-border-strong);
          border-radius: 12px;
          display: flex;
          flex-direction: column;
          overflow: hidden;
        }
        .plaud-gov-preview-cols {
          flex: 1;
          display: flex;
          min-height: 0;
        }
        .plaud-gov-preview-left {
          flex: 0 0 65%;
          border-right: 1px solid var(--gov-border);
          background-color: var(--gov-bg-tertiary);
          display: flex;
          flex-direction: column;
        }
        .plaud-gov-preview-right {
          flex: 0 0 35%;
          padding: 16px;
          overflow-y: auto;
          background-color: var(--gov-bg);
          color: var(--gov-text);
          display: flex;
          flex-direction: column;
          gap: 12px;
        }
        .plaud-gov-var-chip {
          display: inline-flex;
          align-items: center;
          padding: 4px 8px;
          border-radius: 6px;
          background-color: var(--gov-bg-tertiary);
          border: 1px solid var(--gov-border-strong);
          color: var(--gov-text);
          font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
          font-size: 11.5px;
          cursor: pointer;
        }
        .plaud-gov-var-chip:hover {
          background-color: var(--gov-hover);
        }
        .plaud-gov-pill-dept {
          background-color: rgba(14, 165, 233, 0.14);
          border-color: rgba(14, 165, 233, 0.40);
          color: #38bdf8;
          font-weight: 600;
        }
        .plaud-gov-light .plaud-gov-pill-dept {
          background-color: rgba(2, 132, 199, 0.10);
          border-color: rgba(2, 132, 199, 0.32);
          color: #0369a1;
        }
        .plaud-gov-pill-shared {
          background-color: rgba(245, 158, 11, 0.14);
          border-color: rgba(245, 158, 11, 0.42);
          color: #fbbf24;
          font-weight: 500;
        }
        .plaud-gov-light .plaud-gov-pill-shared {
          background-color: rgba(217, 119, 6, 0.10);
          border-color: rgba(217, 119, 6, 0.32);
          color: #b45309;
        }
        .plaud-gov-textarea {
          width: 100%;
          min-height: 78px;
          resize: vertical;
          background-color: var(--gov-bg-tertiary);
          border: 1px solid var(--gov-border-strong);
          color: var(--gov-text);
          border-radius: 8px;
          padding: 8px 10px;
          font-size: 12.5px;
          font-family: inherit;
          outline: none;
        }
        .plaud-gov-textarea:focus {
          border-color: var(--gov-text-muted);
        }
        .plaud-gov-chk-group {
          display: flex;
          flex-wrap: wrap;
          gap: 10px;
          align-items: center;
          padding: 6px 0;
        }
        .plaud-gov-chk-item {
          display: inline-flex;
          align-items: center;
          gap: 5px;
          font-size: 12px;
          color: var(--gov-text);
          cursor: pointer;
          user-select: none;
        }
        .plaud-gov-matrix-wrap {
          overflow-x: auto;
          margin-top: 6px;
        }
        .plaud-gov-edit-box {
          width: min(560px, 95vw);
          max-height: 88vh;
          overflow-y: auto;
          background-color: var(--gov-bg-secondary);
          border: 1px solid var(--gov-border-strong);
          border-radius: 12px;
          padding: 20px;
          color: var(--gov-text);
          display: flex;
          flex-direction: column;
          gap: 12px;
        }
        .plaud-gov-lang-btn {
          border: 1px solid var(--gov-border-strong);
          background-color: var(--gov-bg-secondary);
          color: var(--gov-text);
          font-size: 11.5px;
          font-weight: 600;
          padding: 5px 9px;
          border-radius: 8px;
          cursor: pointer;
        }
        .plaud-gov-lang-btn:hover {
          background-color: var(--gov-hover);
        }
        .plaud-gov-accordion-btn {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          border: none;
          background: transparent;
          color: var(--gov-text-muted);
          font-size: 12px;
          font-weight: 500;
          padding: 4px 0;
          cursor: pointer;
        }
        .plaud-gov-accordion-btn:hover {
          color: var(--gov-text);
        }
      `;
      document.head.appendChild(style);
    }

    // -----------------------------------------------------------------------
    // Far-Left Rail Button Injection (Directly Below RAG Search) & Panel Offset
    // -----------------------------------------------------------------------
    let panelEl = null;
    let headerEl = null;
    let tabsEl = null;
    let bodyEl = null;
    let toastEl = null;
    let pinModalEl = null;
    let previewModalEl = null;
    let editModalEl = null;

    function getRailOffsetPx() {
      let leftPx = 60;
      const btn =
        document.querySelector('[data-plaud-gov-btn="true"]') ||
        document.querySelector('[data-plaud-rag-search-btn="true"]') ||
        document.querySelector('[data-plaud-queue-btn="true"]');
      if (btn && btn.parentElement) {
        const r = btn.parentElement.getBoundingClientRect();
        if (r && r.right >= 40 && r.right <= 120) {
          leftPx = Math.max(leftPx, Math.round(r.right));
        }
      }
      return leftPx;
    }

    function updatePanelOffset() {
      if (!panelEl) return;
      const leftPx = getRailOffsetPx();
      panelEl.style.top = "0px";
      panelEl.style.left = leftPx + "px";
      panelEl.style.width = Math.max(200, window.innerWidth - leftPx) + "px";
      panelEl.style.height = window.innerHeight + "px";
    }

    function updateRailButtonState() {
      const btn = document.querySelector('[data-plaud-gov-btn="true"]');
      if (!btn) return;
      btn.classList.toggle("active", state.open);
      btn.setAttribute("aria-pressed", state.open ? "true" : "false");
    }

    function closeCompetingPanels() {
      // Close AI Queue or RAG Search if open (matching their native toggle UX)
      const qPanel = document.getElementById("plaud-queue-panel");
      if (qPanel && qPanel.classList.contains("open")) {
        const qBtn = document.querySelector('[data-plaud-queue-btn="true"]');
        if (qBtn) qBtn.click();
        else qPanel.classList.remove("open");
      }
      const rPanel = document.getElementById("plaud-rag-search-panel");
      if (rPanel && rPanel.classList.contains("open")) {
        const rBtn = document.querySelector('[data-plaud-rag-search-btn="true"]');
        if (rBtn) rBtn.click();
        else rPanel.classList.remove("open");
      }
      // Close A2UI Canvas right-side drawer (PDF Preview / Transcript Editor) so Governance Hub gets full width
      try {
        if (typeof window.__plaudCloseCanvasDrawer === "function") {
          window.__plaudCloseCanvasDrawer();
        }
        window.dispatchEvent(new CustomEvent("plaud:close-a2ui-drawer"));
      } catch (_) {}
    }

    function ensureRailButton() {
      const existing = document.querySelector('[data-plaud-gov-btn="true"]');
      if (!state.canAccessHub) {
        if (existing) existing.remove();
        return;
      }
      injectStyles();
      if (existing) {
        updateRailButtonState();
        return;
      }
      // Anchor directly below RAG Search icon (fallback to AI Queue icon)
      const anchor =
        document.querySelector('[data-plaud-rag-search-btn="true"]') ||
        document.querySelector('[data-plaud-queue-btn="true"]');
      if (!anchor) return;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.dataset.plaudGovBtn = "true";
      btn.title = "Admin & HOD Hub";
      btn.setAttribute("aria-label", "Admin & HOD Hub");
      btn.setAttribute("aria-pressed", "false");
      btn.innerHTML = SVG_GOV_ICON;
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        togglePanel();
      });
      anchor.insertAdjacentElement("afterend", btn);
      updateRailButtonState();
    }

    function ensurePanelDom() {
      if (panelEl) return;
      panelEl = document.createElement("div");
      panelEl.id = "plaud-gov-panel";
      panelEl.setAttribute("role", "region");
      panelEl.setAttribute("aria-label", "Admin & HOD Hub");

      headerEl = document.createElement("div");
      headerEl.className = "plaud-gov-header";

      tabsEl = document.createElement("div");
      tabsEl.className = "plaud-gov-tabs";

      bodyEl = document.createElement("div");
      bodyEl.className = "plaud-gov-body";

      panelEl.append(headerEl, tabsEl, bodyEl);
      document.body.appendChild(panelEl);
    }

    function openPanel() {
      closeCompetingPanels();
      ensurePanelDom();
      state.open = true;
      syncAllGovThemes();
      updatePanelOffset();
      panelEl.classList.add("open");
      updateRailButtonState();
      renderPanelHeader();
      renderTabs();
      loadAllData();
    }

    function closePanel() {
      if (!state.open) return;
      state.open = false;
      if (panelEl) panelEl.classList.remove("open");
      updateRailButtonState();
      closeEditModal();
      closePinModal();
      closePreviewModal();
    }

    function togglePanel() {
      if (state.open) closePanel();
      else openPanel();
    }

    function renderToast() {
      if (!state.toast) {
        if (toastEl) {
          toastEl.remove();
          toastEl = null;
        }
        return;
      }
      if (!toastEl) {
        toastEl = document.createElement("div");
        document.body.appendChild(toastEl);
      }
      toastEl.className = "plaud-gov-toast plaud-gov-toast-" + state.toast.type;
      applyThemeClass(toastEl);
      toastEl.textContent = state.toast.msg;
    }

    function renderPanelHeader() {
      if (!headerEl) return;
      headerEl.textContent = "";

      const title = document.createElement("div");
      title.className = "plaud-gov-title";
      const iconWrap = document.createElement("span");
      iconWrap.style.cssText = "display:inline-flex;align-items:center;";
      iconWrap.innerHTML = SVG_GOV_ICON;
      const titleText = document.createElement("span");
      titleText.textContent = tr("hubTitle");
      title.append(iconWrap, titleText);

      const right = document.createElement("div");
      right.style.cssText = "display:flex;align-items:center;gap:10px;flex-wrap:wrap;";

      const identityPill = document.createElement("div");
      identityPill.className = "plaud-gov-role-group";
      identityPill.style.cssText = "padding:4px 10px;gap:8px;font-size:12px;";
      const emailSpan = document.createElement("span");
      emailSpan.style.color = "var(--gov-text-muted)";
      emailSpan.textContent = state.userEmail || "LibreChat";
      const roleTag = document.createElement("span");
      roleTag.className = "plaud-gov-pill";
      roleTag.style.cssText =
        "background:var(--gov-primary-bg);color:var(--gov-primary-fg);border-color:transparent;font-weight:600;";
      roleTag.textContent = String(state.role || "staff").toUpperCase();
      const deptTag = document.createElement("span");
      deptTag.className = "plaud-gov-pill plaud-gov-pill-dept";
      deptTag.textContent = state.userDepartmentId || "GLOBAL";
      identityPill.append(emailSpan, roleTag, deptTag);

      const langBtn = document.createElement("button");
      langBtn.type = "button";
      langBtn.className = "plaud-gov-lang-btn";
      langBtn.dataset.plaudGovLangToggle = "true";
      langBtn.textContent = getUiLang() === "en" ? "EN | bm" : "en | BM";
      langBtn.title = "Switch Language / Tukar Bahasa (EN | BM)";
      langBtn.addEventListener("click", function () {
        setUiLang(getUiLang() === "en" ? "ms" : "en");
      });

      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "plaud-gov-close";
      closeBtn.textContent = "✕";
      closeBtn.title = tr("close");
      closeBtn.addEventListener("click", closePanel);

      right.append(identityPill, langBtn, closeBtn);
      headerEl.append(title, right);
    }

    function renderTabs() {
      if (!tabsEl) return;
      tabsEl.textContent = "";
      const tabs = [
        { id: "admin", label: tr("tabAdmin") },
        { id: "vault", label: tr("tabVault") },
        { id: "redact", label: tr("tabRedact") },
      ];
      tabs.forEach(function (t) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "plaud-gov-tab" + (state.activeTab === t.id ? " active" : "");
        btn.textContent = t.label;
        btn.addEventListener("click", function () {
          state.activeTab = t.id;
          renderTabs();
          renderPanelBody();
        });
        tabsEl.appendChild(btn);
      });
    }

    // -----------------------------------------------------------------------
    // PIN Modal for Admin / HOD Role Switch
    // -----------------------------------------------------------------------
    function openPinModal(targetRole) {
      state.pinModalRole = targetRole;
      state.pinError = "";
      renderPinModal();
    }

    function closePinModal() {
      state.pinModalRole = null;
      state.pinError = "";
      if (pinModalEl) {
        pinModalEl.remove();
        pinModalEl = null;
      }
    }

    function renderPinModal() {
      if (!state.pinModalRole) return;
      if (!pinModalEl) {
        pinModalEl = document.createElement("div");
        pinModalEl.className = "plaud-gov-modal-overlay";
        pinModalEl.addEventListener("click", function (e) {
          if (e.target === pinModalEl) closePinModal();
        });
        document.body.appendChild(pinModalEl);
      }
      applyThemeClass(pinModalEl);
      pinModalEl.textContent = "";
      const box = document.createElement("div");
      box.className = "plaud-gov-pin-box";

      const roleLabel = state.pinModalRole === "admin" ? "Admin" : "HOD";
      const h = document.createElement("h3");
      h.style.cssText = "margin:0 0 6px;font-size:15px;font-weight:600;";
      h.textContent = "Pengesahan PIN — " + roleLabel;

      const hint = document.createElement("div");
      hint.style.cssText = "font-size:11.5px;color:var(--gov-text-muted);margin-bottom:12px;";
      hint.textContent = "PIN Demo: Admin 2026 / HOD 1234";

      const input = document.createElement("input");
      input.type = "password";
      input.className = "plaud-gov-input";
      input.placeholder = "Masukkan PIN " + roleLabel + "...";
      input.style.marginBottom = "8px";

      const errEl = document.createElement("div");
      errEl.style.cssText = "color:#ef4444;font-size:12px;min-height:16px;margin-bottom:10px;";
      errEl.textContent = state.pinError;

      const actions = document.createElement("div");
      actions.style.cssText = "display:flex;justify-content:flex-end;gap:8px;";

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "plaud-gov-btn";
      cancelBtn.textContent = "Batal";
      cancelBtn.addEventListener("click", closePinModal);

      const submitBtn = document.createElement("button");
      submitBtn.type = "button";
      submitBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
      submitBtn.textContent = "Sahkan";

      async function doVerify() {
        const pin = input.value.trim();
        if (!pin) {
          errEl.textContent = "Sila masukkan PIN.";
          return;
        }
        submitBtn.disabled = true;
        try {
          const res = await apiFetch("/api/v1/governance/verify-pin", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ role: state.pinModalRole, pin: pin }),
          });
          if (res.valid) {
            setRole(state.pinModalRole);
            closePinModal();
            showToast("Peranan " + roleLabel + " berjaya diaktifkan.", "success");
            renderPanelHeader();
            renderPanelBody();
          } else {
            errEl.textContent = "PIN tidak sah. Sila cuba lagi.";
            submitBtn.disabled = false;
          }
        } catch (err) {
          errEl.textContent = "Ralat pengesahan: " + err.message;
          submitBtn.disabled = false;
        }
      }

      submitBtn.addEventListener("click", doVerify);
      input.addEventListener("keydown", function (e) {
        if (e.key === "Enter") doVerify();
      });

      actions.append(cancelBtn, submitBtn);
      box.append(h, hint, input, errEl, actions);
      pinModalEl.appendChild(box);
      setTimeout(function () {
        input.focus();
      }, 30);
    }

    function buildLabelEl(text) {
      const lbl = document.createElement("label");
      lbl.textContent = text;
      return lbl;
    }

    function buildTableHeader(cols) {
      const thead = document.createElement("thead");
      const tr = document.createElement("tr");
      cols.forEach(function (c) {
        const th = document.createElement("th");
        if (typeof c === "string") {
          th.textContent = c;
        } else {
          th.textContent = c.text;
          if (c.center) th.style.textAlign = "center";
        }
        tr.appendChild(th);
      });
      thead.appendChild(tr);
      return thead;
    }

    function countBulkEmailTokens(raw) {
      const parts = String(raw || "").split(/[,;\r\n]+/);
      const seen = {};
      let cnt = 0;
      parts.forEach(function (p) {
        const c = p.trim().toLowerCase();
        if (c && !seen[c]) {
          seen[c] = true;
          cnt++;
        }
      });
      return cnt;
    }

    function canManageTemplateCard(tpl) {
      if (!tpl) return false;
      const isDefaultBuiltIn = tpl.id === "default";
      const isKrisa =
        String(tpl.engine_type || "").toLowerCase() === "krisa_mcp" ||
        String(tpl.id || "").indexOf("krisa_") === 0;
      if (isDefaultBuiltIn || isKrisa || Boolean(tpl.is_builtin)) return false;
      if (state.role === "admin") return true;
      if (state.role === "hod") {
        const tplDept = String(tpl.department_code || "GLOBAL").toUpperCase();
        const myDept = String(state.userDepartmentId || "GLOBAL").toUpperCase();
        return Boolean(myDept && myDept !== "GLOBAL" && tplDept === myDept);
      }
      return false;
    }

    // -----------------------------------------------------------------------
    // Panel Body Router
    // -----------------------------------------------------------------------
    function renderPanelBody() {
      if (!bodyEl) return;
      bodyEl.textContent = "";
      const wrap = document.createElement("div");
      wrap.className = "plaud-gov-container";
      bodyEl.appendChild(wrap);

      if (state.loading && !state.config) {
        const p = document.createElement("div");
        p.style.cssText = "padding:32px;text-align:center;color:var(--gov-text-muted);font-size:13px;";
        p.textContent = tr("loading");
        wrap.appendChild(p);
        return;
      }
      if (state.activeTab === "admin") {
        renderAdminTab(wrap);
      } else if (state.activeTab === "redact") {
        renderRedactTab(wrap);
      } else {
        renderVaultTab(wrap);
      }
    }

    // -----------------------------------------------------------------------
    // Tab 3 — Sprint 3: Auto-Redact PDF (0 VRAM PyMuPDF) & Rules Management
    // -----------------------------------------------------------------------
    function renderRedactTab(container) {
      const lang = getUiLang();
      const canManageRules =
        state.role === "admin" ||
        (state.role === "hod" && String(state.userDepartmentId || "").toUpperCase() === "QA");
      const canUseTool =
        state.role === "admin" ||
        (Array.isArray(state.enabledUseCases) && state.enabledUseCases.indexOf("auto_redact_pdf") !== -1);

      // 1. Quick Auto-Redact PDF Tool Card
      const toolCard = document.createElement("div");
      toolCard.className = "plaud-gov-card";
      const toolTitle = document.createElement("h3");
      toolTitle.textContent = tr("redactToolTitle");
      toolCard.appendChild(toolTitle);

      if (!canUseTool) {
        const disBanner = document.createElement("div");
        disBanner.className = "plaud-gov-banner";
        disBanner.textContent = tr("redactDisabledNote");
        toolCard.appendChild(disBanner);
      } else {
        const pickRow = document.createElement("div");
        pickRow.style.cssText = "display:flex;align-items:center;gap:10px;flex-wrap:wrap;";

        const fileInp = document.createElement("input");
        fileInp.type = "file";
        fileInp.accept = ".pdf,application/pdf";
        fileInp.style.display = "none";
        fileInp.addEventListener("change", function () {
          if (fileInp.files && fileInp.files[0]) {
            state.redactFile = fileInp.files[0];
            state.redactResult = null;
            state.redactPreviewOpen = false;
            renderPanelBody();
          }
        });

        const dropBtn = document.createElement("div");
        dropBtn.className = "plaud-gov-dropzone";
        dropBtn.style.cssText = "flex:1 1 280px;padding:10px 14px;text-align:left;";
        dropBtn.textContent = state.redactFile
          ? tr("dropSelected") + state.redactFile.name + " (" + formatBytes(state.redactFile.size) + ")"
          : tr("redactDropIdle");
        dropBtn.addEventListener("click", function () {
          fileInp.click();
        });

        const runBtn = document.createElement("button");
        runBtn.type = "button";
        runBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
        runBtn.style.height = "38px";
        runBtn.dataset.plaudRedactRun = "true";
        runBtn.textContent = state.redactBusy ? tr("redactRunning") : tr("redactBtn");
        runBtn.disabled = state.redactBusy || !state.redactFile;
        runBtn.addEventListener("click", async function () {
          if (!state.redactFile) return;
          state.redactBusy = true;
          renderPanelBody();
          try {
            const fd = new FormData();
            fd.append("file", state.redactFile);
            const res = await apiFetch("/api/v1/tools/redact-pdf", {
              method: "POST",
              body: fd,
            });
            state.redactResult = res;
            state.redactPreviewOpen = true;
            showToast(tr("redactTotalLabel") + ": " + (res.total_redactions || 0), "success");
          } catch (err) {
            showToast(err.message, "error");
          } finally {
            state.redactBusy = false;
            renderPanelBody();
          }
        });

        pickRow.append(dropBtn, fileInp, runBtn);
        toolCard.appendChild(pickRow);

        if (state.redactResult) {
          const res = state.redactResult;
          const resBox = document.createElement("div");
          resBox.style.cssText =
            "margin-top:14px;padding:12px 14px;border:1px solid var(--gov-border-strong);border-radius:10px;background:var(--gov-bg);display:flex;flex-direction:column;gap:10px;";

          const badgeRow = document.createElement("div");
          badgeRow.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;align-items:center;";

          const totalPill = document.createElement("span");
          totalPill.className = "plaud-gov-pill plaud-gov-pill-dept";
          totalPill.textContent = tr("redactTotalLabel") + ": " + String(res.total_redactions || 0);
          badgeRow.appendChild(totalPill);

          if (res.verified_text_scrubbed) {
            const verPill = document.createElement("span");
            verPill.className = "plaud-gov-pill plaud-gov-pill-default";
            verPill.textContent = tr("redactVerifiedBadge");
            badgeRow.appendChild(verPill);
          }

          const counts = res.counts_by_rule || {};
          Object.keys(counts).forEach(function (k) {
            const cPill = document.createElement("span");
            cPill.className = "plaud-gov-pill plaud-gov-pill-shared";
            cPill.textContent = k + ": " + String(counts[k]);
            badgeRow.appendChild(cPill);
          });

          const fileRow = document.createElement("div");
          fileRow.setAttribute("data-no-filecard", "true");
          fileRow.style.cssText =
            "display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:10px 12px;border:1px solid var(--gov-border);border-radius:10px;background:var(--gov-bg-secondary);";

          const fileMeta = document.createElement("div");
          fileMeta.style.cssText = "display:flex;align-items:center;gap:8px;min-width:0;flex:1;";

          const pdfBadge = document.createElement("span");
          pdfBadge.className = "plaud-gov-pill plaud-gov-pill-default";
          pdfBadge.textContent = "PDF";

          const fileNameEl = document.createElement("span");
          fileNameEl.style.cssText =
            "font-size:13px;font-weight:600;color:var(--gov-text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;";
          fileNameEl.textContent = res.filename || "redacted.pdf";
          fileNameEl.title = res.filename || "redacted.pdf";

          fileMeta.append(pdfBadge, fileNameEl);

          const actRow = document.createElement("div");
          actRow.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center;flex-shrink:0;";

          const prevToggle = document.createElement("button");
          prevToggle.type = "button";
          prevToggle.className = "plaud-gov-btn plaud-gov-btn-sm";
          prevToggle.textContent = "👁 " + tr("preview");
          prevToggle.addEventListener("click", function () {
            openRedactPreviewModal(res);
          });

          const dlLink = document.createElement("a");
          dlLink.className = "plaud-gov-btn plaud-gov-btn-sm plaud-gov-btn-primary";
          dlLink.setAttribute("data-no-filecard", "true");
          dlLink.style.textDecoration = "none";
          dlLink.href = res.pdf_download_url || "#";
          dlLink.target = "_blank";
          dlLink.rel = "noopener noreferrer";
          dlLink.textContent = "⬇ " + tr("download");

          actRow.append(prevToggle, dlLink);
          fileRow.append(fileMeta, actRow);
          resBox.append(badgeRow, fileRow);

          toolCard.appendChild(resBox);
        }
      }
      container.appendChild(toolCard);

      // 2. Redaction Rules Management Card (Admin & HOD QA editable; read-only for others)
      const rulesCard = document.createElement("div");
      rulesCard.className = "plaud-gov-card";
      const rulesTitle = document.createElement("h3");
      rulesTitle.textContent = tr("redactRulesTitle");
      rulesCard.appendChild(rulesTitle);

      if (!canManageRules) {
        const roBanner = document.createElement("div");
        roBanner.className = "plaud-gov-banner";
        roBanner.textContent = tr("redactReadOnly");
        rulesCard.appendChild(roBanner);
      }

      const rr = state.redactionRules || { builtin: {}, custom_rules: [] };
      const builtinWrap = document.createElement("div");
      builtinWrap.className = "plaud-gov-chk-group";
      builtinWrap.style.cssText = "display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:8px;margin-bottom:14px;";
      BUILTIN_REDACT_RULES.forEach(function (item) {
        const lbl = document.createElement("label");
        lbl.className = "plaud-gov-chk-item";
        const chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = Boolean(rr.builtin && rr.builtin[item.key]);
        chk.disabled = !canManageRules;
        chk.addEventListener("change", function () {
          if (!rr.builtin) rr.builtin = {};
          rr.builtin[item.key] = chk.checked;
        });
        lbl.append(chk, document.createTextNode(lang === "en" ? item.en : item.ms));
        builtinWrap.appendChild(lbl);
      });
      rulesCard.appendChild(builtinWrap);

      if (canManageRules) {
        const addGrid = document.createElement("div");
        addGrid.style.cssText =
          "display:grid;grid-template-columns:1fr 1.4fr auto auto;gap:8px;align-items:end;margin-bottom:12px;";

        const lblField = document.createElement("div");
        lblField.className = "plaud-gov-field";
        lblField.appendChild(buildLabelEl(tr("redactCustomLabel")));
        const lblInp = document.createElement("input");
        lblInp.type = "text";
        lblInp.className = "plaud-gov-input";
        lblInp.placeholder = "Kod Projek Rahsia";
        lblInp.value = state.redactCustomLabel;
        lblInp.addEventListener("input", function () {
          state.redactCustomLabel = lblInp.value;
        });
        lblField.appendChild(lblInp);

        const patField = document.createElement("div");
        patField.className = "plaud-gov-field";
        patField.appendChild(buildLabelEl(tr("redactCustomPattern")));
        const patInp = document.createElement("input");
        patInp.type = "text";
        patInp.className = "plaud-gov-input";
        patInp.placeholder = "PROJEK-RAHSIA-99";
        patInp.value = state.redactCustomPattern;
        patInp.addEventListener("input", function () {
          state.redactCustomPattern = patInp.value;
        });
        patField.appendChild(patInp);

        const rxLbl = document.createElement("label");
        rxLbl.className = "plaud-gov-chk-item";
        rxLbl.style.height = "36px";
        const rxChk = document.createElement("input");
        rxChk.type = "checkbox";
        rxChk.checked = Boolean(state.redactCustomRegex);
        rxChk.addEventListener("change", function () {
          state.redactCustomRegex = rxChk.checked;
        });
        rxLbl.append(rxChk, document.createTextNode(tr("redactIsRegex")));

        const addRuleBtn = document.createElement("button");
        addRuleBtn.type = "button";
        addRuleBtn.className = "plaud-gov-btn";
        addRuleBtn.style.height = "36px";
        addRuleBtn.textContent = tr("redactAddRule");
        addRuleBtn.addEventListener("click", function () {
          if (!state.redactCustomLabel.trim() || !state.redactCustomPattern.trim()) return;
          if (!Array.isArray(rr.custom_rules)) rr.custom_rules = [];
          rr.custom_rules.push({
            id: "cr_" + Math.random().toString(16).slice(2, 10),
            label: state.redactCustomLabel.trim(),
            pattern: state.redactCustomPattern.trim(),
            is_regex: Boolean(state.redactCustomRegex),
            enabled: true,
            created_by: state.userEmail || state.role,
          });
          state.redactCustomLabel = "";
          state.redactCustomPattern = "";
          state.redactCustomRegex = false;
          renderPanelBody();
        });

        addGrid.append(lblField, patField, rxLbl, addRuleBtn);
        rulesCard.appendChild(addGrid);
      }

      const customList = Array.isArray(rr.custom_rules) ? rr.custom_rules : [];
      if (!customList.length) {
        const empty = document.createElement("div");
        empty.style.cssText = "font-size:12px;color:var(--gov-text-muted);margin-bottom:10px;";
        empty.textContent = tr("redactNoCustom");
        rulesCard.appendChild(empty);
      } else {
        const crTbl = document.createElement("table");
        crTbl.className = "plaud-gov-table";
        const crCols = [tr("redactCustomLabel"), tr("redactCustomPattern"), tr("redactIsRegex")];
        if (canManageRules) crCols.push(tr("colAction"));
        crTbl.appendChild(buildTableHeader(crCols));
        const crBody = document.createElement("tbody");
        customList.forEach(function (cr, idx) {
          const row = document.createElement("tr");
          const td1 = document.createElement("td");
          td1.style.fontWeight = "500";
          td1.textContent = cr.label || "";
          const td2 = document.createElement("td");
          td2.style.fontFamily = "ui-monospace, SFMono-Regular, Menlo, monospace";
          td2.textContent = cr.pattern || "";
          const td3 = document.createElement("td");
          td3.textContent = cr.is_regex ? "Regex" : "Text";
          row.append(td1, td2, td3);
          if (canManageRules) {
            const td4 = document.createElement("td");
            const rm = document.createElement("button");
            rm.type = "button";
            rm.className = "plaud-gov-btn plaud-gov-btn-sm plaud-gov-btn-danger";
            rm.textContent = tr("remove");
            rm.addEventListener("click", function () {
              rr.custom_rules.splice(idx, 1);
              renderPanelBody();
            });
            td4.appendChild(rm);
            row.appendChild(td4);
          }
          crBody.appendChild(row);
        });
        crTbl.appendChild(crBody);
        rulesCard.appendChild(crTbl);
      }

      if (canManageRules) {
        const saveRow = document.createElement("div");
        saveRow.style.cssText = "display:flex;justify-content:flex-end;margin-top:12px;";
        const saveRulesBtn = document.createElement("button");
        saveRulesBtn.type = "button";
        saveRulesBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
        saveRulesBtn.textContent = state.redactSavingRules ? tr("saving") : tr("redactSaveRules");
        saveRulesBtn.disabled = state.redactSavingRules;
        saveRulesBtn.addEventListener("click", async function () {
          state.redactSavingRules = true;
          renderPanelBody();
          try {
            const res = await apiFetch("/api/v1/redaction/rules", {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                builtin: rr.builtin,
                custom_rules: rr.custom_rules,
              }),
            });
            if (res.rules) state.redactionRules = res.rules;
            showToast(tr("redactSavedOk"), "success");
          } catch (err) {
            showToast(err.message, "error");
          } finally {
            state.redactSavingRules = false;
            renderPanelBody();
          }
        });
        saveRow.appendChild(saveRulesBtn);
        rulesCard.appendChild(saveRow);
      }

      container.appendChild(rulesCard);
    }

    // -----------------------------------------------------------------------
    // Tab 1 — Admin: AI Config, Permissions, Use-Case Matrix & Enrolment
    // -----------------------------------------------------------------------
    function renderAdminTab(container) {
      const canEdit = hasPermission("can_edit_ai_config") && state.role === "admin";
      const lang = getUiLang();
      const aiCfg = Object.assign(
        {
          default_language: "ms",
          pdf_engine: "word_com_hybrid",
          default_model: "qwen3:4b-instruct-2507-q4_K_M",
          default_template_id: "",
          strict_malaysian_malay: true,
        },
        (state.config && state.config.ai_config) || {}
      );
      const perms = JSON.parse(
        JSON.stringify((state.config && state.config.permissions) || {})
      );

      if (!canEdit) {
        const banner = document.createElement("div");
        banner.className = "plaud-gov-banner";
        banner.textContent = tr("readOnlyBanner");
        container.appendChild(banner);
      }

      const cfgCard = document.createElement("div");
      cfgCard.className = "plaud-gov-card";
      const cfgTitle = document.createElement("h3");
      cfgTitle.textContent = tr("aiCfgTitle");
      cfgCard.appendChild(cfgTitle);

      const grid = document.createElement("div");
      grid.className = "plaud-gov-grid-2";

      const langField = document.createElement("div");
      langField.className = "plaud-gov-field";
      langField.appendChild(buildLabelEl(tr("defaultLang")));
      const langSel = document.createElement("select");
      langSel.className = "plaud-gov-select";
      langSel.disabled = !canEdit;
      [
        { v: "ms", t: "Bahasa Melayu (BM)" },
        { v: "en", t: "English (EN)" },
      ].forEach(function (o) {
        const opt = document.createElement("option");
        opt.value = o.v;
        opt.textContent = o.t;
        if (aiCfg.default_language === o.v) opt.selected = true;
        langSel.appendChild(opt);
      });
      langField.appendChild(langSel);

      const pdfField = document.createElement("div");
      pdfField.className = "plaud-gov-field";
      pdfField.appendChild(buildLabelEl(tr("pdfEngine")));
      const pdfSel = document.createElement("select");
      pdfSel.className = "plaud-gov-select";
      pdfSel.disabled = !canEdit;
      [
        { v: "word_com_hybrid", t: "MS Word COM Hybrid" },
        { v: "reportlab_only", t: "ReportLab Only" },
      ].forEach(function (o) {
        const opt = document.createElement("option");
        opt.value = o.v;
        opt.textContent = o.t;
        if (aiCfg.pdf_engine === o.v) opt.selected = true;
        pdfSel.appendChild(opt);
      });
      pdfField.appendChild(pdfSel);

      const modelField = document.createElement("div");
      modelField.className = "plaud-gov-field";
      modelField.appendChild(buildLabelEl(tr("defaultModel")));
      const modelInp = document.createElement("input");
      modelInp.type = "text";
      modelInp.className = "plaud-gov-input";
      modelInp.value = aiCfg.default_model || "";
      modelInp.disabled = !canEdit;
      modelField.appendChild(modelInp);

      const tplField = document.createElement("div");
      tplField.className = "plaud-gov-field";
      tplField.appendChild(buildLabelEl(tr("defaultTemplate")));
      const tplSel = document.createElement("select");
      tplSel.className = "plaud-gov-select";
      tplSel.disabled = !canEdit;
      const builtInOpt = document.createElement("option");
      builtInOpt.value = "";
      builtInOpt.textContent = tr("builtInFormat");
      if (!aiCfg.default_template_id) builtInOpt.selected = true;
      tplSel.appendChild(builtInOpt);
      state.templates.forEach(function (t) {
        if (t.id === "default" || String(t.engine_type || "").toLowerCase() === "krisa_mcp") return;
        const opt = document.createElement("option");
        opt.value = t.id;
        opt.textContent = t.name + " (" + (t.category || "Minit Mesyuarat") + ")";
        if (aiCfg.default_template_id === t.id) opt.selected = true;
        tplSel.appendChild(opt);
      });
      tplField.appendChild(tplSel);

      grid.append(langField, pdfField, modelField, tplField);
      cfgCard.appendChild(grid);

      const dbpWrap = document.createElement("label");
      dbpWrap.style.cssText =
        "display:inline-flex;align-items:center;gap:8px;margin-top:14px;font-size:13px;cursor:pointer;";
      const dbpChk = document.createElement("input");
      dbpChk.type = "checkbox";
      dbpChk.checked = Boolean(aiCfg.strict_malaysian_malay);
      dbpChk.disabled = !canEdit;
      dbpWrap.append(dbpChk, document.createTextNode(tr("strictMalay")));
      cfgCard.appendChild(dbpWrap);
      container.appendChild(cfgCard);

      const permCard = document.createElement("div");
      permCard.className = "plaud-gov-card";
      const permTitle = document.createElement("h3");
      permTitle.textContent = tr("permMatrixTitle");
      permCard.appendChild(permTitle);

      const tbl = document.createElement("table");
      tbl.className = "plaud-gov-table";
      tbl.appendChild(
        buildTableHeader([
          tr("capability"),
          { text: "HOD", center: true },
          { text: "Staff", center: true },
        ])
      );
      const tbody = document.createElement("tbody");

      const permCheckboxes = { hod: {}, staff: {} };
      CAPABILITIES.forEach(function (cap) {
        const trEl = document.createElement("tr");
        const tdLabel = document.createElement("td");
        tdLabel.textContent = lang === "en" ? cap.en : cap.ms;

        const tdHod = document.createElement("td");
        tdHod.style.textAlign = "center";
        const chkHod = document.createElement("input");
        chkHod.type = "checkbox";
        chkHod.checked = Boolean(perms.hod && perms.hod[cap.key]);
        chkHod.disabled = !canEdit;
        permCheckboxes.hod[cap.key] = chkHod;
        tdHod.appendChild(chkHod);

        const tdStaff = document.createElement("td");
        tdStaff.style.textAlign = "center";
        const chkStaff = document.createElement("input");
        chkStaff.type = "checkbox";
        chkStaff.checked = Boolean(perms.staff && perms.staff[cap.key]);
        chkStaff.disabled = !canEdit;
        permCheckboxes.staff[cap.key] = chkStaff;
        tdStaff.appendChild(chkStaff);

        trEl.append(tdLabel, tdHod, tdStaff);
        tbody.appendChild(trEl);
      });
      tbl.appendChild(tbody);
      permCard.appendChild(tbl);

      const saveRow = document.createElement("div");
      saveRow.style.cssText = "display:flex;justify-content:flex-end;margin-top:14px;";
      const saveBtn = document.createElement("button");
      saveBtn.type = "button";
      saveBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
      saveBtn.textContent = state.savingConfig ? tr("saving") : tr("saveSettings");
      saveBtn.disabled = !canEdit || state.savingConfig;
      saveBtn.addEventListener("click", async function () {
        state.savingConfig = true;
        saveBtn.disabled = true;
        saveBtn.textContent = tr("saving");
        const nextPermissions = { hod: {}, staff: {} };
        CAPABILITIES.forEach(function (c) {
          nextPermissions.hod[c.key] = permCheckboxes.hod[c.key].checked;
          nextPermissions.staff[c.key] = permCheckboxes.staff[c.key].checked;
        });
        try {
          const res = await apiFetch("/api/v1/governance/config", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              ai_config: {
                default_language: langSel.value,
                pdf_engine: pdfSel.value,
                default_model: modelInp.value.trim(),
                default_template_id: tplSel.value,
                strict_malaysian_malay: dbpChk.checked,
              },
              permissions: nextPermissions,
            }),
          });
          state.config = { ai_config: res.ai_config, permissions: res.permissions };
          state.audit = Array.isArray(res.recent_audit) ? res.recent_audit : state.audit;
          notifyTemplatesUpdated();
          showToast(tr("savedSettings"), "success");
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          state.savingConfig = false;
          renderPanelBody();
        }
      });
      saveRow.appendChild(saveBtn);
      permCard.appendChild(saveRow);
      container.appendChild(permCard);

      // Department Use-Case Matrix Card (Admin-only)
      if (canEdit) {
        const ucCard = document.createElement("div");
        ucCard.className = "plaud-gov-card";
        const ucHdr = document.createElement("div");
        ucHdr.style.cssText =
          "display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px;";
        const ucTitle = document.createElement("h3");
        ucTitle.style.margin = "0";
        ucTitle.textContent = tr("useCaseMatrixTitle");
        const ucDirtySpan = document.createElement("span");
        ucDirtySpan.style.cssText = "font-size:11.5px;color:#f59e0b;font-weight:500;";
        ucDirtySpan.textContent = state.useCaseMatrixDirty ? tr("unsavedChanges") : "";
        ucHdr.append(ucTitle, ucDirtySpan);
        ucCard.appendChild(ucHdr);

        if (!state.useCaseMatrixDraft) {
          state.useCaseMatrixDraft = JSON.parse(JSON.stringify(state.departmentUseCases || {}));
        }

        const deptCols = state.departments.map(function (d) {
          return d.code;
        });
        const matrixWrap = document.createElement("div");
        matrixWrap.className = "plaud-gov-matrix-wrap";
        const ucTbl = document.createElement("table");
        ucTbl.className = "plaud-gov-table";
        ucTbl.appendChild(
          buildTableHeader(
            [tr("useCaseCol")].concat(
              deptCols.map(function (dc) {
                return { text: dc, center: true };
              })
            )
          )
        );
        const ucBody = document.createElement("tbody");

        const ucSaveBtn = document.createElement("button");
        ucSaveBtn.type = "button";
        ucSaveBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
        ucSaveBtn.textContent = state.savingUseCases ? tr("saving") : tr("saveUseCases");
        ucSaveBtn.disabled = !state.useCaseMatrixDirty || state.savingUseCases;

        USE_CASES.forEach(function (uc) {
          const row = document.createElement("tr");
          const tdName = document.createElement("td");
          tdName.style.fontWeight = "500";
          tdName.textContent = lang === "en" ? uc.en : uc.ms;
          row.appendChild(tdName);

          deptCols.forEach(function (dc) {
            const td = document.createElement("td");
            td.style.textAlign = "center";
            const chk = document.createElement("input");
            chk.type = "checkbox";
            chk.checked = Boolean(
              state.useCaseMatrixDraft[dc] && state.useCaseMatrixDraft[dc][uc.key]
            );
            chk.addEventListener("change", function () {
              if (!state.useCaseMatrixDraft[dc]) state.useCaseMatrixDraft[dc] = {};
              state.useCaseMatrixDraft[dc][uc.key] = chk.checked;
              state.useCaseMatrixDirty = true;
              ucDirtySpan.textContent = tr("unsavedChanges");
              ucSaveBtn.disabled = state.savingUseCases;
            });
            td.appendChild(chk);
            row.appendChild(td);
          });
          ucBody.appendChild(row);
        });
        ucTbl.appendChild(ucBody);
        matrixWrap.appendChild(ucTbl);
        ucCard.appendChild(matrixWrap);

        const ucFoot = document.createElement("div");
        ucFoot.style.cssText = "display:flex;justify-content:flex-end;margin-top:12px;";
        ucSaveBtn.addEventListener("click", async function () {
          state.savingUseCases = true;
          ucSaveBtn.disabled = true;
          ucSaveBtn.textContent = tr("saving");
          try {
            const res = await apiFetch("/api/v1/governance/config", {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                department_use_cases: state.useCaseMatrixDraft,
              }),
            });
            state.departmentUseCases = res.department_use_cases || state.useCaseMatrixDraft;
            state.useCaseMatrixDraft = JSON.parse(JSON.stringify(state.departmentUseCases));
            state.useCaseMatrixDirty = false;
            state.audit = Array.isArray(res.recent_audit) ? res.recent_audit : state.audit;
            showToast(tr("savedUseCases"), "success");
          } catch (err) {
            showToast(err.message, "error");
          } finally {
            state.savingUseCases = false;
            renderPanelBody();
          }
        });
        ucFoot.appendChild(ucSaveBtn);
        ucCard.appendChild(ucFoot);
        container.appendChild(ucCard);
      }

      // Email Enrolment Registry Card (Admin-only management)
      const enrolCard = document.createElement("div");
      enrolCard.className = "plaud-gov-card";
      const enrolTitle = document.createElement("h3");
      enrolTitle.textContent = tr("enrolTitle");
      enrolCard.appendChild(enrolTitle);

      if (canEdit) {
        const addRow = document.createElement("div");
        addRow.style.cssText =
          "display:grid;grid-template-columns:1.3fr 110px 135px 1fr auto;gap:8px;margin-bottom:10px;align-items:end;";

        const emField = document.createElement("div");
        emField.className = "plaud-gov-field";
        emField.appendChild(buildLabelEl(tr("emailLabel")));
        const emInp = document.createElement("input");
        emInp.type = "email";
        emInp.className = "plaud-gov-input";
        emInp.placeholder = "hod.qa@2enapps.com";
        emInp.value = state.enrolEmail;
        emInp.addEventListener("input", function () {
          state.enrolEmail = emInp.value;
        });
        emField.appendChild(emInp);

        const rlField = document.createElement("div");
        rlField.className = "plaud-gov-field";
        rlField.appendChild(buildLabelEl(tr("roleLabel")));
        const rlSel = document.createElement("select");
        rlSel.className = "plaud-gov-select";
        [
          { v: "staff", t: "Staff" },
          { v: "hod", t: "HOD" },
          { v: "admin", t: "Admin" },
        ].forEach(function (o) {
          const opt = document.createElement("option");
          opt.value = o.v;
          opt.textContent = o.t;
          if (state.enrolRole === o.v) opt.selected = true;
          rlSel.appendChild(opt);
        });
        rlSel.addEventListener("change", function () {
          state.enrolRole = rlSel.value;
        });
        rlField.appendChild(rlSel);

        const dpField = document.createElement("div");
        dpField.className = "plaud-gov-field";
        dpField.appendChild(buildLabelEl(tr("deptLabel")));
        const dpSel = document.createElement("select");
        dpSel.className = "plaud-gov-select";
        state.departments.forEach(function (d) {
          const opt = document.createElement("option");
          opt.value = d.code;
          opt.textContent = d.code;
          if (state.enrolDept === d.code) opt.selected = true;
          dpSel.appendChild(opt);
        });
        dpSel.addEventListener("change", function () {
          state.enrolDept = dpSel.value;
        });
        dpField.appendChild(dpSel);

        const lbField = document.createElement("div");
        lbField.className = "plaud-gov-field";
        lbField.appendChild(buildLabelEl(tr("labelField")));
        const lbInp = document.createElement("input");
        lbInp.type = "text";
        lbInp.className = "plaud-gov-input";
        lbInp.placeholder = "QA Lead";
        lbInp.value = state.enrolLabel;
        lbInp.addEventListener("input", function () {
          state.enrolLabel = lbInp.value;
        });
        lbField.appendChild(lbInp);

        const addBtn = document.createElement("button");
        addBtn.type = "button";
        addBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
        addBtn.style.height = "36px";
        addBtn.textContent = state.enrolBusy ? tr("saving") : tr("enrolBtn");
        addBtn.disabled = state.enrolBusy;
        addBtn.addEventListener("click", async function () {
          if (!state.enrolEmail.trim()) {
            showToast("Sila masukkan alamat e-mel.", "error");
            return;
          }
          state.enrolBusy = true;
          renderPanelBody();
          try {
            const res = await apiFetch("/api/v1/governance/enrolments", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                email: state.enrolEmail.trim(),
                role: state.enrolRole,
                department_id: state.enrolDept,
                label: state.enrolLabel.trim(),
              }),
            });
            state.emailEnrolments = res.email_enrolments || [];
            state.enrolEmail = "";
            state.enrolLabel = "";
            showToast(tr("savedSettings"), "success");
          } catch (err) {
            showToast(err.message, "error");
          } finally {
            state.enrolBusy = false;
            renderPanelBody();
          }
        });

        addRow.append(emField, rlField, dpField, lbField, addBtn);
        enrolCard.appendChild(addRow);

        // Collapsible Bulk Paste Emails Box
        const bulkWrap = document.createElement("div");
        bulkWrap.style.cssText =
          "margin-bottom:14px;padding:10px 12px;border:1px solid var(--gov-border);border-radius:10px;background:var(--gov-bg);";
        const bulkToggleBtn = document.createElement("button");
        bulkToggleBtn.type = "button";
        bulkToggleBtn.className = "plaud-gov-accordion-btn";
        bulkToggleBtn.textContent = (state.bulkOpen ? "▼ " : "▶ ") + tr("bulkToggle");
        bulkToggleBtn.addEventListener("click", function () {
          state.bulkOpen = !state.bulkOpen;
          renderPanelBody();
        });
        bulkWrap.appendChild(bulkToggleBtn);

        if (state.bulkOpen) {
          const bulkInner = document.createElement("div");
          bulkInner.style.cssText = "margin-top:10px;display:flex;flex-direction:column;gap:8px;";

          const bulkTa = document.createElement("textarea");
          bulkTa.className = "plaud-gov-textarea";
          bulkTa.placeholder = tr("bulkPlaceholder");
          bulkTa.value = state.bulkEmailsRaw;

          const bulkCountEl = document.createElement("div");
          bulkCountEl.style.cssText = "font-size:11.5px;color:var(--gov-text-muted);";
          bulkCountEl.textContent =
            countBulkEmailTokens(state.bulkEmailsRaw) + " " + tr("bulkPreviewCount");

          bulkTa.addEventListener("input", function () {
            state.bulkEmailsRaw = bulkTa.value;
            bulkCountEl.textContent =
              countBulkEmailTokens(state.bulkEmailsRaw) + " " + tr("bulkPreviewCount");
          });

          const bulkControls = document.createElement("div");
          bulkControls.style.cssText =
            "display:flex;align-items:center;gap:8px;flex-wrap:wrap;justify-content:space-between;";

          const leftCtrl = document.createElement("div");
          leftCtrl.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;";

          const bRoleSel = document.createElement("select");
          bRoleSel.className = "plaud-gov-select";
          bRoleSel.style.width = "120px";
          [
            { v: "staff", t: "Staff" },
            { v: "hod", t: "HOD" },
            { v: "admin", t: "Admin" },
          ].forEach(function (o) {
            const opt = document.createElement("option");
            opt.value = o.v;
            opt.textContent = o.t;
            if (state.bulkRole === o.v) opt.selected = true;
            bRoleSel.appendChild(opt);
          });
          bRoleSel.addEventListener("change", function () {
            state.bulkRole = bRoleSel.value;
          });

          const bDeptSel = document.createElement("select");
          bDeptSel.className = "plaud-gov-select";
          bDeptSel.style.width = "140px";
          state.departments.forEach(function (d) {
            const opt = document.createElement("option");
            opt.value = d.code;
            opt.textContent = d.code;
            if (state.bulkDept === d.code) opt.selected = true;
            bDeptSel.appendChild(opt);
          });
          bDeptSel.addEventListener("change", function () {
            state.bulkDept = bDeptSel.value;
          });

          leftCtrl.append(bRoleSel, bDeptSel, bulkCountEl);

          const bulkBtn = document.createElement("button");
          bulkBtn.type = "button";
          bulkBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
          bulkBtn.textContent = state.bulkBusy ? tr("bulkProcessing") : tr("bulkSubmit");
          bulkBtn.disabled = state.bulkBusy;
          bulkBtn.addEventListener("click", async function () {
            if (!state.bulkEmailsRaw.trim()) return;
            state.bulkBusy = true;
            renderPanelBody();
            try {
              const res = await apiFetch("/api/v1/governance/enrolments/bulk", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  emails_raw: state.bulkEmailsRaw,
                  role: state.bulkRole,
                  department_id: state.bulkDept,
                }),
              });
              state.bulkResult = {
                added: Array.isArray(res.added) ? res.added : [],
                updated: Array.isArray(res.updated) ? res.updated : [],
                invalid: Array.isArray(res.invalid) ? res.invalid : [],
              };
              if (Array.isArray(res.email_enrolments)) {
                state.emailEnrolments = res.email_enrolments;
              }
              state.bulkEmailsRaw = "";
              showToast(
                tr("bulkSummaryAdded") +
                  ": " +
                  state.bulkResult.added.length +
                  " | " +
                  tr("bulkSummaryUpdated") +
                  ": " +
                  state.bulkResult.updated.length +
                  " | " +
                  tr("bulkSummaryInvalid") +
                  ": " +
                  state.bulkResult.invalid.length,
                "success"
              );
            } catch (err) {
              showToast(err.message, "error");
            } finally {
              state.bulkBusy = false;
              renderPanelBody();
            }
          });

          bulkControls.append(leftCtrl, bulkBtn);
          bulkInner.append(bulkTa, bulkControls);

          if (state.bulkResult) {
            const summary = document.createElement("div");
            summary.className = "plaud-gov-banner";
            summary.style.marginBottom = "0";
            summary.textContent =
              tr("bulkSummaryAdded") +
              ": " +
              state.bulkResult.added.length +
              " · " +
              tr("bulkSummaryUpdated") +
              ": " +
              state.bulkResult.updated.length +
              " · " +
              tr("bulkSummaryInvalid") +
              ": " +
              state.bulkResult.invalid.length +
              (state.bulkResult.invalid.length
                ? " (" + state.bulkResult.invalid.join(", ") + ")"
                : "");
            bulkInner.appendChild(summary);
          }

          bulkWrap.appendChild(bulkInner);
        }
        enrolCard.appendChild(bulkWrap);
      }

      const enrolTbl = document.createElement("table");
      enrolTbl.className = "plaud-gov-table";
      const enrolCols = [tr("colEmail"), tr("colRole"), tr("colDept"), tr("colLabel"), tr("colDate")];
      if (canEdit) enrolCols.push(tr("colAction"));
      enrolTbl.appendChild(buildTableHeader(enrolCols));
      const enrolBody = document.createElement("tbody");
      (state.emailEnrolments || []).forEach(function (item) {
        const trEl = document.createElement("tr");
        const tdE = document.createElement("td");
        tdE.style.fontWeight = "500";
        tdE.textContent = item.email;
        const tdR = document.createElement("td");
        const rPill = document.createElement("span");
        rPill.className = "plaud-gov-pill";
        rPill.textContent = String(item.role || "").toUpperCase();
        tdR.appendChild(rPill);
        const tdD = document.createElement("td");
        const dPill = document.createElement("span");
        dPill.className = "plaud-gov-pill plaud-gov-pill-dept";
        dPill.textContent = String(item.department_id || "GLOBAL").toUpperCase();
        tdD.appendChild(dPill);
        const tdL = document.createElement("td");
        tdL.textContent = item.label || "—";
        const tdT = document.createElement("td");
        tdT.textContent = formatTime(item.added_at);
        trEl.append(tdE, tdR, tdD, tdL, tdT);
        if (canEdit) {
          const tdA = document.createElement("td");
          const rmBtn = document.createElement("button");
          rmBtn.type = "button";
          rmBtn.className = "plaud-gov-btn plaud-gov-btn-sm plaud-gov-btn-danger";
          rmBtn.textContent = tr("remove");
          rmBtn.addEventListener("click", async function () {
            try {
              const res = await apiFetch(
                "/api/v1/governance/enrolments/" + encodeURIComponent(item.email),
                { method: "DELETE" }
              );
              state.emailEnrolments = res.email_enrolments || [];
              showToast(item.email + " removed.", "success");
              renderPanelBody();
            } catch (err) {
              showToast(err.message, "error");
            }
          });
          tdA.appendChild(rmBtn);
          trEl.appendChild(tdA);
        }
        enrolBody.appendChild(trEl);
      });
      enrolTbl.appendChild(enrolBody);
      enrolCard.appendChild(enrolTbl);
      container.appendChild(enrolCard);

      // Collapsible Recent Audit Log Strip
      const auditCard = document.createElement("div");
      auditCard.className = "plaud-gov-card";
      const auditHdr = document.createElement("div");
      auditHdr.style.cssText =
        "display:flex;align-items:center;justify-content:space-between;cursor:pointer;";
      const auditTitle = document.createElement("h3");
      auditTitle.style.margin = "0";
      auditTitle.textContent =
        tr("auditTitle") + " (" + Math.min(10, state.audit.length) + ")";
      const auditToggle = document.createElement("span");
      auditToggle.style.cssText = "font-size:12px;color:var(--gov-text-muted);";
      auditToggle.textContent = state.auditOpen ? tr("hide") : tr("show");
      auditHdr.append(auditTitle, auditToggle);
      auditHdr.addEventListener("click", function () {
        state.auditOpen = !state.auditOpen;
        renderPanelBody();
      });
      auditCard.appendChild(auditHdr);

      if (state.auditOpen) {
        const list = document.createElement("div");
        list.style.cssText = "margin-top:12px;display:flex;flex-direction:column;gap:6px;";
        const items = state.audit.slice(0, 10);
        if (!items.length) {
          const empty = document.createElement("div");
          empty.style.cssText = "font-size:12px;color:var(--gov-text-muted);";
          empty.textContent = tr("noAudit");
          list.appendChild(empty);
        } else {
          items.forEach(function (a) {
            const row = document.createElement("div");
            row.style.cssText =
              "display:flex;align-items:center;gap:8px;font-size:12px;padding:7px 10px;background:var(--gov-bg);border:1px solid var(--gov-border);border-radius:8px;";
            const ts = document.createElement("span");
            ts.style.cssText = "color:var(--gov-text-muted);min-width:110px;";
            ts.textContent = formatTime(a.timestamp);
            const roleBadge = document.createElement("span");
            roleBadge.className = "plaud-gov-pill";
            roleBadge.textContent = String(a.role || "system").toUpperCase();
            const act = document.createElement("span");
            act.style.cssText = "color:var(--gov-text);font-weight:500;";
            act.textContent = a.action || "";
            const tgt = document.createElement("span");
            tgt.style.cssText = "color:var(--gov-text-muted);margin-left:auto;";
            tgt.textContent = a.target || "";
            row.append(ts, roleBadge, act, tgt);
            list.appendChild(row);
          });
        }
        auditCard.appendChild(list);
      }
      container.appendChild(auditCard);
    }

    // -----------------------------------------------------------------------
    // Tab 2 — HOD: Template Vault
    // -----------------------------------------------------------------------
    function buildStarterChipsRow() {
      const wrap = document.createElement("div");
      wrap.style.cssText = "margin-top:10px;display:flex;flex-direction:column;gap:6px;";
      const lbl = document.createElement("div");
      lbl.style.cssText = "font-size:11.5px;color:var(--gov-text-muted);font-weight:500;";
      lbl.textContent = tr("starterChipsLabel");
      const chips = document.createElement("div");
      chips.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;";
      JINJA_STARTER_CHIPS.forEach(function (token) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "plaud-gov-var-chip";
        chip.textContent = token;
        chip.addEventListener("click", function () {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(token).catch(function () {});
          }
          chip.textContent = tr("copied");
          setTimeout(function () {
            chip.textContent = token;
          }, 1200);
          showToast(tr("copied") + " " + token, "info");
        });
        chips.appendChild(chip);
      });
      wrap.append(lbl, chips);
      return wrap;
    }

    function renderVaultTab(container) {
      const canUpload = hasPermission("can_upload_templates") && (state.role === "admin" || state.role === "hod");
      const canDelete = hasPermission("can_delete_templates") && (state.role === "admin" || state.role === "hod");
      const canSetDef = state.role === "admin";
      const lang = getUiLang();

      if (canUpload) {
        const upCard = document.createElement("div");
        upCard.className = "plaud-gov-card";
        const upTitle = document.createElement("h3");
        upTitle.textContent = tr("uploadTitle");
        upCard.appendChild(upTitle);

        const drop = document.createElement("div");
        drop.className = "plaud-gov-dropzone";
        drop.textContent = state.selectedFile
          ? tr("dropSelected") + state.selectedFile.name + " (" + formatBytes(state.selectedFile.size) + ")"
          : tr("dropIdle");

        const fileInput = document.createElement("input");
        fileInput.type = "file";
        fileInput.accept = ".docx";
        fileInput.style.display = "none";
        fileInput.addEventListener("change", function () {
          if (fileInput.files && fileInput.files[0]) {
            state.selectedFile = fileInput.files[0];
            if (!state.uploadName) {
              state.uploadName = state.selectedFile.name.replace(/\.docx$/i, "");
            }
            renderPanelBody();
          }
        });
        drop.addEventListener("click", function () {
          fileInput.click();
        });
        drop.addEventListener("dragover", function (e) {
          e.preventDefault();
          drop.classList.add("dragover");
        });
        drop.addEventListener("dragleave", function () {
          drop.classList.remove("dragover");
        });
        drop.addEventListener("drop", function (e) {
          e.preventDefault();
          drop.classList.remove("dragover");
          const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
          if (f) {
            state.selectedFile = f;
            if (!state.uploadName) state.uploadName = f.name.replace(/\.docx$/i, "");
            renderPanelBody();
          }
        });

        // Owner department: HOD is locked to their own department
        const isHod = state.role === "hod";
        const effectiveOwnerDept = isHod
          ? String(state.userDepartmentId || "GLOBAL").toUpperCase()
          : String(state.uploadDepartment || "GLOBAL").toUpperCase();
        if (isHod) state.uploadDepartment = effectiveOwnerDept;

        const formRow1 = document.createElement("div");
        formRow1.style.cssText =
          "display:grid;grid-template-columns:1.3fr 1fr 1fr 1fr;gap:10px;margin-top:12px;align-items:end;";

        const nameWrap = document.createElement("div");
        nameWrap.className = "plaud-gov-field";
        nameWrap.appendChild(buildLabelEl(tr("tplName")));
        const nameInp = document.createElement("input");
        nameInp.type = "text";
        nameInp.className = "plaud-gov-input";
        nameInp.placeholder = "Minit Mesyuarat Pengurusan";
        nameInp.value = state.uploadName;
        nameInp.addEventListener("input", function () {
          state.uploadName = nameInp.value;
        });
        nameWrap.appendChild(nameInp);

        const catWrap = document.createElement("div");
        catWrap.className = "plaud-gov-field";
        catWrap.appendChild(buildLabelEl(tr("tplCategory")));
        const catSel = document.createElement("select");
        catSel.className = "plaud-gov-select";
        CATEGORIES.forEach(function (c) {
          const opt = document.createElement("option");
          opt.value = c;
          opt.textContent = c;
          if (state.uploadCategory === c) opt.selected = true;
          catSel.appendChild(opt);
        });
        catSel.addEventListener("change", function () {
          state.uploadCategory = catSel.value;
        });
        catWrap.appendChild(catSel);

        const ownerWrap = document.createElement("div");
        ownerWrap.className = "plaud-gov-field";
        ownerWrap.appendChild(buildLabelEl(tr("ownerDept")));
        const ownerSel = document.createElement("select");
        ownerSel.className = "plaud-gov-select";
        ownerSel.disabled = isHod;
        state.departments.forEach(function (d) {
          const opt = document.createElement("option");
          opt.value = d.code;
          opt.textContent = d.code;
          if (effectiveOwnerDept === d.code) opt.selected = true;
          ownerSel.appendChild(opt);
        });
        ownerSel.addEventListener("change", function () {
          state.uploadDepartment = ownerSel.value;
          state.uploadSharedWith = state.uploadSharedWith.filter(function (c) {
            return c !== state.uploadDepartment;
          });
          renderPanelBody();
        });
        ownerWrap.appendChild(ownerSel);

        const ucWrap = document.createElement("div");
        ucWrap.className = "plaud-gov-field";
        ucWrap.appendChild(buildLabelEl(tr("useCasePreset")));
        const ucSel = document.createElement("select");
        ucSel.className = "plaud-gov-select";
        const mmOpt = document.createElement("option");
        mmOpt.value = "MEETING_MINUTES";
        mmOpt.textContent = "MEETING_MINUTES";
        if (state.uploadUseCase === "MEETING_MINUTES") mmOpt.selected = true;
        ucSel.appendChild(mmOpt);
        USE_CASES.forEach(function (uc) {
          const opt = document.createElement("option");
          opt.value = uc.key.toUpperCase();
          opt.textContent = lang === "en" ? uc.en : uc.ms;
          if (state.uploadUseCase === opt.value) opt.selected = true;
          ucSel.appendChild(opt);
        });
        ucSel.addEventListener("change", function () {
          state.uploadUseCase = ucSel.value;
        });
        ucWrap.appendChild(ucSel);

        formRow1.append(nameWrap, catWrap, ownerWrap, ucWrap);

        // Shared With Departments checkboxes (excluding owner department & GLOBAL)
        const shareWrap = document.createElement("div");
        shareWrap.className = "plaud-gov-field";
        shareWrap.style.marginTop = "10px";
        shareWrap.appendChild(buildLabelEl(tr("sharedWith")));
        const shareGroup = document.createElement("div");
        shareGroup.className = "plaud-gov-chk-group";
        state.departments.forEach(function (d) {
          if (d.code === "GLOBAL" || d.code === effectiveOwnerDept) return;
          const lbl = document.createElement("label");
          lbl.className = "plaud-gov-chk-item";
          const chk = document.createElement("input");
          chk.type = "checkbox";
          chk.checked = state.uploadSharedWith.indexOf(d.code) !== -1;
          chk.addEventListener("change", function () {
            if (chk.checked) {
              if (state.uploadSharedWith.indexOf(d.code) === -1) {
                state.uploadSharedWith.push(d.code);
              }
            } else {
              state.uploadSharedWith = state.uploadSharedWith.filter(function (x) {
                return x !== d.code;
              });
            }
          });
          lbl.append(chk, document.createTextNode(d.code));
          shareGroup.appendChild(lbl);
        });
        shareWrap.appendChild(shareGroup);

        // Collapsed-by-default Advanced: Custom System Prompt accordion
        const advWrap = document.createElement("div");
        advWrap.style.marginTop = "6px";
        const advToggle = document.createElement("button");
        advToggle.type = "button";
        advToggle.className = "plaud-gov-accordion-btn";
        advToggle.textContent = (state.uploadAdvOpen ? "▼ " : "▶ ") + tr("advPromptToggle");
        advToggle.addEventListener("click", function () {
          state.uploadAdvOpen = !state.uploadAdvOpen;
          renderPanelBody();
        });
        advWrap.appendChild(advToggle);
        if (state.uploadAdvOpen) {
          const promptTa = document.createElement("textarea");
          promptTa.className = "plaud-gov-textarea";
          promptTa.style.marginTop = "6px";
          promptTa.placeholder = tr("advPromptPlaceholder");
          promptTa.value = state.uploadSystemPrompt;
          promptTa.addEventListener("input", function () {
            state.uploadSystemPrompt = promptTa.value;
          });
          advWrap.appendChild(promptTa);
        }

        const starterChips = buildStarterChipsRow();

        const upFooter = document.createElement("div");
        upFooter.style.cssText = "display:flex;justify-content:flex-end;margin-top:12px;";
        const upBtn = document.createElement("button");
        upBtn.type = "button";
        upBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
        upBtn.style.height = "36px";
        upBtn.textContent = state.uploading ? tr("uploading") : tr("uploadBtn");
        upBtn.disabled = state.uploading || !state.selectedFile;
        upBtn.addEventListener("click", async function () {
          if (!state.selectedFile) return;
          state.uploading = true;
          renderPanelBody();
          try {
            const fd = new FormData();
            fd.append("file", state.selectedFile);
            if (state.uploadName.trim()) fd.append("name", state.uploadName.trim());
            fd.append("category", state.uploadCategory);
            fd.append("uploaded_by_role", state.role);
            fd.append("department_code", effectiveOwnerDept);
            fd.append("shared_with_departments", JSON.stringify(state.uploadSharedWith));
            fd.append("use_case_code", state.uploadUseCase || "MEETING_MINUTES");
            if (state.uploadSystemPrompt.trim()) {
              fd.append("system_prompt", state.uploadSystemPrompt.trim());
            }
            await apiFetch("/api/v1/templates/upload", {
              method: "POST",
              body: fd,
            });
            state.selectedFile = null;
            state.uploadName = "";
            state.uploadSharedWith = [];
            state.uploadSystemPrompt = "";
            showToast(tr("uploadOk"), "success");
            notifyTemplatesUpdated();
            await loadAllData();
          } catch (err) {
            showToast(err.message, "error");
          } finally {
            state.uploading = false;
            renderPanelBody();
          }
        });
        upFooter.appendChild(upBtn);

        upCard.append(drop, fileInput, formRow1, shareWrap, advWrap, starterChips, upFooter);
        container.appendChild(upCard);
      }

      // Toolbar: Search + Category Filter + List/Brick Toggle
      const toolbar = document.createElement("div");
      toolbar.className = "plaud-gov-toolbar";

      const searchInp = document.createElement("input");
      searchInp.type = "search";
      searchInp.className = "plaud-gov-input";
      searchInp.style.flex = "1 1 220px";
      searchInp.placeholder = tr("searchPlaceholder");
      searchInp.value = state.searchQuery;
      searchInp.addEventListener("input", function () {
        state.searchQuery = searchInp.value;
        renderVaultItems(itemsHost, canSetDef, canDelete);
      });

      const catFilter = document.createElement("select");
      catFilter.className = "plaud-gov-select";
      catFilter.style.width = "190px";
      const allOpt = document.createElement("option");
      allOpt.value = "ALL";
      allOpt.textContent = tr("allCategories");
      catFilter.appendChild(allOpt);
      CATEGORIES.forEach(function (c) {
        const opt = document.createElement("option");
        opt.value = c;
        opt.textContent = c;
        if (state.categoryFilter === c) opt.selected = true;
        catFilter.appendChild(opt);
      });
      catFilter.addEventListener("change", function () {
        state.categoryFilter = catFilter.value;
        renderVaultItems(itemsHost, canSetDef, canDelete);
      });

      const viewToggle = document.createElement("div");
      viewToggle.style.cssText = "display:inline-flex;gap:4px;";
      const listBtn = document.createElement("button");
      listBtn.type = "button";
      listBtn.className =
        "plaud-gov-btn" + (state.vaultView === "list" ? " plaud-gov-btn-primary" : "");
      listBtn.textContent = tr("listView");
      listBtn.addEventListener("click", function () {
        setVaultView("list");
        renderPanelBody();
      });
      const brickBtn = document.createElement("button");
      brickBtn.type = "button";
      brickBtn.className =
        "plaud-gov-btn" + (state.vaultView === "brick" ? " plaud-gov-btn-primary" : "");
      brickBtn.textContent = tr("brickView");
      brickBtn.addEventListener("click", function () {
        setVaultView("brick");
        renderPanelBody();
      });
      viewToggle.append(listBtn, brickBtn);

      toolbar.append(searchInp, catFilter, viewToggle);
      container.appendChild(toolbar);

      // Compact Engine Filter Pills (All | Jinja2 Templates | KRISA Docs)
      const krisaCount = state.templates.filter(function (t) {
        return String(t.engine_type || "").toLowerCase() === "krisa_mcp";
      }).length;
      const filterBar = document.createElement("div");
      filterBar.className = "plaud-gov-filter-bar";
      const filterDefs = [
        { key: "ALL", label: tr("filterAll") },
        { key: "jinja2", label: tr("filterJinja") },
        { key: "krisa_mcp", label: tr("filterKrisa") + " (" + krisaCount + ")" },
      ];
      const filterBtns = [];
      filterDefs.forEach(function (fd) {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "plaud-gov-filter-pill" + (state.engineFilter === fd.key ? " active" : "");
        pill.textContent = fd.label;
        pill.addEventListener("click", function () {
          state.engineFilter = fd.key;
          filterBtns.forEach(function (b) {
            b.el.className = "plaud-gov-filter-pill" + (state.engineFilter === b.key ? " active" : "");
          });
          renderVaultItems(itemsHost, canSetDef, canDelete);
        });
        filterBtns.push({ key: fd.key, el: pill });
        filterBar.appendChild(pill);
      });
      container.appendChild(filterBar);

      const itemsHost = document.createElement("div");
      container.appendChild(itemsHost);
      renderVaultItems(itemsHost, canSetDef, canDelete);
    }

    function getFilteredTemplates() {
      const q = (state.searchQuery || "").trim().toLowerCase();
      return state.templates.filter(function (t) {
        const eng = String(t.engine_type || "jinja2").toLowerCase();
        if (state.engineFilter === "jinja2" && eng !== "jinja2") {
          return false;
        }
        if (state.engineFilter === "krisa_mcp" && eng !== "krisa_mcp") {
          return false;
        }
        if (state.categoryFilter !== "ALL" && (t.category || "Minit Mesyuarat") !== state.categoryFilter) {
          return false;
        }
        if (q && String(t.name || "").toLowerCase().indexOf(q) === -1) {
          return false;
        }
        return true;
      });
    }

    function renderVaultItems(host, canSetDef, canDelete) {
      host.textContent = "";
      const list = getFilteredTemplates();
      if (!list.length) {
        const empty = document.createElement("div");
        empty.className = "plaud-gov-card";
        empty.style.cssText = "text-align:center;color:var(--gov-text-muted);padding:28px;";
        empty.textContent = tr("noMatch");
        host.appendChild(empty);
        return;
      }

      if (state.vaultView === "list") {
        const card = document.createElement("div");
        card.className = "plaud-gov-card";
        card.style.padding = "6px 12px";
        const tbl = document.createElement("table");
        tbl.className = "plaud-gov-table";
        tbl.appendChild(
          buildTableHeader([
            tr("tplName"),
            tr("deptLabel"),
            tr("tplCategory"),
            tr("colVars"),
            tr("colSize"),
            tr("colAction"),
          ])
        );
        const tbody = document.createElement("tbody");
        list.forEach(function (tpl) {
          const trEl = document.createElement("tr");
          const tdName = document.createElement("td");
          tdName.style.fontWeight = "600";
          tdName.textContent = tpl.name + " ";
          if (tpl.is_default) {
            const defBadge = document.createElement("span");
            defBadge.className = "plaud-gov-pill plaud-gov-pill-default";
            defBadge.textContent = "Default";
            tdName.appendChild(defBadge);
          }

          const tdDept = document.createElement("td");
          tdDept.style.cssText = "display:flex;gap:4px;flex-wrap:wrap;align-items:center;";
          const deptPill = document.createElement("span");
          deptPill.className = "plaud-gov-pill plaud-gov-pill-dept";
          deptPill.textContent = tpl.department_code || "GLOBAL";
          tdDept.appendChild(deptPill);
          if (Array.isArray(tpl.shared_with_departments) && tpl.shared_with_departments.length) {
            const shPill = document.createElement("span");
            shPill.className = "plaud-gov-pill plaud-gov-pill-shared";
            shPill.textContent = tr("sharedPrefix") + tpl.shared_with_departments.join(", ");
            tdDept.appendChild(shPill);
          }

          const tdCat = document.createElement("td");
          const catPill = document.createElement("span");
          catPill.className = "plaud-gov-pill";
          catPill.textContent = tpl.category || "Minit Mesyuarat";
          tdCat.appendChild(catPill);

          const tdVars = document.createElement("td");
          if (String(tpl.engine_type || "").toLowerCase() === "krisa_mcp") {
            const krisaPill = document.createElement("span");
            krisaPill.className = "plaud-gov-pill plaud-gov-pill-krisa";
            krisaPill.textContent = "KRISA MCP";
            tdVars.appendChild(krisaPill);
          } else {
            tdVars.textContent = "{{ " + (tpl.fields_schema ? tpl.fields_schema.length : 0) + " }}";
          }

          const tdSize = document.createElement("td");
          tdSize.textContent = formatBytes(tpl.file_size_bytes);

          const tdAct = document.createElement("td");
          tdAct.style.cssText = "display:flex;gap:6px;flex-wrap:wrap;";
          appendTemplateActionButtons(tdAct, tpl, canSetDef, canDelete);

          trEl.append(tdName, tdDept, tdCat, tdVars, tdSize, tdAct);
          tbody.appendChild(trEl);
        });
        tbl.appendChild(tbody);
        card.appendChild(tbl);
        host.appendChild(card);
        return;
      }

      const grid = document.createElement("div");
      grid.className = "plaud-gov-bricks";
      list.forEach(function (tpl) {
        const brick = document.createElement("div");
        brick.className = "plaud-gov-brick";

        const thumb = document.createElement("div");
        thumb.className = "plaud-gov-brick-thumb";
        const accent = CATEGORY_ACCENTS[tpl.category || "Minit Mesyuarat"] || "#52525b";

        if (tpl.id !== "default" && tpl.has_preview_png) {
          const img = document.createElement("img");
          img.src = API_BASE + "/api/v1/templates/" + encodeURIComponent(tpl.id) + "/preview.png";
          img.alt = tpl.name;
          img.loading = "lazy";
          img.onerror = function () {
            thumb.textContent = "";
            thumb.appendChild(buildMiniDocFallback(accent));
          };
          thumb.appendChild(img);
        } else {
          thumb.appendChild(buildMiniDocFallback(accent));
        }

        const content = document.createElement("div");
        content.className = "plaud-gov-brick-content";

        const title = document.createElement("div");
        title.className = "plaud-gov-brick-title";
        title.textContent = tpl.name;

        const badges = document.createElement("div");
        badges.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;align-items:center;";

        const deptPill = document.createElement("span");
        deptPill.className = "plaud-gov-pill plaud-gov-pill-dept";
        deptPill.textContent = tpl.department_code || "GLOBAL";
        badges.appendChild(deptPill);

        if (Array.isArray(tpl.shared_with_departments) && tpl.shared_with_departments.length) {
          const shPill = document.createElement("span");
          shPill.className = "plaud-gov-pill plaud-gov-pill-shared";
          shPill.textContent = tr("sharedPrefix") + tpl.shared_with_departments.join(", ");
          badges.appendChild(shPill);
        }

        const catPill = document.createElement("span");
        catPill.className = "plaud-gov-pill";
        catPill.textContent = tpl.category || "Minit Mesyuarat";
        badges.appendChild(catPill);

        const varPill = document.createElement("span");
        if (String(tpl.engine_type || "").toLowerCase() === "krisa_mcp") {
          varPill.className = "plaud-gov-pill plaud-gov-pill-krisa";
          varPill.textContent = "KRISA MCP";
        } else {
          varPill.className = "plaud-gov-pill";
          varPill.textContent = "{{ " + (tpl.fields_schema ? tpl.fields_schema.length : 0) + " }}";
        }
        badges.appendChild(varPill);

        if (tpl.is_default) {
          const defPill = document.createElement("span");
          defPill.className = "plaud-gov-pill plaud-gov-pill-default";
          defPill.textContent = "Default";
          badges.appendChild(defPill);
        }

        const actions = document.createElement("div");
        actions.className = "plaud-gov-brick-actions";
        appendTemplateActionButtons(actions, tpl, canSetDef, canDelete);

        content.append(title, badges, actions);
        brick.append(thumb, content);
        grid.appendChild(brick);
      });
      host.appendChild(grid);
    }

    function buildMiniDocFallback(accentColor) {
      const doc = document.createElement("div");
      doc.className = "plaud-gov-mini-doc";
      const hdr = document.createElement("div");
      hdr.className = "plaud-gov-mini-doc-hdr";
      hdr.style.background = accentColor;
      const body = document.createElement("div");
      body.className = "plaud-gov-mini-doc-body";
      [85, 65, 92, 78, 55, 88, 70].forEach(function (w) {
        const line = document.createElement("div");
        line.className = "plaud-gov-mini-line";
        line.style.width = w + "%";
        body.appendChild(line);
      });
      doc.append(hdr, body);
      return doc;
    }

    function appendTemplateActionButtons(parent, tpl, canSetDef, canDelete) {
      const isDefaultBuiltIn = tpl.id === "default";
      const isKrisa =
        String(tpl.engine_type || "").toLowerCase() === "krisa_mcp" ||
        String(tpl.id || "").indexOf("krisa_") === 0;
      const canManage = canManageTemplateCard(tpl);

      const prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "plaud-gov-btn plaud-gov-btn-sm";
      prevBtn.textContent = tr("preview");
      prevBtn.addEventListener("click", function () {
        openPreviewModal(tpl);
      });
      parent.appendChild(prevBtn);

      if (canManage) {
        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "plaud-gov-btn plaud-gov-btn-sm";
        editBtn.textContent = tr("edit");
        editBtn.addEventListener("click", function () {
          openEditModal(tpl);
        });
        parent.appendChild(editBtn);
      }

      if (canSetDef && !tpl.is_default && !isKrisa) {
        const defBtn = document.createElement("button");
        defBtn.type = "button";
        defBtn.className = "plaud-gov-btn plaud-gov-btn-sm";
        defBtn.textContent = tr("setDefault");
        defBtn.addEventListener("click", async function () {
          try {
            await apiFetch("/api/v1/templates/" + encodeURIComponent(tpl.id) + "/set-default", {
              method: "POST",
            });
            showToast(tpl.name + " -> Default", "success");
            notifyTemplatesUpdated();
            await loadAllData();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
        parent.appendChild(defBtn);
      }

      if (!isDefaultBuiltIn) {
        const dlBtn = document.createElement("a");
        dlBtn.className = "plaud-gov-btn plaud-gov-btn-sm";
        dlBtn.style.textDecoration = "none";
        dlBtn.href = API_BASE + "/api/v1/templates/" + encodeURIComponent(tpl.id) + "/download";
        dlBtn.target = "_blank";
        dlBtn.rel = "noopener";
        dlBtn.textContent = tr("download");
        parent.appendChild(dlBtn);
      }

      if (canDelete && canManage) {
        if (state.confirmDeleteId === tpl.id) {
          const yesBtn = document.createElement("button");
          yesBtn.type = "button";
          yesBtn.className = "plaud-gov-btn plaud-gov-btn-sm plaud-gov-btn-danger";
          yesBtn.textContent = tr("confirmDelete");
          yesBtn.addEventListener("click", async function () {
            try {
              await apiFetch("/api/v1/templates/" + encodeURIComponent(tpl.id), {
                method: "DELETE",
              });
              state.confirmDeleteId = null;
              showToast(tpl.name + " deleted.", "success");
              notifyTemplatesUpdated();
              await loadAllData();
            } catch (err) {
              showToast(err.message, "error");
            }
          });
          const noBtn = document.createElement("button");
          noBtn.type = "button";
          noBtn.className = "plaud-gov-btn plaud-gov-btn-sm";
          noBtn.textContent = tr("cancel");
          noBtn.addEventListener("click", function () {
            state.confirmDeleteId = null;
            renderPanelBody();
          });
          parent.append(yesBtn, noBtn);
        } else {
          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "plaud-gov-btn plaud-gov-btn-sm plaud-gov-btn-danger";
          delBtn.textContent = tr("remove");
          delBtn.addEventListener("click", function () {
            state.confirmDeleteId = tpl.id;
            renderPanelBody();
          });
          parent.appendChild(delBtn);
        }
      }
    }

    // -----------------------------------------------------------------------
    // Edit Template Metadata Modal (Admin: all; HOD: own department only)
    // -----------------------------------------------------------------------
    function openEditModal(tpl) {
      state.editTemplate = {
        id: tpl.id,
        name: tpl.name || "",
        category: tpl.category || "Minit Mesyuarat",
        department_code: String(tpl.department_code || "GLOBAL").toUpperCase(),
        shared_with_departments: Array.isArray(tpl.shared_with_departments)
          ? tpl.shared_with_departments.slice()
          : [],
        use_case_code: tpl.use_case_code || "MEETING_MINUTES",
        system_prompt: tpl.system_prompt || "",
      };
      renderEditModal();
    }

    function closeEditModal() {
      state.editTemplate = null;
      state.editSaving = false;
      if (editModalEl) {
        editModalEl.remove();
        editModalEl = null;
      }
    }

    function renderEditModal() {
      const ed = state.editTemplate;
      if (!ed) return;
      if (!editModalEl) {
        editModalEl = document.createElement("div");
        editModalEl.className = "plaud-gov-modal-overlay";
        editModalEl.addEventListener("click", function (e) {
          if (e.target === editModalEl) closeEditModal();
        });
        document.body.appendChild(editModalEl);
      }
      applyThemeClass(editModalEl);
      editModalEl.textContent = "";

      const lang = getUiLang();
      const isHod = state.role === "hod";
      const box = document.createElement("div");
      box.className = "plaud-gov-edit-box";

      const hdr = document.createElement("div");
      hdr.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;";
      const h = document.createElement("h3");
      h.style.cssText = "margin:0;font-size:15px;font-weight:600;";
      h.textContent = tr("editModalTitle");
      const xBtn = document.createElement("button");
      xBtn.type = "button";
      xBtn.className = "plaud-gov-close";
      xBtn.textContent = "✕";
      xBtn.addEventListener("click", closeEditModal);
      hdr.append(h, xBtn);

      const nameField = document.createElement("div");
      nameField.className = "plaud-gov-field";
      nameField.appendChild(buildLabelEl(tr("tplName")));
      const nameInp = document.createElement("input");
      nameInp.type = "text";
      nameInp.className = "plaud-gov-input";
      nameInp.value = ed.name;
      nameInp.addEventListener("input", function () {
        ed.name = nameInp.value;
      });
      nameField.appendChild(nameInp);

      const row2 = document.createElement("div");
      row2.className = "plaud-gov-grid-2";

      const catField = document.createElement("div");
      catField.className = "plaud-gov-field";
      catField.appendChild(buildLabelEl(tr("tplCategory")));
      const catSel = document.createElement("select");
      catSel.className = "plaud-gov-select";
      CATEGORIES.forEach(function (c) {
        const opt = document.createElement("option");
        opt.value = c;
        opt.textContent = c;
        if (ed.category === c) opt.selected = true;
        catSel.appendChild(opt);
      });
      catSel.addEventListener("change", function () {
        ed.category = catSel.value;
      });
      catField.appendChild(catSel);

      const deptField = document.createElement("div");
      deptField.className = "plaud-gov-field";
      deptField.appendChild(buildLabelEl(tr("ownerDept")));
      const deptSel = document.createElement("select");
      deptSel.className = "plaud-gov-select";
      deptSel.disabled = isHod;
      state.departments.forEach(function (d) {
        const opt = document.createElement("option");
        opt.value = d.code;
        opt.textContent = d.code;
        if (ed.department_code === d.code) opt.selected = true;
        deptSel.appendChild(opt);
      });
      deptSel.addEventListener("change", function () {
        ed.department_code = deptSel.value;
        ed.shared_with_departments = ed.shared_with_departments.filter(function (c) {
          return c !== ed.department_code;
        });
        renderEditModal();
      });
      deptField.appendChild(deptSel);
      row2.append(catField, deptField);

      const ucField = document.createElement("div");
      ucField.className = "plaud-gov-field";
      ucField.appendChild(buildLabelEl(tr("useCasePreset")));
      const ucSel = document.createElement("select");
      ucSel.className = "plaud-gov-select";
      const mmOpt = document.createElement("option");
      mmOpt.value = "MEETING_MINUTES";
      mmOpt.textContent = "MEETING_MINUTES";
      if (ed.use_case_code === "MEETING_MINUTES") mmOpt.selected = true;
      ucSel.appendChild(mmOpt);
      USE_CASES.forEach(function (uc) {
        const opt = document.createElement("option");
        opt.value = uc.key.toUpperCase();
        opt.textContent = lang === "en" ? uc.en : uc.ms;
        if (ed.use_case_code === opt.value) opt.selected = true;
        ucSel.appendChild(opt);
      });
      ucSel.addEventListener("change", function () {
        ed.use_case_code = ucSel.value;
      });
      ucField.appendChild(ucSel);

      const shareField = document.createElement("div");
      shareField.className = "plaud-gov-field";
      shareField.appendChild(buildLabelEl(tr("sharedWith")));
      const shareGroup = document.createElement("div");
      shareGroup.className = "plaud-gov-chk-group";
      state.departments.forEach(function (d) {
        if (d.code === "GLOBAL" || d.code === ed.department_code) return;
        const lbl = document.createElement("label");
        lbl.className = "plaud-gov-chk-item";
        const chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = ed.shared_with_departments.indexOf(d.code) !== -1;
        chk.addEventListener("change", function () {
          if (chk.checked) {
            if (ed.shared_with_departments.indexOf(d.code) === -1) {
              ed.shared_with_departments.push(d.code);
            }
          } else {
            ed.shared_with_departments = ed.shared_with_departments.filter(function (x) {
              return x !== d.code;
            });
          }
        });
        lbl.append(chk, document.createTextNode(d.code));
        shareGroup.appendChild(lbl);
      });
      shareField.appendChild(shareGroup);

      const promptField = document.createElement("div");
      promptField.className = "plaud-gov-field";
      promptField.appendChild(buildLabelEl(tr("advPromptToggle")));
      const promptTa = document.createElement("textarea");
      promptTa.className = "plaud-gov-textarea";
      promptTa.placeholder = tr("advPromptPlaceholder");
      promptTa.value = ed.system_prompt;
      promptTa.addEventListener("input", function () {
        ed.system_prompt = promptTa.value;
      });
      promptField.appendChild(promptTa);

      const foot = document.createElement("div");
      foot.style.cssText = "display:flex;justify-content:flex-end;gap:8px;margin-top:6px;";
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "plaud-gov-btn";
      cancelBtn.textContent = tr("cancel");
      cancelBtn.addEventListener("click", closeEditModal);

      const saveBtn = document.createElement("button");
      saveBtn.type = "button";
      saveBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
      saveBtn.textContent = state.editSaving ? tr("saving") : tr("saveChanges");
      saveBtn.disabled = state.editSaving;
      saveBtn.addEventListener("click", async function () {
        state.editSaving = true;
        saveBtn.disabled = true;
        saveBtn.textContent = tr("saving");
        try {
          const payload = {
            name: ed.name.trim(),
            category: ed.category,
            use_case_code: ed.use_case_code,
            shared_with_departments: ed.shared_with_departments,
            system_prompt: ed.system_prompt,
          };
          if (!isHod) {
            payload.department_code = ed.department_code;
          }
          await apiFetch(
            "/api/v1/templates/" + encodeURIComponent(ed.id) + "/metadata",
            {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            }
          );
          showToast(tr("updateOk"), "success");
          closeEditModal();
          notifyTemplatesUpdated();
          await loadAllData();
        } catch (err) {
          showToast(err.message, "error");
          state.editSaving = false;
          renderEditModal();
        }
      });
      foot.append(cancelBtn, saveBtn);

      box.append(hdr, nameField, row2, ucField, shareField, promptField, foot);
      editModalEl.appendChild(box);
    }

    // -----------------------------------------------------------------------
    // Interactive Template Preview Modal (2-column: PDF iframe + Metadata/Vars)
    // -----------------------------------------------------------------------
    async function openPreviewModal(tpl) {
      state.previewTemplate = tpl;
      state.previewMeta = null;
      state.previewLoading = true;
      renderPreviewModal();
      try {
        const meta = await apiFetch(
          "/api/v1/templates/" + encodeURIComponent(tpl.id) + "/preview-meta"
        );
        state.previewMeta = meta;
      } catch (err) {
        showToast("Gagal memuat metadata pratonton: " + err.message, "error");
      } finally {
        state.previewLoading = false;
        renderPreviewModal();
      }
    }

    function closePreviewModal() {
      state.previewTemplate = null;
      state.previewMeta = null;
      if (previewModalEl) {
        previewModalEl.remove();
        previewModalEl = null;
      }
    }

    function renderPreviewModal() {
      const tpl = state.previewTemplate;
      if (!tpl) return;
      if (!previewModalEl) {
        previewModalEl = document.createElement("div");
        previewModalEl.className = "plaud-gov-modal-overlay";
        previewModalEl.addEventListener("click", function (e) {
          if (e.target === previewModalEl) closePreviewModal();
        });
        document.body.appendChild(previewModalEl);
      }
      applyThemeClass(previewModalEl);
      previewModalEl.textContent = "";

      const box = document.createElement("div");
      box.className = "plaud-gov-preview-box";

      const hdr = document.createElement("div");
      hdr.className = "plaud-gov-header";
      const t = document.createElement("div");
      t.className = "plaud-gov-title";
      t.textContent = "Pratonton Templat — " + tpl.name;
      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "plaud-gov-close";
      closeBtn.textContent = "✕";
      closeBtn.addEventListener("click", closePreviewModal);
      hdr.append(t, closeBtn);

      const cols = document.createElement("div");
      cols.className = "plaud-gov-preview-cols";

      const left = document.createElement("div");
      left.className = "plaud-gov-preview-left";

      const isBuiltIn = tpl.id === "default";
      const pdfUrl =
        (state.previewMeta && state.previewMeta.preview_pdf_url) ||
        (isBuiltIn ? null : API_BASE + "/api/v1/templates/" + encodeURIComponent(tpl.id) + "/preview.pdf");

      if (isBuiltIn || !pdfUrl) {
        const msg = document.createElement("div");
        msg.style.cssText =
          "margin:auto;padding:24px;text-align:center;color:var(--gov-text-muted);max-width:360px;font-size:13px;";
        msg.textContent =
          "Templat rasmi terbina dalam (SV / DBP) dijana secara dinamik oleh ReportLab apabila minit mesyuarat dieksport.";
        left.appendChild(msg);
      } else {
        const topBar = document.createElement("div");
        topBar.style.cssText =
          "padding:8px 14px;background:var(--gov-bg-secondary);border-bottom:1px solid var(--gov-border);display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--gov-text-muted);";
        const statusSpan = document.createElement("span");
        statusSpan.textContent = "Memuatkan pratonton PDF...";
        const openLink = document.createElement("a");
        openLink.href = pdfUrl;
        openLink.target = "_blank";
        openLink.rel = "noopener";
        openLink.style.cssText = "color:var(--gov-text);text-decoration:underline;font-weight:500;";
        openLink.textContent = "Buka Tab Baharu ↗";
        topBar.append(statusSpan, openLink);

        const iframe = document.createElement("iframe");
        iframe.src = pdfUrl;
        iframe.style.cssText = "flex:1;width:100%;border:none;background:var(--gov-bg);";
        iframe.addEventListener("load", function () {
          statusSpan.textContent = "Pratonton PDF sedia";
        });
        left.append(topBar, iframe);
      }

      const right = document.createElement("div");
      right.className = "plaud-gov-preview-right";

      const metaBox = document.createElement("div");
      metaBox.style.cssText =
        "background:var(--gov-bg-secondary);border:1px solid var(--gov-border);border-radius:10px;padding:12px;font-size:12.5px;display:flex;flex-direction:column;gap:6px;";
      const metaRows = [
        ["ID", String(tpl.id || "")],
        [tr("deptLabel"), String(tpl.department_code || "GLOBAL")],
        [
          tr("sharedWith"),
          Array.isArray(tpl.shared_with_departments) && tpl.shared_with_departments.length
            ? tpl.shared_with_departments.join(", ")
            : "—",
        ],
        [tr("tplCategory"), String(tpl.category || "Minit Mesyuarat")],
        [tr("colSize"), formatBytes(tpl.file_size_bytes)],
        [tr("uploadedBy"), String(tpl.uploaded_by_role || "system").toUpperCase()],
      ];
      metaRows.forEach(function (pair) {
        const line = document.createElement("div");
        const strong = document.createElement("strong");
        strong.style.color = "var(--gov-text-muted)";
        strong.textContent = pair[0] + ": ";
        line.append(strong, document.createTextNode(pair[1]));
        metaBox.appendChild(line);
      });
      right.appendChild(metaBox);

      const isKrisa =
        String(tpl.engine_type || "").toLowerCase() === "krisa_mcp" ||
        String(tpl.id || "").indexOf("krisa_") === 0 ||
        Boolean(tpl.is_builtin_krisa);

      if (isKrisa) {
        const krisaReadOnlyWrap = document.createElement("div");
        krisaReadOnlyWrap.style.cssText = "display:flex;flex-direction:column;gap:6px;";
        const krisaPill = document.createElement("span");
        krisaPill.className = "plaud-gov-badge";
        krisaPill.style.cssText =
          "align-self:flex-start;background:rgba(37,99,235,0.14);color:#2563eb;border:1px solid rgba(37,99,235,0.32);font-weight:600;";
        krisaPill.textContent = "KRISA MCP (Read-Only)";
        const krisaNote = document.createElement("div");
        krisaNote.style.cssText = "font-size:12px;color:var(--gov-text-muted);line-height:1.45;";
        krisaNote.textContent =
          "Templat rasmi KRISA (JDN) terbina dalam (baca sahaja). Digunakan terus oleh Agent 3 melalui enjin KRISA MCP.";
        krisaReadOnlyWrap.append(krisaPill, krisaNote);
        right.appendChild(krisaReadOnlyWrap);
      } else {
        const vars =
          (state.previewMeta && state.previewMeta.fields_schema) || tpl.fields_schema || [];
        const varTitle = document.createElement("div");
        varTitle.style.cssText = "font-size:12.5px;font-weight:600;color:var(--gov-text);";
        varTitle.textContent = "Pemboleh Ubah Jinja2 (" + vars.length + ") — klik untuk salin:";
        right.appendChild(varTitle);

        const varWrap = document.createElement("div");
        varWrap.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;";
        vars.forEach(function (v) {
          const chip = document.createElement("button");
          chip.type = "button";
          chip.className = "plaud-gov-var-chip";
          const token = "{{ " + v + " }}";
          chip.textContent = token;
          chip.title = "Klik untuk salin " + token;
          chip.addEventListener("click", function () {
            if (navigator.clipboard && navigator.clipboard.writeText) {
              navigator.clipboard.writeText(token).catch(function () {});
            }
            showToast("Disalin: " + token, "info");
          });
          varWrap.appendChild(chip);
        });
        right.appendChild(varWrap);
      }

      const actRow = document.createElement("div");
      actRow.style.cssText = "display:flex;flex-direction:column;gap:8px;margin-top:auto;padding-top:12px;";
      if (hasPermission("can_set_default_template") && !tpl.is_default && !isKrisa) {
        const setDefBtn = document.createElement("button");
        setDefBtn.type = "button";
        setDefBtn.className = "plaud-gov-btn plaud-gov-btn-primary";
        setDefBtn.textContent = "Jadikan Lalai";
        setDefBtn.addEventListener("click", async function () {
          try {
            await apiFetch("/api/v1/templates/" + encodeURIComponent(tpl.id) + "/set-default", {
              method: "POST",
            });
            showToast("'" + tpl.name + "' ditetapkan sebagai lalai.", "success");
            notifyTemplatesUpdated();
            closePreviewModal();
            await loadAllData();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
        actRow.appendChild(setDefBtn);
      }
      if (!isBuiltIn) {
        const dlLink = document.createElement("a");
        dlLink.className = "plaud-gov-btn";
        dlLink.style.textDecoration = "none";
        dlLink.href = API_BASE + "/api/v1/templates/" + encodeURIComponent(tpl.id) + "/download";
        dlLink.target = "_blank";
        dlLink.rel = "noopener";
        dlLink.textContent = "Muat Turun .docx";
        actRow.appendChild(dlLink);
      }
      right.appendChild(actRow);

      cols.append(left, right);
      box.append(hdr, cols);
      previewModalEl.appendChild(box);
    }

    // -----------------------------------------------------------------------
    // Global Coordination: Close on AI Queue / RAG Search / Chat Navigation
    // -----------------------------------------------------------------------
    document.addEventListener(
      "click",
      function (e) {
        if (!state.open) return;
        const target = e.target;
        if (!target || typeof target.closest !== "function") return;
        if (
          target.closest('[data-plaud-queue-btn="true"]') ||
          target.closest('[data-plaud-rag-search-btn="true"]') ||
          target.closest('nav a, aside a, [data-testid="convo-item"], [data-testid="new-chat-button"]')
        ) {
          closePanel();
        }
      },
      true
    );

    let redactPreviewModalEl = null;

    function closeRedactPreviewModal() {
      state.redactPreviewOpen = false;
      if (redactPreviewModalEl) {
        redactPreviewModalEl.remove();
        redactPreviewModalEl = null;
      }
    }

    function openRedactPreviewModal(res) {
      if (!res || !res.pdf_download_url) return;
      state.redactPreviewOpen = true;
      const baseUrl = String(res.pdf_download_url);
      const inlineUrl = baseUrl + (baseUrl.indexOf("?") >= 0 ? "&inline=1" : "?inline=1");

      if (!redactPreviewModalEl) {
        redactPreviewModalEl = document.createElement("div");
        redactPreviewModalEl.className = "plaud-gov-modal-overlay";
        redactPreviewModalEl.setAttribute("data-redact-preview-modal", "true");
        redactPreviewModalEl.addEventListener("click", function (e) {
          if (e.target === redactPreviewModalEl) closeRedactPreviewModal();
        });
        document.body.appendChild(redactPreviewModalEl);
      }
      applyThemeClass(redactPreviewModalEl);
      redactPreviewModalEl.textContent = "";

      const box = document.createElement("div");
      box.className = "plaud-gov-preview-box";
      box.style.cssText = "width:min(960px, 94vw);height:min(86vh, 840px);display:flex;flex-direction:column;";

      const hdr = document.createElement("div");
      hdr.className = "plaud-gov-header";
      const t = document.createElement("div");
      t.className = "plaud-gov-title";
      t.textContent = tr("redactPreviewBtn") + (res.filename ? " — " + res.filename : "");

      const hdrActions = document.createElement("div");
      hdrActions.style.cssText = "display:flex;align-items:center;gap:8px;";

      const openTabBtn = document.createElement("button");
      openTabBtn.type = "button";
      openTabBtn.className = "plaud-gov-btn plaud-gov-btn-sm";
      openTabBtn.setAttribute("data-no-filecard", "true");
      openTabBtn.textContent = tr("openNewTab");
      openTabBtn.addEventListener("click", function () {
        window.open(inlineUrl, "_blank", "noopener,noreferrer");
      });

      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "plaud-gov-close";
      closeBtn.setAttribute("aria-label", tr("close"));
      closeBtn.textContent = "✕";
      closeBtn.addEventListener("click", closeRedactPreviewModal);

      hdrActions.append(openTabBtn, closeBtn);
      hdr.append(t, hdrActions);

      const frameWrap = document.createElement("div");
      frameWrap.style.cssText = "flex:1;min-height:0;background:#ffffff;display:flex;";

      const iframe = document.createElement("iframe");
      iframe.src = inlineUrl;
      iframe.title = res.filename || "Redacted PDF Preview";
      iframe.style.cssText = "width:100%;height:100%;border:none;background:#ffffff;";
      frameWrap.appendChild(iframe);

      box.append(hdr, frameWrap);
      redactPreviewModalEl.appendChild(box);
    }

    // Escape key dismissal: close Edit modal / PIN modal / Preview modal first, then Governance Hub
    document.addEventListener(
      "keydown",
      function (e) {
        if (e.key !== "Escape") return;
        if (redactPreviewModalEl || state.redactPreviewOpen) {
          e.preventDefault();
          e.stopPropagation();
          closeRedactPreviewModal();
          return;
        }
        if (editModalEl || state.editTemplate) {
          e.preventDefault();
          e.stopPropagation();
          closeEditModal();
          return;
        }
        if (pinModalEl || state.pinModalRole) {
          e.preventDefault();
          e.stopPropagation();
          closePinModal();
          return;
        }
        if (previewModalEl || state.previewTemplate) {
          e.preventDefault();
          e.stopPropagation();
          closePreviewModal();
          return;
        }
        if (state.open) {
          e.preventDefault();
          e.stopPropagation();
          closePanel();
        }
      },
      true
    );

    window.addEventListener("resize", function () {
      if (state.open) updatePanelOffset();
    });

    // -----------------------------------------------------------------------
    // Bootstrap + Multi-Strategy Identity Detection & SPA MutationObserver
    // -----------------------------------------------------------------------
    function init() {
      installAuthHooks();
      if (typeof MutationObserver !== "undefined" && document.body) {
        const obs = new MutationObserver(function () {
          if (state.canAccessHub && !document.querySelector('[data-plaud-gov-btn="true"]')) {
            ensureRailButton();
          }
        });
        obs.observe(document.body, { childList: true, subtree: true });
      }
      // Fallback after 600ms if passive XHR/fetch hooks haven't captured the user yet
      setTimeout(function () {
        resolveLibreChatIdentityFallback();
      }, 600);
    }

    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", init);
    } else {
      init();
    }
  } catch (err) {
    console.error("[2enAI GovHub] Init error:", err);
  }
})();
